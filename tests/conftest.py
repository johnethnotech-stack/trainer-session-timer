import os
import sys
from datetime import datetime, timezone

import pytest

# Make the project root importable when pytest is run from any folder.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from timer_app import model as M  # noqa: E402
from timer_app.importer import ImportedDay, ImportedTopic, ImportResult, model_from_import  # noqa: E402
from timer_app.engine import TimerEngine  # noqa: E402
from timer_app.store import ProjectStore  # noqa: E402


class FakeClock:
    """Controls both the monotonic clock and the UTC clock used by the engine."""

    def __init__(self):
        self.t = 1_800_000_000.0

    def mono(self) -> float:
        return self.t

    def utc(self) -> str:
        return datetime.fromtimestamp(self.t, timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    def advance(self, seconds: float) -> None:
        self.t += seconds


def sample_result() -> ImportResult:
    return ImportResult(source="test", days=[
        ImportedDay("Day 1", [
            ImportedTopic("Introduction", 60 * 60, "60"),
            ImportedTopic("Tools", 30 * 60, "30"),
            ImportedTopic("Practice", None, "", issue="No duration given"),
        ]),
        ImportedDay("Day 2", [ImportedTopic("Advanced", 45 * 60, "45")]),
    ])


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def project(tmp_path, clock):
    """A new project saved to a temporary workbook, with an engine driven by a fake clock."""
    model = model_from_import(sample_result(), "Test programme", str(tmp_path / "schedule.xlsx"))
    workbook = str(tmp_path / "tracking.xlsx")
    recovery = str(tmp_path / "recovery")
    store = ProjectStore.create(workbook, model, recovery)
    engine = TimerEngine(store, mono=clock.mono, utc=clock.utc)
    return engine, store, workbook, recovery


def run_for(engine, clock, seconds: float, step: float = 10.0) -> None:
    """Let time pass in small steps, ticking the engine as the app does once a second."""
    elapsed = 0.0
    while elapsed < seconds:
        chunk = min(step, seconds - elapsed)
        clock.advance(chunk)
        engine.tick()
        elapsed += chunk
