"""Personal review reports. Neutral descriptions only: no scores, rankings or judgements."""
from __future__ import annotations

from . import model as M
from .engine import TimerEngine


def _session_elapsed(session: dict) -> float:
    return float(session.get("elapsed_seconds") or 0.0)


def _break_seconds(brk: dict) -> float:
    return float(brk.get("duration_seconds") or 0.0)


def _checklist(engine: TimerEngine, topic_id: str) -> dict:
    """Subtopic ticks for one topic: how many are covered, and which are not yet."""
    items = engine.subtopics_of_topic(topic_id)
    return {
        "total": len(items),
        "covered": sum(1 for s in items if s["covered"]),
        "missing": [s["name"] for s in items if not s["covered"]],
    }


def _checklist_text(checklist: dict) -> str:
    if checklist["total"] == 0:
        return "-"
    return f"{checklist['covered']} of {checklist['total']} covered"


def daily_summary(engine: TimerEngine, day_id: str) -> dict:
    model = engine.m
    day = engine.day(day_id)
    sessions = [s for s in model["sessions"] if s["day_id"] == day_id]
    session_ids = {s["session_id"] for s in sessions}
    intervals_today = [i for i in model["intervals"] if i["session_id"] in session_ids]
    breaks = [b for b in model["breaks"] if b["session_id"] in session_ids]

    topic_ids = [t["topic_id"] for t in engine.topics_of_day(day_id)]
    for interval in intervals_today:
        if interval["topic_id"] not in topic_ids:
            topic_ids.append(interval["topic_id"])

    rows = []
    for topic_id in topic_ids:
        topic = engine.topic(topic_id)
        today = sum(i["duration_seconds"] or 0.0 for i in intervals_today if i["topic_id"] == topic_id)
        total = engine.topic_actual(topic_id)
        allocated = topic["allocated_seconds"]
        rows.append({
            "name": topic["name"] + ("" if topic["day_id"] == day_id else f" (from {engine.day(topic['day_id'])['name']})"),
            "allocated": allocated,
            "actual_today": today,
            "actual_total": total,
            "difference": None if allocated is None else total - allocated,
            "status": topic["status"] + (" (removed from schedule)" if topic["removed"] else ""),
            "checklist": _checklist(engine, topic_id),
        })

    return {
        "day": day["name"],
        "day_status": engine.day_status(day_id),
        "sessions": [{
            "start": M.local_clock(s["start_utc"]),
            "end": M.local_clock(s["end_utc"]) if s["end_utc"] else "still open",
            "date": s["calendar_date"],
            "elapsed": _session_elapsed(s),
            "interrupted": bool(s.get("interrupted")),
        } for s in sessions],
        "session_count": len(sessions),
        "elapsed_total": sum(_session_elapsed(s) for s in sessions),
        "teaching_total": sum(i["duration_seconds"] or 0.0 for i in intervals_today),
        "break_total": sum(_break_seconds(b) for b in breaks),
        "topics": rows,
        "unfinished": [r["name"] for r in rows if r["status"].startswith(("In progress", "Pending"))
                       and r["allocated"] is not None],
    }


def overall_summary(engine: TimerEngine) -> dict:
    model = engine.m
    days = []
    for day in sorted(model["days"], key=lambda d: d["sort_order"]):
        if day["removed"]:
            continue
        topics = engine.topics_of_day(day["day_id"])
        days.append({
            "name": day["name"],
            "status": engine.day_status(day["day_id"]),
            "topics": len(topics),
            "completed": sum(1 for t in topics if t["status"] == M.COMPLETED),
        })
    topic_rows = []
    for topic in model["topics"]:
        actual = engine.topic_actual(topic["topic_id"])
        if topic["removed"] and actual == 0:
            continue  # removed before any teaching: nothing to report
        topic_rows.append({
            "name": topic["name"],
            "day": engine.day(topic["day_id"])["name"],
            "allocated": topic["allocated_seconds"],
            "actual": actual,
            "status": topic["status"] + (" (removed)" if topic["removed"] else ""),
            "checklist": _checklist(engine, topic["topic_id"]),
        })
    over = [r for r in topic_rows if r["allocated"] is not None and r["actual"] > r["allocated"] > 0]
    under = [r for r in topic_rows if r["allocated"] is not None and r["status"].startswith("Completed")
             and r["actual"] < r["allocated"]]
    return {
        "days": days,
        "topics": topic_rows,
        "teaching_total": sum(i["duration_seconds"] or 0.0 for i in model["intervals"]),
        "break_total": sum(_break_seconds(b) for b in model["breaks"]),
        "elapsed_total": sum(_session_elapsed(s) for s in model["sessions"]),
        "session_count": len(model["sessions"]),
        "over_allocation": over,
        "under_allocation": under,
        "reopened": [t["name"] for t in model["topics"]
                     if any(e["event_type"] == "Reopened" and e["topic_id"] == t["topic_id"]
                            for e in model["events"])],
    }


