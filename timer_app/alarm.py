"""The time alarm. It rings again and again until the trainer presses Snooze or Stop.

The sound loop is kept separate from the window so it can be tested without a screen.
"""
from __future__ import annotations

import sys

RING_EVERY_MS = 2000      # the alarm sound repeats this often while the alarm is waiting for an answer
SNOOZE_MS = 60_000        # Snooze silences the alarm for one minute, then it rings again


def play_alarm_sound() -> None:
    """Play one alarm sound (a Windows system sound). Never blocks, and never raises."""
    if sys.platform != "win32":
        return
    try:
        import winsound
        winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
    except Exception:
        try:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            pass  # no sound device: the alarm window still shows


class AlarmController:
    """States: idle -> ringing -> snoozed -> ringing ... -> stopped.

    `scheduler(ms, fn)` must return a job id, and `cancel(job_id)` must cancel it. In the app these are
    the Tk root's after() and after_cancel().
    """

    def __init__(self, scheduler, cancel, play=play_alarm_sound, on_show=None, on_hide=None,
                 ring_every_ms: int = RING_EVERY_MS, snooze_ms: int = SNOOZE_MS):
        self._schedule = scheduler
        self._cancel = cancel
        self._play = play
        self.on_show = on_show
        self.on_hide = on_hide
        self._ring_every = ring_every_ms
        self._snooze = snooze_ms
        self._job = None
        self.state = "idle"
        self.rings = 0

    def start(self) -> None:
        if self.state != "idle":
            return
        self.state = "ringing"
        self._show()
        self._ring()

    def snooze(self) -> None:
        if self.state != "ringing":
            return
        self.state = "snoozed"
        self._cancel_job()
        self._hide()
        self._job = self._schedule(self._snooze, self._wake)

    def stop(self) -> None:
        if self.state == "stopped":
            return
        self.state = "stopped"
        self._cancel_job()
        self._hide()

    @property
    def active(self) -> bool:
        return self.state in ("ringing", "snoozed")

    # ----- internal -----
    def _ring(self) -> None:
        if self.state != "ringing":
            return
        self.rings += 1
        self._play()
        self._job = self._schedule(self._ring_every, self._ring)

    def _wake(self) -> None:
        self._job = None
        if self.state == "snoozed":
            self.state = "ringing"
            self._show()
            self._ring()

    def _cancel_job(self) -> None:
        if self._job is not None:
            self._cancel(self._job)
            self._job = None

    def _show(self) -> None:
        if self.on_show:
            self.on_show()

    def _hide(self) -> None:
        if self.on_hide:
            self.on_hide()
