import os

import pytest

from timer_app import model as M
from timer_app.engine import EngineError, TimerEngine
from timer_app.store import ProjectStore
from timer_app import workbook as WB
from conftest import run_for


def topic_ids(engine, day_name):
    day = next(d for d in engine.days() if d["name"] == day_name)
    return [t["topic_id"] for t in engine.topics_of_day(day["day_id"])]


def day_id(engine, day_name):
    return next(d["day_id"] for d in engine.days() if d["name"] == day_name)


def test_countdown_expiry_goes_to_overtime_and_does_not_complete(project, clock):
    engine, *_ = project
    tid = topic_ids(engine, "Day 1")[1]  # Tools: 30 min
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(tid)
    run_for(engine, clock, 30 * 60 + 5 * 60 + 32)
    assert engine.remaining(tid) == pytest.approx(-(5 * 60 + 32), abs=0.01)
    assert engine.topic(tid)["status"] == M.IN_PROGRESS
    assert M.fmt_countdown(engine.remaining(tid)) == "+05:32"


def test_paused_time_is_not_counted(project, clock):
    engine, *_ = project
    tid = topic_ids(engine, "Day 1")[0]
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(tid)
    run_for(engine, clock, 120)
    engine.pause()
    clock.advance(600)  # waiting while paused
    engine.tick()
    engine.start_topic(tid)
    run_for(engine, clock, 60)
    assert engine.topic_actual(tid) == pytest.approx(180, abs=0.01)


def test_switching_topic_pauses_previous_and_does_not_start_new(project, clock):
    engine, *_ = project
    a, b, _ = topic_ids(engine, "Day 1")
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 100)
    engine.select_topic(b)
    assert engine.running_topic_id() is None
    assert engine.topic_actual(a) == pytest.approx(100, abs=0.01)
    run_for(engine, clock, 50)
    assert engine.topic_actual(b) == 0
    engine.start_topic(b)
    run_for(engine, clock, 20)
    assert engine.topic_actual(b) == pytest.approx(20, abs=0.01)
    assert engine.topic_actual(a) == pytest.approx(100, abs=0.01)


def test_only_one_topic_runs_at_a_time(project, clock):
    engine, *_ = project
    a, b, _ = topic_ids(engine, "Day 1")
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    engine.start_topic(b)
    open_intervals = [i for i in engine.m["intervals"] if i["end_utc"] is None]
    assert len(open_intervals) == 1 and open_intervals[0]["topic_id"] == b


def test_break_pauses_topic_and_excludes_break_time(project, clock):
    engine, *_ = project
    tid = topic_ids(engine, "Day 1")[0]
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(tid)
    run_for(engine, clock, 60)
    engine.start_break()
    assert engine.running_topic_id() is None
    run_for(engine, clock, 300)
    engine.end_break()
    assert engine.running_topic_id() is None  # must be started manually
    assert engine.topic_actual(tid) == pytest.approx(60, abs=0.01)
    brk = engine.m["breaks"][0]
    assert brk["duration_seconds"] == pytest.approx(300, abs=0.01)


def test_completing_selects_next_pending_but_does_not_start_it(project, clock):
    engine, *_ = project
    a, b, c = topic_ids(engine, "Day 1")
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 30)
    nxt = engine.complete_topic(a)
    assert nxt["topic_id"] == b
    assert engine.selected_topic_id == b
    assert engine.running_topic_id() is None
    assert engine.topic(a)["status"] == M.COMPLETED


def test_reopening_keeps_history_and_accumulates(project, clock):
    engine, *_ = project
    a = topic_ids(engine, "Day 1")[0]
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 100)
    engine.complete_topic(a)
    engine.reopen_topic(a)
    assert engine.topic(a)["status"] == M.IN_PROGRESS
    engine.start_topic(a)
    run_for(engine, clock, 50)
    assert engine.topic_actual(a) == pytest.approx(150, abs=0.01)
    types = [e["event_type"] for e in engine.m["events"] if e["topic_id"] == a]
    assert "Completed" in types and "Reopened" in types


def test_time_accumulates_across_sessions_on_same_topic(project, clock):
    engine, *_ = project
    a = topic_ids(engine, "Day 1")[0]
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 200)
    engine.end_session()
    clock.advance(4 * 3600)  # afternoon, same day
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 100)
    engine.end_session()
    assert len(engine.m["sessions"]) == 2
    assert engine.topic_actual(a) == pytest.approx(300, abs=0.01)
    assert {i["session_id"] for i in engine.m["intervals"]} == {"S0001", "S0002"}


def test_sleep_gap_is_not_counted(project, clock):
    engine, *_ = project
    a = topic_ids(engine, "Day 1")[0]
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 60)
    clock.advance(3600)  # the computer sleeps for an hour: no ticks happen
    message = engine.tick()
    assert message and "asleep" in message
    assert engine.running_topic_id() is None
    assert engine.topic_actual(a) == pytest.approx(60, abs=0.01)


