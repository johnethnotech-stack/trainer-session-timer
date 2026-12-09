"""Builds the real windows once and drives them through a full training day (needs a desktop display)."""
import os
import sys
import tkinter as tk

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from timer_app import importer, workbook  # noqa: E402
from timer_app.store import ProjectStore  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from tkinter import messagebox
    # Dialogs would block the test run. Record them instead of showing them.
    shown = []
    monkeypatch.setattr(messagebox, "showwarning", lambda title, message, **k: shown.append(message))
    monkeypatch.setattr(messagebox, "showinfo", lambda title, message, **k: shown.append(message))
    monkeypatch.setattr(messagebox, "showerror", lambda title, message, **k: shown.append(message))
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    from timer_app.app import App
    try:
        application = App()
    except tk.TclError:
        pytest.skip("no display available")
    application.shown_dialogs = shown
    yield application
    try:
        application.root.destroy()
    except tk.TclError:
        pass


def test_full_day_through_the_windows(app, tmp_path):
    import make_samples

    schedule = str(tmp_path / "Sample_Training_Schedule.xlsx")
    make_samples.make_excel(schedule, make_samples.GENERAL)
    before = open(schedule, "rb").read()

    model = importer.model_from_import(importer.read_schedule(schedule), "Sample programme", schedule)
    tracking = str(tmp_path / "Tracking.xlsx")
    workbook.create_blank(tracking)
    ProjectStore.create(tracking, model, app.registry.recovery_dir)

    assert app.open_project(tracking)
    engine = app.engine
    day1 = engine.days()[0]["day_id"]

    app.act(engine.start_session, day1)
    first_topic = engine.topics_of_day(day1)[0]["topic_id"]
    app.act(engine.start_topic, first_topic)
    app.show_floating()
    app.show_reports()
    app.show_workspace()
    app.root.update()
    engine.heartbeat()
    app.root.update()

    app.act(engine.start_break)
    app.act(engine.end_break)
    app.act(engine.complete_topic, first_topic)
    app.refresh_views()
    app.root.update()

    # The unset-duration topic cannot be started; the message is shown, not a crash.
    unset = next(t for t in engine.topics_of_day(day1) if t["needs_duration"])
    app.act(engine.start_topic, unset["topic_id"])
    assert engine.running_topic_id() is None
    assert any("no allocated time" in m for m in app.shown_dialogs)

    app.act(engine.end_session)
    assert app.close_project(ask=False)
    assert app.store is None

    reopened = workbook.read_model(tracking)
    assert reopened["sessions"][0]["status"] == "Ended"
    assert len(reopened["intervals"]) == 1
    assert {d["name"] for d in reopened["days"]} == {"Day 1", "Day 2", "Day 3"}
    assert open(schedule, "rb").read() == before  # the schedule file was never changed

    entries = app.registry.projects()
    assert entries and entries[0]["workbook_path"] == tracking


def test_subtopic_and_update_windows_build_and_work(app, tmp_path):
    import make_samples
    schedule = str(tmp_path / "Sample_Training_Schedule.xlsx")
    make_samples.make_excel(schedule, make_samples.GENERAL)
    model = importer.model_from_import(importer.read_schedule(schedule), "Checklist test", schedule)
    tracking = str(tmp_path / "Checklist.xlsx")
    workbook.create_blank(tracking)
    ProjectStore.create(tracking, model, app.registry.recovery_dir)
    assert app.open_project(tracking)
    engine = app.engine
    day1 = engine.days()[0]["day_id"]
    topic = engine.topics_of_day(day1)[0]["topic_id"]
    app.act(engine.add_subtopic, topic, "Define the goal")
    app.act(engine.add_subtopic, topic, "Show the example")
    app.workspace.topic_tree.selection_set(topic)
    app.refresh_views()
    app.root.update()
    total = len(engine.subtopics_of_topic(topic))
    assert total >= 2
    assert len(app.workspace.subtopic_tree.get_children("")) == total
    app.act(engine.start_session, day1)
    app.act(engine.select_topic, topic)  # what "Select for timer" does
    app.show_floating()
    app.floating.tick_next_subtopic()  # ticks the first unticked subtopic
    app.refresh_views()
    assert sum(1 for s in engine.subtopics_of_topic(topic) if s["covered"]) == 1
    assert str(app.floating.btn_tick.cget("state")) == "normal"
    app.show_reports()
    app.reports.refresh()
    assert f"Checklist: 1 of {total} covered" in app.reports.daily_text.get("1.0", "end")

    from timer_app.ui import UpdateDialog
    dialog = UpdateDialog(app)
    app.root.update()
    assert "You have version" in dialog.status.cget("text")  # no GitHub contact until the button is clicked
    dialog.destroy()
    assert app.close_project(ask=False)
