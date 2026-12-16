"""MECHR1 (16 Dec 2026): 1.0 mechanics nothing read before (builder/search/mechr1.py). Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.search import mechr1
from builder.search.models import Skill

BOW_LINE = ["Bow Rain Skills fire 50% increased number of Projectiles"]


def test_bow_rain_increased_projectiles_on_a_bow_rain_main_skill():
    roa = Skill("Rain of Arrows", 1, attack=True)
    mods, notes = mechr1.bow_rain_projectiles(BOW_LINE, roa, {"Attack", "Rain", "Bow", "ProjectileNumber"})
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("ProjectileCount", "MORE", 50)]
    assert notes[0]["value"] == "x1.5"
    # two lines add (increased stats sum); reduced subtracts
    mods = mechr1.bow_rain_projectiles(BOW_LINE * 2 + ["Bow Rain Skills fire 20% reduced number of Projectiles"],
                                       roa, {"Rain", "Bow"})[0]
    assert mods[0]["value"] == pytest.approx(80)


def test_bow_rain_line_skips_other_main_skills_and_the_crossbow_line():
    # a crossbow Rain skill (no Bow type) and a bow non-Rain skill get a 0 note
    for types in ({"Rain", "CrossbowSkill"}, {"Bow", "Projectile"}):
        mods, notes = mechr1.bow_rain_projectiles(BOW_LINE, Skill("X", 1, attack=True), types)
        assert mods == [] and notes[0]["value"] == 0
    # the crossbows' "additional Projectile" line is r10_mechb3's, not this reader's
    assert mechr1.bow_rain_projectiles(["Rain Skills fire an additional Projectile"], Skill("Rain of Arrows", 1),
                                       {"Rain", "Bow"}) == ([], [])


def test_bow_rain_is_off_under_the_0_5_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mechr1.bow_rain_projectiles(BOW_LINE, Skill("Rain of Arrows", 1), {"Rain", "Bow"}) == ([], [])


def _sk(name, group, **kw):
    return Skill(name, group, **kw)


def test_totem_kind_lines_raise_only_their_kind_of_totem():
    skills = [_sk("Shockwave Totem", 1, totem_limit=1), _sk("Shockwave Slam", 1),
              _sk("Fireball", 2, spell=True), _sk("Spell Totem", 2, totem_limit=1), _sk("Ancestral Warrior Totem", 3)]
    lines = [{"source": "item:Weapon 1", "text": "+1 to maximum number of Summoned Totems which use Melee Attacks"},
             {"source": "item:Weapon 2", "text": "+1 to maximum number of Summoned Totems which cast Spells"}]
    mods, notes = mechr1.totem_kind_limits(lines, skills)
    got = sorted((m["name"], m["type"], m["value"], m["skill"]) for m in mods)
    assert got == sorted([("ActiveTotemLimit", "BASE", 1.0, n)
                          for n in ("Shockwave Totem", "Shockwave Slam", "Fireball", "Spell Totem")])
    assert all(n["value"] == "+1" for n in notes)


def test_tree_melee_totem_line_is_left_to_the_ledger_and_no_totem_gives_a_zero_note():
    tree = [{"source": "passive:Ancestral Artifice", "text": "+1 to maximum number of Summoned Totems which use Melee Attacks"}]
    assert mechr1.totem_kind_limits(tree, [_sk("Shockwave Totem", 1, totem_limit=1)]) == ([], [])
    mods, notes = mechr1.totem_kind_limits(
        [{"source": "item:Weapon 1", "text": "+2 to maximum number of Summoned Totems which use Attacks"}],
        [_sk("Fireball", 1, spell=True), _sk("Ancestral Warrior Totem", 2)])
    assert mods == [] and notes[0]["value"] == 0
    # ballistae count as totems which use Attacks
    mods, _ = mechr1.totem_kind_limits(
        [{"source": "item:Weapon 1", "text": "+2 to maximum number of Summoned Totems which use Attacks"}],
        [_sk("Artillery Ballista", 1, totem_limit=2)])
    assert [(m["skill"], m["value"]) for m in mods] == [("Artillery Ballista", 2.0)]


def test_surpassing_rearm_adds_the_part_past_pobs_100_cap():
    trap = Skill("Explosive Trap", 1)
    mods, notes = mechr1.surpassing_rearm(trap, 120.0)  # Lead Trap's 100% + a 20% Ulaman's prefix
    assert [(m["name"], m["type"], m["skill"]) for m in mods] == [("DPS", "MORE", "Explosive Trap")]
    assert mods[0]["value"] == pytest.approx(10.0)  # 2.2 go-offs vs PoB's 2.0
    assert notes[0]["value"] == "x1.100"
    assert mechr1.surpassing_rearm(trap, 100.0) == ([], [])  # PoB's x2 is right at 100
    assert mechr1.surpassing_rearm(trap, None) == ([], [])


def test_surpassing_rearm_is_off_under_the_0_5_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mechr1.surpassing_rearm(Skill("Explosive Trap", 1), 150.0) == ([], [])


def test_fissure_branch_an_additional_time_adds_a_branch_per_fissure():
    from builder.search import models

    vf = Skill("Volcanic Fissure", 1, attack=True, melee=True)
    level = {models.FISSURE_BASE_STAT: 1, "number_of_branching_fissures": 2}
    sets = [{"label": "Volcanic Fissure", "DPS": 100.0, "TotalDPS": 100.0, "AverageDamage": 100.0}]
    # a boss at melee range (1 m radius at 2 m): every branch reaches it (test_mechb113's setting): 1 + 2 + 1 = x4
    mods, _ = models.fissure_count_model(vf, "Volcanic Fissure", sets, level, {}, ["Fissures Branch an additional time"], 1.0)
    assert mods[0]["value"] == pytest.approx(300.0, abs=0.01)
    # the tree's 12% + 30% Surpassing smalls / notable: + 0.42 branches
    mods, _ = models.fissure_count_model(vf, "Volcanic Fissure", sets, level, {}, [
        "12% Surpassing Chance for Fissures to Branch an additional time",
        "30% Surpassing Chance for Fissures to Branch an additional time"], 1.0)
    assert mods[0]["value"] == pytest.approx(242.0, abs=0.01)
    assert models.fissure_branch_extra(["Fissures Branch an additional time", "Fissures branch"]) == 1.0


def test_fissure_branch_lines_are_off_under_the_0_5_rules(monkeypatch):
    from builder.search import models

    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.fissure_branch_extra(["Fissures Branch an additional time"]) == 0.0


def _impale_row(**extra):
    row = {"LedgerImpaleChance": 100, "LedgerImpaleChanceCrit": 100, "LedgerImpaleEffect": 1.0, "LedgerImpaleCount": 1,
           "LedgerImpaleExtract": 1.0, "AverageHit": 1000.0, "TotalDPS": 2000.0, "CritChance": 0,
           "PhysicalHitAverage": 600.0, "PhysicalCritAverage": 600.0,  # after the boss's armour (pre-mitigation 800)
           "PhysicalStoredHitAvg": 800.0, "PhysicalStoredCritAvg": 800.0}
    return {**row, **extra}


def test_electrified_impales_store_pre_mitigation_physical_taken_as_lightning_with_the_explosion():
    from builder.search import models

    plain = models.impale_parts(_impale_row())["magnitude"]
    assert plain == pytest.approx(0.3 * 600)
    # all Electrified, the boss at 50% Lightning resistance after penetration: 0.3 x 800 x 0.5 x 1.4
    elec = models.impale_parts(_impale_row(LedgerImpaleElectrified=1, LedgerImpaleLightningMult=0.5))["magnitude"]
    assert elec == pytest.approx(0.3 * 800 * 0.5 * 1.4)
    # a dual-wield attack with one Electrifying dagger: half and half
    half = models.impale_parts(_impale_row(LedgerImpaleElectrified=0.5, LedgerImpaleLightningMult=0.5))["magnitude"]
    assert half == pytest.approx((plain + elec) / 2)
    # no multiplier published (no Electrified line): plain
    assert models.impale_parts(_impale_row(LedgerImpaleElectrified=1))["magnitude"] == pytest.approx(plain)


def test_electrified_impales_are_off_under_the_0_5_rules(monkeypatch):
    from builder.search import models

    monkeypatch.setenv("POE2_RULES", "0.5")
    row = _impale_row(LedgerImpaleElectrified=1, LedgerImpaleLightningMult=0.5)
    assert models.impale_parts(row)["magnitude"] == pytest.approx(0.3 * 600)


LUNARIS = ["Ambushing Strikes are Lunaris Boosted"]


def test_lunaris_boost_converts_and_builds_freeze_on_the_ambush_share():
    mods, notes = mechr1.lunaris_ambush(LUNARIS, "Viper Strike", True, 0.25, "Shroud")
    got = {(m["name"], m["type"]): m["value"] for m in mods}
    assert got == {("PhysicalDamageConvertToCold", "BASE"): 25.0, ("EnemyFreezeBuildup", "INC"): 25.0}
    assert all(m["skill"] == "Viper Strike" for m in mods)
    # not a Strike, or no Ambush: 0 notes, no mods
    for strike, share in ((False, 0.5), (True, 0.0)):
        mods, notes = mechr1.lunaris_ambush(LUNARIS, "Viper Strike", strike, share)
        assert mods == [] and notes[0]["value"] == 0
    assert mechr1.lunaris_ambush([], "Viper Strike", True, 0.5) == ([], [])


def test_lunaris_ambush_counts_as_a_boost_source_and_is_off_under_0_5(monkeypatch):
    from builder.search import r10_models10

    # the line is no longer in the unread list
    assert not r10_models10.BOOST_UNREAD.match(LUNARIS[0])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mechr1.lunaris_ambush(LUNARIS, "Viper Strike", True, 0.5) == ([], [])


def test_active_blocked_recently_share_from_raised_shield_and_parries(monkeypatch):
    from types import SimpleNamespace

    from builder.search import boss_hits, conditions

    box = {c.var: c for c in conditions.CONDITIONS}["conditionActiveBlockedRecently"]
    assert box.uptime_fn is conditions.active_blocked_recently_share
    monkeypatch.setattr(conditions.bosses, "benefit_skill_time", lambda stats: 2.0)
    monkeypatch.setattr(boss_hits, "shares", lambda stats: (0.2, 0.0))  # 20% red flash: unblockable
    monkeypatch.setattr(boss_hits, "evade_block", lambda stats: (0.0, 0.3))
    # no Blocking skill: 0 (no flat rate)
    assert conditions.active_blocked_recently_share({}) == 0.0
    # Raise Shield up 25% of the fight: each hit actively Blocked with 0.8 x 0.25 = 0.2; two hits in 4 s
    assert conditions.active_blocked_recently_share({"_raised_share": 0.25}) == pytest.approx(1 - 0.8 ** 2)
    # a Parry every 4 s (0.25/s): half of the 2 s hits parried
    plan = SimpleNamespace(parries=0.25)
    assert conditions.active_blocked_recently_share({"_parry_plan": plan}) == pytest.approx(1 - 0.5 ** 2)
    both = conditions.active_blocked_recently_share({"_raised_share": 0.25, "_parry_plan": plan})
    assert both == pytest.approx(1 - (0.8 * 0.5) ** 2)


def test_overgrown_totem_block_lines_are_not_the_players(monkeypatch):
    """AUDIT97 A67-328: Tawhoa's Overgrowth's 'Fissures Branch an additional time' sits under 'Skills used by Overgrown
    Totems have:' and must not reach the player's fissures; the quarterstaff's own line still does."""
    from builder.search import models

    lines = [{"source": "passive:Tawhoa's Overgrowth", "text": "Your Melee Totems can be Overgrown"},
             {"source": "passive:Tawhoa's Overgrowth", "text": ""},
             {"source": "passive:Tawhoa's Overgrowth", "text": "Skills used by Overgrown Totems have:"},
             {"source": "passive:Tawhoa's Overgrowth", "text": "Fissures Branch an additional time"},
             {"source": "passive:Tawhoa's Overgrowth", "text": "Strikes deal Splash Damage"},
             {"source": "passive:Ruination", "text": "30% Surpassing Chance for Fissures to Branch an additional time"}]
    texts = mechr1.outside_overgrown(lines)
    assert "Fissures Branch an additional time" not in texts and "Strikes deal Splash Damage" not in texts
    assert "Your Melee Totems can be Overgrown" in texts
    assert models.fissure_branch_extra(texts) == pytest.approx(0.3)
    weapon = lines + [{"source": "item:Weapon 1", "text": "Fissures Branch an additional time"}]
    assert models.fissure_branch_extra(mechr1.outside_overgrown(weapon)) == pytest.approx(1.3)


