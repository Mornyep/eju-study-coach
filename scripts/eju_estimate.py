#!/usr/bin/env python3
"""EJU 非官方估分：按一份卷子的数据包，把错题换算成尺度分的估计区间。

只用标准库，不联网，不写学习记录。结果是估计，不是 JASSO 的成绩。

    python3 scripts/eju_estimate.py list
    python3 scripts/eju_estimate.py show 2026-2-ja-tokyo
    python3 scripts/eju_estimate.py score 2026-2-ja-tokyo --wrong R-3,LR-4 --unsure L-20
    python3 scripts/eju_estimate.py score 2026-2-ja-tokyo --counts R=3,L=5
    python3 scripts/eju_estimate.py score 2026-2-ja-tokyo --wrong R-3 --writing 35 --handoff eju-estimate.json

题号写成「分区-题号」，分区和题号以 show 的输出为准。数据包可以写 id，也可以写目录路径。
"""
import argparse
import datetime
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PACKS = os.path.normpath(os.path.join(HERE, "..", "assets", "estimator", "packs"))
NAME, VERSION = "eju-study-coach estimator", "1.0"
SPARSE = 12   # 一个分区标记超过这么多题时，几乎没有样本支撑


class EstimateError(Exception):
    pass


def top(b, x):
    """刻度顶端的偏移：b < 0 是余量，只要有标记就整份生效；b > 0 随第一道错题逐步加上。"""
    if b < 0:
        return b if x > 0 else 0.0
    return b * min(1, x)


def score(params, states):
    """states: {"R-1": "w", "LR-4": "u"}，没写的题按做对算。返回 R、L、T 的 mid/lo/hi。"""
    out, floor = {}, params["floor"]
    for sc in ("R", "L"):
        p = params["sections"][sc]
        sum_w = sum_u = 0.0
        n_w = n_u = 0
        for it in p["items"]:
            s = states.get(f"{it['sec']}-{it['n']}")
            if s == "w":
                sum_w += it["w"]
                n_w += 1
            elif s == "u":
                sum_u += it["w"]
                n_u += 1
        x = n_w + 0.5 * n_u
        b = p["B"]
        b_opt, b_pes = b - 0.5 * abs(b), b + 0.5 * abs(b)
        mid = max(floor, p["C"]["mid"] - max(0.0, top(b, x) + sum_w + 0.5 * sum_u))
        hi = max(floor, p["C"]["hi"] - max(0.0, top(b_opt, n_w) + p["uLoF"] * sum_w))
        lo = max(floor, p["C"]["lo"] - max(0.0, top(b_pes, n_w + n_u) + p["uHiF"] * (sum_w + sum_u)))
        out[sc] = {"mid": mid, "lo": min(lo, mid), "hi": max(hi, mid), "n_wrong": n_w, "n_unsure": n_u}
    out["T"] = _total(out)
    return out


def score_counts(params, counts):
    """只知道每个分区错了几题时的粗估：用拟合时的「典型考生」曲线，区间沿用同一组系数。"""
    out, floor = {}, params["floor"]
    for sc in ("R", "L"):
        p = params["sections"][sc]
        curve, k = p["typical_curve"], float(counts.get(sc, 0))
        if k < 0 or k > len(curve) - 1:
            raise EstimateError(f"{sc} 的错题数要在 0 到 {len(curve) - 1} 之间")
        whole = min(int(k), len(curve) - 2)
        mid = curve[whole] + (k - whole) * (curve[whole + 1] - curve[whole])
        b = p["B"]
        base = max(0.0, p["C"]["mid"] - mid - top(b, k))   # 典型考生错 k 题时的权重和
        b_opt, b_pes = b - 0.5 * abs(b), b + 0.5 * abs(b)
        hi = max(floor, p["C"]["hi"] - max(0.0, top(b_opt, k) + p["uLoF"] * base))
        lo = max(floor, p["C"]["lo"] - max(0.0, top(b_pes, k) + p["uHiF"] * base))
        out[sc] = {"mid": mid, "lo": min(lo, mid), "hi": max(hi, mid), "n_wrong": k, "n_unsure": 0}
    out["T"] = _total(out)
    return out


