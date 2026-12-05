#!/usr/bin/env python3
"""把学习状态导出成四样东西：掌握地图、错题本（含考前一页）、Anki 卡片、日历。

只用标准库，不联网。输入是一份学习状态 JSON（格式见 references/study-exports.md，
例子见 assets/study-state.example.json），也可以直接读 Core 的 export 文件。

    python3 scripts/eju_study_export.py map      state.json -o 掌握地图.md
    python3 scripts/eju_study_export.py mistakes state.json -o 错题本.md
    python3 scripts/eju_study_export.py onepage  state.json -o 考前一页.md
    python3 scripts/eju_study_export.py anki     state.json -o anki.txt
    python3 scripts/eju_study_export.py ics      state.json -o 复习.ics
    python3 scripts/eju_study_export.py map --core-export core-export.json

不写 -o 就打印到屏幕。输出文件已存在时不覆盖，加 --force 才覆盖。
"""
import argparse
import datetime
import hashlib
import json
import os
import sys

RESULTS = ("independent", "hinted", "answer_seen", "guessed", "wrong", "seen_only", "ungraded")
LEVELS = ["未测", "只看过", "待回炉", "独立做对一次", "隔几天后仍独立做对"]
CAUSES = ["读题/日语理解", "知识", "方法", "图表", "计算", "时间", "待确认"]
GAP_DAYS = 2


class ExportError(Exception):
    pass


def _date(text, where):
    try:
        return datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ExportError(f"{where} 的日期要写成 YYYY-MM-DD：{text!r}")


def load_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError) as e:
        raise ExportError(f"读不了学习状态文件：{e}")
    if isinstance(state, dict) and state.get("format") == "eju-core-export":
        state = from_core_export(state)
    return validate(state)


def validate(state):
    if not isinstance(state, dict) or not isinstance(state.get("items"), list):
        raise ExportError("学习状态要是一个对象，里面有 items 列表。")
    if state.get("exam_date"):
        _date(state["exam_date"], "exam_date")
    seen = set()
    for i, item in enumerate(state["items"]):
        where = f"items[{i}]"
        if not isinstance(item, dict) or not item.get("id") or not item.get("node"):
            raise ExportError(f"{where} 需要 id 和 node。")
        if item["id"] in seen:
            raise ExportError(f"题目 id 重复：{item['id']}")
        seen.add(item["id"])
        for j, ev in enumerate(item.get("events", [])):
            if ev.get("result") not in RESULTS:
                raise ExportError(f"{where}.events[{j}].result 只能是 {'、'.join(RESULTS)}")
            _date(ev.get("date"), f"{where}.events[{j}]")
        if item.get("retest_date"):
            _date(item["retest_date"], f"{where}.retest_date")
        if item.get("cause") and item["cause"] not in CAUSES:
            raise ExportError(f"{where}.cause 只能是 {'、'.join(CAUSES)}")
    return state


def from_core_export(data):
    """Core 的结构化导出 → 学习状态。只用实际保存的作答和曝光；错因和修正 Core 导出里没有。"""
    retracted = {e.get("targetId") for e in data.get("events", []) if e.get("type") == "retract"}
    items = {}
    for e in data.get("events", []):
        if e.get("type") not in ("attempt", "exposure") or e.get("id") in retracted:
            continue
        item = items.setdefault(e["itemId"], {"id": e["itemId"], "source": e["itemId"],
                                             "node": (e.get("nodes") or ["未标节点"])[-1], "events": []})
        if e.get("nodes"):
            item["node"] = e["nodes"][-1]
        if e["type"] == "exposure":
            result = "answer_seen" if e.get("level") == "answer" else "seen_only"
        elif e.get("result") == "ungraded":
            result = "ungraded"
        elif e.get("result") != "correct":
            result = "wrong"
        elif e.get("guessed"):
            result = "guessed"
        elif e.get("hint", "H0") != "H0":
            result = "hinted"
        else:
            result = "independent"
        item["events"].append({"date": e["date"], "result": result,
                               "same_item_redo": bool(e.get("seenBefore")) and e["type"] == "attempt"})
    return {"source": "core-export", "items": list(items.values())}


