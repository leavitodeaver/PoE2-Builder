"""ROLES3: a curse socketed in an item-granted meta (Bijouborne's Cast on Charm Use) is read as triggered, not cast by
hand (conditions.curse_gems; POE2T28924)."""
from types import SimpleNamespace

import pytest

from builder.search import conditions as c
from builder.search import models

GROUPS = [{"index": 3, "gems": [{"name": "Cast on Charm Use"}, {"name": "Dominate"},
                                {"name": "Heightened Curse", "support": True}]}]
DOMINATE = {"skillTypes": ["AppliesCurse", "Spell"]}
COCU = {"skillTypes": ["Meta", "Triggers", "GeneratesEnergy"]}


def test_without_the_granted_meta_the_curse_reads_cast_by_hand():
    # the old reading (Context.gems leaves item-granted skills out): no meta in the group, so "cast by hand"
    use = models.curse_uses(GROUPS, {"Dominate": DOMINATE}, {}, 2.0, rates={"Dominate": 0.0})[0]
    assert use.by_hand and use.share > 0


def test_with_the_granted_meta_a_zero_trigger_rate_is_zero():
    gems = {"Dominate": DOMINATE, "Cast on Charm Use": COCU}
    use = models.curse_uses(GROUPS, gems, {}, 2.0, rates={"Dominate": 0.0})[0]
    assert not use.by_hand and use.share == 0.0 and "triggered by Cast on Charm Use" in use.how
    fed = models.curse_uses(GROUPS, gems, {"_curse_durations": {"Dominate": 9.0}}, 2.0, rates={"Dominate": 0.05})[0]
    assert abs(fed.share - 0.45) < 1e-9  # (its own rate x its duration)


def test_curse_gems_reads_all_gems(monkeypatch):
    ctx = SimpleNamespace(gems={"Dominate": DOMINATE}, all_gems={"Dominate": DOMINATE, "Cast on Charm Use": COCU})
    assert "Cast on Charm Use" in c.curse_gems(ctx)
    assert c.curse_gems(SimpleNamespace(gems={"Dominate": DOMINATE})) == {"Dominate": DOMINATE}
    monkeypatch.setenv("POE2_CURSE_ALL_GEMS", "0")
    assert "Cast on Charm Use" not in c.curse_gems(ctx)


# ---- A67-358 (AUDIT98 HOLD on dfcb55db7): the Mana cap's line charged at the main's time share t
from builder.search import assumptions as a


def test_cap_line_carries_the_time_share_and_readers_get_uses_of_the_full_pace():
    line = a.cap_line(0.5, "Ice Strike", 0.7)  # (cut_t = paid / (t x spend) = 0.5: paid = 0.35 of the full spend)
    assert line["time"] == 0.7 and "time" not in a.cap_line(0.5, "X")
    mods = [line]
    assert abs(a.Assumptions.held_cost_cut(mods, "Ice Strike") - 0.35) < 1e-9  # (uses / PoB's full pace)
    assert abs(a.Assumptions.held_cost_cut(mods, "Ice Strike", charged=True) - 0.5) < 1e-9  # (the line's own)


def test_main_time_share_takes_t_once():
    line = a.cap_line(0.4, "Ice Strike", 0.7)
    build = SimpleNamespace(objective=SimpleNamespace(press_scales={"Ice Strike": 0.7}, busy=lambda: 0.0))
    a.publish_cost_cut(SimpleNamespace(), [])  # (no main named: nothing published)
    build.main_cost_cut_of = ("Ice Strike", 1)
    a.publish_cost_cut(build, [line])
    assert abs(build.main_cost_cut - 0.28) < 1e-9 and abs(build.main_cost_cut_charged - 0.4) < 1e-9
    share = a.main_time_share(build, SimpleNamespace(name="Ice Strike"), hits=False)
    assert abs(share - 0.28) < 1e-9  # (0.7 x 0.4: what the Mana pays, the binding one; not 0.7 x 0.28)


