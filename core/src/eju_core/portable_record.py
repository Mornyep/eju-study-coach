"""Portable learning record: the text format shared with chat-only use.

Export projects the event log into the same record block the coach writes in
chat. Import keeps a chat record verbatim as an ``archive`` event: it is
reference material reported by the learner, never an attempt, so it creates no
evidence, exposure or schedule.
"""
from __future__ import annotations

import hashlib
import json
import re

from .errors import CoreError

HEADER = re.compile(r"^\s*(?:```\w*\s*)?#*\s*EJU\s*学习记录")
MAX_TEXT = 50000
SOURCE = "portable_record"


def _one_line(value, limit=160) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


class PortableRecordMixin:
    def _item_label(self, item_id) -> str:
        item = self.items.get(item_id) or {}
        if not item:
            return f"{item_id}（题目不在当前登记内容中）"
        if item.get("kind") == "official":
            pages = "、".join(str(p) for p in item.get("pages", []))
            source = _one_line(item.get("sourcePath") or item.get("displayTitle"), 80)
            return f"{source}{' p.' + pages if pages else ''}｜{item_id}"
        return f"原创练习 {_one_line(item.get('title'), 40)}｜{item_id}｜{item.get('version', '')}"

    @staticmethod
    def _attempt_mark(attempt) -> str:
        result, hint = attempt.get("result"), attempt.get("hint", "H0")
        if result == "ungraded":
            mark = "未评分"
        elif result == "incorrect":
            mark = "×"
        elif attempt.get("guessed"):
            mark = "猜对?"
        elif hint != "H0":
            mark = "提示后△"
        else:
            mark = "独立○"
        notes = [hint] if hint != "H0" else []
        if attempt.get("seenBefore"):
            notes.append("见过")
        if attempt.get("guessed") and result != "correct":
            notes.append("猜")
        seconds = attempt.get("seconds")
        notes.append(f"用时 {int(seconds)} 秒（{'工作台实测' if attempt.get('timingSource') == 'workbench' else '本人报告'}）"
                     if seconds is not None else "用时未测")
        return mark + "（" + "，".join(notes) + "）"

    def export_portable_record(self, session_id: str | None = None) -> dict:
        from .store import today

        with self.connection() as db:
            db.execute("BEGIN")
            if session_id is not None:
                self.check_session(db, session_id)
            rows = self._writing_rows(db)
            revision, profile = self.meta(db, "revision"), self.meta(db, "profile")
        events = [event for _, event in rows]
        retracted = {e.get("targetId") for e in events if e.get("type") == "retract"}
        attempts = [e for e in events if e.get("type") == "attempt" and e["id"] not in retracted]
        latest = {}
        for attempt in attempts:
            latest[attempt["itemId"]] = attempt
        attempted = set(latest)
        exposures = {}
        for e in events:
            if e.get("type") == "exposure" and e.get("itemId") not in attempted:
                exposures[e["itemId"]] = e
        resolved = {e.get("issueId") for e in events if e.get("type") == "resolve"}
        issues = [e for e in events if e.get("type") == "issue" and e["id"] not in resolved]
        pending = [entry for entry in self._review_queue_entries(events, rows) if entry["status"] == "pending"]
        plans = [e for e in events if e.get("type") == "plan"]
        writing = self._writing_resume_summary(rows, 10)
        chat_records = [e for e in events if e.get("type") == "archive" and e.get("source") == SOURCE]

        subjects = "、".join(profile.get("subjects") or []) or "未填"
        lines = [
            f"EJU 学习记录 · {today()} · core-r{revision} · 完整交接",
            f"来源：本地 EJU Core 导出，资料库修订 {revision}。这是可携带的文字记录，不是整库备份。",
            f"考试：{_one_line(profile.get('exam')) or '未填'}｜科目：{subjects}｜每次时间：{profile.get('minutes') or '未填'}",
        ]
        if profile.get("goal"):
            lines.append(f"目标：{_one_line(profile['goal'])}")
        lines.append(f"作答：共 {len(attempts)} 次，{len(latest)} 道题；下面是每题最近一次")
        for attempt in sorted(latest.values(), key=lambda e: e["date"]):
            lines.append(f"- [{self._item_label(attempt['itemId'])}] {attempt['date']} → {self._attempt_mark(attempt)}")
        lines.append(f"待复盘：{len(pending)} 项" + ("" if pending else "（无）"))
        for entry in pending:
            reasons = "；".join(r["label"] for r in entry["reasons"])
            note = entry.get("coaching_note") or {}
            step = f"｜下一步：{_one_line(note.get('next_step'))}" if note.get("next_step") else ""
            lines.append(f"- [{self._item_label(entry['item_id'])}] {entry['date']}：{reasons}{step}")
        lines.append(f"曝光：{len(exposures)} 道看过但没有作答记录" + ("" if exposures else "（无）"))
        for e in exposures.values():
            level = {"stem": "只见题面", "hint": "见过提示", "answer": "见过答案"}.get(e.get("level"), "见过")
            lines.append(f"- [{self._item_label(e['itemId'])}] {e['date']} {level}")
        if issues:
            lines.append(f"题目争议：{len(issues)} 项未解决")
            lines += [f"- [{self._item_label(e['itemId'])}] {_one_line(e.get('reason'))}" for e in issues]
        drafts = writing["drafts"]
        if drafts:
            lines.append(f"记述：{writing['draft_count']} 篇" + ("（只列最近 10 篇）" if writing["has_more"] else ""))
            state = {"feedback_available": "已有反馈，待改稿", "awaiting_feedback": "待反馈",
                     "empty_draft": "空稿", "source_unavailable": "题源不可用"}
            lines += [f"- {_one_line(d['title'], 60)}｜第 {d['version_count']} 稿｜{state.get(d['state'], d['state'])}" for d in drafts]
        if chat_records:
            lines.append(f"带回的聊天记录：{len(chat_records)} 条，最近一条 {chat_records[-1]['date']}（只作资料，不计入上面的作答）")
        plan = plans[-1] if plans else None
        lines.append("下次第一步：" + (_one_line(plan.get("next_action"), 300) if plan and plan.get("next_action") else "未定"))
        lines.append("说明：没列出的技能是未知，不是已掌握；提示后或见过的正确不算独立掌握。")
        text = "\n".join(lines) + "\n"
        return {"ok": True, "revision": revision, "format": "eju-portable-record", "handoff": "完整交接",
                "text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "counts": {"attempts": len(attempts), "items": len(latest), "pending_reviews": len(pending),
                           "exposures": len(exposures), "open_issues": len(issues),
                           "writing_drafts": writing["draft_count"], "chat_records": len(chat_records)},
                "instruction": "把 text 原样交给学习者保存；这不是保存回执，也不能代替 backup。"}

    def daily_brief(self) -> dict:
        """Bounded, read-only view for a reminder agent. Creates no session and writes nothing."""
        from .store import today

        with self.connection() as db:
            db.execute("BEGIN")
            rows = self._writing_rows(db)
            revision, profile = self.meta(db, "revision"), self.meta(db, "profile")
        events = [event for _, event in rows]
        pending = [entry for entry in self._review_queue_entries(events, rows) if entry["status"] == "pending"]
        plans = [e for e in events if e.get("type") == "plan"]
        writing = self._writing_resume_summary(rows, 3)
        waiting = [d for d in writing["drafts"] if d["state"] == "feedback_available"]
        recall = self.recall_summary(events)
        attempts = [e for e in events if e.get("type") == "attempt"]
        next_action = _one_line(plans[-1].get("next_action"), 300) if plans and plans[-1].get("next_action") else None
        if pending:
            first = f"回看 {self._item_label(pending[0]['item_id'])} 的讲解，再做一道没见过的同类题"
        elif waiting:
            first = f"按反馈改一稿：{_one_line(waiting[0]['title'], 60)}"
        elif next_action:
            first = next_action
        else:
            first = None
        return {"ok": True, "format": "eju-daily-brief", "local_date": today(), "revision": revision,
                "exam": _one_line(profile.get("exam")) or None, "minutes": profile.get("minutes"),
                "subjects": list(profile.get("subjects") or []),
                "last_study_date": attempts[-1]["date"] if attempts else None,
                "pending_reviews": {"count": len(pending),
                                    "top": [{"item": self._item_label(e["item_id"]), "date": e["date"],
                                             "why": "；".join(r["label"] for r in e["reasons"])} for e in pending[:3]]},
                "writing_waiting_revision": [_one_line(d["title"], 60) for d in waiting],
                "recall": {"cards": recall["card_count"], "open_trials": len(recall["open_trials"])},
                "planned_next_action": next_action, "suggested_first_action": first,
                "nothing_due": first is None,
                "limits": ["只读：没有记录作答、曝光或提醒。", "提醒过不等于做过；作答只在学习会话里记录。",
                           "回忆卡是否到期要在学习会话里用 read_recall_cards 看。"]}

    def import_portable_record(self, session_id: str, expected_revision: int, request_id: str, text: str) -> dict:
        from .store import identifier

        identifier(request_id, "request_id")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
            raise CoreError("invalid_record", "记录不能为空，也不能超过 50000 字。")
        if not HEADER.match(text):
            raise CoreError("invalid_record", "这不像一份「EJU 学习记录」；需要以这个标题开头的记录原文。")
        digest = hashlib.sha256(text.strip().encode("utf-8")).hexdigest()
        with self.connection() as db:
            db.execute("BEGIN")
            self.check_session(db, session_id)
            for row in db.execute("SELECT id,body FROM events"):
                event = json.loads(row["body"])
                if event.get("type") == "archive" and event.get("content_sha256") == digest and row["id"] != request_id:
                    return {"ok": True, "saved": False, "already_imported": True, "event_id": row["id"],
                            "revision": self.meta(db, "revision"),
                            "message": "这份记录已经带回过，没有重复保存。"}
        receipt = self.record_learning_event(session_id, expected_revision, {
            "id": request_id, "type": "archive", "content": text, "source": SOURCE, "content_sha256": digest})
        if receipt.get("ok"):
            receipt.update(already_imported=False, evidence_created=False,
                           instruction="原文已作为资料保存，可用 read_record_detail 读取。它是学习者带回的自述，"
                                       "不是 Core 里的作答：不产生证据、曝光或复习安排。"
                                       "需要接着做的事请和学习者确认后写进计划。")
        return receipt