def test_wind_blade_dps_slow_and_fast_hits():
    from builder.search import mechr1
    # one hit every 2.5 s: each hit's 1 blade goes off alone, 0.2 x 1000 a hit at 0.4 hits/s
    assert abs(mechr1.wind_blade_dps(0.4, 1, 1000) - 80.0) < 1e-9
    # 4 hits/s, 1 blade a hit: 10 blades in 2.5 s, +2 s delay: 10 x 200 / 4.5
    assert abs(mechr1.wind_blade_dps(4.0, 1, 1000) - 2000 / 4.5) < 1e-9
    assert mechr1.wind_blade_dps(4.0, 0, 1000) == 0.0


def test_wind_blade_model_more_and_unique_line(monkeypatch):
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    row = {"TotalDPS": 4000.0, "AverageHit": 1000.0, "CritChance": 0.0, "PhysicalHitAverage": 1000.0,
           "PhysicalCritAverage": 2000.0}
    mods, notes = mechr1.wind_blade_model("Ice Strike", True, 1, [], row)
    assert mods and abs(mods[0]["value"] - 100 * (2000 / 4.5) / 4000) < 1e-3
    mods2, notes2 = mechr1.wind_blade_model(
        "Ice Strike", True, 1, ["Hits which inflict Wind Blades on Unique targets inflict +1 Wind Blade"], row)
    assert abs(mods2[0]["value"] - 100 * (2000 / (10 / 8 + 2)) / 4000) < 1e-3 and "+1" in notes2[0]["basis"]
    assert mechr1.wind_blade_model("Spark", False, 1, [], row) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert mechr1.wind_blade_model("Ice Strike", True, 1, [], row) == ([], [])
