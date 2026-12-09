"""Timing rules for the trainer's sessions, topics and breaks.

Rules (from the requirements document):
* Only running topic intervals count as teaching time.
* Breaks are tracked separately and pause the running topic.
* Time while the computer is asleep, hibernating or shut down is never counted.
  Time is measured with a monotonic clock that is advanced regularly. If the gap
  since the last advance is longer than GAP_LIMIT_SECONDS the computer must have
  been asleep or suspended, so that gap is discarded and the running topic is
  paused at the last moment it was known to be running.
* Countdown reaching zero switches the display to overtime; it never completes a topic.
* Completing a topic selects the next pending topic but does not start it.
"""
from __future__ import annotations

import time
from datetime import date

from . import model as M
from .store import ProjectStore

GAP_LIMIT_SECONDS = 15.0


class EngineError(Exception):
    """A requested action cannot be carried out right now. The message is shown to the trainer."""


class TimerEngine:
    def __init__(self, store: ProjectStore, mono=time.monotonic, utc=M.utc_now):
        self.store = store
        self._mono = mono
        self._utc = utc
        self.selected_topic_id: str | None = None
        self._last_mono = mono()
        self._last_utc = utc()
        self.store.model.setdefault("subtopics", [])  # projects saved before subtopics existed

    # ------------------------------------------------------------------ queries
    @property
    def m(self) -> dict:
        return self.store.model

    def topic(self, topic_id: str) -> dict:
        topic = M.find(self.m["topics"], "topic_id", topic_id)
        if topic is None:
            raise EngineError("That topic no longer exists.")
        return topic

    def day(self, day_id: str) -> dict:
        day = M.find(self.m["days"], "day_id", day_id)
        if day is None:
            raise EngineError("That training day no longer exists.")
        return day

    def active_session(self) -> dict | None:
        return next((s for s in self.m["sessions"] if s["end_utc"] is None), None)

    def open_break(self) -> dict | None:
        return next((b for b in self.m["breaks"] if b["end_utc"] is None), None)

    def _open_interval(self) -> dict | None:
        return next((i for i in self.m["intervals"] if i["end_utc"] is None), None)

    def running_topic_id(self) -> str | None:
        interval = self._open_interval()
        return interval["topic_id"] if interval else None

    def topic_actual(self, topic_id: str) -> float:
        return sum(i["duration_seconds"] or 0.0 for i in self.m["intervals"]
                   if i["topic_id"] == topic_id)

    def remaining(self, topic_id: str) -> float | None:
        topic = self.topic(topic_id)
        if topic["allocated_seconds"] is None:
            return None
        return topic["allocated_seconds"] - self.topic_actual(topic_id)

    def topics_of_day(self, day_id: str, include_removed: bool = False) -> list[dict]:
        topics = [t for t in self.m["topics"] if t["day_id"] == day_id
                  and (include_removed or not t["removed"])]
        return sorted(topics, key=lambda t: t["sort_order"])

    def days(self) -> list[dict]:
        return sorted((d for d in self.m["days"] if not d["removed"]), key=lambda d: d["sort_order"])

    def day_status(self, day_id: str) -> str:
        topics = self.topics_of_day(day_id)
        if not topics:
            return M.PENDING
        if all(t["status"] == M.COMPLETED for t in topics):
            return M.COMPLETED
        if any(t["status"] != M.PENDING for t in topics):
            return M.IN_PROGRESS
        return M.PENDING

    def next_pending_day(self) -> dict | None:
        return next((d for d in self.days() if self.day_status(d["day_id"]) != M.COMPLETED), None)

    def next_pending_topic(self, day_id: str, after_order: int | None = None) -> dict | None:
        pending = [t for t in self.topics_of_day(day_id)
                   if t["status"] != M.COMPLETED and not t["needs_duration"]]
        if after_order is not None:
            later = [t for t in pending if t["sort_order"] > after_order]
            if later:
                return later[0]
        return pending[0] if pending else None

    # ------------------------------------------------------------ internal helpers
    def _event(self, event_type: str, detail: str = "", day_id=None, topic_id=None, session_id=None):
        now = self._utc()
        self.m["events"].append({
            "event_id": M.next_id("E", self.m["events"], "event_id"),
            "timestamp_utc": now,
            "local_time": M.local_clock(now),
            "event_type": event_type,
            "day_id": day_id,
            "topic_id": topic_id,
            "session_id": session_id,
            "detail": detail,
        })

    def _advance(self) -> str | None:
        """Add the time since the last advance to whatever is running.

        Returns a message if a sleep or suspension gap was detected.
        """
        mono = self._mono()
        delta = mono - self._last_mono
        self._last_mono = mono
        message = None
        interval = self._open_interval()
        if delta > GAP_LIMIT_SECONDS:
            if interval is not None:
                self._close_interval(interval, self._last_utc,
                                     "Auto-paused: computer was asleep or suspended; that time was not counted.")
                message = ("The computer was asleep or suspended. The running topic was paused at "
                           f"{M.local_clock(self._last_utc)}. Click Start to resume.")
            self._last_utc = self._utc()
            return message
        session = self.active_session()
        if session is not None:
            session["elapsed_seconds"] = round((session.get("elapsed_seconds") or 0.0) + delta, 2)
        if interval is not None:
            interval["duration_seconds"] = round((interval["duration_seconds"] or 0.0) + delta, 2)
        brk = self.open_break()
        if brk is not None:
            brk["duration_seconds"] = round((brk["duration_seconds"] or 0.0) + delta, 2)
        self._last_utc = self._utc()
        return message

    def _close_interval(self, interval: dict, end_utc: str, reason: str) -> None:
        interval["end_utc"] = end_utc
        self._event("Paused", f"{reason} Active time: {round(interval['duration_seconds'] or 0)} s.",
                    topic_id=interval["topic_id"], session_id=interval["session_id"])

    def _commit(self) -> None:
        self.store.commit()

    # ------------------------------------------------------------ timer lifecycle
    def tick(self) -> str | None:
        """Called about once a second by the app. Returns a message if a sleep gap was found."""
        message = self._advance()
        if message:
            self._commit()
        return message

    def heartbeat(self) -> str | None:
        """Save the current timing state. Called every few seconds while a session is open."""
        message = self._advance()
        self.m["project"]["last_heartbeat_utc"] = self._last_utc
        self._commit()
        return message

    def recover_after_interruption(self) -> list[str]:
        """After a crash or shutdown, close intervals and breaks at the last saved heartbeat."""
        stamp = self.m["project"].get("last_heartbeat_utc")
        messages = []
        for interval in self.m["intervals"]:
            if interval["end_utc"] is None:
                end = max(stamp or interval["start_utc"], interval["start_utc"])
                interval["end_utc"] = end
                self._event("Recovered", "Interval closed at the last saved time after an interruption.",
                            topic_id=interval["topic_id"], session_id=interval["session_id"])
                messages.append("A running topic was closed at its last saved time.")
        for brk in self.m["breaks"]:
            if brk["end_utc"] is None:
                brk["end_utc"] = max(stamp or brk["start_utc"], brk["start_utc"])
                self._event("Recovered", "Break closed at the last saved time after an interruption.",
                            session_id=brk["session_id"])
                messages.append("A break was closed at its last saved time.")
        session = self.active_session()
        if session is not None and messages:
            session["interrupted"] = True
            messages.append("The previous session was interrupted.")
        if messages:
            self._commit()
        return messages

    def suspend_for_close(self) -> None:
        """Called when the trainer closes the project or the application."""
        self._advance()
        if self._open_interval():
            self.pause("Paused: application closed.")
        brk = self.open_break()
        if brk is not None:
            self.end_break(reason="Break ended: application closed.")
        if self.active_session() is not None:
            self._event("Note", "Application closed while a session was open. The session stays open to resume.",
                        session_id=self.active_session()["session_id"])
        self.m["project"]["last_heartbeat_utc"] = self._last_utc
        self._commit()

    # ------------------------------------------------------------ sessions
    def start_session(self, day_id: str) -> dict:
        if self.active_session() is not None:
            raise EngineError("A training session is already running. End it before starting another.")
        day = self.day(day_id)
        if day["removed"]:
            raise EngineError("That training day has been removed from the schedule.")
        self._advance()
        session = {
            "session_id": M.next_id("S", self.m["sessions"], "session_id"),
            "day_id": day_id,
            "calendar_date": M.local_date(self._utc()),
            "start_utc": self._utc(),
            "end_utc": None,
            "status": "Active",
            "interrupted": False,
            "elapsed_seconds": 0.0,
        }
        self.m["sessions"].append(session)
        self._event("Session started", f"Training day: {day['name']}", day_id=day_id,
                    session_id=session["session_id"])
        self._commit()
        return session

    def end_session(self) -> None:
        session = self.active_session()
        if session is None:
            raise EngineError("There is no training session running.")
        self._advance()
        if self.open_break() is not None:
            self.end_break(reason="Break ended: session ended.")
        if self._open_interval() is not None:
            self.pause("Paused: session ended.")
        session["end_utc"] = self._utc()
        session["status"] = "Ended"
        self._event("Session ended", f"Elapsed {round(session['elapsed_seconds'] or 0)} s.",
                    day_id=session["day_id"], session_id=session["session_id"])
        self.m["project"]["last_heartbeat_utc"] = self._last_utc
        self._commit()

    # ------------------------------------------------------------ topics
    def select_topic(self, topic_id: str | None) -> None:
        """Choose the topic shown in the timer. A running topic is paused first; the new one is not started."""
        if topic_id is not None:
            self.topic(topic_id)
        running = self.running_topic_id()
        if running and running != topic_id:
            self._advance()
            self.pause("Paused: topic switched.")
        self.selected_topic_id = topic_id

    def start_topic(self, topic_id: str | None = None) -> None:
        topic_id = topic_id or self.selected_topic_id
        if topic_id is None:
            raise EngineError("Select a topic first.")
        topic = self.topic(topic_id)
        session = self.active_session()
        if session is None:
            raise EngineError("Start a training session before starting a topic.")
        if self.open_break() is not None:
            raise EngineError("End the break before starting a topic.")
        if topic["removed"]:
            raise EngineError("That topic has been removed from the schedule.")
        if topic["needs_duration"]:
            raise EngineError("This topic has no allocated time yet. Set its duration in schedule editing first.")
        if topic["status"] == M.COMPLETED:
            raise EngineError("This topic is completed. Reopen it if you need to teach more.")
        if self.running_topic_id() == topic_id:
            return
        self._advance()
        if self._open_interval() is not None:
            self.pause("Paused: topic switched.")
        if topic["status"] == M.PENDING:
            topic["status"] = M.IN_PROGRESS
        self.m["intervals"].append({
            "interval_id": M.next_id("I", self.m["intervals"], "interval_id"),
            "session_id": session["session_id"],
            "topic_id": topic_id,
            "start_utc": self._utc(),
            "end_utc": None,
            "duration_seconds": 0.0,
        })
        self.selected_topic_id = topic_id
        self._event("Started", topic["name"], day_id=topic["day_id"], topic_id=topic_id,
                    session_id=session["session_id"])
        self._commit()

    def pause(self, reason: str = "Paused.") -> None:
        if self._open_interval() is None:
            return
        self._advance()  # may itself close the interval if a sleep gap was found
        interval = self._open_interval()
        if interval is not None:
            self._close_interval(interval, self._last_utc, reason)
        self._commit()

    def complete_topic(self, topic_id: str) -> dict | None:
        topic = self.topic(topic_id)
        if topic["status"] == M.COMPLETED:
            raise EngineError("This topic is already completed.")
        if self.running_topic_id() == topic_id:
            self._advance()
            self.pause("Paused: topic completed.")
        topic["status"] = M.COMPLETED
        self._event("Completed", f"Actual teaching time: {round(self.topic_actual(topic_id))} s; "
                    f"allocated: {round(topic['allocated_seconds'] or 0)} s.",
                    day_id=topic["day_id"], topic_id=topic_id)
        nxt = self.next_pending_topic(topic["day_id"], after_order=topic["sort_order"])
        self.selected_topic_id = nxt["topic_id"] if nxt else None
        self._commit()
        return nxt

    def reopen_topic(self, topic_id: str) -> None:
        topic = self.topic(topic_id)
        if topic["status"] != M.COMPLETED:
            raise EngineError("Only a completed topic can be reopened.")
        topic["status"] = M.IN_PROGRESS
        self._event("Reopened", "Topic reopened by the trainer. Earlier history is kept.",
                    day_id=topic["day_id"], topic_id=topic_id)
        self._commit()

    # ------------------------------------------------------------ breaks
    def start_break(self) -> None:
        session = self.active_session()
        if session is None:
            raise EngineError("Start a training session before taking a break.")
        if self.open_break() is not None:
            raise EngineError("A break is already running.")
        self._advance()
        if self._open_interval() is not None:
            self.pause("Paused: break started.")
        self.m["breaks"].append({
            "break_id": M.next_id("B", self.m["breaks"], "break_id"),
            "session_id": session["session_id"],
            "start_utc": self._utc(),
            "end_utc": None,
            "duration_seconds": 0.0,
        })
        self._event("Break started", "", session_id=session["session_id"])
        self._commit()

    def end_break(self, reason: str = "Break ended. Click Start to resume teaching.") -> None:
        brk = self.open_break()
        if brk is None:
            raise EngineError("No break is running.")
        self._advance()
        brk["end_utc"] = self._last_utc
        self._event("Break ended", reason, session_id=brk["session_id"])
        self._commit()

    # ------------------------------------------------------------ schedule editing
    def add_day(self, name: str) -> dict:
        name = name.strip()
        if not name:
            raise EngineError("Give the training day a name.")
        order = max((d["sort_order"] for d in self.m["days"]), default=0) + 1
        day = {"day_id": M.next_id("D", self.m["days"], "day_id"), "name": name,
               "sort_order": order, "removed": False}
        self.m["days"].append(day)
        self._event("Schedule edit", f"Day added: {name}", day_id=day["day_id"])
        self._commit()
        return day

    def rename_day(self, day_id: str, name: str) -> None:
        day = self.day(day_id)
        name = name.strip()
        if not name:
            raise EngineError("Give the training day a name.")
        self._event("Schedule edit", f"Day renamed: '{day['name']}' -> '{name}'", day_id=day_id)
        day["name"] = name
        self._commit()

    def remove_day(self, day_id: str) -> None:
        day = self.day(day_id)
        if any(s["day_id"] == day_id and s["end_utc"] is None for s in self.m["sessions"]):
            raise EngineError("End the training session on this day before removing it.")
        day["removed"] = True
        self._event("Schedule edit", f"Day removed: {day['name']} (its history is kept)", day_id=day_id)
        self._commit()

    def add_topic(self, day_id: str, name: str, allocated_seconds: int | None) -> dict:
        self.day(day_id)
        name = name.strip()
        if not name:
            raise EngineError("Give the topic a name.")
        rows = self.topics_of_day(day_id, include_removed=True)
        order = max((t["sort_order"] for t in rows), default=0) + 1
        topic = {
            "topic_id": M.next_id("T", self.m["topics"], "topic_id"),
            "day_id": day_id, "name": name, "allocated_seconds": allocated_seconds,
            "sort_order": order, "status": M.PENDING, "removed": False,
            "needs_duration": allocated_seconds is None,
        }
        self.m["topics"].append(topic)
        self._event("Schedule edit", f"Topic added: {name}", day_id=day_id, topic_id=topic["topic_id"])
        self._commit()
        return topic

    def edit_topic(self, topic_id: str, name: str | None = None,
                   allocated_seconds: int | None = None) -> None:
        topic = self.topic(topic_id)
        changes = []
        if name is not None and name.strip() and name.strip() != topic["name"]:
            changes.append(f"name '{topic['name']}' -> '{name.strip()}'")
            topic["name"] = name.strip()
        if allocated_seconds is not None and allocated_seconds != topic["allocated_seconds"]:
            old = topic["allocated_seconds"]
            changes.append(f"allocation {round(old or 0)} s -> {allocated_seconds} s")
            topic["allocated_seconds"] = allocated_seconds
            topic["needs_duration"] = False
        if changes:
            self._event("Schedule edit", "; ".join(changes), day_id=topic["day_id"], topic_id=topic_id)
            self._commit()

    def move_topic(self, topic_id: str, direction: int) -> None:
        topic = self.topic(topic_id)
        rows = self.topics_of_day(topic["day_id"])
        index = next(i for i, t in enumerate(rows) if t["topic_id"] == topic_id)
        target = index + direction
        if 0 <= target < len(rows):
            other = rows[target]
            topic["sort_order"], other["sort_order"] = other["sort_order"], topic["sort_order"]
            self._event("Schedule edit", f"Topic moved: {topic['name']}", day_id=topic["day_id"], topic_id=topic_id)
            self._commit()

    def remove_topic(self, topic_id: str) -> None:
        topic = self.topic(topic_id)
        if self.running_topic_id() == topic_id:
            self.pause("Paused: topic removed from schedule.")
        topic["removed"] = True
        if self.selected_topic_id == topic_id:
            self.selected_topic_id = None
        self._event("Schedule edit", f"Topic removed: {topic['name']} (its history is kept)",
                    day_id=topic["day_id"], topic_id=topic_id)
        self._commit()

    # ------------------------------------------------------------ subtopics (checklist, no time)
    def subtopic(self, subtopic_id: str) -> dict:
        item = M.find(self.m["subtopics"], "subtopic_id", subtopic_id)
        if item is None:
            raise EngineError("That subtopic no longer exists.")
        return item

    def subtopics_of_topic(self, topic_id: str, include_removed: bool = False) -> list[dict]:
        items = [s for s in self.m["subtopics"] if s["topic_id"] == topic_id
                 and (include_removed or not s["removed"])]
        return sorted(items, key=lambda s: s["sort_order"])

    def uncovered_subtopics(self, topic_id: str) -> list[dict]:
        return [s for s in self.subtopics_of_topic(topic_id) if not s["covered"]]

    def add_subtopic(self, topic_id: str, name: str) -> dict:
        topic = self.topic(topic_id)
        name = name.strip()
        if not name:
            raise EngineError("Give the subtopic a name.")
        rows = self.subtopics_of_topic(topic_id, include_removed=True)
        order = max((s["sort_order"] for s in rows), default=0) + 1
        item = {
            "subtopic_id": M.next_id("U", self.m["subtopics"], "subtopic_id"),
            "topic_id": topic_id, "name": name, "sort_order": order,
            "covered": False, "covered_utc": None, "removed": False,
        }
        self.m["subtopics"].append(item)
        self._event("Schedule edit", f"Subtopic added to '{topic['name']}': {name}",
                    day_id=topic["day_id"], topic_id=topic_id)
        self._commit()
        return item

    def rename_subtopic(self, subtopic_id: str, name: str) -> None:
        item = self.subtopic(subtopic_id)
        topic = self.topic(item["topic_id"])
        name = name.strip()
        if not name:
            raise EngineError("Give the subtopic a name.")
        if name != item["name"]:
            self._event("Schedule edit", f"Subtopic renamed: '{item['name']}' -> '{name}'",
                        day_id=topic["day_id"], topic_id=topic["topic_id"])
            item["name"] = name
            self._commit()

    def move_subtopic(self, subtopic_id: str, direction: int) -> None:
        item = self.subtopic(subtopic_id)
        rows = self.subtopics_of_topic(item["topic_id"])
        index = next(i for i, s in enumerate(rows) if s["subtopic_id"] == subtopic_id)
        target = index + direction
        if 0 <= target < len(rows):
            other = rows[target]
            item["sort_order"], other["sort_order"] = other["sort_order"], item["sort_order"]
            topic = self.topic(item["topic_id"])
            self._event("Schedule edit", f"Subtopic moved: {item['name']}",
                        day_id=topic["day_id"], topic_id=topic["topic_id"])
            self._commit()

    def remove_subtopic(self, subtopic_id: str) -> None:
        item = self.subtopic(subtopic_id)
        topic = self.topic(item["topic_id"])
        item["removed"] = True  # kept in the workbook; a covered tick stays on record
        self._event("Schedule edit", f"Subtopic removed: {item['name']} (its history is kept)",
                    day_id=topic["day_id"], topic_id=topic["topic_id"])
        self._commit()

    def toggle_subtopic(self, subtopic_id: str) -> bool:
        """Tick or untick a subtopic. Ticking records the time. It never starts or stops the topic timer."""
        item = self.subtopic(subtopic_id)
        topic = self.topic(item["topic_id"])
        if item["covered"]:
            item["covered"] = False
            item["covered_utc"] = None
            self._event("Subtopic unticked", item["name"], day_id=topic["day_id"], topic_id=topic["topic_id"])
        else:
            item["covered"] = True
            item["covered_utc"] = self._utc()
            self._event("Subtopic covered", item["name"], day_id=topic["day_id"], topic_id=topic["topic_id"])
        self._commit()
        return item["covered"]
