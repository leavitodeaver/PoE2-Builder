"""MECHR32: Delayed Danger's hidden hazard_damage_+%_per_second_while_armed_up_to_100% (no game text) from the allocated
node, on the main hazard's end-of-duration hits under Delayed Reaction (models.delayed_danger_model). Pure tests."""
from __future__ import annotations

from builder.search import models

NODE = ["passive:Delayed Danger", "passive:Something Else"]


def _plan(at_once):
    return lambda main, stats: (None, at_once, None, None)


def test_no_node_no_model():
    assert models.delayed_danger_model(models.Skill("Spearfield"), {"Duration": 10}, ["passive:Other"], True) == ([], [])


def test_without_delayed_reaction_a_zero_note():
    mods, notes = models.delayed_danger_model(models.Skill("Spearfield"), {"Duration": 10}, NODE, False)
    assert mods == [] and notes[0]["value"] == 0 and "UNVERIFIED" in notes[0]["basis"]


def test_end_hits_take_the_capped_ramp_as_increased_damage(monkeypatch):
    monkeypatch.setattr(models, "delayed_reaction_plan", _plan(0.25))
    (mod,), notes = models.delayed_danger_model(models.Skill("Spearfield"), {"Duration": 10}, NODE, True)
    assert (mod["name"], mod["type"], mod["skill"]) == ("Damage", "INC", "Spearfield")
    assert abs(mod["value"] - 75.0) < 1e-6  # (10 s armed: capped at 100, on 75% of the hits)
    assert "Without the hidden stat" in notes[0]["play"]


def test_a_short_duration_ramps_partly(monkeypatch):
    monkeypatch.setattr(models, "delayed_reaction_plan", _plan(0.0))
    (mod,), _ = models.delayed_danger_model(models.Skill("Spearfield"), {"Duration": 0}, NODE, True)
    assert abs(mod["value"] - 50.0) < 1e-6  # (Delayed Reaction's 2 s, 25% a second)