def item_level(item):
    """看过不等于掌握：只有没见过答案的独立做对才往上走，同一道题重做不算隔天再测。"""
    events = sorted(item.get("events", []), key=lambda e: e["date"])
    if not events:
        return 0
    graded = [e for e in events if e["result"] not in ("seen_only", "ungraded")]
    if not graded:
        return 1
    if graded[-1]["result"] != "independent":
        return 1 if graded[-1]["result"] == "answer_seen" and len(graded) == 1 else 2
    clean = [datetime.date.fromisoformat(e["date"]) for e in graded
             if e["result"] == "independent" and not e.get("same_item_redo")]
    last_miss = max([datetime.date.fromisoformat(e["date"]) for e in graded if e["result"] != "independent"],
                    default=None)
    if last_miss:
        clean = [d for d in clean if d > last_miss]
    if not clean:
        return 2   # 最近一次做对的是见过的原题，只证明记住了
    return 4 if (max(clean) - min(clean)).days >= GAP_DAYS else 3


def node_rows(state):
    """节点的状态取它下面各题里最弱的一档：一道题做对不代表整个节点稳了。"""
    nodes = {}
    for item in state["items"]:
        row = nodes.setdefault((item.get("subject", ""), item["node"]),
                               {"levels": [], "self_marked": False, "open": 0, "last": ""})
        row["levels"].append(item_level(item))
        row["self_marked"] = row["self_marked"] or bool(item.get("self_marked"))
        row["open"] += 1 if is_open(item) else 0
        row["last"] = max([row["last"]] + [e["date"] for e in item.get("events", [])])
    return nodes


def is_open(item):
    return item_level(item) == 2 or (item.get("cause") and item.get("retest_status") != "passed")


def render_map(state):
    out = ["# 掌握地图", "",
           "状态只根据记录下来的作答。没出现的节点是未测，不是已掌握；节点取它下面最弱的一道题。", "",
           "|科目|节点|状态|题数|未关闭|最近作答|本人自评|", "|---|---|---|---:|---:|---|---|"]
    rows = node_rows(state)
    for (subject, node), row in sorted(rows.items(), key=lambda kv: (kv[0][0], min(kv[1]["levels"]), kv[0][1])):
        out.append(f"|{subject or '—'}|{node}|{LEVELS[min(row['levels'])]}|{len(row['levels'])}|{row['open']}|"
                   f"{row['last'] or '—'}|{'已会（未检验）' if row['self_marked'] else ''}|")
    counts = [sum(1 for r in rows.values() if min(r["levels"]) == i) for i in range(len(LEVELS))]
    out += ["", "合计：" + "，".join(f"{LEVELS[i]} {n}" for i, n in enumerate(counts) if n) if rows else "还没有记录。",
            "", f"「{LEVELS[4]}」指两次独立做对相隔至少 {GAP_DAYS} 天，用的是没见过的同类题。"
                "本人自评单独一栏，不改变状态。这张表不能换算成分数。"]
    return "\n".join(out) + "\n"


def open_items(state):
    return [it for it in state["items"] if is_open(it)]


def render_mistakes(state):
    out = ["# 错题本", "", "只列还没关闭的错因。回炉用没见过的同类题做对才关闭；同一道原题重做只证明记住了。", ""]
    items = open_items(state)
    if not items:
        return "\n".join(out + ["现在没有未关闭的错题。"]) + "\n"
    for cause in CAUSES + [None]:
        group = [it for it in items if (it.get("cause") if it.get("cause") in CAUSES else None) == cause]
        if not group:
            continue
        out += [f"## {cause or '还没标错因'}（{len(group)}）", ""]
        for it in sorted(group, key=lambda x: x.get("retest_date") or "9999"):
            last = sorted(it.get("events", []), key=lambda e: e["date"])[-1:] or [{}]
            out.append(f"- **{it.get('source') or it['id']}**｜{it.get('subject', '')} {it['node']}")
            if it.get("fix"):
                out.append(f"  - 修正：{it['fix']}")
            out.append(f"  - 最近：{last[0].get('date', '无记录')} {RESULT_LABEL.get(last[0].get('result'), '')}"
                       f"｜回炉：{it.get('retest_date') or '未安排'}"
                       + (f"（{RETEST_LABEL.get(it.get('retest_status'), it.get('retest_status'))}）" if it.get("retest_status") else ""))
    return "\n".join(out) + "\n"


RESULT_LABEL = {"independent": "独立做对", "hinted": "提示后做对", "answer_seen": "看答案后", "guessed": "猜对",
                "wrong": "做错", "seen_only": "只看过", "ungraded": "未评分", None: ""}
RETEST_LABEL = {"planned": "已安排", "passed": "已通过", "failed": "未通过，第二轮", "postponed": "顺延"}


