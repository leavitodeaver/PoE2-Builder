"""FIX2 (sample 1499, Dark Effigy with "Skills have +5 to Rage cost"): the wait for Rage settles, and a totem's uses cost you."""

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import conditions as c

EFFIGY, PART = "Dark Effigy", "Vile Effusion"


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


def conditions(main):
    """A Conditions over one group: the totem and the part it uses, 5 Rage a use each."""
    gem = {"name": EFFIGY, "support": False, "skillTypes": ["SummonsTotem", "Spell", "Totemable"]}
    rows = [{"index": 1, "active": 1, "rageCost": 5.0, "cooldown": 10.0}, {"index": 1, "active": 2, "rageCost": 5.0}]
    answers = {"groups": {"groups": [{"index": 1, "main": True, "skills": [{"name": EFFIGY}, {"name": PART}]}]}}

    def call(method, **kw):
        if method == "useRates":
            return {"rates": [r for r in rows if r["active"] in kw["actives"]]}
        return answers[method]

    got = c.Conditions.__new__(c.Conditions)
    got.build = SimpleNamespace(call=call, ctx=SimpleNamespace(all_gems={EFFIGY: gem}, gems={EFFIGY: gem}))
    got.main_skill = main
    got.main_types = {"Spell", "UsedByTotem"} if main == PART else set()  # (a set, as Conditions.__init__ makes it)
    return got


def test_what_a_totem_uses_costs_you_each_time_since_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    stats = {"Speed": 1.2, "_main_share": 1.0}
    spend, each = conditions(PART)._rage_costs(stats)
    key = PART + c.RAGE_COST_KEY
    assert spend[key] == pytest.approx(6.0) and each[key] == 5.0 and stats["_rage_cost_paced"] == {key}
    monkeypatch.setattr(rules10, "on", lambda: False)  # (0.5: its placing alone)
    stats = {"Speed": 1.2, "_main_share": 1.0}
    assert key not in conditions(PART)._rage_costs(stats)[0] and stats["_rage_cost_paced"] == set()