def test_shutdown_recovery_uses_last_heartbeat_and_adds_no_time(project, clock, tmp_path):
    engine, store, workbook, recovery = project
    a = topic_ids(engine, "Day 1")[0]
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 90)
    engine.heartbeat()
    run_for(engine, clock, 5)  # not yet saved: lost, not invented
    clock.advance(8 * 3600)  # Windows shut down overnight
    reopened = ProjectStore.open(workbook, recovery)
    engine2 = TimerEngine(reopened, mono=clock.mono, utc=clock.utc)
    messages = engine2.recover_after_interruption()
    assert messages
    assert engine2.topic_actual(a) == pytest.approx(90, abs=0.01)
    assert engine2.active_session() is not None  # trainer must choose resume or end
    assert engine2.active_session()["interrupted"] is True


def test_session_elapsed_includes_breaks_but_not_sleep(project, clock):
    engine, *_ = project
    a = topic_ids(engine, "Day 1")[0]
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 60)
    engine.start_break()
    run_for(engine, clock, 120)
    engine.end_break()
    clock.advance(3600)
    engine.tick()
    session = engine.active_session()
    assert session["elapsed_seconds"] == pytest.approx(180, abs=0.01)


def test_cannot_start_without_session_or_on_completed_or_unset_topic(project, clock):
    engine, *_ = project
    a, b, c = topic_ids(engine, "Day 1")
    with pytest.raises(EngineError):
        engine.start_topic(a)
    engine.start_session(day_id(engine, "Day 1"))
    with pytest.raises(EngineError):
        engine.start_topic(c)  # no duration set
    engine.start_topic(a)
    engine.complete_topic(a)
    with pytest.raises(EngineError):
        engine.start_topic(a)


def test_training_day_is_independent_of_calendar(project, clock):
    engine, *_ = project
    engine.start_session(day_id(engine, "Day 2"))
    session = engine.active_session()
    assert session["day_id"] == day_id(engine, "Day 2")
    assert session["calendar_date"]  # recorded separately


def test_schedule_edits_keep_topic_id_and_history(project, clock):
    engine, *_ = project
    a, b, _ = topic_ids(engine, "Day 1")
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 40)
    engine.pause()
    engine.edit_topic(a, name="Renamed intro", allocated_seconds=20 * 60)
    engine.move_topic(a, +1)
    assert engine.topic(a)["topic_id"] == a
    assert topic_ids(engine, "Day 1")[0] == b
    assert engine.topic_actual(a) == pytest.approx(40, abs=0.01)
    assert any("allocation" in e["detail"] for e in engine.m["events"] if e["event_type"] == "Schedule edit")


def test_removed_topic_keeps_its_history(project, clock):
    engine, *_ = project
    a = topic_ids(engine, "Day 1")[0]
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 30)
    engine.remove_topic(a)
    assert a not in topic_ids(engine, "Day 1")
    assert engine.topic_actual(a) == pytest.approx(30, abs=0.01)


def test_workbook_round_trip_preserves_everything(project, clock):
    engine, store, workbook, recovery = project
    a = topic_ids(engine, "Day 1")[0]
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 75)
    engine.pause()
    engine.end_session()
    reloaded = WB.read_model(workbook)
    assert reloaded["project"]["name"] == "Test programme"
    assert len(reloaded["topics"]) == len(engine.m["topics"])
    assert reloaded["intervals"][0]["duration_seconds"] == pytest.approx(75, abs=0.01)
    assert reloaded["sessions"][0]["status"] == "Ended"
    assert reloaded["topics"][0]["needs_duration"] is False
    assert reloaded["topics"][2]["needs_duration"] is True


def test_locked_workbook_keeps_changes_in_recovery_and_retries(project, clock, monkeypatch):
    engine, store, workbook, recovery = project
    a = topic_ids(engine, "Day 1")[0]
    original_save = WB._atomic_save

    def locked(wb, path):
        raise PermissionError("locked by Excel")

    monkeypatch.setattr(WB, "_atomic_save", locked)
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    run_for(engine, clock, 30)
    assert store.dirty is True
    assert "NOT SAVED" in store.status_text()
    assert os.path.exists(store.recovery_path)

    monkeypatch.setattr(WB, "_atomic_save", original_save)
    assert store.retry() is True
    assert store.dirty is False
    assert not os.path.exists(store.recovery_path)
    assert WB.read_model(workbook)["intervals"][0]["duration_seconds"] == pytest.approx(30, abs=0.01)


def test_recovery_file_restores_unsaved_changes_after_crash(project, clock, monkeypatch):
    engine, store, workbook, recovery = project
    a = topic_ids(engine, "Day 1")[0]

    def locked(wb, path):
        raise PermissionError("locked by Excel")

    monkeypatch.setattr(WB, "_atomic_save", locked)
    engine.start_session(day_id(engine, "Day 1"))
    engine.start_topic(a)
    monkeypatch.undo()
    # Simulate a crash: a new process finds the recovery file but not the saved change.
    fresh = ProjectStore.open(workbook, recovery)
    pending = fresh.pending_recovery()
    assert pending is not None
    fresh.restore_recovery(pending)
    assert fresh.dirty is False
    assert WB.read_model(workbook)["sessions"]