def _total(out):
    m = out["R"]["mid"] + out["L"]["mid"]
    return {
        "mid": m,
        "hi": m + math.hypot(out["R"]["hi"] - out["R"]["mid"], out["L"]["hi"] - out["L"]["mid"]),
        "lo": m - math.hypot(out["R"]["mid"] - out["R"]["lo"], out["L"]["mid"] - out["L"]["lo"]),
    }


def pack_dir(ref):
    if os.path.isdir(ref):
        return ref
    path = os.path.join(PACKS, ref)
    if os.path.sep in ref or ref in ("", ".", "..") or not os.path.isdir(path):
        raise EstimateError(f"没有这份数据包：{ref}。用 list 看现有的数据包。")
    return path


def load_pack(ref):
    d = pack_dir(ref)
    try:
        with open(os.path.join(d, "pack.json"), encoding="utf-8") as f:
            pack = json.load(f)
        with open(os.path.join(d, "params.json"), encoding="utf-8") as f:
            params = json.load(f)
    except (OSError, ValueError) as e:
        raise EstimateError(f"数据包不完整或读不了：{e}")
    return pack, params


def list_packs():
    out = []
    if os.path.isdir(PACKS):
        for name in sorted(os.listdir(PACKS)):
            try:
                pack, _ = load_pack(name)
            except EstimateError:
                continue
            out.append({"id": pack["id"], "paper": pack["paper"], "status": pack.get("status", "")})
    return out


def valid_ids(params):
    return {f"{it['sec']}-{it['n']}" for sc in ("R", "L") for it in params["sections"][sc]["items"]}


def parse_marks(wrong, unsure, params):
    ids, states = valid_ids(params), {}
    for text, mark in ((wrong, "w"), (unsure, "u")):
        for raw in (text or "").replace("，", ",").split(","):
            key = raw.strip().upper()
            if not key:
                continue
            if key not in ids:
                raise EstimateError(f"这份卷子没有 {raw.strip()} 这道题。用 show 看分区和题号。")
            if states.get(key, mark) != mark:
                raise EstimateError(f"{key} 同时出现在错题和不确定里，只能选一个。")
            states[key] = mark
    return states


def parse_counts(text):
    counts = {}
    for raw in text.replace("，", ",").split(","):
        if not raw.strip():
            continue
        try:
            k, v = raw.split("=")
            k, v = k.strip().upper(), float(v)
        except ValueError:
            raise EstimateError("错题数写成 R=3,L=5（R 是読解，L 是聴解・聴読解合计）。")
        if k not in ("R", "L"):
            raise EstimateError("错题数只分 R（読解）和 L（聴解・聴読解合计）。")
        counts[k] = v
    return counts


def build_result(pack, params, res, mode, writing=None):
    warnings = []
    if pack.get("status") == "provisional":
        warnings.append(pack.get("status_note") or "参数还没有用本回的官方成绩校准过。")
    for sc in ("R", "L"):
        if res[sc]["n_wrong"] + res[sc]["n_unsure"] > SPARSE:
            warnings.append(f"{pack['scales'][sc]['name']}标记超过 {SPARSE} 题，这个范围几乎没有样本支撑，只能当粗略参考。")
    if mode == "counts":
        warnings.append("只按错题数估，没有区分错的是哪几题，比逐题标记更粗。")
    rnd = lambda r: {k: int(round(r[k])) for k in ("lo", "mid", "hi")}
    result = {
        "official": False,
        "pack": pack["id"], "paper": pack["paper"], "mode": mode,
        "reading": dict(rnd(res["R"]), all_correct=params["sections"]["R"]["C"]["mid"],
                        wrong=res["R"]["n_wrong"], unsure=res["R"]["n_unsure"]),
        "listening": dict(rnd(res["L"]), all_correct=params["sections"]["L"]["C"]["mid"],
                          wrong=res["L"]["n_wrong"], unsure=res["L"]["n_unsure"]),
        "total": rnd(res["T"]),
        "cross_validation_error": params.get("loo"),
        "warnings": warnings,
    }
    if writing is not None:
        result["writing_self_assessed"] = writing
    return result


