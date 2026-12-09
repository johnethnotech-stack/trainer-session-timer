"""The sample schedules import as documented. The quick alarm test must stay under five minutes per topic."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from timer_app import importer  # noqa: E402

SAMPLES = os.path.join(ROOT, "samples")


@pytest.fixture(scope="session", autouse=True)
def fresh_samples():
    import make_samples
    make_samples.make_excel(os.path.join(SAMPLES, "Sample_Training_Schedule.xlsx"), make_samples.GENERAL)
    make_samples.make_word(os.path.join(SAMPLES, "Sample_Training_Schedule.docx"), make_samples.GENERAL)
    make_samples.make_excel(os.path.join(SAMPLES, "Sample_AI_Workshop_Schedule.xlsx"),
                            make_samples.AI_WORKSHOP, "AI workshop")
    make_samples.make_excel(os.path.join(SAMPLES, "Sample_Quick_Alarm_Test.xlsx"),
                            make_samples.QUICK_TEST, "Alarm test")


def test_quick_alarm_test_topics_are_all_under_five_minutes():
    import make_samples
    for _day, topic, duration, _subs in make_samples.QUICK_TEST:
        minutes = int(duration)
        assert 0 < minutes < 5, topic


def test_general_sample_flags_the_topic_without_a_duration():
    result = importer.read_schedule(os.path.join(SAMPLES, "Sample_Training_Schedule.xlsx"))
    flagged = [t.name for d in result.days for t in d.topics if t.issue]
    assert flagged == ["Q&A and wrap-up"]
    assert sum(len(t.subtopics) for d in result.days for t in d.topics) == 16


def test_ai_workshop_sample_matches_the_decks():
    result = importer.read_schedule(os.path.join(SAMPLES, "Sample_AI_Workshop_Schedule.xlsx"))
    assert [d.name for d in result.days] == [
        "Day 1 - Level 1: Prompts and context", "Day 2 - Level 2: AI tools",
        "Day 3 - Level 3: Build with Claude Code", "Day 4 - Level 4: Agents", "Day 5 - Close"]
    assert result.topic_count == 20
    assert result.problem_count == 0
    first = result.days[0].topics[0]
    assert first.name == "Part A: Prompt engineering" and first.seconds == 15 * 60
    assert len(first.subtopics) == 5


def test_quick_alarm_sample_imports_with_subtopics():
    result = importer.read_schedule(os.path.join(SAMPLES, "Sample_Quick_Alarm_Test.xlsx"))
    assert result.topic_count == 5
    assert result.problem_count == 0
    assert all(t.seconds <= 4 * 60 for d in result.days for t in d.topics)
    assert sum(len(t.subtopics) for d in result.days for t in d.topics) == 6
