"""ROLES13 (19 Dec): the three Bloodforged prefixes PoB built nothing for (r10_gemr1.bloodforged_triggers' ROLES13
note; engine/data10_patch.lua BLOODFORGED_10; bridge.bloodforgedGrants), pure."""
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _build(skills, rows, groups_extra=()):
    groups = [{"index": 7, "enabled": True, "fullDPS": True, "skills": skills, "gems": []}, *groups_extra]

    def call(what, indices=(), actives=None, **kw):
        if what == "useRates":
            if indices and indices[0] != 7:
                return {"rates": [{"cooldown": 4.0, "name": "Thunderstorm"}]}
            return {"rates": [rows[actives[0] - 1]]}
        raise AssertionError(what)
    return SimpleNamespace(groups=lambda: groups, call=call, main_group=lambda: {"index": 1},
                           ctx=SimpleNamespace(gems={"Rolling Slam": {"skillTypes": ["Attack", "Slam"]},
                                                     "Fireball": {"skillTypes": ["Spell"]}},
                                               request=SimpleNamespace(boss=None)))


def test_ignite_consumes_from_the_build():
    from builder.search import models, r10_gemr1 as g
    # the main consumes at its next hit, then the 1 s immunity, then its own wait to Ignite again
    assert g.bf_ignite_consumes(2.0, 0.5, 4.0, True) == pytest.approx(1 / (0.5 + models.CONSUME_IMMUNE + 1.0))
    # (ROLES17, A67-476) side consumers take from the same Ignites: one cycle, never more consumes than Ignites applied
    both = g.bf_ignite_consumes(2.0, 0.1, 4.0, True, side=0.5)
    assert both == pytest.approx(1 / (1 / 2.5 + models.CONSUME_IMMUNE + 1 / 0.2)) and both < 0.2
    assert g.bf_ignite_consumes(2.0, 0.1, 4.0, True, side=50.0) < 0.2 and g.bf_ignite_consumes(2.0, 0.1, 4.0, False, side=50.0) < 0.2
    # an Ignite gone before the next hit: nothing to consume; nothing consumes, or nothing Ignites: 0 (no flat rate)
    assert g.bf_ignite_consumes(2.0, 0.5, 0.2, True) == 0.0
    assert g.bf_ignite_consumes(2.0, 0.5, 4.0, False) == 0.0
    assert g.bf_ignite_consumes(2.0, 0.5, 4.0, True, side=1.0, ignited=False) == 0.0


def test_crater_asks_and_slams(monkeypatch):
    from builder import rules10
    from builder.search import r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    line = "Spend an Endurance Charge if able when you Slam to Trigger Crater"
    st = {"Speed": 1.5, "_main_share": 0.8}
    assert g.bf_crater_asks([line], "Rolling Slam", {"Attack", "Slam"}, st) == pytest.approx(1.2)
    assert g.bf_crater_asks([line], "Fireball", {"Spell"}, st) == 0.0  # (not a Slam)
    assert g.bf_crater_asks(["Trigger Crater"], "Rolling Slam", {"Slam"}, st) == 0.0
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.bf_crater_asks([line], "Rolling Slam", {"Slam"}, st) == 0.0


def test_the_three_are_rated_from_their_events(monkeypatch):
    from builder import rules10
    from builder.search import bosses, conditions, models, r10_gemr1 as g
    monkeypatch.setattr(rules10, "on", lambda: True)
    skills = [{"name": "Elemental Discharge", "id": g.BF_DISCHARGE_ID},
              {"name": "Accelerated Growth", "id": g.BF_GROWTH_ID},
              {"name": "Crater", "id": g.BF_CRATER_ID}]
    rows = [{"cooldown": 1.0, "AverageHit": 1000.0}, {"AverageHit": 500.0}, {"AverageHit": 200.0}]
    storm = {"index": 9, "enabled": True, "skills": [{"name": "Thunderstorm"}], "gems": []}
    build = _build(skills, rows, [storm])
    monkeypatch.setattr(g, "bf_discharge_events", lambda b, m, s: (0.4, "consumes"))
    monkeypatch.setattr(models, "press_choices", lambda b: {})
    monkeypatch.setattr(models, "ailment_up_of", lambda b: ({}, ""))
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (0.25, "its 4 s cooldown", False))
    monkeypatch.setattr(bosses, "still_there", lambda boss, r, d, **k: (0.5, "half"))
    monkeypatch.setattr(conditions, "charges_reaching", lambda b, kind, name: (0.3, "flow") if
                        (kind, name) == ("Endurance", g.BF_CRATER_CONSUMER) else (0.0, ""))
    main = SimpleNamespace(name="Rolling Slam", attack=True, group=1)
    dps, notes, owned = g.bloodforged_triggers(build, main, {"Speed": 1.0, "HitChance": 100.0})
    assert owned == [(7, 1), (7, 2), (7, 3)]
    discharge = g.bf_trigger_rate("x", 1.0, 0.4) * 1000
    growth = 0.25 * 0.5 * 500  # (one flower a Thunderstorm use, the boss still there half the time)
    crater = min(1.0, 0.3) * 3 * 200  # (Slams that find an Endurance Charge, 3 Fissures each)
    assert dps == pytest.approx(discharge + growth + crater)
    # no Consume, no Drench skill, no Endurance Charge: every one 0 (no flat rate)
    monkeypatch.setattr(g, "bf_discharge_events", lambda b, m, s: (0.0, "none"))
    monkeypatch.setattr(conditions, "charges_reaching", lambda b, kind, name: (0.0, "none"))
    dps, notes, owned = g.bloodforged_triggers(_build(skills, rows), main, {"Speed": 1.0, "HitChance": 100.0})
    assert dps == 0.0 and len(owned) == 3


