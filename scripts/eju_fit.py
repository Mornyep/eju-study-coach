#!/usr/bin/env python3
"""重新拟合一份估分数据包的参数（维护数据包时用，平时估分不需要）。

每个 200 分的分区：

    score = max(FLOOR, C - max(0, B*[有错题] + sum(w_i * x_i)))

    C    封顶分：全对能拿到的尺度分，不是 200。取自数据包的 calibration.json。
    B    刻度顶端的偏移。B > 0：第一道错题多扣一些；B < 0：有余量，第一道错题扣得少。
    w_i  题目权重 = u × 题档系数；x_i = 错 1、不确定 0.5、对 0

u 和 B 用往届「错 k 题 → 尺度分」样本拟合。样本分两种：分区样本（読解错 k 题 → 読解分）
和总分样本（読解错 kR 题 + 听力错 kL 题 → 总分）。两个分区一起拟合，总分样本也用得上。

样本只有错题数，没有具体错了哪几题，所以拟合时假设一位典型考生：每道题都可能错，
越难的题档越容易错（TIER_MISS）。

试过但没有采用（2026-11-12，留一法交叉验证）：
  * 加二次项：样本内误差更低（听力 9.8 → 8.3），但 27 题里错 16 题左右就触到 28 分的下限，
    不合理；错 0–8 题的曲线两种做法一样。
  * 拉大题档系数或错题倾向：误差变化不到 0.5 分。

    python3 scripts/eju_fit.py <数据包>             # 只打印诊断，不改文件
    python3 scripts/eju_fit.py <数据包> --write     # 写回数据包的 params.json
    python3 scripts/eju_fit.py <数据包> --samples 我的样本.csv --no-loo

数据包里的 samples.csv 是能公开的样本。发布的 params.json 拟合时可能另有没公开的样本
（见数据包的 README），所以用公开样本重新拟合，结果会有小的出入。
"""
import argparse
import csv
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eju_estimate import pack_dir  # noqa: E402

TIER_MULT = {"A": 1.25, "B": 1.0, "C": 0.8, "D": 0.5}   # weight multiplier
TIER_MISS = {"A": 0.5, "B": 1.0, "C": 2.0, "D": 2.5}    # relative odds of being the missed item
FLOOR = 25.0          # overwritten from calibration.json (official minima 28 / 30 in 2026-1)
MIN_SPREAD = 0.15     # the u band is never narrower than +-15 %
B_RANGE = (-6.0, 12.0)
U_RANGE = (3.0, 12.0)
DRAWS = 4000
HUBER = 8.0


def load_items(pack_path):
    with open(pack_path, encoding="utf-8") as f:
        key = json.load(f)
    by_scale = {"R": [], "L": []}
    for sec in key["sections"]:
        for it in sec["items"]:
            by_scale[sec["scale"]].append({"sec": sec["id"], "n": it["n"], "tier": it["tier"],
                                           "m": TIER_MULT[it["tier"]], "odds": TIER_MISS[it["tier"]]})
    return by_scale


