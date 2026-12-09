"""Subtopics: checklist items under a topic. They have no time of their own.

The main check here is reconciliation: after a full run, every number in the reports must match
what is stored in the tracking workbook, and nothing the trainer did may be missing from the workbook.
"""
import os
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from timer_app import model as M
from timer_app import reports
from timer_app import workbook as WB
from timer_app.app import App
from timer_app.engine import EngineError
from timer_app.importer import read_schedule
from conftest import run_for


def ids(engine, day_name):
    day = next(d for d in engine.days() if d["name"] == day_name)
    return day["day_id"], [t["topic_id"] for t in engine.topics_of_day(day["day_id"])]


def test_subtopics_are_added_ticked_and_recorded(project, clock):
    engine, store, workbook, _ = project
    day_id, topics = ids(engine, "Day 1")
    a = engine.add_subtopic(topics[0], "Define the goal")["subtopic_id"]
    engine.add_subtopic(topics[0], "Show the example")
    assert [s["name"] for s in engine.subtopics_of_topic(topics[0])] == ["Define the goal", "Show the example"]
    assert len(engine.uncovered_subtopics(topics[0])) == 2

    assert engine.toggle_subtopic(a) is True
    assert engine.subtopic(a)["covered_utc"] is not None
    assert len(engine.uncovered_subtopics(topics[0])) == 1
    assert engine.toggle_subtopic(a) is False
    assert engine.subtopic(a)["covered_utc"] is None
    types = [e["event_type"] for e in engine.m["events"] if e["topic_id"] == topics[0]]
    assert "Subtopic covered" in types and "Subtopic unticked" in types


def test_subtopics_never_change_topic_time(project, clock):
    engine, *_ = project
    day_id, topics = ids(engine, "Day 1")
    item = engine.add_subtopic(topics[0], "Warm-up question")["subtopic_id"]
    engine.start_session(day_id)
    engine.start_topic(topics[0])
    run_for(engine, clock, 60)
    engine.toggle_subtopic(item)  # ticking does not pause or change the timer
    assert engine.running_topic_id() == topics[0]
    run_for(engine, clock, 30)
    engine.toggle_subtopic(item)
    assert engine.topic_actual(topics[0]) == pytest.approx(90, abs=0.01)


def test_subtopic_ticks_are_independent_of_topic_completion(project, clock):
    engine, *_ = project
    day_id, topics = ids(engine, "Day 1")
    engine.add_subtopic(topics[0], "Left open")
    engine.start_session(day_id)
    engine.start_topic(topics[0])
    run_for(engine, clock, 10)
    engine.complete_topic(topics[0])  # allowed; the UI asks for confirmation first
    assert engine.topic(topics[0])["status"] == M.COMPLETED
    assert len(engine.uncovered_subtopics(topics[0])) == 1


def test_remove_rename_move_keep_history(project, clock):
    engine, store, workbook, _ = project
    day_id, topics = ids(engine, "Day 1")
    a = engine.add_subtopic(topics[0], "First")["subtopic_id"]
    b = engine.add_subtopic(topics[0], "Second")["subtopic_id"]
    engine.toggle_subtopic(a)
    engine.move_subtopic(b, -1)
    assert [s["subtopic_id"] for s in engine.subtopics_of_topic(topics[0])] == [b, a]
    engine.rename_subtopic(b, "Second, renamed")
    engine.remove_subtopic(a)
    assert [s["name"] for s in engine.subtopics_of_topic(topics[0])] == ["Second, renamed"]
    stored = engine.subtopic(a)
    assert stored["removed"] is True and stored["covered"] is True  # the tick stays on record


def test_blank_names_are_refused(project):
    engine, *_ = project
    _, topics = ids(engine, "Day 1")
    with pytest.raises(EngineError):
        engine.add_subtopic(topics[0], "   ")


def test_schedule_subtopic_column_is_imported(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["Day", "Topic", "Duration", "Subtopic"])
    ws.append(["Day 1", "Core concepts", 60, "Define the goal"])
    ws.append([None, None, None, "Show the example"])
    ws.append([None, "Exercise", 30, None])
    path = str(tmp_path / "s.xlsx")
    wb.save(path)
    result = read_schedule(path)
    topics = result.days[0].topics
    assert [t.name for t in topics] == ["Core concepts", "Exercise"]  # "Subtopic" is not read as a topic
    assert topics[0].subtopics == ["Define the goal", "Show the example"]
    assert topics[1].subtopics == []
    assert result.problem_count == 0


