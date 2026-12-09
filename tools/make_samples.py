"""Creates the sample files in the samples folder.

* Sample_Training_Schedule.xlsx / .docx - a small general example. One topic has no duration, so the import flags it.
* Sample_Quick_Alarm_Test.xlsx          - every topic is 3 or 4 minutes, so the two-minutes-left alarm and the
                                          time-up alarm can be checked in a few minutes.
* Blank_Tracking_Workbook.xlsx          - an empty tracking workbook to start a new project with.

Each schedule uses the same layout: Day, Topic, Duration, Subtopic. A subtopic sits on its own row under its
topic, with the Day, Topic and Duration cells left empty. A subtopic has no time of its own.

Run:  python tools\\make_samples.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import docx  # noqa: E402
from openpyxl import Workbook  # noqa: E402

from timer_app import workbook as WB  # noqa: E402

SAMPLES = os.path.join(ROOT, "samples")
HEADER = ["Day", "Topic", "Duration", "Subtopic"]

# (day, topic, duration, [subtopics]). An empty duration means the import flags the topic.
GENERAL = [
    ("Day 1", "Welcome and objectives", "15", ["Why we are here", "What you will be able to do"]),
    ("", "Core concepts", "1h 30m", ["Definitions", "Worked example", "Common mistakes"]),
    ("", "Hands-on: first exercise", "45", ["Set up the exercise", "Check the answers together"]),
    ("", "Q&A and wrap-up", "", ["Open questions", "Feedback form"]),  # no duration: flagged on import
    ("Day 2", "Review of Day 1", "20", ["Recap the main points"]),
    ("", "Advanced techniques", "1:30", ["Technique one", "Technique two"]),
    ("", "Case study", "00:50:00", []),
    ("Day 3", "Practice session", "60", ["Pair work", "Share one result"]),
    ("", "Final assessment", "40 min", ["Assessment brief", "Scoring"]),
]

# Every topic is 3 or 4 minutes. Start a topic and watch: "two minutes left" comes after about one minute,
# and "time is up" after three or four minutes.
QUICK_TEST = [
    ("Day 1 - Alarm test", "Test A: three minutes with subtopics", "3", ["Subtopic A1", "Subtopic A2"]),
    ("", "Test B: three minutes, no subtopics", "3", []),
    ("", "Test C: four minutes with subtopics", "4", ["Subtopic C1", "Subtopic C2", "Subtopic C3"]),
    ("Day 2 - Alarm test", "Test D: three minutes with subtopics", "3", ["Subtopic D1"]),
    ("", "Test E: three minutes, no subtopics", "3", []),
]


def _rows(entries):
    """Expand (day, topic, duration, subtopics) into table rows: one row per topic and one per subtopic."""
    rows = []
    for day, topic, duration, subtopics in entries:
        first_subtopic = subtopics[0] if subtopics else None
        rows.append([day or None, topic, duration or None, first_subtopic])
        for extra in subtopics[1:]:
            rows.append([None, None, None, extra])
    return rows


def make_excel(path, entries, sheet_title="Schedule"):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title
    ws.append(HEADER)
    for row in _rows(entries):
        ws.append(row)
    wb.save(path)


def make_word(path, entries):
    document = docx.Document()
    document.add_heading("Sample training schedule", level=1)
    table = document.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, ["Day", "Topic", "Duration (minutes)", "Subtopic"]):
        cell.text = text
    for row in _rows(entries):
        cells = table.add_row().cells
        for cell, value in zip(cells, row):
            cell.text = "" if value is None else str(value)
    document.save(path)


if __name__ == "__main__":
    os.makedirs(SAMPLES, exist_ok=True)
    make_excel(os.path.join(SAMPLES, "Sample_Training_Schedule.xlsx"), GENERAL)
    make_word(os.path.join(SAMPLES, "Sample_Training_Schedule.docx"), GENERAL)
    make_excel(os.path.join(SAMPLES, "Sample_Quick_Alarm_Test.xlsx"), QUICK_TEST, "Alarm test")
    WB.create_blank(os.path.join(SAMPLES, "Blank_Tracking_Workbook.xlsx"))
    print("Sample files written to", SAMPLES)