def test_readers_switch_off(monkeypatch):
    monkeypatch.setattr(a, "MANA_CAP_READERS", False)
    assert "time" not in a.cap_line(0.4, "Ice Strike", 0.7)


# ---- A67-359 (AUDIT98, residual OVER on 23437f420): the press hold's fit
def _fit_self(rows):
    return SimpleNamespace(build=SimpleNamespace(press_mana_rows=rows, press_mana_fit={}))


def test_press_fit_takes_the_main_hits_and_unheld_spend_off_first():
    me = _fit_self([("Glacial Cascade", 30.0)])
    # income after the drain 25 (5 of it the main's own hits), presses 36 of which 6 are a Command's (unheld)
    words = a.Assumptions.press_fit(me, 25.0, 36.0, 5.0)
    assert abs(me.build.press_mana_fit["Glacial Cascade"] - (25 - 5 - 6) / 30) < 1e-9 and "Mind over Matter" in words


def test_press_fit_none_when_the_income_pays():
    me = _fit_self([("Glacial Cascade", 20.0)])
    assert a.Assumptions.press_fit(me, 25.0, 20.0, 3.0) == "" and me.build.press_mana_fit == {}


def test_press_fit_switch_off_reads_as_before(monkeypatch):
    monkeypatch.setattr(a, "PRESS_FIT_AFTER_DRAIN", False)
    me = _fit_self([("Glacial Cascade", 30.0)])
    a.Assumptions.press_fit(me, 25.0, 36.0, 5.0)
    assert abs(me.build.press_mana_fit["Glacial Cascade"] - 25 / 36) < 1e-9


# ---- A67-376 (AUDIT99, residual OVER of A67-359): the Mind over Matter drain reads the income before the presses
from builder.search import models as _m, objective as _obj, recovery as _rec


def _mom_fit(monkeypatch, on):
    monkeypatch.setattr(a, "MOM_BEFORE_PRESSES", on)
    monkeypatch.setattr(a.Assumptions, "press_mana", lambda self, main, found=None, skip=None: (31.5, "p"))
    monkeypatch.setattr(_rec, "mom_mana_drain", lambda stats: (6.0, "Mind over Matter 6.0/s"))
    monkeypatch.setattr(_rec, "mom_hit_reading", lambda stats, preset=None: (stats, 0.0, 0.0, "", None))
    monkeypatch.setattr(_rec, "mom_drain_parts", lambda stats: (6.0, 0.0))
    monkeypatch.setattr(_obj, "boss_taken", lambda stats, every=None: ({t: 0.0 for t in _obj.RECOVERY_DAMAGE_TYPES}, 1.0, 1.0))
    objective = SimpleNamespace(press_scales={}, busy=lambda: 0.0)
    build = SimpleNamespace(stats={"ManaPerSecondCost": 24.3, "ManaRegenRecovery": 19.4, "ManaCost": 10.0},
                            call=lambda method, **kw: {"lines": []}, objective=objective,
                            press_mana_rows=[("Glacial Cascade", 31.5)])
    a.Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), _m.Skill("Ice Strike", group=1, attack=True), {})
    return build.press_mana_fit["Glacial Cascade"]


def test_the_mom_hits_take_their_mana_before_a_held_press(monkeypatch):
    before = _mom_fit(monkeypatch, False)
    after = _mom_fit(monkeypatch, True)
    assert before == pytest.approx(19.4 / 31.5)  # (the drain read on <= 0 income: its hits' part dropped)
    assert after < before - 1e-6  # (the hits take theirs first: less left for the presses)


