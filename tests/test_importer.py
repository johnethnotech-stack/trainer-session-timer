import hashlib

import docx
import pytest
from openpyxl import Workbook

from timer_app.importer import ScheduleError, model_from_import, parse_duration, read_schedule


def _sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def make_xlsx(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Schedule"
    ws.append(["Day", "Topic", "Duration"])
    ws.append(["Day 1", "Welcome", 30])
    ws.append([None, "Core concepts", "1h 30m"])
    ws.append([None, "Exercise", "00:40:00"])
    ws.append([None, "Wrap up", None])
    ws.append(["Day 2", "Advanced topic", "45 min"])
    ws.append([None, "Bad value", "soon"])
    wb.save(path)
    return path


def test_parses_xlsx_with_filled_down_days_and_formats(tmp_path):
    path = make_xlsx(str(tmp_path / "schedule.xlsx"))
    before = _sha(path)
    result = read_schedule(path)
    assert _sha(path) == before, "the schedule file must never be changed"
    day1, day2 = result.days
    assert day1.name == "Day 1" and [t.name for t in day1.topics] == [
        "Welcome", "Core concepts", "Exercise", "Wrap up"]
    assert [t.seconds for t in day1.topics] == [30 * 60, 90 * 60, 40 * 60, None]
    assert day1.topics[3].issue  # missing duration is flagged, not guessed
    assert day2.topics[1].issue  # invalid duration is flagged
    assert result.problem_count == 2


def test_heading_rows_name_the_day_without_a_day_column(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.append(["Topic", "Minutes"])
    ws.append(["Morning"])
    ws.append(["Intro", 20])
    ws.append(["Afternoon"])
    ws.append(["Lab", 60])
    path = str(tmp_path / "headings.xlsx")
    wb.save(path)
    result = read_schedule(path)
    assert [d.name for d in result.days] == ["Morning", "Afternoon"]
    assert result.days[1].topics[0].seconds == 3600


def test_parses_docx_table(tmp_path):
    document = docx.Document()
    table = document.add_table(rows=1, cols=3)
    table.rows[0].cells[0].text = "Day"
    table.rows[0].cells[1].text = "Topic"
    table.rows[0].cells[2].text = "Duration (minutes)"
    for day, topic, minutes in [("Day 1", "Ice breaker", "15"), ("Day 1", "Methods", "50")]:
        cells = table.add_row().cells
        cells[0].text, cells[1].text, cells[2].text = day, topic, minutes
    path = str(tmp_path / "schedule.docx")
    document.save(path)
    result = read_schedule(path)
    assert result.days[0].name == "Day 1"
    assert [t.seconds for t in result.days[0].topics] == [900, 3000]


def test_unsupported_file_and_no_topics_are_reported(tmp_path):
    txt = tmp_path / "notes.txt"
    txt.write_text("hello")
    with pytest.raises(ScheduleError):
        read_schedule(str(txt))
    wb = Workbook()
    wb.active.append(["just", "some", "text"])
    path = str(tmp_path / "empty.xlsx")
    wb.save(path)
    with pytest.raises(ScheduleError):
        read_schedule(path)


@pytest.mark.parametrize("value,expected", [
    (45, 2700), ("45", 2700), ("45 min", 2700), ("1h 30m", 5400), ("1:30", 5400),
    ("00:45:00", 2700), ("2 hours", 7200), (0, None), ("soon", None),
])
def test_parse_duration(value, expected):
    seconds, problem = parse_duration(value)
    assert seconds == expected
    assert (problem is None) == (expected is not None)


def test_model_from_import_flags_unset_durations(tmp_path):
    path = make_xlsx(str(tmp_path / "schedule.xlsx"))
    model = model_from_import(read_schedule(path), "Programme", path)
    flagged = [t for t in model["topics"] if t["needs_duration"]]
    assert {t["name"] for t in flagged} == {"Wrap up", "Bad value"}
    assert model["project"]["schedule_file"] == path
