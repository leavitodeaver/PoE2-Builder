"""ITEMS10: Makoto's Entropic Wasting from the build's own Perfect-Timing rate (models.entropic_wasting_model)."""
import pytest

from builder import ledger
from builder.search import models

TEXTS = ["Gain 1 Entropic Wasting every 1 seconds if you haven't Perfectly Timed a Skill Recently",
         "Take 100 Chaos Damage per second per Entropic Wasting while not on Low Life",
         "Lose all Entropic Wasting when you Perfectly Time a Skill"]


def test_stacks_build_only_after_four_quiet_seconds():
    assert models.entropic_stacks(5.0, 1.0, 1.0, 4.0) == (0.0, 0.0)  # (a reset every 5 s: the first stack would be at 5)
    peak, mean = models.entropic_stacks(8.0, 1.0, 1.0, 4.0)  # (stacks at 5, 6, 7)
    assert peak == 3 and mean == pytest.approx((3 + 2 + 1) / 8)


def test_a_perfect_timing_build_every_few_seconds_takes_nothing():
    mods, notes = models.entropic_wasting_model(TEXTS, 0.5, "the main skill", 120.0, "the build's kill time", 0.0, "")
    assert mods == [] and notes[0]["value"] == "0 (never stacks)"


def test_slow_resets_charge_the_worst_stack_count():
    mods, notes = models.entropic_wasting_model(TEXTS, 0.1, "pressed", 120.0, "kill time", 0.0, "")
    assert mods[0]["name"] == "ChaosDegen" and mods[0]["value"] == pytest.approx(100 * 5)  # (10 s cycle: stacks at 5..9)


def test_no_source_grows_over_the_fight_and_low_life_removes_it():
    mods, notes = models.entropic_wasting_model(TEXTS, 0.0, "no Perfect Timing skill", 30.0, "kill time", 0.0, "")
    assert mods[0]["value"] == pytest.approx(100 * 29)  # (stacks at 1..29 s)
    mods, _ = models.entropic_wasting_model(TEXTS, 0.0, "none", 30.0, "kill time", 1.0, "always on Low Life")
    assert mods == []


def test_the_lines_are_ledger_models():
    for text in TEXTS:
        entry = ledger.model_entry(text)
        assert entry is not None and entry.raw["model"] == "entropic_wasting_model"
        assert entry.id.startswith("model-items10-entropic-wasting")
