"""Reads a training schedule (.xlsx or .docx) and turns it into project data.

The schedule file is only read, never written. Layout expected:
* a header row with a topic column (Topic / Session / Title / Subject ...) and a
  duration column (Duration / Minutes / Allocation / Time ...);
* an optional Day column whose value is filled down, or a single-cell row such as
  "Day 1" above the topics of that day;
* durations as minutes (45), text ("45 min", "1h 30m") or a time (1:30, 00:45:00).

Unclear values are never guessed. A topic without a usable duration is kept but
flagged, and it cannot be started until the trainer sets its duration.
"""
from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import time, timedelta

from . import model as M


class ScheduleError(Exception):
    """The schedule file cannot be read."""


@dataclass
class ImportedTopic:
    name: str
    seconds: int | None
    duration_text: str
    issue: str = ""
    subtopics: list[str] = field(default_factory=list)  # checklist items; they have no time


@dataclass
class ImportedDay:
    name: str
    topics: list[ImportedTopic] = field(default_factory=list)


@dataclass
class ImportResult:
    source: str
    days: list[ImportedDay] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # shown in the preview so the trainer can check them

    @property
    def topic_count(self) -> int:
        return sum(len(d.topics) for d in self.days)

    @property
    def problem_count(self) -> int:
        return len(self.issues) + sum(1 for d in self.days for t in d.topics if t.issue)


TOPIC_WORDS = ("topic", "session", "title", "subject", "module", "lesson", "content", "activity", "item")
DURATION_WORDS = ("duration", "allocat", "minute", "min", "hours", "length", "time")
DAY_WORDS = ("day",)
SUBTOPIC_WORDS = ("subtopic", "sub-topic", "sub topic")


def read_schedule(path: str) -> ImportResult:
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        tables = _tables_from_xlsx(path)
    elif ext == ".docx":
        tables = _tables_from_docx(path)
    else:
        raise ScheduleError("This file type is not supported. Please choose an Excel (.xlsx) or Word (.docx) schedule.")
    result = ImportResult(source=os.path.basename(path))
    for label, rows in tables:
        _parse_table(label, rows, result)
    if result.topic_count == 0:
        raise ScheduleError("No topics were found. The schedule needs a header row with a Topic column "
                            "and a Duration column.")
    return result


def _tables_from_xlsx(path: str):
    from openpyxl import load_workbook
    try:
        wb = load_workbook(path, data_only=True, read_only=True)
    except Exception as exc:
        raise ScheduleError(f"The schedule could not be opened: {exc}") from exc
    tables = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        tables.append((f"sheet '{ws.title}'", rows))
    return tables


def _tables_from_docx(path: str):
    import docx
    try:
        document = docx.Document(path)
    except Exception as exc:
        raise ScheduleError(f"The Word schedule could not be opened: {exc}") from exc
    tables = []
    for number, table in enumerate(document.tables, start=1):
        rows = [[cell.text for cell in row.cells] for row in table.rows]
        tables.append((f"table {number}", rows))
    return tables


def _norm(value) -> str:
    return "" if value is None else str(value).strip().lower()


def _find_header(rows: list[list]):
    for index, row in enumerate(rows[:25]):
        cells = [_norm(c) for c in row]
        sub_col = _column_for(cells, SUBTOPIC_WORDS)
        # "Subtopic" also contains "topic", so the topic column must skip the subtopic column.
        topic_col = _column_for(cells, TOPIC_WORDS, exclude=(sub_col,) if sub_col is not None else ())
        duration_col = _column_for(cells, DURATION_WORDS)
        if topic_col is not None and duration_col is not None and topic_col != duration_col:
            day_col = _column_for(cells, DAY_WORDS, exclude=tuple(c for c in (topic_col, duration_col, sub_col)
                                                                  if c is not None))
            return index, topic_col, duration_col, day_col, sub_col
    return None


def _column_for(cells: list[str], words, exclude=()):
    for word in words:
        for index, cell in enumerate(cells):
            if index not in exclude and cell and word in cell:
                return index
    return None