def test_workbook_without_subtopics_sheet_still_opens(project, clock, tmp_path):
    engine, store, workbook, _ = project
    old = load_workbook(workbook)
    del old["Subtopics"]
    old.save(workbook)  # simulate a workbook created before subtopics existed
    model = WB.read_model(workbook)
    assert model["subtopics"] == []
    from timer_app.store import ProjectStore
    from timer_app.engine import TimerEngine
    reopened = TimerEngine(ProjectStore.open(workbook, store.recovery_dir), mono=clock.mono, utc=clock.utc)
    _, topics = ids(reopened, "Day 1")
    reopened.add_subtopic(topics[0], "Added later")
    assert "Subtopics" in load_workbook(workbook).sheetnames


def test_reports_and_workbook_reconcile_after_a_full_run(project, clock):
    engine, store, workbook, _ = project
    day1, t1 = ids(engine, "Day 1")
    day2, t2 = ids(engine, "Day 2")

    s1 = engine.add_subtopic(t1[0], "Goal")["subtopic_id"]
    engine.add_subtopic(t1[0], "Example")
    engine.add_subtopic(t1[1], "Only item")
    engine.toggle_subtopic(s1)

    engine.start_session(day1)
    engine.start_topic(t1[0])
    run_for(engine, clock, 120)
    engine.start_break()
    run_for(engine, clock, 300)
    engine.end_break()
    engine.start_topic(t1[0])
    run_for(engine, clock, 60)
    engine.complete_topic(t1[0])
    engine.end_session()

    engine.start_session(day2)  # afternoon session on another day
    engine.start_topic(t2[0])
    run_for(engine, clock, 90)
    engine.end_session()

    store.retry()
    saved = WB.read_model(workbook)

    # Every change made in the app is in the workbook.
    assert len(saved["subtopics"]) == len(engine.m["subtopics"]) == 3
    assert {s["subtopic_id"]: s["covered"] for s in saved["subtopics"]} == {
        s["subtopic_id"]: s["covered"] for s in engine.m["subtopics"]}
    assert len(saved["events"]) == len(engine.m["events"])
    assert len(saved["intervals"]) == len(engine.m["intervals"])
    assert len(saved["breaks"]) == 1

    # The reports agree with the workbook numbers.
    daily = reports.daily_summary(engine, day1)
    assert daily["teaching_total"] == pytest.approx(sum(i["duration_seconds"] for i in saved["intervals"]
                                                       if i["session_id"] in {s["session_id"] for s in saved["sessions"] if s["day_id"] == day1}))
    assert daily["break_total"] == pytest.approx(300, abs=0.01)
    first = next(t for t in daily["topics"] if t["name"] == "Introduction")
    assert first["checklist"] == {"total": 2, "covered": 1, "missing": ["Example"]}
    assert first["actual_total"] == pytest.approx(180, abs=0.01)

    overall = reports.overall_summary(engine)
    assert overall["teaching_total"] == pytest.approx(sum(i["duration_seconds"] for i in saved["intervals"]))
    assert overall["break_total"] == pytest.approx(sum(b["duration_seconds"] for b in saved["breaks"]))
    text = reports.format_daily(daily)
    assert "Checklist: 1 of 2 covered" in text and "Not yet covered: Example" in text

    # The reopened workbook, read by a fresh engine, produces the same figures.
    from timer_app.store import ProjectStore
    from timer_app.engine import TimerEngine
    fresh = TimerEngine(ProjectStore.open(workbook, store.recovery_dir), mono=clock.mono, utc=clock.utc)
    assert reports.overall_summary(fresh)["teaching_total"] == pytest.approx(overall["teaching_total"])
    assert reports.daily_summary(fresh, day1)["topics"] == daily["topics"]


def test_time_alert_sounds_once_before_the_end_and_once_at_zero(project, clock, monkeypatch):
    engine, store, workbook, _ = project
    day_id, topics = ids(engine, "Day 1")
    sounds = []
    monkeypatch.setattr("timer_app.app.play_short_alert", lambda: sounds.append(1))
    fake = SimpleNamespace(readonly=False, engine=engine, _alerted=set(),
                           notify=lambda message: None, topic=engine.topic)
    engine.start_session(day_id)
    engine.start_topic(topics[1])  # 30 minutes
    for _ in range(0, 28 * 60, 10):  # 28 minutes: 2 minutes left
        clock.advance(10)
        engine.tick()
        App._check_time_alerts(fake)
    assert len(sounds) == 1
    for _ in range(0, 3 * 60, 10):  # past the end
        clock.advance(10)
        engine.tick()
        App._check_time_alerts(fake)
    assert len(sounds) == 2  # one short sound at 2 minutes left, one when the time is up, no repeats
