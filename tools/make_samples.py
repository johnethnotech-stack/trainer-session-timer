"""Creates sample files in the samples folder: a schedule (Excel and Word) and a blank tracking workbook.

Run:  .venv\\Scripts\\python tools\\make_samples.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import docx  # noqa: E402
from openpyxl import Workbook  # noqa: E402

from timer_app import workbook as WB  # noqa: E402

SAMPLES = os.path.join(ROOT, "samples")
ROWS = [
    ("Day 1", "Welcome and objectives", "15"),
    ("", "Core concepts", "1h 30m"),
    ("", "Hands-on: first exercise", "45"),
    ("", "Q&A and wrap-up", ""),          # missing duration: flagged on import, not guessed
    ("Day 2", "Review of Day 1", "20"),
    ("", "Advanced techniques", "1:30"),
    ("", "Case study", "00:50:00"),
    ("Day 3", "Practice session", "60"),
    ("", "Final assessment", "40 min"),
]


def make_excel(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Schedule"
    ws.append(["Day", "Topic", "Duration"])
    for day, topic, duration in ROWS:
        ws.append([day or None, topic, duration or None])
    wb.save(path)


def make_word(path):
    document = docx.Document()
    document.add_heading("Sample training schedule", level=1)
    table = document.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, ["Day", "Topic", "Duration (minutes)"]):
        cell.text = text
    for day, topic, duration in ROWS:
        cells = table.add_row().cells
        cells[0].text, cells[1].text, cells[2].text = day, topic, duration
    document.save(path)


if __name__ == "__main__":
    os.makedirs(SAMPLES, exist_ok=True)
    make_excel(os.path.join(SAMPLES, "Sample_Training_Schedule.xlsx"))
    make_word(os.path.join(SAMPLES, "Sample_Training_Schedule.docx"))
    WB.create_blank(os.path.join(SAMPLES, "Blank_Tracking_Workbook.xlsx"))
    print("Sample files written to", SAMPLES)
