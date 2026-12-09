"""The alarm keeps ringing until Snooze or Stop. Time is simulated, so no sound is played here."""
from timer_app.alarm import AlarmController, RING_EVERY_MS, SNOOZE_MS


class FakeTimers:
    """Stands in for Tk's after(): jobs run when the test moves the clock forward."""

    def __init__(self):
        self.now = 0
        self.jobs = {}
        self.next_id = 0

    def schedule(self, ms, fn):
        self.next_id += 1
        self.jobs[self.next_id] = (self.now + ms, fn)
        return self.next_id

    def cancel(self, job_id):
        self.jobs.pop(job_id, None)

    def advance(self, ms):
        end = self.now + ms
        while True:
            due = sorted((t, i) for i, (t, _) in self.jobs.items() if t <= end)
            if not due:
                break
            t, job_id = due[0]
            self.now = t
            _, fn = self.jobs.pop(job_id)
            fn()
        self.now = end


def make(timers, rings, shown, hidden):
    return AlarmController(scheduler=timers.schedule, cancel=timers.cancel,
                           play=lambda: rings.append(timers.now),
                           on_show=lambda: shown.append(timers.now),
                           on_hide=lambda: hidden.append(timers.now))


def test_alarm_rings_repeatedly_until_it_is_stopped():
    timers, rings, shown, hidden = FakeTimers(), [], [], []
    alarm = make(timers, rings, shown, hidden)
    alarm.start()
    assert alarm.state == "ringing" and shown == [0]
    timers.advance(10 * RING_EVERY_MS)
    assert len(rings) == 11  # the first ring at once, then every RING_EVERY_MS
    alarm.stop()
    count = len(rings)
    timers.advance(60_000)
    assert len(rings) == count  # no more sound after Stop
    assert alarm.state == "stopped" and hidden


def test_snooze_silences_for_one_minute_then_rings_again():
    timers, rings, shown, hidden = FakeTimers(), [], [], []
    alarm = make(timers, rings, shown, hidden)
    alarm.start()
    timers.advance(1000)
    alarm.snooze()
    assert alarm.state == "snoozed" and hidden
    before = len(rings)
    timers.advance(SNOOZE_MS - 1)
    assert len(rings) == before  # silent during the snooze
    timers.advance(1)
    assert alarm.state == "ringing"
    assert len(rings) == before + 1 and len(shown) == 2  # rings again and the window returns


def test_stop_during_snooze_cancels_the_wake_up():
    timers, rings, shown, hidden = FakeTimers(), [], [], []
    alarm = make(timers, rings, shown, hidden)
    alarm.start()
    alarm.snooze()
    alarm.stop()
    timers.advance(5 * SNOOZE_MS)
    assert alarm.state == "stopped"
    assert len(shown) == 1  # never shown again


def test_snooze_only_works_while_ringing():
    timers, rings, shown, hidden = FakeTimers(), [], [], []
    alarm = make(timers, rings, shown, hidden)
    alarm.snooze()  # idle: nothing happens
    assert alarm.state == "idle" and not hidden
    alarm.start()
    alarm.stop()
    alarm.snooze()  # already stopped: nothing happens
    assert alarm.state == "stopped"
