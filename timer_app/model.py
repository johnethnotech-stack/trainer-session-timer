"""Data model for one training project.

A project is kept in memory as a plain dictionary of lists. The same structure
is written to the Excel tracking workbook and to the local recovery file, so it
only holds strings, numbers, booleans and None. Timestamps are UTC ISO strings
ending in 'Z'.
"""
from __future__ import annotations

from datetime import datetime, timezone
import uuid

SCHEMA_VERSION = "1"

PENDING = "Pending"
IN_PROGRESS = "In progress"
COMPLETED = "Completed"

PROJECT_ACTIVE = "Active"
PROJECT_COMPLETED = "Completed"
PROJECT_ARCHIVED = "Archived"

# Worksheet name -> (model key, column names in order).
SHEETS = {
    "Days": ("days", ["day_id", "name", "sort_order", "removed"]),
    "Topics": ("topics", ["topic_id", "day_id", "name", "allocated_seconds", "sort_order",
                          "status", "removed", "needs_duration", "actual_seconds"]),
    "Sessions": ("sessions", ["session_id", "day_id", "calendar_date", "start_utc", "end_utc",
                              "status", "interrupted", "elapsed_seconds"]),
    "Intervals": ("intervals", ["interval_id", "session_id", "topic_id", "start_utc", "end_utc",
                                "duration_seconds"]),
    "Breaks": ("breaks", ["break_id", "session_id", "start_utc", "end_utc", "duration_seconds"]),
    "Events": ("events", ["event_id", "timestamp_utc", "local_time", "event_type", "day_id",
                          "topic_id", "session_id", "detail"]),
    # Checklist items under a topic. They have no time of their own.
    "Subtopics": ("subtopics", ["subtopic_id", "topic_id", "name", "sort_order", "covered",
                                "covered_utc", "removed"]),
}

# Sheets that older workbooks may not have. A missing one is read as empty and created on the next save.
OPTIONAL_SHEETS = {"Subtopics"}

PROJECT_FIELDS = ["project_id", "name", "schedule_file", "status", "created_at",
                  "last_heartbeat_utc", "schema_version"]

BOOL_COLUMNS = {"removed", "needs_duration", "interrupted", "covered"}
INT_COLUMNS = {"sort_order", "allocated_seconds"}
FLOAT_COLUMNS = {"duration_seconds", "elapsed_seconds", "actual_seconds"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def local_clock(utc_text: str) -> str:
    return parse_utc(utc_text).astimezone().strftime("%H:%M:%S")


def local_date(utc_text: str) -> str:
    return parse_utc(utc_text).astimezone().strftime("%Y-%m-%d")


def seconds_between(start_utc: str, end_utc: str) -> float:
    return max(0.0, (parse_utc(end_utc) - parse_utc(start_utc)).total_seconds())


def fmt_hms(seconds: float) -> str:
    """Format seconds as m:ss, or h:mm:ss once an hour is reached."""
    total = int(round(abs(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def fmt_countdown(remaining_seconds: float) -> str:
    """Countdown while time remains, '+mm:ss' once the allocation is exceeded."""
    if remaining_seconds < 0:
        return "+" + fmt_hms(-remaining_seconds)
    return fmt_hms(remaining_seconds)


def next_id(prefix: str, rows: list[dict], key: str) -> str:
    numbers = []
    for row in rows:
        value = row.get(key) or ""
        tail = value[len(prefix):]
        if value.startswith(prefix) and tail.isdigit():
            numbers.append(int(tail))
    return f"{prefix}{(max(numbers) + 1 if numbers else 1):04d}"


def new_model(name: str, schedule_file: str | None) -> dict:
    return {
        "project": {
            "project_id": uuid.uuid4().hex,
            "name": name,
            "schedule_file": schedule_file or "",
            "status": PROJECT_ACTIVE,
            "created_at": utc_now(),
            "last_heartbeat_utc": None,
            "schema_version": SCHEMA_VERSION,
        },
        "days": [],
        "topics": [],
        "sessions": [],
        "intervals": [],
        "breaks": [],
        "events": [],
        "subtopics": [],
    }


def find(rows: list[dict], key: str, value: str) -> dict | None:
    for row in rows:
        if row.get(key) == value:
            return row
    return None