def render_onepage(state, limit=18):
    items = [it for it in open_items(state) if it.get("fix")]
    order = sorted(items, key=lambda it: (CAUSES.index(it["cause"]) if it.get("cause") in CAUSES else 99,
                                          it.get("retest_date") or "9999"))
    out = ["# 考前一页", ""]
    if state.get("exam_date"):
        out += [f"考试：{state['exam_date']}", ""]
    out += ["只放还没关闭、而且有一句话修正的错因。考前看这一页，不新开题。", ""]
    if not order:
        return "\n".join(out + ["现在没有可放的条目。"]) + "\n"
    for it in order[:limit]:
        out.append(f"- [{it.get('cause') or '待确认'}] {it['node']}：{it['fix']}（{it.get('source') or it['id']}）")
    if len(order) > limit:
        out += ["", f"还有 {len(order) - limit} 条没放进来，完整的见错题本。"]
    return "\n".join(out) + "\n"


def _field(text):
    return " ".join(str(text).replace("\t", " ").split())


def render_anki(state, deck="EJU 错因卡"):
    """Anki 的文本导入格式：制表符分隔，文件头声明分隔符、牌组和列。"""
    rows = []
    for it in state["items"]:
        card = it.get("card") or {}
        if card.get("front") and card.get("back"):
            tags = " ".join(t.replace(" ", "_") for t in ["eju", it.get("subject", ""), it.get("cause", "")] if t)
            rows.append("\t".join([_field(card["front"]), _field(card["back"]),
                                   _field(it.get("source") or it["id"]), tags]))
    if not rows:
        raise ExportError("没有可导出的卡片：题目里要有 card.front 和 card.back。")
    head = ["#separator:tab", "#html:false", f"#deck:{deck}", "#notetype:Basic", "#columns:Front\tBack\tSource\tTags",
            "#tags column:4"]
    return "\n".join(head + rows) + "\n"


def _ics_text(text):
    return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line):
    raw, parts = line.encode("utf-8"), []
    while len(raw) > 75:
        cut = 75
        while cut > 0 and (raw[cut] & 0xC0) == 0x80:
            cut -= 1
        parts.append(raw[:cut].decode("utf-8"))
        raw = b" " + raw[cut:]
    parts.append(raw.decode("utf-8"))
    return "\r\n".join(parts)


def render_ics(state):
    events = []
    if state.get("exam_date"):
        events.append((state["exam_date"], "EJU 考试", "考试日期由学习者提供，以受験票为准。"))
    for it in state["items"]:
        if it.get("retest_date") and it.get("retest_status") != "passed":
            events.append((it["retest_date"], f"EJU 回炉：{it['node']}",
                           f"{it.get('source') or it['id']}。用没见过的同类题，先独立做。"))
    if not events:
        raise ExportError("没有可放进日历的日期：需要 exam_date 或题目的 retest_date。")
    stamp = "19700101T000000Z"   # 固定值，同样的输入得到同样的文件
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//eju-study-coach//study-export//ZH", "CALSCALE:GREGORIAN"]
    for day, title, note in sorted(events):
        d = datetime.date.fromisoformat(day)
        uid = hashlib.sha256(f"{day}|{title}|{note}".encode("utf-8")).hexdigest()[:24] + "@eju-study-coach"
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{d:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{d + datetime.timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_ics_text(title)}", f"DESCRIPTION:{_ics_text(note)}", "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


RENDER = {"map": render_map, "mistakes": render_mistakes, "onepage": render_onepage,
          "anki": render_anki, "ics": render_ics}


def main(argv=None):
    ap = argparse.ArgumentParser(description="导出掌握地图、错题本、考前一页、Anki 卡片、日历")
    ap.add_argument("kind", choices=sorted(RENDER))
    ap.add_argument("state", nargs="?", help="学习状态 JSON")
    ap.add_argument("--core-export", help="改用 Core 的 export 文件作输入")
    ap.add_argument("-o", "--output", help="输出文件；不写就打印")
    ap.add_argument("--force", action="store_true", help="输出文件已存在时覆盖")
    a = ap.parse_args(argv)
    try:
        if bool(a.state) == bool(a.core_export):
            raise ExportError("学习状态文件和 --core-export 二选一。")
        text = RENDER[a.kind](load_state(a.state or a.core_export))
        if not a.output:
            sys.stdout.write(text)
            return 0
        if os.path.exists(a.output) and not a.force:
            raise ExportError(f"{a.output} 已经存在，没有覆盖。换个文件名，或加 --force。")
        with open(a.output, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        print(f"已写入 {a.output}")
        return 0
    except ExportError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
