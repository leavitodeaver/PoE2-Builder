"""MECHC77 (pure): Unbound Potential from The Unleashed's Runic Bindings (models.UNBOUND_LINE's note) and its visits from
the build's presses (conditions.Conditions._unbound_visits)."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import conditions, models

LINE = "Lose all Runic Bindings when you Shapeshift to gain that much Unbound Potential"
MAIN = models.Skill(name="Rampage", attack=True, melee=True)


def test_the_average_is_the_share_of_each_stay_under_five_seconds():
    assert models.unbound_average(0.2, 0.2) == pytest.approx(1 - math.exp(-1.0))
    assert models.unbound_average(0.2, 0.1) == pytest.approx((1 - math.exp(-1.0)) / 2)  # half the stays begin after a Spell
    assert models.unbound_average(0.0, 0.0) == 0.0
    assert models.unbound_average(0.5, 0.0) == 0.0  # shifts back with no Spell: no Binding
    assert models.unbound_average(10.0, 10.0) == pytest.approx(1.0, abs=1e-9)  # can't pass one a visit


def test_a_loop_decays_one_every_five_seconds():
    # (MECHC79, R73-9: a fixed tick, the first loss 2.5 s in on average; first=5 is the old from-the-gain reading)
    assert models.unbound_loop(10, 50.0) == pytest.approx((10 * 2.5 + 45 * 5) / 50)  # 5.0
    assert models.unbound_loop(10, 50.0, first=5.0) == pytest.approx(5.5)  # 10 + 9 + ... + 1 over ten 5 s steps
    assert models.unbound_loop(1, 2.0) == pytest.approx(1.0)
    assert models.unbound_loop(2, 20.0, first=5.0) == pytest.approx((2 * 5 + 1 * 5) / 20)
    assert models.unbound_loop(15, 50.0, first=5.0) == pytest.approx(5.5)  # at most 10


def test_the_model_adds_damage_on_the_main_skill_and_defence_at_its_share():
    mods, notes = models.unbound_potential_model([LINE], MAIN, (0.25, 0.25, ["Spark"], "presses"), 0.8)
    average = 1 - math.exp(-0.625)  # (MECHC79, R73-9: the fixed tick, 2.5 s on average; the row 1 - e^-1.25)
    assert (mods[0]["line"], mods[0]["skill"]) == ("1% increased Damage", "Rampage")  # (the main skill alone)
    assert mods[0]["scale"] == pytest.approx(20 * average, abs=0.01)
    assert [m["line"] for m in mods[1:]] == ["1% increased Armour", "1% increased Energy Shield"]
    assert all(m["scale"] == pytest.approx(10 * average * 0.8, abs=0.01) for m in mods[1:])
    assert notes[0]["entry"] == models.UNBOUND_ENTRY and "Spark" in notes[0]["basis"]
    assert "R73-9" in notes[0]["basis"] and "Without the Spell presses: 0" in notes[0]["play"]
    assert f"{1 - math.exp(-1.25):.2f}" in notes[0]["basis"]  # (the row: the loss counted from each gain)


def test_no_line_no_animal_main_no_spell_and_forbidden():
    assert models.unbound_potential_model(["Gain 1 Runic Binding on Hit with Spells"], MAIN, (1, 1, [], ""), 1) == ([], [])
    mods, notes = models.unbound_potential_model([LINE], MAIN, None, 1.0)
    assert mods == [] and notes[0]["value"] == "0" and "animal form" in notes[0]["basis"]
    mods, notes = models.unbound_potential_model([LINE], MAIN, (0.4, 0.0, [], "a warcry"), 1.0)
    assert mods == [] and "no flat rate" in notes[0]["basis"]
    mods, notes = models.unbound_potential_model([LINE], MAIN, (0.4, 0.4, ["Spark"], ""), 1.0, {models.UNBOUND_ENTRY})
    assert mods == [] and notes[0]["value"] == "not counted"


def _conditions(main_types, gems, uses):
    groups = [{"index": 1, "gems": [{"name": "Rampage"}] + [{"name": n} for n in gems]}]
    build = SimpleNamespace(call=lambda name, **_: {"groups": groups},
                            ctx=SimpleNamespace(gems={"Rampage": {"skillTypes": sorted(main_types)}, **gems}))
    return SimpleNamespace(main_types=set(main_types), main_skill="Rampage", build=build,
                           _group_uses=lambda groups, names, rows=None: {n: uses[n] for n in names if n in uses},
                           _chosen_use=lambda name: 0.0)


def test_visits_come_from_the_presses_that_shift_back(monkeypatch):
    from builder.request import constraints

    monkeypatch.setattr(constraints, "presses", lambda gem: True)
    gems = {"Spark": {"skillTypes": ["Spell", "Damage", "Projectile"]},
            "Infernal Cry": {"skillTypes": ["Warcry", "Buff"]},
            "Furious Slam": {"skillTypes": ["Attack", "Damage", "Shapeshift", "Bear"]}}
    me = _conditions({"Attack", "Shapeshift", "Bear", "Damage"}, gems,
                     {"Spark": 0.2, "Infernal Cry": 0.1, "Furious Slam": 0.3})
    back, spell, names, how = conditions.Conditions._unbound_visits(me, 1.5)
    assert back == pytest.approx(0.3) and spell == pytest.approx(0.2) and names == ["Spark"]
    human = _conditions({"Spell", "Damage"}, gems, {"Spark": 0.2})
    assert conditions.Conditions._unbound_visits(human, 1.5) is None  # a Human-form main skill: not read here


ATZIRI = "Cannot be Light Stunned by Deflected Hits"


def test_deflected_hits_cant_light_stun_you_with_atziris_step():
    """(recovery.DEFLECTED_NO_LIGHT_STUN's note) only the hits not Deflected can Light Stun you, at their full size."""
    from builder.search import recovery

    assert recovery.deflect_stun_split({"DeflectChance": 40}, 0.84) == (1.0, 0.84, "")
    keep, size, how = recovery.deflect_stun_split({"DeflectChance": 40, "_texts": [ATZIRI]}, 0.84)
    assert keep == pytest.approx(0.6) and size == 1.0 and "Atziri's Step" in how
    assert recovery.deflect_stun_split({"DeflectChance": 40, "_deflect_stops": ("LightStun",)}, 0.84)[:2] == (
        pytest.approx(0.6), 1.0)
    assert recovery.deflect_stun_split({"DeflectChance": 100, "_texts": [ATZIRI]}, 1.0)[0] == 0.0


def test_the_time_lost_to_light_stuns_falls_with_the_line():
    from builder.search import bosses, recovery

    named = {"enemySkillTime": 1.0, "EvadeChance": 0, "EffectiveBlockChance": 0, "PhysicalTakenHit": 1500,
             "ColdTakenHit": 1500, "FireTakenHit": 1500, "LightningTakenHit": 1500, "ChaosTakenHit": 1500,
             "StunThreshold": 1000, "StunAvoidChance": 0, "StunDuration": 0.5, "DeflectChance": 50,
             "DeflectEffect": 40, "_boss": bosses.REAL[0]}
    without = recovery._light_stuns(named)[0]
    rate, how = recovery._light_stuns({**named, "_texts": [ATZIRI]})
    assert 0 < rate < without and "Atziri's Step" in how
    assert recovery._light_stuns({**named, "DeflectChance": 100, "_texts": [ATZIRI]})[0] == 0.0
    assert recovery.light_stun_lost({**named, "_texts": [ATZIRI]})[0] < recovery.light_stun_lost(named)[0]


def test_the_charm_triggers_see_it_through_deflect_stops():
    from builder.search import flasks

    assert flasks.deflect_stops([ATZIRI]) == ("LightStun",)
    assert flasks.deflect_stops(["Deflected Hits cannot inflict Bleeding on you", ATZIRI]) == ("Bleed", "LightStun")
    assert flasks.deflect_stops(["Cannot be Light Stunned"]) == ()


WARDEN = "+100 to Deflection Rating per 50 missing Energy Shield"


def test_forgotten_wardens_deflection_from_the_average_missing_energy_shield():
    """(recovery.WARDEN_DEFLECTION's note) below Full Energy Shield, half of it missing on average; on full, none."""
    from builder.search import recovery

    mods, notes = recovery.warden_deflection([WARDEN], 2000, 0.4, "how")
    # (MECHC79, R73-10: whole chunks of 50: the average of floor(X / 50) over 0-2000 is 19.5, not 20)
    assert mods == [{"kind": "Raw", "name": "DeflectionRating", "type": "BASE", "value": pytest.approx(100 * 19.5 * 0.6)}]
    assert notes[0]["entry"] == recovery.WARDEN_ENTRY and "+2,400" in notes[0]["basis"]  # (the all-missing row)
    assert recovery.warden_deflection([WARDEN], 2000, 1.0, "full all fight")[0] == []
    assert recovery.warden_deflection([WARDEN], 0, 0.0, "no Energy Shield")[0] == []
    assert recovery.warden_deflection(["+100 to Deflection Rating"], 2000, 0.0, "") == ([], [])
    assert recovery.warden_deflection([WARDEN], 2000, 0.0, "", {recovery.WARDEN_ENTRY})[1][0]["value"] == "not counted"


def test_warden_counts_whole_chunks_of_50():
    """(MECHC79, R73-10) floor(missing / 50): an Energy Shield pool under 50 gives none; 120 gives (0 x 50 + 1 x 50 +
    2 x 20) / 120 chunks on average."""
    from builder.search import recovery

    assert recovery.warden_chunks(40, 50) == 0.0
    assert recovery.warden_chunks(120, 50) == pytest.approx((50 + 2 * 20) / 120)
    assert recovery.warden_deflection([WARDEN], 40, 0.0, "how")[0] == []