def _mins(seconds) -> str:
    if seconds is None:
        return "-"
    return f"{round(seconds / 60):d} min"


def _signed_mins(seconds) -> str:
    if seconds is None:
        return "-"
    minutes = round(seconds / 60)
    if minutes == 0:
        return "on allocation"
    return f"{abs(minutes)} min {'above' if minutes > 0 else 'below'} the allocation"


def format_daily(summary: dict) -> str:
    lines = [f"Daily report - {summary['day']} ({summary['day_status']})", ""]
    lines.append(f"Sessions: {summary['session_count']}")
    for s in summary["sessions"]:
        note = " (interrupted)" if s["interrupted"] else ""
        lines.append(f"  {s['date']}  {s['start']} to {s['end']}  elapsed {_mins(s['elapsed'])}{note}")
    lines.append(f"Overall session elapsed time: {_mins(summary['elapsed_total'])}")
    lines.append(f"Total actual teaching time:   {_mins(summary['teaching_total'])}")
    lines.append(f"Total break duration:         {_mins(summary['break_total'])}")
    lines.append("")
    lines.append(f"{'Topic':<40}{'Allocated':>12}{'Today':>10}{'Total':>10}  Status / difference")
    for r in summary["topics"]:
        diff = _signed_mins(r["difference"]) if r["status"].startswith("Completed") else r["status"]
        lines.append(f"{r['name'][:39]:<40}{_mins(r['allocated']):>12}{_mins(r['actual_today']):>10}"
                     f"{_mins(r['actual_total']):>10}  {diff}")
        if r["checklist"]["total"]:
            lines.append(f"    Checklist: {_checklist_text(r['checklist'])}")
            if r["checklist"]["missing"]:
                lines.append("    Not yet covered: " + "; ".join(r["checklist"]["missing"]))
    if summary["unfinished"]:
        lines.append("")
        lines.append(f"Unfinished topics: {len(summary['unfinished'])}")
    return "\n".join(lines)


def format_overall(summary: dict) -> str:
    lines = ["Overall programme report", ""]
    lines.append(f"Training days: {len(summary['days'])}")
    for d in summary["days"]:
        lines.append(f"  {d['name']:<20} {d['status']:<12} {d['completed']} of {d['topics']} topics completed")
    lines.append("")
    lines.append(f"Sessions recorded:            {summary['session_count']}")
    lines.append(f"Total session elapsed time:   {_mins(summary['elapsed_total'])}")
    lines.append(f"Total actual teaching time:   {_mins(summary['teaching_total'])}")
    lines.append(f"Total break duration:         {_mins(summary['break_total'])}")
    lines.append("")
    lines.append(f"{'Topic':<36}{'Day':<14}{'Allocated':>11}{'Actual':>10}  Status")
    for r in summary["topics"]:
        lines.append(f"{r['name'][:35]:<36}{r['day'][:13]:<14}{_mins(r['allocated']):>11}"
                     f"{_mins(r['actual']):>10}  {r['status']}")
        if r["checklist"]["total"]:
            lines.append(f"    Checklist: {_checklist_text(r['checklist'])}")
    lines.append("")
    if summary["over_allocation"]:
        lines.append("Topics that took more time than allocated:")
        for r in summary["over_allocation"]:
            lines.append(f"  {r['name']}: {_signed_mins(r['actual'] - r['allocated'])}")
    if summary["under_allocation"]:
        lines.append("Completed topics that took less time than allocated:")
        for r in summary["under_allocation"]:
            lines.append(f"  {r['name']}: {_signed_mins(r['actual'] - r['allocated'])}")
    if summary["reopened"]:
        lines.append("Reopened topics: " + ", ".join(sorted(set(summary["reopened"]))))
    return "\n".join(lines)
