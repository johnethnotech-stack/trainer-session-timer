"""Creates the sample files in the samples folder.

* Sample_Training_Schedule.xlsx / .docx - a small general example. One topic has no duration, so the import flags it.
* Sample_AI_Workshop_Schedule.xlsx      - the one-day AI for Teaching workshop, from the decks in "Sample PPT".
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

# One-day workshop, from the five decks in "Sample PPT". The decks give times for some parts only;
# the other durations are estimates and can be changed in the app.
AI_WORKSHOP = [
    ("Day 1 - Level 1: Prompts and context", "Part A: Prompt engineering", "15", [
        "Weak prompt vs strong prompt", "The four parts of a good prompt", "Guidelines double the quality",
        "Improve by chatting", "Ask the AI to improve your prompt"]),
    ("", "Part B: Context engineering", "60", [
        "Prompt vs context", "The five context layers", "Four ways context goes wrong",
        "Ten questions for your context file", "Hands-on: build your course brain (25 min)",
        "Test it with one line"]),
    ("Day 2 - Level 2: AI tools", "Projects: one workspace per course", "20", [
        "Five layers in a Project", "One course brain, many outputs"]),
    ("", "NotebookLM: study notebook", "30", [
        "Sources, Chat and Studio", "Studio: study guide, flashcards, quiz", "Learning Guide mode",
        "Hands-on: build a study notebook (15 min)"]),
    ("", "Artifacts: interactive teaching aid", "30", [
        "Describe it, Claude builds it", "Hands-on: build an interactive aid (15 min)", "Which tool, when?"]),
    ("", "Paid add-ins (demo only)", "10", [
        "Claude for PowerPoint, Word and Excel", "Claude in Chrome"]),
    ("", "Rules for every tool", "5", [
        "Register numbers only", "Check every fact and answer key", "Tell students when AI was used"]),
    ("Day 3 - Level 3: Build with Claude Code", "Plan before you build", "30", [
        "The six planning questions", "Turn the plan into a prompt", "Plan, ask, build, test, fix, share"]),
    ("", "Build 1: the Class Dashboard", "45", [
        "Enter marks by register number", "Rules from your context file", "Test it before you trust it",
        "Change it by chatting"]),
    ("", "How the explainer video is made", "20", [
        "Five steps from brief to video", "A video brief has six parts"]),
    ("", "Hands-on: video brief (15 min)", "15", [
        "Fill in the six parts", "Write five short scenes"]),
    ("", "Rules for anything AI builds", "5", [
        "Check every number", "Register numbers only", "AI builds, you decide"]),
    ("Day 4 - Level 4: Agents", "Chat answers vs agents finish the job", "15", [
        "The four parts of every automation", "The six parts of an agent"]),
    ("", "The Monday agent", "30", [
        "The agent's logic in one line", "What it does every Monday", "Run it now",
        "Free plan: run it yourself once a week"]),
    ("", "Hands-on: plan your own automation (15 min)", "15", [
        "Assignment reminders", "Weekly lesson prep", "Monthly department report"]),
    ("", "Bonus: learner report agent", "15", [
        "Reads marks every month", "Suggests help for slow and advanced learners"]),
    ("", "The one rule for every agent", "5", [
        "Nothing reaches students without your approval", "You check every number"]),
    ("Day 5 - Close", "Responsible use: four rules", "30", [
        "You stay in charge", "Protect student data", "Be fair when you suspect AI use",
        "Set clear AI rules for every assignment"]),
    ("", "Showcase: 2 or 3 volunteers", "15", [
        "What did you build?", "What will it save you each week?", "What will you try first on Monday?"]),
    ("", "Your Monday plan", "10", [
        "Use your Project for one real lesson plan", "Share one NotebookLM notebook with a class",
        "Enter one class in the Dashboard"]),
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
    make_excel(os.path.join(SAMPLES, "Sample_AI_Workshop_Schedule.xlsx"), AI_WORKSHOP, "AI workshop")
    make_excel(os.path.join(SAMPLES, "Sample_Quick_Alarm_Test.xlsx"), QUICK_TEST, "Alarm test")
    WB.create_blank(os.path.join(SAMPLES, "Blank_Tracking_Workbook.xlsx"))
    print("Sample files written to", SAMPLES)
