"""Reading and writing the Excel tracking workbook.

The workbook is the permanent record of a project. Saving is done to a temporary
file first and then swapped into place, so an interrupted or refused save (for
example when Excel has the file open) never leaves a half-written workbook.
"""
from __future__ import annotations

import os
import tempfile
from datetime import datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment

from . import model as M


class WorkbookError(Exception):
    """The workbook cannot be used as a tracking workbook."""


ABOUT_LINES = [
    "Trainer Session Timer - tracking workbook",
    "",
    "This workbook is the permanent record of one training project. Please keep it.",
    "Each sheet holds one kind of record. Timestamps are UTC (Z) and are written by the app.",
    "Days: training days. Topics: topics with their allocated time (seconds).",
    "Sessions: each training session (morning, afternoon...). Breaks: break periods.",
    "Intervals: every period a topic timer was running. Only these count as teaching time.",
    "Events: audit history (starts, pauses, completions, reopenings, schedule edits).",
    "Subtopics: checklist items under a topic. They have no time; they use the topic's time.",
    "Please do not edit the records by hand while the app is open.",
]

HEADER_FILL = PatternFill("solid", fgColor="DCE6F1")


def classify(path: str) -> str:
    """Return 'tracking', 'blank' or 'foreign' for an existing .xlsx file."""
    wb = load_workbook(path)
    names = set(wb.sheetnames)
    if "Project" in names or any(name in names for name in M.SHEETS):
        return "tracking"
    if all(ws.max_row <= 1 and ws.max_column <= 1 and ws.cell(1, 1).value is None
           for ws in wb.worksheets):
        return "blank"
    return "foreign"


def create_blank(path: str) -> None:
    wb = Workbook()
    wb.save(path)


def read_model(path: str) -> dict:
    try:
        wb = load_workbook(path, data_only=True)
    except Exception as exc:  # corrupt or unreadable file
        raise WorkbookError(f"The tracking workbook could not be read:\n{path}\n\n{exc}") from exc
    if "Project" not in wb.sheetnames:
        raise WorkbookError("This workbook is not a Trainer Session Timer tracking workbook "
                            "(no 'Project' sheet found).")

    model = {"project": {}}
    project_sheet = wb["Project"]
    for row in project_sheet.iter_rows(min_row=2, values_only=True):
        key, value = (row + (None, None))[:2]
        if key:
            model["project"][str(key)] = None if value is None else str(value)
    for field in M.PROJECT_FIELDS:
        model["project"].setdefault(field, None)
    if not model["project"].get("project_id"):
        raise WorkbookError("The Project sheet has no project_id, so the workbook cannot be linked.")

    for sheet_name, (key, columns) in M.SHEETS.items():
        if sheet_name not in wb.sheetnames:
            if sheet_name in M.OPTIONAL_SHEETS:
                model[key] = []  # workbook made before this sheet existed
                continue
            raise WorkbookError(f"The tracking workbook is missing the '{sheet_name}' sheet.")
        model[key] = _read_table(wb[sheet_name], sheet_name, columns)
    return model


def _read_table(ws, sheet_name: str, columns: list[str]) -> list[dict]:
    header = [str(c).strip() if c is not None else "" for c in
              next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())]
    index = {name: i for i, name in enumerate(header)}
    for needed in columns:
        if needed not in index and needed != "actual_seconds":
            raise WorkbookError(f"Sheet '{sheet_name}' is missing the column '{needed}'.")
    rows = []
    for values in ws.iter_rows(min_row=2, values_only=True):
        if all(v is None or v == "" for v in values):
            continue
        record = {}
        for name in columns:
            if name == "actual_seconds" or name not in index:
                continue
            raw = values[index[name]] if index[name] < len(values) else None
            record[name] = _convert(name, raw)
        rows.append(record)
    return rows


def _convert(name: str, raw):
    if raw is None or raw == "":
        return None
    if name in M.BOOL_COLUMNS:
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().upper() in {"TRUE", "YES", "1", "Y"}
    if name in M.INT_COLUMNS:
        return int(round(float(raw)))
    if name in M.FLOAT_COLUMNS:
        return float(raw)
    if isinstance(raw, datetime):
        return raw.isoformat()
    return str(raw)


def write_model(path: str, model: dict) -> None:
    """Write the whole model to the workbook. Other sheets in the file are kept."""
    if os.path.exists(path):
        wb = load_workbook(path)
    else:
        wb = Workbook()
    for sheet_name in ["Project", "About", *M.SHEETS.keys()]:
        if sheet_name in wb.sheetnames:
            del wb[sheet_name]
    if wb.sheetnames == ["Sheet"] and wb["Sheet"].max_row <= 1 and wb["Sheet"].cell(1, 1).value is None:
        del wb["Sheet"]

    # Derived column: actual teaching seconds per topic, from the intervals.
    actual: dict[str, float] = {}
    for interval in model["intervals"]:
        actual[interval["topic_id"]] = actual.get(interval["topic_id"], 0.0) + (
            interval.get("duration_seconds") or 0.0)
    for topic in model["topics"]:
        topic["actual_seconds"] = round(actual.get(topic["topic_id"], 0.0), 1)

    ws = wb.create_sheet("Project")
    _write_row(ws, ["Key", "Value"], header=True)
    for field in M.PROJECT_FIELDS:
        _write_row(ws, [field, model["project"].get(field)])
    _style_sheet(ws)

    for sheet_name, (key, columns) in M.SHEETS.items():
        ws = wb.create_sheet(sheet_name)
        _write_row(ws, columns, header=True)
        for record in model.get(key, []):
            _write_row(ws, [record.get(c) for c in columns])
        _style_sheet(ws)

    about = wb.create_sheet("About")
    for line in ABOUT_LINES:
        about.append([line])
    about["A1"].font = Font(bold=True, size=12)
    about.column_dimensions["A"].width = 110

    _atomic_save(wb, path)


def _write_row(ws, values, header: bool = False) -> None:
    ws.append(list(values))
    if header:
        for cell in ws[ws.max_row]:
            cell.font = Font(bold=True)
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(vertical="center")


def _style_sheet(ws) -> None:
    ws.freeze_panes = "A2"
    for column in ws.columns:
        width = max((len(str(c.value)) for c in column if c.value is not None), default=8)
        ws.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 48)


def _atomic_save(wb, path: str) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    fd, temp_path = tempfile.mkstemp(prefix="~tst_", suffix=".xlsx", dir=folder)
    os.close(fd)
    try:
        wb.save(temp_path)
        # os.replace fails (PermissionError) while Excel holds the file open,
        # so the existing workbook is left untouched in that case.
        os.replace(temp_path, path)
    except BaseException:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        raise
