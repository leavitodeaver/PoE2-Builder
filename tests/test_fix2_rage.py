"""FIX2 (sample 1499, Dark Effigy with "Skills have +5 to Rage cost"): the wait for Rage settles, from the share that is
really installed."""

from types import SimpleNamespace

import pytest

from builder.search import conditions as c
from builder.search import models
from builder.search.assumptions import Assumptions


def settle(gain, paced_full, sides, f, rounds=12, old=False):
    """The share after some rounds, from `f`: the main skill's cost follows the share, the others' don't."""
    for _ in range(rounds):
        costs = {"main": paced_full * f, "side": sides}
        f = min(1.0, f * gain / sum(costs.values())) if old else c.rage_cost_scale(gain, costs, {"main"}, f)
    return f


def test_the_share_settles_at_the_same_place_from_everywhere():
    for start in (0.02, 0.4, 1.0):
        assert settle(2.0, 5.0, 1.0, start) == pytest.approx(2.0 / 6.0)
        assert settle(0.3, 0.0, 0.25, start) == 1.0  # (the Rage that comes covers the placing: nothing waits)
        assert settle(0.2, 0.0, 0.25, start) == pytest.approx(0.8)
    # (before: a step a round, up or down, so where it stood was the round it stopped at)
    assert settle(0.3, 0.0, 0.25, 0.05, rounds=4, old=True) == pytest.approx(0.05 * 1.2 ** 4)
    assert settle(0.2, 0.0, 0.25, 1.0, rounds=4, old=True) == pytest.approx(0.8 ** 4)


def test_a_main_skill_alone_settles_as_before():
    for f in (0.1, 0.7, 1.0):
        costs = {"main": 5.0 * f}
        assert c.rage_cost_scale(2.0, costs, {"main"}, f) == pytest.approx(min(1.0, f * 2.0 / (5.0 * f)))
        assert c.rage_cost_scale(2.0, costs, None, f) == c.rage_cost_scale(2.0, costs, {"main"}, f)
    assert c.rage_cost_scale(1.0, {}, set(), 1.0) == 1.0


def held(value):
    """A build whose installed lines hold the wait for Rage at `value` % (None: none installed)."""
    lines = [{"name": "Speed", "type": "MORE", "value": -50.0, "tag": "LightStunned"}]
    if value is not None:
        lines.append({"name": "Speed", "type": "MORE", "value": value, "tag": models.RAGE_WAIT_TAG})
    return SimpleNamespace(installed_lines=lambda: lines)


def test_the_share_is_the_one_in_the_installed_line():
    assert c.rage_wait_held(held(None)) == 1.0 and c.rage_wait_held(SimpleNamespace()) == 1.0
    assert c.rage_wait_held(held(-94.77)) == pytest.approx(0.0523)
    assert c.rage_wait_held(held(-100.0)) == c.RAGE_WAIT_LEAST  # (never 0: the full pace is read back through it)


def test_a_round_that_forgot_the_share_doesnt_free_the_uses():
    """Sample 1499: 5.52 Rage a second asked at the full pace, 0.264 gained; PoB held at x0.0523 asks 0.2887."""
    costs = {"main": 5.52 * 0.0523}
    assert c.rage_cost_scale(0.264, costs, {"main"}, 1.0) == pytest.approx(0.914, abs=1e-3)  # (before: the share forgotten)
    assert c.rage_cost_scale(0.264, costs, {"main"}, c.rage_wait_held(held(-94.77))) == pytest.approx(0.264 / 5.52)


def test_the_assumptions_tell_the_build_what_is_installed():
    build = SimpleNamespace(rage_paid={"cost_share": 0.25, "asked": 4.0})
    assume = Assumptions(build)
    assert c.rage_wait_held(build) == 1.0
    assume.mods = assume.rage_cost_wait()[0]
    build.rage_paid = None  # (a round without Rage costs: the line stays installed)
    assert c.rage_wait_held(build) == pytest.approx(0.25)
    assume.mods = []  # (a state put back: its own lines count)
    assert c.rage_wait_held(build) == 1.0


def test_a_throwaway_assumptions_doesnt_take_the_installed_lines_over():
    """(FIX3) Sample 1499 again: conditions asks Assumptions(build).press_caps(...) and the like of new, empty ones."""
    build = SimpleNamespace(rage_paid={"cost_share": 0.05, "asked": 5.52})
    own = Assumptions(build)
    own.mods = own.rage_cost_wait()[0]
    assert Assumptions(build).mods == [] and c.rage_wait_held(build) == pytest.approx(0.05)
    own.mods = []
    assert c.rage_wait_held(build) == 1.0


def test_what_a_totem_uses_is_asked_at_the_main_skills_speed():
    """The gem's group: the totem (the main skill) and the part it uses. PoB's Speed is the part's uses; asked once."""
    effigy, part = "Dark Effigy", "Vile Effusion"
    gem = {"name": effigy, "support": False, "skillTypes": ["SummonsTotem", "Spell", "Totemable"]}
    rows = [{"index": 1, "active": 1, "rageCost": 5.0, "cooldown": 10.0}, {"index": 1, "active": 2, "rageCost": 5.0}]
    groups = {"groups": [{"index": 1, "main": True, "skills": [{"name": effigy}, {"name": part}]}]}

    def call(method, **kw):
        return {"rates": [r for r in rows if r["active"] in kw["actives"]]} if method == "useRates" else groups

    got = c.Conditions.__new__(c.Conditions)
    got.build = SimpleNamespace(call=call, ctx=SimpleNamespace(all_gems={effigy: gem}, gems={effigy: gem}))
    got.main_skill, got.main_types = effigy, {"SummonsTotem", "Spell", "UsedByTotem"}
    stats = {"Speed": 1.2, "_main_share": 0.5}
    spend, each = got._rage_costs(stats)
    key = effigy + c.RAGE_COST_KEY
    assert spend == {key: pytest.approx(3.0)} and each == {key: 5.0} and stats["_rage_cost_paced"] == {key}