def _parse_table(label: str, rows: list[list], result: ImportResult) -> None:
    rows = [r for r in rows if any(_norm(c) for c in r)]
    if not rows:
        return
    header = _find_header(rows)
    if header is None:
        result.issues.append(f"{label}: no Topic and Duration header row was found, so it was skipped.")
        return
    header_index, topic_col, duration_col, day_col, sub_col = header
    current_day = None
    last_topic = None  # the topic that subtopic-only rows belong to
    for offset, row in enumerate(rows[header_index + 1:], start=header_index + 2):
        used = [c for c in (topic_col, duration_col, day_col, sub_col) if c is not None]
        cells = list(row) + [None] * (max(used) + 1 - len(row))
        where = f"{label}, row {offset}"
        if day_col is not None and _text(cells[day_col]):
            current_day = _text(cells[day_col])
        topic_name = _text(cells[topic_col])
        duration_raw = cells[duration_col]
        has_duration = _text(duration_raw) is not None
        sub_text = _text(cells[sub_col]) if sub_col is not None else None
        populated = [_text(c) for c in row if _text(c)]
        if topic_name is None and not has_duration and sub_text is not None:
            # A subtopic-only row: a checklist item for the topic above it.
            if last_topic is None:
                result.issues.append(f"{where}: subtopic '{sub_text}' has no topic above it, so it was ignored.")
            else:
                last_topic.subtopics.append(sub_text)
            continue
        if day_col is None and not has_duration and topic_name is not None and len(populated) == 1:
            # Without a Day column, a single-cell row such as "Day 1" is a heading.
            current_day = topic_name
            last_topic = None
            result.notes.append(f"{where}: '{topic_name}' was read as a training day heading.")
            continue
        if topic_name is None and not has_duration:
            if len(populated) == 1:
                current_day = populated[0]  # a "Day 1" heading row
            continue
        if topic_name is None:
            result.issues.append(f"{where}: a duration was given without a topic name, so the row was ignored.")
            continue
        if current_day is None:
            current_day = "Day 1"
            result.issues.append(f"{where}: no training day was given before this topic; it was placed in 'Day 1'.")
        seconds, problem = parse_duration(duration_raw)
        duration_text = _text(duration_raw) or ""
        topic = ImportedTopic(name=topic_name, seconds=seconds, duration_text=duration_text,
                              issue=problem or "")
        if problem:
            topic.issue = f"{problem} (row {offset})"
        if sub_text is not None:
            topic.subtopics.append(sub_text)  # a subtopic written on the same row as its topic
        _day_for(result, current_day).topics.append(topic)
        last_topic = topic


def _day_for(result: ImportResult, name: str) -> ImportedDay:
    for day in result.days:
        if day.name == name:
            return day
    day = ImportedDay(name=name)
    result.days.append(day)
    return day


def _text(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


_HOURS = re.compile(r"(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours)\b")
_MINUTES = re.compile(r"(\d+(?:\.\d+)?)\s*(?:m|min|mins|minute|minutes)\b")
_CLOCK = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")
_PLAIN = re.compile(r"^\d+(?:\.\d+)?$")


def parse_duration(value) -> tuple[int | None, str | None]:
    """Return (seconds, problem). Blank values give (None, None): missing, not invalid."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, "No duration given"
    if isinstance(value, bool):
        return None, "Duration not understood"
    if isinstance(value, (int, float)):
        if value <= 0:
            return None, "Duration must be more than zero"
        return int(round(value * 60)), None
    if isinstance(value, time):
        seconds = value.hour * 3600 + value.minute * 60 + value.second
        return (seconds, None) if seconds > 0 else (None, "Duration must be more than zero")
    if isinstance(value, timedelta):
        seconds = int(round(value.total_seconds()))
        return (seconds, None) if seconds > 0 else (None, "Duration must be more than zero")
    text = str(value).strip().lower()
    clock = _CLOCK.match(text)
    if clock:
        hours, minutes = int(clock.group(1)), int(clock.group(2))
        secs = int(clock.group(3) or 0)
        seconds = hours * 3600 + minutes * 60 + secs
        return (seconds, None) if seconds > 0 else (None, "Duration must be more than zero")
    if _PLAIN.match(text):
        minutes = float(text)
        return (int(round(minutes * 60)), None) if minutes > 0 else (None, "Duration must be more than zero")
    hours = _HOURS.search(text)
    minutes = _MINUTES.search(text)
    if hours or minutes:
        seconds = (float(hours.group(1)) * 3600 if hours else 0) + (float(minutes.group(1)) * 60 if minutes else 0)
        seconds = int(round(seconds))
        return (seconds, None) if seconds > 0 else (None, "Duration must be more than zero")
    return None, f"Duration '{value}' not understood"


def model_from_import(result: ImportResult, name: str, schedule_path: str) -> dict:
    """Build a new project model from an import result. Topics without a duration are flagged."""
    model = M.new_model(name, schedule_path)
    model["project"]["project_id"] = uuid.uuid4().hex
    for day_order, imported_day in enumerate(result.days, start=1):
        day = {"day_id": M.next_id("D", model["days"], "day_id"), "name": imported_day.name,
               "sort_order": day_order, "removed": False}
        model["days"].append(day)
        for topic_order, imported in enumerate(imported_day.topics, start=1):
            topic_id = M.next_id("T", model["topics"], "topic_id")
            model["topics"].append({
                "topic_id": topic_id,
                "day_id": day["day_id"],
                "name": imported.name,
                "allocated_seconds": imported.seconds,
                "sort_order": topic_order,
                "status": M.PENDING,
                "removed": False,
                "needs_duration": imported.seconds is None,
            })
            for item_order, text in enumerate(imported.subtopics, start=1):
                model["subtopics"].append({
                    "subtopic_id": M.next_id("U", model["subtopics"], "subtopic_id"),
                    "topic_id": topic_id,
                    "name": text,
                    "sort_order": item_order,
                    "covered": False,
                    "covered_utc": None,
                    "removed": False,
                })
    model["events"].append({
        "event_id": "E0001", "timestamp_utc": M.utc_now(), "local_time": M.local_clock(M.utc_now()),
        "event_type": "Project created", "day_id": None, "topic_id": None, "session_id": None,
        "detail": f"Schedule imported from {os.path.basename(schedule_path)}",
    })
    return model
