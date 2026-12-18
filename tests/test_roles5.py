"""ROLES5 (MECHR23's ask): a side row no chosen rate names, held by the pools, is published as build.press_mana_held
(the uses skill_use_rate reads, once mech-r1's press_choices folds it in), and the pools' spend readers read the rates
WITHOUT that hold, so the fit doesn't compound pass by pass."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions as a
from builder.search import models as _m

ROW = "Infernal Cry"  # (a cooldown-paced side row: no chosen rate names it)


def _me():
    objective = SimpleNamespace(press_choices={"Glacial Cascade": 0.5})
    me = SimpleNamespace(build=SimpleNamespace(objective=objective, press_rate_fit={}, press_mana_fit={}))
    me.press_fit_now = {}
    return me


def test_a_held_row_is_published_for_its_uses(monkeypatch):
    monkeypatch.setattr(a, "PRESS_MANA_HELD", True)
    me = _me()
    words = a.Assumptions.press_rate_fit(me, [(ROW, 20.0)], 10.0, 20.0)
    assert me.build.press_mana_fit == {ROW: pytest.approx(0.5)}
    assert getattr(me.build, a.PRESS_MANA_HELD_ATTR) == {ROW: pytest.approx(0.5)}
    assert me.build.press_mana_held is not me.build.press_mana_fit  # (the entry read clears its own copy only)
    assert "Infernal Cry" in words
    me.build.press_mana_fit = {}  # (the entry scales' read-once clear)
    assert me.build.press_mana_held == {ROW: pytest.approx(0.5)}  # (kept for the pass)


def test_the_switch_off_publishes_no_hold(monkeypatch):
    monkeypatch.setattr(a, "PRESS_MANA_HELD", False)
    me = _me()
    a.Assumptions.press_rate_fit(me, [(ROW, 20.0)], 10.0, 20.0)
    assert me.build.press_mana_fit == {ROW: pytest.approx(0.5)}
    assert not hasattr(me.build, a.PRESS_MANA_HELD_ATTR)


def test_the_hold_clears_once_the_mana_pays(monkeypatch):
    monkeypatch.setattr(a, "PRESS_MANA_HELD", True)
    me = _me()
    a.Assumptions.press_rate_fit(me, [(ROW, 20.0)], 10.0, 20.0)
    a.Assumptions.press_rate_fit(me, [(ROW, 20.0)], 40.0, 20.0)
    assert me.build.press_mana_held == {}


def test_the_older_press_fit_path_publishes_it_too(monkeypatch):
    monkeypatch.setattr(a, "PRESS_MANA_HELD", True)
    monkeypatch.setattr(a, "PRESS_MANA_FIT", True)
    monkeypatch.setattr(a, "PRESS_FIT_AFTER_DRAIN", False)
    me = _me()
    me.build.press_mana_rows = [(ROW, 20.0)]
    a.Assumptions.press_fit(me, 10.0, 20.0)
    assert me.build.press_mana_held == {ROW: pytest.approx(0.5)}


def _folding_press_choices(build, raw=False):
    """mech-r1 c68cf85d9's press_choices in miniature: the held fits fold into what skill_use_rate applies."""
    if raw:  # (no chosen rate names the row: its uses are skill_use_rate's, here the folded rate below)
        return {}
    return {ROW: 0.25 * min(1.0, (getattr(build, a.PRESS_MANA_HELD_ATTR, None) or {}).get(ROW, 1.0))}


def test_the_spend_reader_reads_without_the_hold_and_restores_it(monkeypatch):
    monkeypatch.setattr(_m, "press_choices", _folding_press_choices)
    build = SimpleNamespace(press_mana_held={ROW: 0.5})
    assert _folding_press_choices(build)[ROW] == pytest.approx(0.125)  # (the readers: held)
    assert a.unheld_press_choices(build)[ROW] == pytest.approx(0.25)  # (the spend reader: full)
    assert build.press_mana_held == {ROW: 0.5}  # (restored)


@pytest.mark.parametrize("unheld, settles", [(True, True), (False, False)])
def test_the_fit_settles_pass_by_pass(monkeypatch, unheld, settles):
    """80 Mana a use at 0.25/s = 20/s against 10/s: x0.5 every pass when the spend is read without the hold; read
    with it, the spend halves, the next fit reads 1, then 0.5 again: the cycle the guard prevents."""
    monkeypatch.setattr(a, "PRESS_MANA_HELD", True)
    monkeypatch.setattr(_m, "press_choices", _folding_press_choices)
    me = _me()
    fits = []
    for _ in range(4):
        choices = a.unheld_press_choices(me.build) if unheld else _m.press_choices(me.build)
        spend = 80.0 * choices[ROW]
        a.Assumptions.press_rate_fit(me, [(ROW, spend)], 10.0, spend, uses=[choices[ROW]])
        fits.append(round((me.build.press_mana_held or {}).get(ROW, 1.0), 4))
    assert (fits == [0.5] * 4) is settles