def test_drenches_read_tasalio_only_on_a_frozen_boss(monkeypatch):
    from builder.search import conditions, models, r10_gemr1 as g
    charge = {"index": 9, "enabled": True, "skills": [{"name": "Tasalio's Charge"}], "gems": []}
    build = _build([], [], [charge])
    monkeypatch.setattr(models, "press_choices", lambda b: {})
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (2.0, "pressed", False))
    monkeypatch.setattr(models, "ailment_up_of", lambda b: ({"Freeze": 0.1}, ""))
    rate, how, every = g.bf_drenches(build, None, {})
    assert rate == pytest.approx(0.2) == every and "Frozen" in how
    rate, how, every = g.bf_drenches(_build([], []), None, {})
    assert rate == 0.0 and "no Drench skill" in how


def test_a_standing_storm_drenches_afresh_once_a_storm(monkeypatch):
    from builder.search import conditions, models, r10_gemr1 as g
    storm = {"index": 9, "enabled": True, "skills": [{"name": "Thunderstorm"}], "gems": []}
    build = _build([], [], [storm])
    build.call = lambda what, indices=(), actives=None, **kw: {"rates": [{"duration": 4.0}]}
    monkeypatch.setattr(models, "press_choices", lambda b: {})
    monkeypatch.setattr(models, "ailment_up_of", lambda b: ({}, ""))
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (0.9, "pressed", False))
    rate, how, every = g.bf_drenches(build, None, {})
    assert rate == pytest.approx(0.25) and every == pytest.approx(0.9)  # (headline one a 4 s storm; row every cast)


def test_data_patch_and_bridge_name_the_game_ids():
    from builder.search import r10_gemr1 as g
    patch = (ROOT / "engine" / "data10_patch.lua").read_text(encoding="utf-8")
    bridge = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    for sid in (g.BF_DISCHARGE_ID, g.BF_GROWTH_ID, g.BF_CRATER_ID):
        assert f"{sid} = {{" in patch and f'skillId = "{sid}"' in bridge
    assert 'from = "TriggeredExplosiveGrowthPlayerTwo"' in patch  # (the tier-2 plant: 2.5 m, 3 s, x1.5)
    assert 'noDamage = { "Cold", "Lightning" }' in patch  # ("to deal Fire Damage")


def test_gem5s_discharge_model_leaves_the_bloodforged_copy_alone():
    from builder.search import assumptions, r10_gemr1 as g
    groups = [{"index": 7, "enabled": True, "fullDPS": True, "gems": [],
               "skills": [{"name": "Elemental Discharge", "id": g.BF_DISCHARGE_ID}]}]
    build = SimpleNamespace(groups=lambda: groups, call=lambda *a, **k: (_ for _ in ()).throw(AssertionError(a)))
    assert assumptions.elemental_discharge(build, None) == (0.0, [])  # (no cut of its PoB entry here: bf_entry_cuts')


def test_an_item_trigger_a_model_rated_is_used_at_that_rate():
    from builder.search import conditions
    # (row 3) no model rate: 0 uses, as ROLES11 had it; a model's trigger rate (the bridge's itemTriggerRate): that rate
    each, why, low = conditions.skill_use_rate({"itemTriggered": True, "speed": 2.0})
    assert each == 0.0 and not low
    each, why, low = conditions.skill_use_rate({"itemTriggered": True, "itemTriggerRate": 0.4, "speed": 0.4})
    assert each == pytest.approx(0.4) and "model" in why
    bridge = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert "entry.itemTriggerRate = " in bridge


def test_a_consumer_that_never_ignites_waits_for_the_other_groups_ignites():
    from builder.search import models, r10_gemr1 as g
    # (POE2T34264: Fireball + Flame Pillar, a side Fireball Igniting) the wait is 1 / the others' Ignites a second
    assert g.bf_ignite_consumes(0.7, 0.0, 4.0, True, others=0.07) == pytest.approx(
        1 / (1 / 0.7 + models.CONSUME_IMMUNE + 1 / 0.07))
    # (ROLES17) no Ignite at a rate the build reads: 0 (no source, no flat rate)
    assert g.bf_ignite_consumes(0.7, 0.0, 4.0, True, side=1.0) == 0.0