# ---- A67-373 (AUDIT99, UNDER from 1a27cfdfb): _skill_hits takes the main's time share once
def test_skill_hits_takes_t_once():
    line = a.cap_line(0.4, "Ice Strike", 0.7)
    calls = {"useRates": {"rates": [{"name": "Ice Strike", "speed": 2.0}]}, "groups": {"mainSocketGroup": 1}}
    build = SimpleNamespace(objective=SimpleNamespace(press_scales={"Ice Strike": 0.7}, busy=lambda: 0.0),
                            call=lambda method, **kw: calls[method], main_cost_cut_of=("Ice Strike", 1))
    a.publish_cost_cut(build, [line])
    group = {"index": 1, "skills": [{"name": "Ice Strike"}]}
    hits, _ = a._skill_hits(build, group, 1, {"Ice Strike": 0.7})
    chance = _m.hit_fraction({"name": "Ice Strike", "speed": 2.0})
    assert hits == pytest.approx(2.0 * chance * 0.7 * 0.4)  # (t x cut_t = what the Mana pays; not 0.7 x 0.28)


# ---- A67-358 point 3 (AUDIT98): a totem main's cost isn't charged at the press model's stale time share
def _cap_spend(skill, press_scales, monkeypatch, on=True):
    monkeypatch.setattr(a, "TOTEM_TIME_NOW", on)
    seen = {}

    def row(pools, *args, **kw):
        seen.update({k: v[2] for k, v in pools.items()})
        return 1.0, None
    monkeypatch.setattr(_m, "mana_cap_row", row)
    objective = SimpleNamespace(press_scales=press_scales, busy=lambda: 0.0)
    build = SimpleNamespace(stats={"ManaPerSecondCost": 24.3, "ManaRegenRecovery": 19.4},
                            call=lambda method, **kw: {"lines": []}, objective=objective)
    a.Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), skill, {})
    return seen.get("Mana")


def test_a_totem_main_cost_at_its_whole_rate(monkeypatch):
    totem = _m.Skill("Ice Strike", group=1, attack=True, by_totem=True)
    assert _cap_spend(totem, {"Ice Strike": 0.5}, monkeypatch) == pytest.approx(24.3)  # (a stale 0.5 not read)
    assert _cap_spend(totem, {"Ice Strike": 0.5}, monkeypatch, on=False) == pytest.approx(12.15)  # (before)
    hand = _m.Skill("Ice Strike", group=1, attack=True)
    assert _cap_spend(hand, {"Ice Strike": 0.5}, monkeypatch) == pytest.approx(12.15)  # (a hand-used main: unchanged)


# ---- the manager 16 Dec 12:23: the chosen press rate itself lowered where the Mana can't pay it (models.PRESS_RATE_FIT)
def _rate_self(choice, fit=None):
    objective = SimpleNamespace(press_choices={"Glacial Cascade": choice})
    return SimpleNamespace(build=SimpleNamespace(objective=objective, press_rate_fit=dict(fit or {}),
                                                 press_mana_fit={}))


def _spend(me):  # (the row's Mana a second at the rate the readers use now: 63 a press)
    return [("Glacial Cascade", 63.0 * _m.press_choices(me.build)["Glacial Cascade"])]


def test_the_chosen_rate_is_lowered_to_what_the_mana_pays_and_settles():
    me = _rate_self(0.45)
    words = a.Assumptions.press_rate_fit(me, _spend(me), 19.4, 63.0 * 0.45)
    fit = me.build.press_rate_fit["Glacial Cascade"]
    assert fit == pytest.approx(19.4 / 28.35) and "lowered" in words
    assert _m.press_choices(me.build)["Glacial Cascade"] == pytest.approx(19.4 / 63)  # (the readers' rate)
    assert _m.press_choices(me.build, raw=True)["Glacial Cascade"] == 0.45  # (the search's own: unchanged)
    again = _spend(me)  # (the next pass: the spend at the lowered rate, the fit already in)
    a.Assumptions.press_rate_fit(me, again, 19.4, again[0][1])
    assert me.build.press_rate_fit["Glacial Cascade"] == pytest.approx(fit)  # (the same: no compounding)
    assert me.build.press_mana_fit == {}  # (no entry hold besides)