def handoff(pack, result):
    """报考文书一侧读取的交接格式（schema_version 1）。"""
    basis = f"{pack['paper']}，对答案后" + ("按错题数" if result["mode"] == "counts" else "逐题标记") + "换算；非官方估计"
    subjects = [{"id": pack["scales"][sc]["handoff_id"], "kind": "estimate",
                 "low": result[key]["lo"], "mid": result[key]["mid"], "high": result[key]["hi"], "basis": basis}
                for sc, key in (("R", "reading"), ("L", "listening"))]
    if "writing_self_assessed" in result:
        w = result["writing_self_assessed"]
        subjects.append({"id": "japanese_writing", "kind": "estimate", "low": w, "mid": w, "high": w,
                         "basis": "自评，記述无法对答案"})
    return {
        "schema_version": 1,
        "session": pack["session"],
        "estimator": {"name": NAME, "version": VERSION,
                      "method": "封顶分减去按题档加权的扣分；系数由往届「错题数→尺度分」样本拟合，区间约覆盖样本八成的散布"},
        "generated_at": datetime.datetime.now().astimezone().replace(microsecond=0).isoformat(),
        "subjects": subjects,
    }


def text_report(r):
    line = lambda name, v, extra="": f"{name}  约 {v['mid']}（{v['lo']}–{v['hi']}）{extra}"
    out = [f"{r['paper']}｜非官方估分，不是成绩",
           line("読解        ", r["reading"], f"  全对约 {r['reading']['all_correct']}"),
           line("聴解・聴読解", r["listening"], f"  全对约 {r['listening']['all_correct']}"),
           line("合计（400） ", r["total"])]
    if "writing_self_assessed" in r:
        w = r["writing_self_assessed"]
        out.append(f"含記述自评 {w}：约 {r['total']['mid'] + w}（{r['total']['lo'] + w}–{r['total']['hi'] + w}，满分 450）")
    out += ["注意：" + w for w in r["warnings"]]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="EJU 非官方估分")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="列出数据包")
    sp = sub.add_parser("show", help="看一份数据包的分区、题号和题档")
    sp.add_argument("pack")
    sc = sub.add_parser("score", help="估分")
    sc.add_argument("pack")
    sc.add_argument("--wrong", default="", help="做错的题，如 R-3,LR-4")
    sc.add_argument("--unsure", default="", help="不确定的题，按半道错题算")
    sc.add_argument("--counts", help="只知道错题数时用，如 R=3,L=5；不能和 --wrong/--unsure 同用")
    sc.add_argument("--writing", type=int, help="記述自评分（0–50），只做加总，不参与换算")
    sc.add_argument("--handoff", metavar="FILE", help="另存一份报考文书可读的交接文件")
    sc.add_argument("--json", action="store_true", help="输出 JSON")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            print(json.dumps(list_packs(), ensure_ascii=False, indent=1))
            return 0
        pack, params = load_pack(a.pack)
        if a.cmd == "show":
            print(f"{pack['paper']}（{pack['id']}，{pack.get('status', '')}）")
            for s in pack["sections"]:
                print(f"{s['id']}  {s['name']}  →{pack['scales'][s['scale']]['name']}： " +
                      " ".join(f"{s['id']}-{it['n']}[{it['tier']}]" for it in s["items"]))
            print("题档：" + "；".join(f"{k} {v}" for k, v in pack["tiers"].items()))
            return 0
        if a.writing is not None and not 0 <= a.writing <= 50:
            raise EstimateError("記述自评分在 0 到 50 之间。")
        if a.counts:
            if a.wrong or a.unsure:
                raise EstimateError("--counts 不能和 --wrong/--unsure 同用。")
            res, mode = score_counts(params, parse_counts(a.counts)), "counts"
        else:
            res, mode = score(params, parse_marks(a.wrong, a.unsure, params)), "items"
        result = build_result(pack, params, res, mode, a.writing)
        if a.handoff:
            with open(a.handoff, "w", encoding="utf-8") as f:
                json.dump(handoff(pack, result), f, ensure_ascii=False, indent=2)
                f.write("\n")
            result["handoff_file"] = a.handoff
        print(json.dumps(result, ensure_ascii=False, indent=1) if a.json else text_report(result))
        return 0
    except EstimateError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
