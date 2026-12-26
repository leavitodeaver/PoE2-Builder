"""R10 MECHBB3 (MECH-B2): the 1.0 rules of the MECHB2 queue's rows, each with its 0.5 path (POE2_RULES=0.5)."""
from __future__ import annotations

import pytest

from builder.search import models
from builder.search.models import Skill


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(FIXUP11, the manager's 18 Dec 01:29 decision: the approved 1.0 overlay stays ON; tests are made data-aware) Each
    1.0 correction tested here applies only while PoB's data is 0.5's (models.pob_data_05): over the overlay the data
    carries the 1.0 numbers itself and the code stands down (right). The tests pin the 0.5-data path they test (as
    test_r10_mechbc1, FIXUP8); test_overlay_stands_down below checks the stand-down."""
    monkeypatch.setattr(models, "POB_DATA_05", True)


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


# ---- AUDIT66 A66-9, 1.0.0 line 854: a cooldown starts when the effect begins (use time + cooldown) ----

def _row(cooldown=4.0, cast_rate=1.0, recovery=1.0, **extra):
    return {"index": 2, "active": 1, "name": "Frost Bomb", "cooldown": cooldown, "castRate": cast_rate,
            "cooldownRecoveryMod": recovery, "speed": min(cast_rate, 1 / cooldown) if cooldown else cast_rate, "repeats": 1, **extra}


def _skill(**kw):
    return Skill("Frost Bomb", 2, spell=True, cooldown=4.0, **kw)


def test_854_a_1s_cast_on_a_4s_cooldown_comes_every_5s(rules10):
    mods, notes = models.cooldown_at_effect_1_0(_skill(), _row())
    assert [(m["name"], m["type"], round(m["value"], 6)) for m in mods] == [("CooldownRecovery", "BASE", 1.0)]
    assert mods[0]["tag"] == models.COOLDOWN_AT_EFFECT_TAG and mods[0]["skill"] == "Frost Bomb" and mods[0]["group"] == 2
    assert "every 5.00 s" in notes[0]["value"] and "0.5 timing: 4.00 s" in notes[0]["value"]
    assert notes[0]["confidence"] == "MEDIUM" and "854" in notes[0]["basis"]


def test_854_the_added_seconds_scale_with_cooldown_recovery(rules10):
    # (PoB adds BASE seconds before dividing by the recovery: 40% faster recovery, x1.4: + use x 1.4 s gives + use s)
    mods, _ = models.cooldown_at_effect_1_0(_skill(), _row(cooldown=4.0 / 1.4, cast_rate=2.0, recovery=1.4))
    assert mods[0]["value"] == pytest.approx(0.5 * 1.4)


def test_854_a_long_cast_with_a_short_cooldown(rules10):
    # (0.5: max(2 s, 1 s) = 2 s; 1.0: 2 s + 1 s)
    _, notes = models.cooldown_at_effect_1_0(_skill(), _row(cooldown=1.0, cast_rate=0.5))
    assert "every 3.00 s" in notes[0]["value"] and "0.5 timing: 2.00 s" in notes[0]["value"]


def test_854_the_model_reads_its_own_cooldown_without_its_own_seconds(rules10):
    # (a later pass: PoB's cooldown already holds the + 1 s; the value doesn't move and the note reads the 4 s)
    mods, notes = models.cooldown_at_effect_1_0(_skill(), _row(cooldown=5.0, cooldownAdded10=1.0))
    assert mods[0]["value"] == pytest.approx(1.0) and "every 5.00 s" in notes[0]["value"]


def test_854_repeats_time_from_the_first(rules10):
    # (3 repeats of 0.5 s on a 1 s cooldown: 0.5 timing max(1.5, 1) = 1.5 s; 1.0 max(1.5, 1 + 0.5) = 1.5 s)
    _, notes = models.cooldown_at_effect_1_0(_skill(), _row(cooldown=1.0, cast_rate=2.0, repeats=3))
    assert "every 1.50 s" in notes[0]["value"] and "0.5 timing: 1.50 s" in notes[0]["value"]


@pytest.mark.parametrize("row_extra, skill_kw", [
    ({"storedUses": 2}, {}),                 # (its timer runs back to back when the cooldown limits it)
    ({"cooldownTriggered": True}, {}),       # (no use time: the effect begins at the trigger)
    ({}, {"triggered": True}),
    ({"cooldownChannel": True}, {}),         # (UNVERIFIED: the channel's effect begins as it does)
    ({"cooldownNoLimit": True}, {}),         # (PoB's CooldownDoesNotLimitSkillSpeed)
    ({}, {"by_totem": True}),                # (the totem's use, not a Player Skill's)
    ({"castRate": 0}, {}),
    ({"cooldown": 0}, {}),
])
def test_854_not_changed(rules10, row_extra, skill_kw):
    assert models.cooldown_at_effect_1_0(_skill(**skill_kw), _row(**row_extra)) == ([], [])


def test_854_attacks_are_low(rules10):
    _, notes = models.cooldown_at_effect_1_0(Skill("Leap Slam", 2, attack=True, cooldown=4.0), _row())
    assert notes[0]["confidence"] == "LOW"


def test_854_warcries_get_no_pob_line_their_readers_take_the_cast(rules10):
    # (PoB already times a cry's Empower share as cooldown + cast: a line would count the cast twice there)
    row = _row(cooldown=8.0, cast_rate=1.25, warcry=True)
    assert models.cooldown_at_effect_1_0(Skill("Infernal Cry", 2, cooldown=8.0), row) == ([], [])
    assert models.warcry_cooldown_cycle(row) == pytest.approx(8.8)
    assert models.warcry_use_rate(row, 0.1)[0] == pytest.approx(1 / 8.8)
    assert models.press_use_rate(row)[0] == pytest.approx(1 / 8.8)
    assert models.warcry_cooldown_cycle({**row, "storedUses": 2}) == 8.0
    assert models.warcry_cooldown_cycle(_row()) == 4.0  # (not a cry: PoB's own cooldown, the line carries it)


def test_854_warcries_05(rules05):
    row = _row(cooldown=8.0, cast_rate=1.25, warcry=True)
    assert models.warcry_cooldown_cycle(row) == 8.0 and models.warcry_use_rate(row, 0.1)[0] == pytest.approx(1 / 8)


def test_854_the_05_path(rules05):
    assert models.cooldown_at_effect_1_0(_skill(), _row()) == ([], [])
    assert models.cooldown_at_effect_mods(lambda *a, **k: pytest.fail("no PoB call under 0.5"), [_skill()]) == ([], [])


def test_854_one_call_for_every_cooldown_skill(rules10):
    calls = []

    def call(method, **kw):
        calls.append((method, kw))
        if method == "groups":
            return {"groups": [{"index": 1, "skills": [{"name": "Spark"}]},
                               {"index": 2, "skills": [{"name": "Frost Bomb"}]},
                               {"index": 3, "skills": [{"name": "Arc"}, {"name": "Infernal Cry"}]}]}
        assert method == "useRates" and kw == {"indices": [2, 3], "actives": [1, 2]}
        return {"rates": [_row(), {**_row(cooldown=8.0), "index": 3, "active": 2, "name": "Infernal Cry"}]}
    skills = [Skill("Spark", 1, spell=True), _skill(), Skill("Infernal Cry", 3, cooldown=8.0),
              Skill("Arc", 3, spell=True), Skill("Cast on Crit Spark", 1, triggered=True, cooldown=0.15)]
    mods, notes = models.cooldown_at_effect_mods(call, skills)
    assert [c[0] for c in calls] == ["groups", "useRates"]
    assert sorted((m["skill"], m["group"]) for m in mods) == [("Frost Bomb", 2), ("Infernal Cry", 3)]
    assert len(mods) == 2 and len(notes) == 2
    assert all(m["group"] in (2, 3) for m in mods)


def test_854_no_cooldown_skill_no_call(rules10):
    assert models.cooldown_at_effect_mods(lambda *a, **k: pytest.fail("no call"), [Skill("Spark", 1, spell=True)]) == ([], [])


# ---- 1.0.0 line 908: crossbow ammo reloads in the background while another ammo skill fires ----

_XBOW = {"FiringRate": 4.0, "EffectiveBoltCount": 4.0, "EffectiveReloadTime": 1.0, "ChanceToNotConsumeAmmo": 0}


def test_908_side_firing_inside_the_reloads(rules10):
    # (beta 0.2: the main's cycle 1 s firing + 1 s reload; the side's 0.2 of the fight fits in the reloads: x1/(1-0.2))
    main = Skill("Armour Piercing Rounds", 1, attack=True)
    mods, notes = models.background_reload_1_0(main, _XBOW, [("Galvanic Rounds", 0.8, 0.25)])
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(25.0) and mods[0]["group"] == 1
    assert "908" in notes[0]["basis"] and notes[0]["value"] == "x1.250"


def test_908_at_most_every_reload_hidden(rules10):
    # (beta 0.8: x1/(1-0.8) = 5 capped at 1 + R F / N = 2)
    mods, _ = models.background_reload_1_0(Skill("A", 1, attack=True), _XBOW, [("B", 3.2, 0.25)])
    assert mods[0]["value"] == pytest.approx(100.0)


@pytest.mark.parametrize("stats, sides", [
    ({**_XBOW, "ChanceToNotConsumeAmmo": 100}, [("B", 1.0, 0.25)]),   # (never reloads)
    ({**_XBOW, "EffectiveReloadTime": 0}, [("B", 1.0, 0.25)]),
    (_XBOW, []),                                                      # (no side ammo skill pressed)
    (_XBOW, [("B", 0.0, 0.25)]),
])
def test_908_nothing(rules10, stats, sides):
    assert models.background_reload_1_0(Skill("A", 1, attack=True), stats, sides) == ([], [])


def test_908_the_05_path(rules05):
    assert models.background_reload_1_0(Skill("A", 1, attack=True), _XBOW, [("B", 0.8, 0.25)]) == ([], [])


def test_908_the_assumptions_reader(rules10, monkeypatch):
    from types import SimpleNamespace

    from builder.search import assumptions as amod

    monkeypatch.setattr(amod, "skill_types_of", lambda ctx, name: ["CrossbowAmmoSkill", "Attack"] if name != "Spark" else [])
    calls = []

    def call(method, **kw):
        calls.append(method)
        if method == "stats":
            return dict(_XBOW)
        if method == "groups":
            return {"mainSocketGroup": 1, "groups": [{"index": 1, "mainActiveSkill": 1}, {"index": 2, "mainActiveSkill": 1},
                                                     {"index": 3, "mainActiveSkill": 1}]}
        assert method == "useRates" and kw["indices"] == [2]
        return {"rates": [{"index": 2, "name": "Galvanic Rounds", "speed": 2.0, "castRate": 4.0, "reloadTime": 1.0}]}
    build = SimpleNamespace(call=call, ctx=None, objective=SimpleNamespace(press_scales={"Galvanic Rounds": 0.4}))
    found = [Skill("Armour Piercing Rounds", 1, attack=True), Skill("Galvanic Rounds", 2, attack=True),
             Skill("Spark", 3, spell=True)]
    mods, notes = amod.background_reload(build, found, found[0])
    # (0.4 x 2.0 = 0.8 presses/s x 0.25 s = 0.2 of the fight: x1.25)
    assert mods and mods[0]["value"] == pytest.approx(25.0)


# Shattering Roar's own hit (provisional Command-damage model; 1.0.0 line 984)
def test_roar_hit_scale_by_level():
    assert models.shattering_roar_hit_scale(20) == pytest.approx(815 / 470)
    assert models.shattering_roar_hit_scale(13) == pytest.approx(312 / 197)
    assert models.shattering_roar_hit_scale(1) == pytest.approx(312 / 197)
    assert 312 / 197 < models.shattering_roar_hit_scale(16) < 815 / 470


def test_roar_hit_needs_a_frozen_boss_and_takes_1_0s_numbers(rules10):
    roar = {"AverageDamage": 1000.0, "Cooldown": 8.0}
    dps, mods, notes = models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.5, "test", 20)
    # 1.0: x1.734 hit, 3 s cooldown, half the presses find a Frozen boss
    assert dps == pytest.approx(1000 * 815 / 470 * 0.5 / 3.0)
    assert notes[0]["confidence"] == "LOW" and "RE-CHECK at 1.0" in notes[0]["basis"]
    assert notes[0]["uses"] == pytest.approx(1 / 3.0)
    assert any(m.get("name") == "AddedShatteringRoarHit" for m in mods)
    assert models.shattering_roar_hit_model(roar, 0.0, 0.0, 0.0, "", 20)[0] == 0.0  # never Frozen: no hit


def test_roar_hit_under_0_5(rules05):
    dps, _, _ = models.shattering_roar_hit_model({"AverageDamage": 1000.0, "Cooldown": 8.0}, 0.0, 0.0, 1.0, "", 20)
    assert dps == pytest.approx(1000 / 8.0)


def test_roar_hit_charges_the_command_and_the_brutes_roar(rules10):
    roar = {"AverageDamage": 600.0, "Cooldown": 8.0}
    dps, _, notes = models.shattering_roar_hit_model(roar, 300.0, 100.0, 1.0, "", 20)
    gross = 600 * 815 / 470 / 3.0
    assert dps == pytest.approx(gross - 300 * 1.0 / 3.0 - 100 * 1.0 / 3.0)
    # a net loss isn't pressed for the hit
    dps, mods, notes = models.shattering_roar_hit_model(roar, 5000.0, 0.0, 1.0, "", 20)
    assert dps == 0.0 and mods == [] and "net loss" in notes[0]["basis"]


def test_roar_hit_no_pob_hit_is_zero(rules10):
    dps, mods, notes = models.shattering_roar_hit_model({}, 0.0, 0.0, 1.0)
    assert dps == 0.0 and mods == [] and notes[0]["value"] == 0


# ---- 1.0.0 line 895: Pustules grow with the target's limit-bound Poison damage taken ----
def _pustule_rates():
    return [{"speed": 1.0, "repeats": 1, "detonationTime": 15.0, "storedPoisonPerPercent": 969,
             "storedPoisonMaxMore": 300}]


def test_895_pustule_store_cites_1_0_and_is_medium(rules10):
    _, notes = models.pustule_cap(_pustule_rates(), "Poison Spores", poison_dps=5000.0)
    stored = next(n for n in notes if "stored Poison" in n["label"])
    assert stored["confidence"] == "MEDIUM" and "1.0.0 line 895" in stored["basis"]


def test_895_pustule_store_under_0_5_unchanged(rules05):
    _, notes = models.pustule_cap(_pustule_rates(), "Poison Spores", poison_dps=5000.0)
    stored = next(n for n in notes if "stored Poison" in n["label"])
    assert stored["confidence"] == "LOW-MEDIUM" and "1.0.0" not in stored["basis"]


def test_roar_hit_reads_the_minions_level_row(rules05):
    # PoB read row 1 (5-7); the minion's level row is 188-282
    roar = {"AverageDamage": 6.0, "Cooldown": 8.0, "skillBaseMin": 5, "skillBaseMax": 7, "levelBaseMin": 188,
            "levelBaseMax": 282}
    dps, _, notes = models.shattering_roar_hit_model(roar, 0.0, 0.0, 1.0, "", 20)
    assert dps == pytest.approx(6.0 * 470 / 12 / 8.0)
    assert "first row" in notes[0]["basis"]


# ---- 1.0.0 line 955: Earthshatter's 6-9 Earthen Pillars, 8 s, 100% of base speed, 0.1 s Added ----
def test_955_earthshatter_pillars_and_duration(rules10):
    assert models.earthshatter_1_0(6, 6.0, 20)[:2] == (9.0, 8.0)
    assert models.earthshatter_1_0(6, 6.0, 7)[:2] == (6.0, 8.0)  # (RECHECK4: 6 at 5-8)
    assert models.earthshatter_1_0(6, 3.0, 1)[:2] == (5.0, 4.0)  # (the build's halved duration kept; RECHECK4: 5 at 1-4)
    assert models.earthshatter_1_0(6, 6.0, 14)[0] == 8.0  # (RECHECK4: the 1.0 data, 8 at 13-16)
    assert models.earthshatter_1_0(7, 6.0, 20)[:2] == (7, 6.0)  # (data no longer 0.5's: as given)


def test_955_earthshatter_under_0_5(rules05):
    assert models.earthshatter_1_0(6, 6.0, 20)[:2] == (6, 6.0)


def test_955_earthshatter_speed_and_added_time(rules10):
    sk = Skill(name="Earthshatter", attack=True, speed_mult=1.0, group=2, attack_speed_multiplier=-20)
    mods, notes = models.added_attack_time_1_0(sk)
    assert {"kind": "SkillData", "skill": "Earthshatter", "key": "attackSpeedMultiplier", "value": 0} in [
        {k: m.get(k) for k in ("kind", "skill", "key", "value")} for m in mods]
    assert any(m.get("name") == "Speed" and m.get("type") == "BASE" and m.get("value") == pytest.approx(0.1)
               for m in mods)


# ---- 1.0.0 line 917: Gas Grenade's Explosion / Gas Cloud damage ----
@pytest.mark.parametrize("set_label, ratio", [("Poison Cloud", 779 / 612), ("Explosion", 735 / 612)])
def test_917_gas_grenade_damage(rules10, set_label, ratio):
    mods, notes = models.gem_damage_1_0(Skill(name="Gas Grenade", group=3, stat_set=set_label))
    assert mods[0]["value"] == pytest.approx(100 * (ratio - 1), abs=0.01) and "1.0.0 line 917" in notes[0]["basis"]


def test_917_gas_grenade_impact_unchanged(rules10):
    assert models.gem_damage_1_0(Skill(name="Gas Grenade", group=3, stat_set="Impact")) == ([], [])


# ---- 1.0.0 line 1052: Arctic Armour's burst no longer per Stage, 164-246 at 20 ----
def _arctic(stats_extra=None):
    from builder.search import bosses
    stats = {"_boss": bosses.DEFAULT}
    return models.arctic_armour_model(stats, 0.25, {})


def test_1052_arctic_armour_burst_1_0(rules10):
    mods, notes = _arctic()
    more = [m for m in mods if m.get("name") == "Damage"]
    if notes and "0 a second" != notes[0]["value"]:
        assert more and more[0]["value"] == pytest.approx(100 * (410 / 253 - 1), abs=0.01)
        assert "line 1052" in notes[0]["basis"] and "stages held" not in notes[0]["basis"]


def test_1052_arctic_armour_under_0_5(rules05):
    mods, notes = _arctic()
    assert not [m for m in mods if m.get("name") == "Damage"]
    assert "1052" not in notes[0]["basis"]


# ---- 1.0.0 lines 915 / 916: what Explosive Shot / Shockburst Shards no longer do ----
def test_915_explosive_shot_cannot_ignite(rules10):
    mods, notes = models.lost_abilities_1_0(Skill(name="Explosive Shot", group=2))
    assert [m["name"] for m in mods] == ["CannotIgnite"] and mods[0]["type"] == "FLAG"
    assert "RE-CHECK at 1.0" in notes[0]["basis"]


@pytest.mark.parametrize("name", ["Galvanic Shards", "Shockburst Shards"])
def test_916_shockburst_shards_cannot_shock_electrocute_or_chain(rules10, name):
    mods, _ = models.lost_abilities_1_0(Skill(name=name, group=2))
    assert {m["name"] for m in mods} == {"CannotShock", "CannotElectrocute", "CannotChain"}
    assert all(m["skill"] == name for m in mods)


def test_915_916_under_0_5(rules05):
    assert models.lost_abilities_1_0(Skill(name="Explosive Shot", group=2)) == ([], [])


# ---- 1.0.0 line 1046: Repulsion 8-9 s ----
def test_1046_repulsion_duration(rules10):
    assert models.curse_duration_1_0("Repulsion", 7.4, 7.4) == pytest.approx(9.0)
    assert models.curse_fallback("Repulsion") == 9.0


def test_1046_repulsion_under_0_5(rules05):
    assert models.curse_duration_1_0("Repulsion", 7.4, 7.4) == pytest.approx(7.4)


# ---- 1.0.0 line 970: Essence Drain's DoT by gem level ----
# (RECHECK3B: the 1.0 export's ratio at every level; 20 / 30 as the notes, 3 within 0.2% of their rounded 16.5 / 19.3)
@pytest.mark.parametrize("level, ratio", [(20, 454.8 / 443.5), (30, 2368.1 / 1955.8), (3, 0.8568), (1, 0.8471),
                                          (25, 1.1081), (40, 1.4949)])
def test_970_essence_drain_dot(rules10, level, ratio):
    mods, notes = models.gem_damage_1_0(Skill(name="Essence Drain", group=2, stat_set="Damage over Time",
                                              gem_level=level))
    assert mods[0]["value"] == pytest.approx(100 * (ratio - 1), abs=0.01) and "line 970" in notes[0]["basis"]


def test_970_essence_drain_projectile_unchanged(rules10):
    assert models.gem_damage_1_0(Skill(name="Essence Drain", group=2, stat_set="Projectile", gem_level=20)) == ([], [])


# ---- RECHECK3B: Arctic Armour's 1.0 burst ratio by gem level (the 1.0 export, not level 20's at every level) ----
def _arctic_bursting(monkeypatch, gem_level):
    from builder.search import boss_hits, bosses
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: 2.0)
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 0.5)
    monkeypatch.setattr(boss_hits, "block_share", lambda stats: 0.0)
    monkeypatch.setattr(models, "boss_melee_share", lambda boss, gain=True: (1.0, "a test share"))
    return models.arctic_armour_model({"_boss": "x"}, 0.25, {}, gem_level=gem_level)


@pytest.mark.parametrize("gem_level, ratio", [(1, 1.0), (5, 1.2314), (10, 1.3623), (13, 1.4322), (20, 1.6172),
                                              (None, 1.6172), (40, 2.5734), (45, 2.5734)])
def test_1052_arctic_armour_burst_by_gem_level(rules10, monkeypatch, gem_level, ratio):
    mods, notes = _arctic_bursting(monkeypatch, gem_level)
    more = [m for m in mods if m.get("name") == "Damage"]
    assert len(more) == 1 and more[0]["value"] == pytest.approx(100 * (ratio - 1), abs=0.01)
    assert f"x{ratio:.3f}" in notes[0]["basis"]


def test_1052_arctic_armour_level_20_matches_the_note():
    # the export's level-20 ratio against the patch note's 164-246 vs 101-152 (within 0.3%)
    assert models.arctic_burst_1_0(20) == pytest.approx(410 / 253, rel=3e-3)


def test_1052_arctic_armour_by_level_under_0_5(rules05, monkeypatch):
    mods, notes = _arctic_bursting(monkeypatch, 5)
    assert not [m for m in mods if m.get("name") == "Damage"] and "1052" not in notes[0]["basis"]


def test_overlay_stands_down(rules10, monkeypatch):
    """(FIXUP11) Over the approved 1.0 overlay (models.pob_data_05 False) the by-level corrections above stand down:
    PoB's data already holds the 1.0 numbers, so applying them again would count them twice."""
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.gem_damage_1_0(Skill(name="Essence Drain", group=2, stat_set="Damage over Time", gem_level=20)) == ([], [])
    mods, _ = _arctic_bursting(monkeypatch, 20)
    assert not [m for m in mods if m.get("name") == "Damage"]
