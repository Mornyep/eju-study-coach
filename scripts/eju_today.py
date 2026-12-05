#!/usr/bin/env python3
"""每日简报：今天该做哪一件事。给定时提醒用，只读，不改任何记录。

    python3 scripts/eju_today.py state.json
    python3 scripts/eju_today.py state.json --date 2027-05-08 --minutes 20 --json
    python3 scripts/eju_today.py --core-export core-export.json

输入和 eju_study_export.py 相同。没有到期的事时 nothing_due 为 true，提醒方应当保持安静。
"""
import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eju_study_export as ex  # noqa: E402

SOON_DAYS = 2


def brief(state, today, minutes=None):
    def label(it):
        return f"{it['node']}（{it.get('source') or it['id']}）"

    due, soon, unscheduled = [], [], []
    for it in state["items"]:
        if not ex.is_open(it):
            continue
        when = it.get("retest_date")
        if not when or it.get("retest_status") == "passed":
            unscheduled.append(it)
            continue
        gap = (datetime.date.fromisoformat(when) - today).days
        if gap <= 0:
            due.append((gap, it))
        elif gap <= SOON_DAYS:
            soon.append((gap, it))
    due.sort(key=lambda x: x[0])
    last = max([e["date"] for it in state["items"] for e in it.get("events", [])], default=None)
    days_left = (datetime.date.fromisoformat(state["exam_date"]) - today).days if state.get("exam_date") else None
    if due:
        gap, it = due[0]
        first = f"回炉 {label(it)}：找一道没见过的同类题，先独立做"
        why = "今天到期" if gap == 0 else f"已过期 {-gap} 天"
    elif unscheduled:
        it = unscheduled[0]
        first, why = f"给 {label(it)} 安排一次回炉，或者现在就做一道没见过的同类题", "错因还没关闭，也没有回炉日期"
    else:
        first, why = None, None
    return {
        "format": "eju-daily-brief", "date": today.isoformat(), "minutes": minutes,
        "exam_date": state.get("exam_date"), "days_to_exam": days_left,
        "exam_passed": days_left is not None and days_left < 0,
        "sprint": days_left is not None and 0 <= days_left < 21,
        "last_study_date": last,
        "days_since_last_study": (today - datetime.date.fromisoformat(last)).days if last else None,
        "due": [{"item": label(it), "retest_date": it["retest_date"], "overdue_days": -gap,
                 "fix": it.get("fix")} for gap, it in due],
        "coming_up": [{"item": label(it), "retest_date": it["retest_date"]} for _, it in sorted(soon, key=lambda x: x[0])],
        "open_without_date": len(unscheduled),
        "suggested_first_action": first, "reason": why,
        "nothing_due": first is None,
    }


def render(b):
    if b["exam_passed"]:
        return "记录里的考试日期已经过了。提醒先停，等学习者给出下一场的日期。\n"
    head = f"EJU 今日简报 · {b['date']}"
    if b["days_to_exam"] is not None:
        head += f" · 距考试 {b['days_to_exam']} 天" + ("（冲刺期）" if b["sprint"] else "")
    out = [head]
    if b["nothing_due"]:
        out.append("今天没有到期的回炉。不用提醒；学习者自己来学时按计划继续。")
    else:
        budget = f"（今天约 {b['minutes']} 分钟）" if b["minutes"] else ""
        out.append(f"今天先做这一件{budget}：{b['suggested_first_action']}")
        out.append(f"原因：{b['reason']}")
        if len(b["due"]) > 1:
            out.append(f"另外还有 {len(b['due']) - 1} 项到期，做完这件再说。")
    if b["coming_up"]:
        out.append("这两天到期：" + "；".join(f"{c['item']} {c['retest_date']}" for c in b["coming_up"]))
    out.append("这是提醒，不是记录：做没做、做得怎样，只在学习会话里记。")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="EJU 每日简报（只读）")
    ap.add_argument("state", nargs="?", help="学习状态 JSON")
    ap.add_argument("--core-export", help="改用 Core 的 export 文件作输入")
    ap.add_argument("--date", help="今天的日期 YYYY-MM-DD，默认取本机日期")
    ap.add_argument("--minutes", type=int, help="今天能用的分钟数")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if bool(a.state) == bool(a.core_export):
            raise ex.ExportError("学习状态文件和 --core-export 二选一。")
        today = ex._date(a.date, "--date") if a.date else datetime.date.today()
        b = brief(ex.load_state(a.state or a.core_export), today, a.minutes)
        sys.stdout.write(json.dumps(b, ensure_ascii=False, indent=1) + "\n" if a.json else render(b))
        return 0
    except ex.ExportError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