def test_the_fit_goes_back_to_1_once_the_income_pays():
    me = _rate_self(0.45, {"Glacial Cascade": 0.5})
    a.Assumptions.press_rate_fit(me, _spend(me), 40.0, 63.0 * 0.225)
    assert me.build.press_rate_fit == {} and _m.press_choices(me.build)["Glacial Cascade"] == 0.45


def test_a_row_with_no_chosen_rate_keeps_the_entry_hold():
    me = _rate_self(0.45)
    a.Assumptions.press_rate_fit(me, [("Other Skill", 30.0)], 15.0, 30.0)
    assert me.build.press_rate_fit == {} and me.build.press_mana_fit == {"Other Skill": pytest.approx(0.5)}


def test_the_rate_fit_switch(monkeypatch):
    me = _rate_self(0.45, {"Glacial Cascade": 0.5})
    monkeypatch.setattr(_m, "PRESS_RATE_FIT", False)
    assert _m.press_choices(me.build)["Glacial Cascade"] == 0.45


def test_the_search_reads_the_raw_choices():
    from builder.search import inner
    me = _rate_self(0.45, {"Glacial Cascade": 0.5})
    assert inner.press_choices(me.build) == {"Glacial Cascade": 0.45}


# ---- U503 (FIX3): a held skill that pays by the second
def _held_cost_drain(monkeypatch, on, **costs):
    """(the Mana a second the casts lose, the row's words) with 72 Mana a second back and a hit each 3.6 s that asks for 516 a second."""
    monkeypatch.setattr(a, "HELD_COST", on)
    monkeypatch.setattr(a.Assumptions, "press_mana", lambda self, main, found=None, skip=None: (0.0, ""))
    monkeypatch.setattr(_rec, "mom_mana_drain", lambda stats: (516.0, "Mind over Matter 516.0/s"))
    monkeypatch.setattr(_rec, "mom_hit_reading", lambda stats, preset=None: (stats, 1 / 3.6, 0.0, "", None))
    monkeypatch.setattr(_rec, "mom_drain_parts", lambda stats: (516.0, 0.0))
    monkeypatch.setattr(_obj, "boss_taken", lambda stats, every=None: ({t: 0.0 for t in _obj.RECOVERY_DAMAGE_TYPES}, 1 / 3.6, 1.0))
    seen = {}
    monkeypatch.setattr(_m, "mana_cap_row", lambda pools, *args, **kw: (seen.update({k: v for k, v in pools.items()}), (1.0, None))[1])
    build = SimpleNamespace(stats={"ManaRegenRecovery": 72.0, "Mana": 783.0, **costs}, call=lambda method, **kw: {"lines": []},
                            objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0))
    a.Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), _m.Skill("Stormhunt", group=1, attack=True), {})
    return build.cost_cap_drain["Mana"], str(seen)


def test_a_held_skill_gets_the_mana_that_comes_back_between_the_hits(monkeypatch):
    held = {"ManaCost": 0.0, "ManaPerSecondCost": 37.0}
    before, _ = _held_cost_drain(monkeypatch, False, **held)
    after, words = _held_cost_drain(monkeypatch, True, **held)
    assert before == pytest.approx(516.0)  # (more than all that comes back: nothing for the skill, its damage 0)
    paid = _rec.mom_cast_mana(72.0, 37.0, 1 / 3.6, 516.0 * 3.6)
    assert after == pytest.approx(72.0 - paid) and paid > 37.0  # (enough for all of it)
    assert "a held skill: one second's, LOW" in words


def test_a_cost_a_use_reads_as_before(monkeypatch):
    use = {"ManaCost": 20.0, "ManaPerSecondCost": 40.0}
    assert _held_cost_drain(monkeypatch, True, **use) == _held_cost_drain(monkeypatch, False, **use)
    free = {"ManaCost": 0.0, "ManaPerSecondCost": 0.0}
    assert _held_cost_drain(monkeypatch, True, **free)[0] == pytest.approx(516.0)