def test_mana_and_life_holds_combine_to_the_lower(monkeypatch):
    monkeypatch.setattr(a, "PRESS_MANA_HELD", True)
    monkeypatch.setattr(a, "LIFE_PRESS_FIT", True)
    me = _me()
    a.Assumptions.press_rate_fit(me, [(ROW, 20.0)], 16.0, 20.0)  # (Mana: x0.8)
    a.Assumptions.press_rate_fit(me, [(ROW, 10.0)], 5.0, 10.0, pool="Life")  # (Life: x0.5)
    assert me.build.press_mana_held == {ROW: pytest.approx(0.5)}


def test_a_ledger_cut_row_carries_both_fits(monkeypatch):
    """The ledger grants half of Infernal Cry's asked uses (its spend 20/s is at those) and the Mana pays half of that:
    a quarter of the asked uses. mech-r1's press_choices takes min(ledger 0.5, held), so held must read 0.25; the Full
    DPS entry keeps x0.5 (the ledger scales the entry itself)."""
    monkeypatch.setattr(a, "PRESS_MANA_HELD", True)
    me = _me()
    me.build.objective.press_scales = {_m.PRESS_FIT + ROW: 0.5, _m.PRESS_FIT + "Other": 0.1}
    a.Assumptions.press_rate_fit(me, [(f"{ROW}: Buff", 20.0)], 10.0, 20.0)
    assert me.build.press_mana_fit == {f"{ROW}: Buff": pytest.approx(0.5)}
    assert me.build.press_mana_held == {f"{ROW}: Buff": pytest.approx(0.25)}
    assert min(0.5, me.build.press_mana_held[f"{ROW}: Buff"]) == pytest.approx(0.5 * 0.5)


def test_cast_on_charm_use_at_zero_says_the_charms_reason():
    """(ROLES5, THE USER's run1) every charm read 0 uses on the worst-case pinnacle (its trigger reads the lowest real
    boss's hits of its type: Zarokh's are all Physical); the note said only "none equipped, or none makes the charges"."""
    why = "Evergreen Topaz Charm of the Surgeon: 0.000 uses/s x 20 charges (its trigger: worst case: ... Zarokh)"
    rate, how = _m.energy_gain("Cast on Charm Use", {"_charm_charges": 0.0, "_charm_basis": why}, "Spark")
    assert rate == 0.0 and why in how
    rate, how = _m.energy_gain("Cast on Charm Use", {}, "Spark")
    assert rate == 0.0 and "none equipped" in how


# ---- (ROLES5, THE USER 17 Dec) a charm's "when you take <Type> damage from a Hit" reads the type you TAKE
def _zarokh(shift=None):
    hit = {"_boss": "Zarokh, the Temporal", "enemySkillTime": 1.5, "EvadeChance": 0.0, "EffectiveBlockChance": 0.0}
    hit.update(shift or {})
    return {t: (r, h) for t, r, h in __import__("builder.search.flasks", fromlist=["x"]).boss_hits_gain(hit)}


def test_physical_taken_as_lightning_and_chaos_fires_those_charms(monkeypatch):
    from builder.search import flasks
    monkeypatch.setattr(flasks, "CHARM_TAKEN_AS", True)
    before = _zarokh()
    assert before["Lightning"][0] == 0.0 and before["Chaos"][0] == 0.0 and before["Physical"][0] > 0
    after = _zarokh({"DamageShiftPhysicalToLightning": 20.0, "DamageShiftPhysicalToChaos": 10.0,
                     "DamageShiftPhysicalToPhysical": 70.0})
    assert after["Lightning"][0] == pytest.approx(before["Physical"][0]) and "taken as Lightning" in after["Lightning"][1]
    assert after["Chaos"][0] == pytest.approx(before["Physical"][0])
    assert after["Fire"][0] == 0.0 and after["Physical"][0] == pytest.approx(before["Physical"][0])
    gone = _zarokh({"DamageShiftPhysicalToLightning": 100.0, "DamageShiftPhysicalToPhysical": 0.0})
    assert gone["Physical"][0] == 0.0 and "all taken as another type" in gone["Physical"][1]


def test_the_switch_off_reads_the_boss_types(monkeypatch):
    from builder.search import flasks
    monkeypatch.setattr(flasks, "CHARM_TAKEN_AS", False)
    assert _zarokh({"DamageShiftPhysicalToLightning": 20.0, "DamageShiftPhysicalToPhysical": 80.0})["Lightning"][0] == 0.0
