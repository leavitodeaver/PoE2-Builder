"""(U307, its second half; an OVERCOUNT) A press is held to the most uses the build can feed it (a shield bash comes only on a
boss hit it Blocks) in its damage and its time; what its uses GIVE (Armour Break, Shock, Ignite, Crush, Extracts, charges) took
the rate the search asked for. Every reader of a use rate stops at the cap now. No PoB."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models

SHIELD = {"index": 5, "name": "Raise Shield", "speed": 1.52, "castTime": 0.66}
GEM = {"name": "Raise Shield", "enabled": True, "support": False}
CADENCE = {"name": sorted(models.CADENCE_SUPPORTS)[0], "enabled": True, "support": True}


def _build(groups, scales=None, **chosen):
    objective = SimpleNamespace(press_scales=dict(scales or {}), **{models.PRESS_CHOICES: chosen})
    calls = {"getConfig": {"input": {"enemyDistance": 20}}, "sourceLines": {"lines": []}, "groups": {"groups": groups}}
    return SimpleNamespace(objective=objective, call=lambda what, **kw: calls[what],
                           ctx=SimpleNamespace(gems={}, request=None))


def _assume(monkeypatch, build):
    monkeypatch.setattr(assumptions, "usage_rules", lambda b: {})
    assume = object.__new__(assumptions.Assumptions)
    assume.build = build
    return assume


def test_a_capped_press_gives_its_effects_at_the_cap():
    asked = models.PressChoices({"Raise Shield": 1.0})
    held = models.PressChoices({"Raise Shield": 1.0}, most={"Raise Shield@5": 0.2})
    assert conditions.skill_use_rate(SHIELD, asked)[0] == pytest.approx(1.0)
    uses, why, _ = conditions.skill_use_rate(SHIELD, held)
    assert uses == pytest.approx(0.2) and "the most the build can feed it" in why
    assert models.granted_use_rate(SHIELD, held)[0] == pytest.approx(0.2)
    # the ledger's share is of those uses, so it comes on top: half the time granted is half the bashes
    half = models.PressChoices({"Raise Shield": 1.0}, most={"Raise Shield@5": 0.2}, fits={"Raise Shield": 0.5})
    assert conditions.skill_use_rate(SHIELD, half)[0] == pytest.approx(0.1)
    assert models.granted_use_rate(SHIELD, half)[0] == pytest.approx(0.1)


def test_a_cap_above_the_asked_rate_and_another_groups_cap_change_nothing():
    for most in ({"Raise Shield@5": 3.0}, {"Raise Shield@6": 0.2}):
        held = models.PressChoices({"Raise Shield": 0.5}, most=most)
        assert conditions.skill_use_rate(SHIELD, held)[0] == pytest.approx(0.5)


def test_no_feed_at_all_is_no_use():
    held = models.PressChoices({"Raise Shield": 1.0}, most={"Raise Shield@5": 0.0})
    assert conditions.skill_use_rate(SHIELD, held)[0] == 0.0


def test_the_press_models_caps_reach_the_readers(monkeypatch):
    groups = [{"index": 1, "main": True, "gems": [{**GEM, "name": "Mace Strike"}]}, {"index": 5, "enabled": True, "gems": [GEM]}]
    build = _build(groups, {"Raise Shield": 0.13}, **{"Raise Shield": 1.0})
    cap = models.PressCap(1 / models.PARRY_EVERY, "blocks")
    _assume(monkeypatch, build).keep_press_most(groups, 1, {5}, {}, {5: cap})
    assert build.objective.press_scales["Raise Shield"] == 0.13  # (its damage's own scale stays)
    choices = models.press_choices(build)
    assert choices.most == {"Raise Shield@5": pytest.approx(1 / models.PARRY_EVERY)}
    assert conditions.skill_use_rate(SHIELD, choices)[0] == pytest.approx(1 / models.PARRY_EVERY)


def test_a_chosen_press_outside_full_dps_has_the_same_cap(monkeypatch):
    groups = [{"index": 1, "main": True, "gems": [{**GEM, "name": "Mace Strike"}]}, {"index": 5, "enabled": True, "gems": [GEM]}]
    build = _build(groups, **{"Raise Shield": 1.0})
    _assume(monkeypatch, build).keep_press_most(groups, 1, set())
    assert conditions.skill_use_rate(SHIELD, models.press_choices(build))[0] == pytest.approx(1 / models.PARRY_EVERY)
    build = _build(groups)  # (no rate chosen: nothing to hold)
    _assume(monkeypatch, build).keep_press_most(groups, 1, set())
    assert build.objective.press_scales == {}


def test_cadences_pace_is_a_cap_and_snap_keeps_its_own():
    row = {"index": 5, "gems": [GEM, CADENCE]}
    assert models.press_most([row], {5: models.CADENCE_PACE}, {}) == {models.PRESS_MOST + "Raise Shield@5": models.CADENCE_PACE}
    snap = {"index": 6, "gems": [{**GEM, "name": "Snap"}]}
    assert models.press_most([snap], {}, {6: models.PressCap(0.1, "finds an ailment")}) == {}
    assert models.press_most([{**row, "main": True}], {5: 1.25}, {}) == {}


def test_the_switch(monkeypatch):
    monkeypatch.setattr(models, "PRESS_MOST_READS", False)
    groups = [{"index": 5, "enabled": True, "gems": [GEM]}]
    build = _build(groups, **{"Raise Shield": 1.0})
    _assume(monkeypatch, build).keep_press_most(groups, 1, {5}, {}, {5: models.PressCap(0.2, "blocks")})
    assert build.objective.press_scales == {}
    assert conditions.skill_use_rate(SHIELD, models.press_choices(build))[0] == pytest.approx(1.0)