def load_points(samples_path):
    """Section samples, total samples, and row counts by kind."""
    sec, tot, counts = {"R": [], "L": []}, [], {}
    with open(samples_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["use"] != "fit":
                continue
            grp = "total" if row["section"] == "TOTAL" else row["kind"]
            counts[grp] = counts.get(grp, 0) + 1
            base = {"loss": float(row["ceiling"]) - float(row["score"]), "w": float(row["weight"]),
                    "src": row["session"] + "/" + row["kind"], "score": float(row["score"])}
            if row["section"] == "TOTAL":
                k_r = float(row["r_wrong"])
                tot.append(dict(base, kR=k_r, kL=float(row["wrong"]) - k_r))
            else:
                sec[row["section"]].append(dict(base, k=float(row["wrong"])))
    return sec, tot, counts


def expected_cum(items):
    """E[sum of multipliers of the first j missed items], j = 0..n.

    Missed items are drawn without replacement with odds TIER_MISS
    (Efraimidis-Spirakis keys). Fixed seed, so the result is reproducible.
    """
    rng = random.Random(20261108)
    n = len(items)
    acc = [0.0] * (n + 1)
    for _ in range(DRAWS):
        order = sorted(items, key=lambda it: rng.random() ** (1.0 / it["odds"]), reverse=True)
        run = 0.0
        for j, it in enumerate(order, start=1):
            run += it["m"]
            acc[j] += run
    return [a / DRAWS for a in acc]


def cum_at(ecum, k):
    whole = int(k)
    if whole >= len(ecum) - 1:
        return ecum[-1]
    return ecum[whole] + (k - whole) * (ecum[whole + 1] - ecum[whole])


def top(b, k):
    """Top-of-scale offset, same rule as the page: slack (b < 0) applies in full
    once anything is wrong; an extra drop (b > 0) phases in over the first item."""
    if b < 0:
        return b if k > 0 else 0.0
    return b * min(k, 1.0)


def predict_loss(ecum, u, b, k):
    return max(0.0, top(b, k) + u * cum_at(ecum, k))


def huber(resid, delta=HUBER):
    """Quadratic for small residuals, linear beyond `delta` points, so that one
    wild self-report (e.g. '7 wrong -> 103') cannot drag the whole curve."""
    a = abs(resid)
    return 0.5 * a * a if a <= delta else delta * (a - 0.5 * delta)


def frange(lo, hi, step):
    out, x = [], lo
    while x <= hi + 1e-9:
        out.append(round(x, 4))
        x += step
    return out


def fit_section(sc, ecums, sec_rows, tot_rows, other, u_grid, b_grid):
    """Grid search for one section. Total samples enter with the other
    section's current prediction subtracted."""
    osc = "L" if sc == "R" else "R"
    targets = [(p["k"], cum_at(ecums[sc], p["k"]), p["loss"], p["w"]) for p in sec_rows]
    if other is not None:
        for t in tot_rows:
            rest = predict_loss(ecums[osc], other[0], other[1], t["k" + osc])
            targets.append((t["k" + sc], cum_at(ecums[sc], t["k" + sc]), t["loss"] - rest, t["w"]))
    best = None
    for b in b_grid:
        tops = [top(b, k) for k, _, _, _ in targets]
        for u in u_grid:
            err = 0.0
            for (_, c, y, w), tp in zip(targets, tops):
                err += w * huber(max(0.0, tp + u * c) - y)
            if best is None or err < best[0]:
                best = (err, u, b)
    return best[1], best[2]


def fit_joint(ecums, sec, tot, u_step=0.05, b_step=0.25, rounds=4):
    u_grid, b_grid = frange(U_RANGE[0], U_RANGE[1], u_step), frange(B_RANGE[0], B_RANGE[1], b_step)
    par = {sc: fit_section(sc, ecums, sec[sc], [], None, u_grid, b_grid) for sc in ("R", "L")}
    for _ in range(rounds):
        par["R"] = fit_section("R", ecums, sec["R"], tot, par["L"], u_grid, b_grid)
        par["L"] = fit_section("L", ecums, sec["L"], tot, par["R"], u_grid, b_grid)
    return par


def leave_one_out(ecums, sec, tot):
    """Refit without each sample in turn and predict it. Coarser grid (speed)."""
    acc = {"R": [0.0, 0.0], "L": [0.0, 0.0], "T": [0.0, 0.0]}
    for sc in ("R", "L"):
        for i, p in enumerate(sec[sc]):
            sec2 = dict(sec)
            sec2[sc] = sec[sc][:i] + sec[sc][i + 1:]
            par = fit_joint(ecums, sec2, tot, 0.1, 0.5, 2)
            acc[sc][0] += p["w"] * abs(predict_loss(ecums[sc], par[sc][0], par[sc][1], p["k"]) - p["loss"])
            acc[sc][1] += p["w"]
    for i, t in enumerate(tot):
        par = fit_joint(ecums, sec, tot[:i] + tot[i + 1:], 0.1, 0.5, 2)
        pred = sum(predict_loss(ecums[s], par[s][0], par[s][1], t["k" + s]) for s in ("R", "L"))
        acc["T"][0] += t["w"] * abs(pred - t["loss"])
        acc["T"][1] += t["w"]
    return {k: round(v[0] / v[1], 2) for k, v in acc.items()}


def weighted_quantile(pairs, q):
    pairs = sorted(pairs)
    total = sum(w for _, w in pairs)
    acc = 0.0
    for v, w in pairs:
        acc += w
        if acc >= q * total:
            return v
    return pairs[-1][0]


def main(argv=None):
    global FLOOR
    ap = argparse.ArgumentParser(description="重新拟合估分数据包的参数")
    ap.add_argument("pack", help="数据包 id 或目录")
    ap.add_argument("--samples", help="样本表，默认用数据包里的 samples.csv")
    ap.add_argument("--write", action="store_true", help="把结果写回数据包的 params.json")
    ap.add_argument("--no-loo", action="store_true", help="跳过留一法交叉验证（慢）")
    a = ap.parse_args(argv)
    data = pack_dir(a.pack)
    with open(os.path.join(data, "calibration.json"), encoding="utf-8") as f:
        cal = json.load(f)
    ceil = cal["ceiling_prior"]
    FLOOR = float(cal.get("floor_prior", FLOOR))
    items = load_items(os.path.join(data, "pack.json"))
    sec, tot, counts = load_points(a.samples or os.path.join(data, "samples.csv"))
    ecums = {sc: expected_cum(items[sc]) for sc in ("R", "L")}
    par = fit_joint(ecums, sec, tot)
    params = {"tier_mult": TIER_MULT, "tier_miss_odds": TIER_MISS, "floor": FLOOR, "sections": {},
              "sample_counts": counts}

    for sc in ("R", "L"):
        ecum, (u, b) = ecums[sc], par[sc]
        mults = [it["m"] for it in items[sc]]
        print(f"\n== {sc}: {len(mults)} items, {len(sec[sc])} section samples + {len(tot)} total samples ->  u={u}  B={b}")
        ratios, abs_err, wsum, per_wrong = [], 0.0, 0.0, []
        for p in sorted(sec[sc], key=lambda x: x["k"]):
            pred = predict_loss(ecum, u, b, p["k"])
            base = u * cum_at(ecum, p["k"])
            if base > 0:
                ratios.append(((p["loss"] - top(b, p["k"])) / base, p["w"]))
            abs_err += p["w"] * abs(pred - p["loss"])
            wsum += p["w"]
            per_wrong.append((p["loss"] / p["k"], p["w"]))
            print(f"   k={p['k']:<4} obs loss {p['loss']:5.1f}  pred {pred:5.1f}  resid {p['loss'] - pred:+5.1f}  w={p['w']}  [{p['src']}]")
        mae = abs_err / wsum
        lo_f = min(weighted_quantile(ratios, 0.10), 1 - MIN_SPREAD)
        hi_f = max(weighted_quantile(ratios, 0.90), 1 + MIN_SPREAD)
        lo_f, hi_f = max(lo_f, 0.6), min(hi_f, 1.6)
        obs_per = sum(v * w for v, w in per_wrong) / sum(w for _, w in per_wrong)
        print(f"   in-sample weighted MAE = {mae:.1f} pts;  u band factor {lo_f:.2f}..{hi_f:.2f};  "
              f"mean item weight {u * sum(mults) / len(mults):.1f};  sum of weights {u * sum(mults):.0f} (ceiling {ceil[sc]['mid']})")
        curve = [max(FLOOR, ceil[sc]["mid"] - predict_loss(ecum, u, b, k)) for k in range(0, len(mults) + 1)]
        params["sections"][sc] = {
            "C": ceil[sc], "B": round(b, 2), "u": round(u, 2), "uLoF": round(lo_f, 3), "uHiF": round(hi_f, 3),
            "mae": round(mae, 2), "nFit": len(sec[sc]), "obsPerWrong": round(obs_per, 1),
            "items": [{"sec": it["sec"], "n": it["n"], "tier": it["tier"], "w": round(u * it["m"], 2)}
                      for it in items[sc]],
            "typical_curve": [round(v, 1) for v in curve],
        }
        mono = all(curve[i] >= curve[i + 1] for i in range(len(curve) - 1))
        print(f"   all-correct={curve[0]:.1f} (not 200), monotone={mono}, typical curve k=0..12: {[round(v) for v in curve[:13]]}")

    print("\n== total samples (in the fit)")
    params["checks"] = []
    for t in sorted(tot, key=lambda x: x["kR"] + x["kL"]):
        pred_loss = sum(predict_loss(ecums[s], par[s][0], par[s][1], t["k" + s]) for s in ("R", "L"))
        predicted = t["score"] + t["loss"] - pred_loss
        params["checks"].append({"session": t["src"].split("/")[0], "r_wrong": t["kR"], "l_wrong": t["kL"],
                                 "observed": t["score"], "predicted": round(predicted, 1)})
        print(f"   [{t['src']}] R{t['kR']:g}+L{t['kL']:g}: observed {t['score']:.0f}, model {predicted:.0f}  w={t['w']}")

    if not a.no_loo:
        print("\n== leave-one-out cross-validation (weighted mean abs error, points)")
        params["loo"] = leave_one_out(ecums, sec, tot)
        print(f"   reading {params['loo']['R']}, listening {params['loo']['L']}, totals {params['loo']['T']}")

    nov = cal.get("item_mentions", {})
    params["sample_summary"] = {
        "individual": counts.get("self", 0) + counts.get("teacher", 0),
        "totals": counts.get("total", 0),
        "table_bands": counts.get("table", 0),
        "official_sessions": len(cal.get("official", [])),
        "nov_threads": nov.get("threads", 0),
        "nov_comments": nov.get("comments_scanned", 0),
    }

    if a.write:
        with open(os.path.join(data, "params.json"), "w", encoding="utf-8") as f:
            json.dump(params, f, ensure_ascii=False, indent=1)
        print("\nwrote params.json")
    return params


if __name__ == "__main__":
    main()
