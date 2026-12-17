"""MECHR20: Pefected Priming ("Hazards gain 25% Critical Damage Bonus per second while armed, up to 100%") from the
build's own armed time: Delayed Reaction's end-of-duration hits only (a hazard under the boss goes off as it arms)."""
from __future__ import annotations

from builder.search import models

LINE = "Hazards gain 25% Critical Damage Bonus per second while armed, up to 100%"


def _plan(at_once: float):
    return lambda main, stats, replaced_blast=False: (3.0, at_once, "how", 1.0)


def test_no_line_no_model():
    main = models.Skill("Spearfield")
    assert models.priming_model(main, {"Duration": 10}, ["something else"], True) == ([], [])


def test_without_delayed_reaction_nothing_but_a_note():
    mods, notes = models.priming_model(models.Skill("Spearfield"), {"Duration": 10}, [LINE], False)
    assert mods == [] and notes[0]["value"] == 0


def test_end_hits_take_the_capped_ramp_weighted_by_their_share(monkeypatch):
    monkeypatch.setattr(models, "delayed_reaction_plan", _plan(0.25))
    mods, notes = models.priming_model(models.Skill("Spearfield"), {"Duration": 10}, [LINE], True)
    (mod,) = mods
    assert mod["line"] == "+1% to Critical Damage Bonus" and mod["skill"] == "Spearfield"
    assert abs(mod["scale"] - 75.0) < 1e-6  # (10 s armed: capped at 100, on 75% of the hits)


def test_a_short_duration_ramps_partly(monkeypatch):
    monkeypatch.setattr(models, "delayed_reaction_plan", _plan(0.0))
    (mod,), _ = models.priming_model(models.Skill("Spearfield"), {"Duration": 0}, [LINE], True)
    assert abs(mod["scale"] - 50.0) < 1e-6  # (no duration: Delayed Reaction's 2 s, 25% a second)


def test_all_at_once_gives_nothing(monkeypatch):
    monkeypatch.setattr(models, "delayed_reaction_plan", _plan(1.0))
    mods, notes = models.priming_model(models.Skill("Spearfield"), {"Duration": 10}, [LINE], True)
    assert mods == [] and notes[0]["value"] == 0


def test_a67_413_the_bonus_is_flat_and_parses_as_base_crit_multiplier(monkeypatch):
    """A67-413 (AUDIT103): 'gain 25%' on a '_+_' stat is FLAT (+N% to), not 'increased': with +100% increased Critical
    Damage Bonus elsewhere an 'increased' reading gives 225% where the flat form gives 250%."""
    import re
    monkeypatch.setattr(models, "delayed_reaction_plan", _plan(0.25))
    (mod,), notes = models.priming_model(models.Skill("Spearfield"), {"Duration": 10}, [LINE], True)
    assert "increased" not in mod["line"]
    assert re.fullmatch(r"\+1% to Critical Damage Bonus", mod["line"])
    assert "increased" not in notes[0]["basis"].split("Not counted")[0]
