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
    monkeypatch.setattr(conditions.bosses, "benefit_skill_time", lambda stats, stand=True: 2.0)
    monkeypatch.setattr(boss_hits, "shares", lambda stats: (0.2, 0.0))  # 20% red flash: unblockable
    monkeypatch.setattr(boss_hits, "evade_block", lambda stats: (0.0, 0.3))
    # no Blocking skill: 0 (no flat rate)
    assert conditions.active_blocked_recently_share({}) == 0.0
    # Raise Shield up 25% of the fight: each hit actively Blocked with 0.8 x 0.25 = 0.2; two hits in 4 s
    assert conditions.active_blocked_recently_share({"_raised_share": 0.25}) == pytest.approx(1 - 0.8 ** 2)
    # (U483: with the shield up nothing is Evaded, so Evasion takes nothing off)
    monkeypatch.setattr(boss_hits, "evade_block", lambda stats: (0.6, 0.3))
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


def test_ambush_blood_reads_split_dagger_line_mastery_and_corrupting():
    from builder.search import mechr1
    texts = ["Ambushing Hits with this Weapon inflict Corrupted Blood on", "Hit equal to 30% of Damage dealt",
             "Ambushing Hits inflict Corrupted Blood equal to 30% of Damage", "Ambushing Hits are Corrupting"]
    assert mechr1.ambush_blood_pct(texts) == 160.0
    assert mechr1.ambush_blood_pct(["30% increased Damage with Ambushing Skills"]) == 0.0


def test_ambush_corrupted_blood_adds_the_pools_marginal(monkeypatch):
    from builder import rules10
    from builder.search import bosses, mechr1, models
    from builder.search import conditions as conditions_mod
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(conditions_mod, "boss_pool", lambda name, reading=None: 1_000_000.0)
    monkeypatch.setattr(bosses, "life_share_of_pool", lambda name=None: 1.0)
    stats = {"TotalDPS": 10_000.0, "Speed": 2.0, "FullDPS": 10_000.0, "Life": 1000}
    hit = {"rate": 0.25, "each": 1.6, "how": "test"}
    mods, notes = mechr1.ambush_corrupted_blood(["Ambushing Hits inflict Corrupted Blood equal to 30% of Damage"],
                                                stats, hit, "Twister")
    inflict = 0.30 * 5000 * 1.6 * 0.25
    assert notes[0]["cb_inflict"] == inflict
    want = models.corrupted_blood_extra(inflict, 10_000.0 - 2000.0, 1_000_000.0, 0.0)[0]  # (MECHR22: less its own hits)
    assert mods and mods[0]["kind"] == "Derived" and abs(mods[0]["value"] - round(want * 100)) <= 1
    # the marginal beside another source is less than alone (the pool is shared)
    mods2, _ = mechr1.ambush_corrupted_blood(["Ambushing Hits inflict Corrupted Blood equal to 30% of Damage"],
                                             stats, hit, "Twister", other_inflict=5000.0)  # (MECHR22: under its 8,000 drain)
    assert notes and mods2
    # no Stealth source: 0 with a note
    none_mods, none_notes = mechr1.ambush_corrupted_blood(
        ["Ambushing Hits are Corrupting"], stats, {}, "Twister")
    assert none_mods == [] and none_notes[0]["value"] == 0


def test_surprise_on_break_lucky_first_hit(monkeypatch):
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    stats = {"TotalDPS": 2000.0, "AverageHit": 1000.0, "CritChance": 20.0, "CritMultiplier": 3.0, "Speed": 2.0}
    mods, notes = mechr1.surprise_on_break(["Surprise enemies in your Presence when you break Stealth"], stats,
                                           {"rate": 0.2, "each": 1.5, "how": "t"}, "Viper Strike")
    gain = (0.36 - 0.20) * 2 / (1 + 0.2 * 2)
    assert abs(mods[0]["value"] - 100 * 0.2 * 1000 * 1.5 * gain / 2000) < 1e-3
    assert mechr1.surprise_on_break([], stats, {"rate": 0.2}, "Viper Strike") == ([], [])


def test_tailwind_model_counts_stealth_entries(monkeypatch):
    from builder.search import boss_hits, bosses, models
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 0.5)
    monkeypatch.setattr(boss_hits, "block_share", lambda stats, evaded_first=True: 0.0)
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: 2.0)
    # 1 Tailwind an entry at 0.5 entries/s, hits landing 0.25/s: climb 2 a gap, mean 1 stack
    mods, notes = models.tailwind_model([], {}, None, 1.0, None, stealth=(0.5, "t"))
    assert abs(notes[0]["value"] - 1.0) < 1e-9 and mods[0]["value"] == 1.0
    assert models.tailwind_model([], {}, None, 1.0, None) == ([], [])


def test_stealth_inputs_read_darkness_and_tailwind_on_entering():
    from builder.preview import stealth

    class Fake:
        def call(self, name, **kw):
            assert name == "sourceLines"
            return {"lines": [{"source": "item:Body Armour", "text": "Gain 12 Darkness when you enter Stealth"},
                              {"source": "item:Body Armour", "text": "Gain 1 Tailwind when you enter Stealth"}]}
    out = stealth.ambush_inputs(Fake())
    assert out["enter"] == 12 and out["tailwind"] == 1 and "+12 Darkness" in out["how"]


def test_pob_per_impale_on_enemy_lines_read_the_models_stack_not_pobs_flat_5(monkeypatch):
    from builder import rules10
    from builder.search import r10_models10
    monkeypatch.setattr(rules10, "on", lambda: True)
    line = "Adds 2 to 4 Physical Damage for each Impale on Enemy"
    mods, how = r10_models10.impale_stack_mods([line], 0.0, 0.0)  # no Impale inflow: 0 on the boss
    assert len(mods) == 1 and mods[0]["name"] == "Multiplier:ImpaleStacks" and mods[0]["type"] == "OVERRIDE"
    assert mods[0]["value"] == 0 and mods[0].get("enemy") and "flat 5" in how
    mods, _ = r10_models10.impale_stack_mods([line], 1.0, 4.0)  # inflow / Extractions = 0.25
    assert abs(mods[0]["value"] - 0.25) < 1e-9
    mods, _ = r10_models10.impale_stack_mods([line, "1% increased Magnitude of Poison you inflict per Impale on target"],
                                             3.0, 2.0)  # inflow above the Extractions: the 1.0 limit, 20
    assert mods[0]["value"] == 20 and any(m["name"] == "AilmentMagnitude" for m in mods)
    assert r10_models10.impale_stack_mods(["10% increased Damage"], 1.0, 1.0) == ([], "")


def test_blood_soaked_raises_the_readied_share_of_a_consumer(monkeypatch):
    from builder import rules10
    from builder.search import mechr1, r10_models10
    monkeypatch.setattr(rules10, "on", lambda: True)
    # always Blood-Soaked: every Perforate use counts as from Ready Stance
    assert mechr1.blood_soaked_share(["You are Blood-Soaked"], "Perforate", 0.2)[0] == 1.0
    # Blood Harvest 25% of the fight: 0.2 + 0.8 x 0.25
    assert abs(mechr1.blood_soaked_share([], "Perforate", 0.2, 0.25)[0] - 0.4) < 1e-9
    # one after each Readied use, taken by the next use (MECHR2: a Readied one too, which turns Blood and raises no
    # Readied share): r + (1 - r) r; the chained row 1
    r, chained, how = mechr1.blood_soaked_share(["Gain Blood-Soaked after using a Skill from Ready Stance"], "Cyclone", 0.3)
    assert abs(r - 0.51) < 1e-9 and chained == 1.0 and "Blood Stance" in how
    # not a consumer, or no source: unchanged
    assert mechr1.blood_soaked_share(["You are Blood-Soaked"], "Rain of Arrows", 0.2) == (0.2, 0.2, "")
    assert mechr1.blood_soaked_share([], "Perforate", 0.2) == (0.2, 0.2, "")
    # it carries into the Readied lines: 15% Recently at the raised share
    lines = ["15% increased Damage if you have used a skill from Ready Stance Recently"]
    plain, _ = r10_models10.readied_mods(lines, "Perforate", 0.0, 0.0, "x")
    soaked, _ = r10_models10.readied_mods(lines, "Perforate", 1.0, 1.0, "x")
    assert plain == [] and soaked and soaked[0]["scale"] == 15.0


def test_stance_shares_split_readied_uses_by_stance():
    from builder.search import mechr1
    sh = mechr1.stance_shares(0.6, 2.0, blood=0.4, sand=0.2)  # blood 0.2 of uses, sand 0.1
    assert abs(sh["plain"] - 0.4) < 1e-9 and abs(sh["blood"] - 0.2) < 1e-9 and abs(sh["sand"] - 0.1) < 1e-9
    assert abs(sh["ready"] - 0.3) < 1e-9
    capped = mechr1.stance_shares(0.2, 1.0, blood=1.0, sand=1.0)  # entries can't pass the Readied share
    assert capped["blood"] == 0.2 and capped["sand"] == 0.0 and capped["ready"] == 0.0
    soaked = mechr1.stance_shares(1.0, 1.0, 0.0, 0.0, soaked=0.5)  # Blood-Soaked's added share counts as Blood
    assert soaked["blood"] == 0.5 and soaked["ready"] == 0.5


def test_stance_variant_model_weights_the_sets(monkeypatch):
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    sets = [{"label": "Strike", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Shockwave", "TotalDPS": 50.0, "Speed": 1.0},
            {"label": "Blood Wave", "TotalDPS": 80.0, "Speed": 1.0}, {"label": "Sand Disk", "TotalDPS": 30.0, "Speed": 1.0}]
    shares = {"plain": 0.5, "ready": 0.25, "blood": 0.25, "sand": 0.0}
    mods, notes = mechr1.stance_variant_model("Sword Slash", "Strike", sets, shares)
    # per use: plain 100, ready 150, blood 180; all 1 s: 0.5x100 + 0.25x150 + 0.25x180 = 132.5
    assert abs(mods[0]["value"] - 32.5) < 1e-3 and "x1.325" in notes[0]["value"]
    # a search that scored the Blood Wave set alone (80): the average against it
    mods2, _ = mechr1.stance_variant_model("Sword Slash", "Blood Wave", sets, shares)
    assert abs(mods2[0]["value"] - 100 * (132.5 / 80 - 1)) < 1e-2
    # Perforate from Ready Stance performs the Drill (a slower use: its own time)
    psets = [{"label": "Strikes", "TotalDPS": 100.0, "Speed": 2.0}, {"label": "Drill", "TotalDPS": 120.0, "Speed": 1.0}]
    pm, _ = mechr1.stance_variant_model("Perforate", "Strikes", psets, {"plain": 0.5, "ready": 0.5})
    # damage 0.5x50 + 0.5x120 = 85 over 0.5x0.5 + 0.5x1 = 0.75 s: 113.3 vs 100
    assert abs(pm[0]["value"] - 100 * (85 / 0.75 / 100 - 1)) < 1e-2
    # no stance use: nothing changes; not a stance skill: nothing
    assert mechr1.stance_variant_model("Sword Slash", "Strike", sets, {"plain": 1.0}) == ([], [])
    assert mechr1.stance_variant_model("Spark", "Spark", sets, shares) == ([], [])


def test_cyclone_window_limits_the_enhanced_time():
    from builder.search import mechr1
    # one Blood Stance entry every 20 s: 6 s of 20 enhanced
    sh = mechr1.channel_shares(6.0, blood=0.05, sand=0.0)
    assert abs(sh["blood"] - 0.3) < 1e-9 and abs(sh["plain"] - 0.7) < 1e-9
    # entries every 4 s: the window covers all of it; Sand gets what's left
    sh2 = mechr1.channel_shares(6.0, blood=0.25, sand=0.25)
    assert sh2["blood"] == 1.0 and sh2["sand"] == 0.0
    assert mechr1.CHANNEL_WINDOW["Cyclone"] == 6.0 and "Worldcutter" not in mechr1.CHANNEL_WINDOW


def test_stance_variant_model_by_time_and_with_ailments(monkeypatch):
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    # Cyclone by time: 30% of the channel Blood-Enhanced (150 DPS) vs plain 100: 115
    sets = [{"label": "Cyclone", "TotalDPS": 100.0, "Speed": 5.0},
            {"label": "Blood-Enhanced", "TotalDPS": 150.0, "Speed": 5.0}]
    mods, _ = mechr1.stance_variant_model("Cyclone", "Cyclone", sets, {"plain": 0.7, "blood": 0.3}, by_time=True)
    # (A67-345) an enhanced second: the spin + one blood wave every 0.62 s (30 a wave): 148.4 DPS
    assert abs(mods[0]["value"] - 100 * ((0.7 * 100 + 0.3 * (100 + 30 / 0.62)) / 100 - 1)) < 1e-3
    # the search scored Blood-Enhanced on all of it: cut down to 115 / 150
    mods2, _ = mechr1.stance_variant_model("Cyclone", "Blood-Enhanced", sets, {"plain": 0.7, "blood": 0.3}, by_time=True)
    assert abs(mods2[0]["value"] - 100 * ((0.7 * 100 + 0.3 * (100 + 30 / 0.62)) / 150 - 1)) < 1e-3
    # Perforate's Drill: fewer hits, more Bleeding: hit MORE down, the Bleed rise by its own line (U500: AilmentEffect; a Damage MORE
    # with the Dot flag never reached it; what PoB makes of the lines: test_fix5_stances)
    psets = [{"label": "Strikes", "TotalDPS": 100.0, "BleedDPS": 10.0, "Speed": 1.0},
             {"label": "Drill", "TotalDPS": 40.0, "BleedDPS": 110.0, "Speed": 1.0}]
    pm, notes = mechr1.stance_variant_model("Perforate", "Strikes", psets, {"plain": 0.5, "ready": 0.5})
    assert pm[0]["name"] == "DPS" and abs(pm[0]["value"] - (-30.0)) < 1e-3  # hits 70 vs 100
    assert pm[1]["name"] == "AilmentEffect" and pm[1]["keywordFlags"] == ["Bleed"] and abs(pm[1]["value"] - 100 * (6 / 0.7 - 1)) < 1e-2  # 60 vs 10, over the DPS MORE's x0.7 already on it (A67-344)
    assert "x1.182" in notes[0]["value"]  # total 130 vs 110
    # a FALL in ailments: its own MORE down, the hits untouched by it (POE2T30106: no fold into the hit MORE)
    psets2 = [{"label": "Strikes", "TotalDPS": 100.0, "BleedDPS": 50.0, "Speed": 1.0},
              {"label": "Drill", "TotalDPS": 120.0, "BleedDPS": 0.0, "Speed": 1.0}]
    pm2, _ = mechr1.stance_variant_model("Perforate", "Strikes", psets2, {"plain": 0.5, "ready": 0.5})
    assert len(pm2) == 2 and abs(pm2[0]["value"] - 10.0) < 1e-3  # hits 110 vs 100
    assert pm2[1]["keywordFlags"] == ["Bleed"] and abs(pm2[1]["value"] - 100 * (0.5 / 1.1 - 1)) < 1e-3  # Bleed 25 vs 50, over the DPS MORE's x1.1 (A67-344)
    # no ailment on the scored set: the variants' as an added input
    psets3 = [{"label": "Strikes", "TotalDPS": 100.0, "Speed": 1.0},
              {"label": "Drill", "TotalDPS": 100.0, "BleedDPS": 40.0, "Speed": 1.0}]
    pm3, _ = mechr1.stance_variant_model("Perforate", "Strikes", psets3, {"plain": 0.5, "ready": 0.5})
    assert len(pm3) == 1 and pm3[0]["kind"] == "Derived" and abs(pm3[0]["value"] - 2000) <= 1


def test_prowess_enters_blood_and_sand_at_once():
    """(MECHR2, AUDIT97 A67-341) Gladiator's Prowess's Frenzy uses enter Blood AND Sand Stance (one 'both' use); its uses
    without a charge stay plain Ready, not Sand (the overcount)."""
    from builder.search import mechr1, r10_models10
    # Prowess 1 use/s, 0.25 of them with a Frenzy Charge; the main 1 use/s, all Readied (r = 1)
    st = {"Gladiator's Prowess": (1.0, 0.25, "x")}
    sand, blood, _ = r10_models10.stance_entries(st)
    both = mechr1.both_entries(st)
    assert (sand, blood, both) == (0.25, 0.25, 0.25)
    sh = mechr1.stance_shares(1.0, 1.0, blood, sand, both=both)
    assert sh["both"] == 0.25 and sh["blood"] == 0.0 and sh["sand"] == 0.0 and abs(sh["ready"] - 0.75) < 1e-9
    # before the fix (both=0): blood 0.25 and the rest of r (0.75) as Sand
    old = mechr1.stance_shares(1.0, 1.0, blood, sand)
    assert old["sand"] == 0.25 and old["blood"] == 0.25 and old["ready"] == 0.5
    # beside Bloodied Blade (Blood only) and Sand Scour (Sand only)
    st2 = {**st, "Bloodied Blade": (1.0, 0.1, "x"), "Sand Scour": (1.0, 0.2, "x")}
    sand2, blood2, _ = r10_models10.stance_entries(st2)
    sh2 = mechr1.stance_shares(1.0, 2.0, blood2, sand2, both=mechr1.both_entries(st2))
    assert abs(sh2["both"] - 0.125) < 1e-9 and abs(sh2["blood"] - 0.05) < 1e-9 and abs(sh2["sand"] - 0.1) < 1e-9
    # the Cyclone channel: a 6 s window per entry
    ch = mechr1.channel_shares(6.0, blood=0.05, sand=0.05, both=0.05)
    assert abs(ch["both"] - 0.3) < 1e-9 and ch["blood"] == 0.0 and ch["sand"] == 0.0 and abs(ch["plain"] - 0.7) < 1e-9


def test_both_stance_use_gets_both_payoffs(monkeypatch):
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    sets = [{"label": "Strike", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Shockwave", "TotalDPS": 50.0, "Speed": 1.0},
            {"label": "Blood Wave", "TotalDPS": 80.0, "Speed": 1.0}, {"label": "Sand Disk", "TotalDPS": 30.0, "Speed": 1.0}]
    mods, _ = mechr1.stance_variant_model("Sword Slash", "Strike", sets, {"plain": 0.5, "both": 0.5})
    assert abs(mods[0]["value"] - 100 * ((0.5 * 100 + 0.5 * 210) / 100 - 1)) < 1e-6  # Strike + Blood Wave + Sand Disk
    # Cyclone: Blood-Enhanced + (Sand-Enhanced - plain)
    csets = [{"label": "Cyclone", "TotalDPS": 100.0, "Speed": 5.0},
             {"label": "Blood-Enhanced", "TotalDPS": 150.0, "Speed": 5.0},
             {"label": "Sand-Enhanced", "TotalDPS": 130.0, "Speed": 5.0}]
    cm, notes = mechr1.stance_variant_model("Cyclone", "Cyclone", csets, {"plain": 0.7, "both": 0.3}, by_time=True)
    # the spin + a wave every 0.62 s (30) + a disk every 0.333 s (26)
    assert abs(cm[0]["value"] - 100 * ((0.7 * 100 + 0.3 * (100 + 30 / 0.62 + 26 / 0.333)) / 100 - 1)) < 1e-3
    assert "Cyclone + Blood-Enhanced + Sand-Enhanced" in notes[0]["basis"]
    # Perforate: Drill + Blood Waves + Sand Disks (the Drill once)
    psets = [{"label": "Strikes", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Drill", "TotalDPS": 40.0, "Speed": 1.0},
             {"label": "Blood Waves", "TotalDPS": 30.0, "Speed": 1.0}, {"label": "Sand Disks", "TotalDPS": 20.0, "Speed": 1.0}]
    pm, _ = mechr1.stance_variant_model("Perforate", "Strikes", psets, {"plain": 0.0, "both": 1.0})
    assert abs(pm[0]["value"] - (-10.0)) < 1e-6  # 90 vs 100


def test_ambush_blood_by_hand_and_split_per_source(monkeypatch):
    """(MECHR2, A67-332) parse-3's hand weighting and two-line join, adopted."""
    from builder.search import mechr1
    head, tail = "Ambushing Hits with this Weapon inflict Corrupted Blood on", "Hit equal to 30% of Damage dealt"
    dagger = [{"text": head, "source": "item:Weapon 1"}, {"text": tail, "source": "item:Weapon 1"}]
    glob = [{"text": "Ambushing Hits inflict Corrupted Blood equal to 20% of Damage", "source": "tree:1"}]
    # main hand only: 30 + 20; alternating hands: 15 + 20; hits with the off hand only: 0 + 20
    assert mechr1.ambush_blood_parts(dagger + glob, {"MainHandHitChance": 100.0})[0] == 50.0
    both = {"MainHandHitChance": 100.0, "OffHandHitChance": 100.0, "DualWieldDoubleHits": False}
    assert mechr1.ambush_blood_parts(dagger + glob, both)[0] == 35.0
    # both hands at once (A67-353): the dagger line rides half of each use's damage: 15 + 20
    assert mechr1.ambush_blood_parts(dagger + glob, {**both, "DualWieldDoubleHits": True})[0] == 35.0
    assert mechr1.ambush_blood_parts(dagger + glob, {"OffHandHitChance": 100.0})[0] == 20.0
    # two such daggers, alternating: each its own hand's half (summed, not one line's max)
    off = [{"text": head, "source": "item:Weapon 2"}, {"text": tail, "source": "item:Weapon 2"}]
    assert mechr1.ambush_blood_parts(dagger + off, both)[0] == 30.0
    # the split pair is joined only within one source
    mixed = [{"text": head, "source": "item:Weapon 1"}, {"text": tail, "source": "item:Weapon 2"}]
    assert mechr1.ambush_blood_parts(mixed)[0] == 0.0
    # off hand only: a note, no mod
    from builder import rules10
    monkeypatch.setattr(rules10, "on", lambda: True)
    mods, notes = mechr1.ambush_corrupted_blood([], {"TotalDPS": 1.0, "Speed": 1.0}, {"rate": 1.0}, "Twister",
                                                entries=dagger, hands={"OffHandHitChance": 100.0})
    assert mods == [] and notes[0]["value"] == 0 and "doesn't hit with that weapon" in notes[0]["basis"]


def test_ambush_blood_takes_out_the_installed_ambush_more(monkeypatch):
    """(MECHR2, AUDIT97 404p) PoB's TotalDPS holds the Ambush more the last pass installed: taken back out."""
    from builder import rules10
    from builder.search import bosses, mechr1
    from builder.search import conditions as conditions_mod
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(conditions_mod, "boss_pool", lambda name, reading=None: 1_000_000.0)
    monkeypatch.setattr(bosses, "life_share_of_pool", lambda name=None: 1.0)
    stats = {"TotalDPS": 10_000.0, "Speed": 2.0, "FullDPS": 10_000.0, "Life": 1000}
    line = ["Ambushing Hits inflict Corrupted Blood equal to 30% of Damage"]
    _, notes = mechr1.ambush_corrupted_blood(line, stats, {"rate": 0.25, "each": 1.6, "more": 0.25, "how": "t"}, "T")
    assert abs(notes[0]["cb_inflict"] - 0.30 * 5000 / 1.25 * 1.6 * 0.25) < 1e-9


def test_ambush_corrupted_blood_line_is_read_once():
    """(MECHR2, A67-332) once parse-3 and mech-r1 merge, ONE reader of the line: one ledger entry matches it, the dagger's
    split pair counts once, and parse-3's removed reader (20576320c) isn't back."""
    import importlib
    import inspect
    import re
    from pathlib import Path

    import yaml

    from builder.preview import stealth
    from builder.search import mechr1
    lines = ["Ambushing Hits with this Weapon inflict Corrupted Blood on Hit equal to 30% of Damage dealt",
             "Ambushing Hits inflict Corrupted Blood equal to 30% of Damage", "Ambushing Hits are Corrupting"]
    root = Path(__file__).resolve().parents[1] / "ledger" / "entries"
    for text in lines:
        hits = []
        for f in sorted(root.glob("*.yaml")):
            for e in yaml.safe_load(f.read_text(encoding="utf-8")) or []:
                pat = isinstance(e, dict) and e.get("match")
                # (gem_stat entries match a gem's stats, not item / tree lines)
                if pat and pat != "^$" and e.get("kind") != "gem_stat" and re.search(pat, text, re.I):
                    hits.append(e["id"])
        assert hits == [mechr1.AMBUSH_BLOOD_ENTRY], (text, hits)
    split = ["Ambushing Hits with this Weapon inflict Corrupted Blood on", "Hit equal to 30% of Damage dealt"]
    assert mechr1.ambush_blood_pct(split) == 30.0
    try:
        p4 = importlib.import_module("builder.search.parse4_lines")
    except ImportError:
        p4 = None
    assert p4 is None or not any(hasattr(p4, n) for n in ("AMBUSH_CB", "ambush_cb_model", "has_cb"))
    assert "ambush_cb_model" not in inspect.getsource(stealth)


def test_blood_soaked_after_ready_not_counted_under_blood_harvest(monkeypatch):
    """(MECHR2, AUDIT97 NIT A67-335) the after-Ready soak adds r x (1 - h), not r, beside Blood Harvest."""
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    line = ["Gain Blood-Soaked after using a Skill from Ready Stance"]
    r, _, how = mechr1.blood_soaked_share(line, "Perforate", 0.2, 0.5)
    # a use finds a soak at pb = 0.5 + 0.5 x 0.2 = 0.6 (not r: A67-335), so r' = 0.2 + 0.8 x 0.6 = 0.68
    assert abs(r - 0.68) < 1e-9 and "10% outside Blood Harvest" in how
    assert abs(mechr1.blood_soaked_share(line, "Perforate", 0.2)[0] - 0.36) < 1e-9  # no Blood Harvest: 0.2 + 0.8 x 0.2


def test_sand_ingrained_and_the_coats_over_the_stance_kinds(monkeypatch):
    """(MECHR2) Sand-Ingrained (KeywordPopups SandIngrained), Blood-Soaked's twin, and both coats as the chance a use
    finds one, over every stance kind (a Readied use takes a coat too)."""
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    always = ["You are Sand-Ingrained"]
    assert mechr1.coat_chances(always, "Cyclone", 0.0)[:2] == (0.0, 1.0)
    assert mechr1.blood_soaked_share(always, "Perforate", 0.2)[0] == 1.0
    # after each Readied use: r u a second over u uses: ps = r
    pb, ps, _ = mechr1.coat_chances(["Gain Sand-Ingrained after using a Skill from Ready Stance"], "Perforate", 0.25, uses=2.0)
    assert pb == 0.0 and abs(ps - 0.25) < 1e-9
    # every 50 Wind Blades: 10 blades a second over 2 uses a second: 0.1 a use
    wind = ["Gain Sand-Ingrained after inflicting a total of 50 Wind Blades"]
    assert abs(mechr1.coat_chances(wind, "Perforate", 0.0, uses=2.0, blades=10.0)[1] - 0.1) < 1e-9
    _, ps0, parts = mechr1.coat_chances(wind, "Perforate", 0.0, uses=2.0)
    assert ps0 == 0.0 and "no Wind Blades source: 0" in parts[0]
    # not a consumer: nothing
    assert mechr1.coat_chances(always, "Rain of Arrows", 0.5) == (0.0, 0.0, [])
    # the kinds: plain / ready -> blood / sand / both; blood -> both at ps; sand -> both at pb
    sh = mechr1.coat_shares({"plain": 0.4, "ready": 0.2, "both": 0.1, "blood": 0.2, "sand": 0.1}, 0.5, 0.5)
    assert abs(sum(sh.values()) - 1.0) < 1e-9
    assert abs(sh["plain"] - 0.1) < 1e-9 and abs(sh["ready"] - 0.05) < 1e-9
    assert abs(sh["both"] - (0.1 + 0.6 * 0.25 + 0.2 * 0.5 + 0.1 * 0.5)) < 1e-9
    assert abs(sh["blood"] - (0.6 * 0.25 + 0.1)) < 1e-9 and abs(sh["sand"] - (0.6 * 0.25 + 0.05)) < 1e-9
    # no coat: unchanged
    base = {"plain": 0.5, "ready": 0.5}
    assert {k: v for k, v in mechr1.coat_shares(base, 0.0, 0.0).items() if v} == base


def test_sand_ingrained_line_has_one_ledger_entry():
    import re
    from pathlib import Path

    import yaml
    root = Path(__file__).resolve().parents[1] / "ledger" / "entries"
    for text in ("You are Sand-Ingrained", "Gain Sand-Ingrained after using a Skill from Ready Stance",
                 "Gain Sand-Ingrained after inflicting a total of 50 Wind Blades"):
        hits = [e["id"] for f in sorted(root.glob("*.yaml")) for e in yaml.safe_load(f.read_text(encoding="utf-8")) or []
                if isinstance(e, dict) and e.get("match") not in (None, "^$") and e.get("kind") != "gem_stat"
                and re.search(e["match"], text, re.I)]
        assert hits == ["model-mechr2-sand-ingrained"], (text, hits)


def test_greentusk_keeps_parried_for_main_hand_hits(monkeypatch):
    """(MECHR2) Greentusk's "Hits do not remove the Parried Debuff while in your Main Hand" raises parried_keep."""
    from builder import rules10
    from builder.search import mechr1, models
    monkeypatch.setattr(rules10, "on", lambda: True)
    line = {"text": "Hits do not remove the Parried Debuff while in your Main Hand", "source": "item:Weapon 1"}
    assert mechr1.greentusk_keep([line], {"MainHandHitChance": 90.0}, 0.15) == 0.99
    alt = {"MainHandHitChance": 90.0, "OffHandHitChance": 90.0, "DualWieldDoubleHits": False}
    assert abs(mechr1.greentusk_keep([line], alt, 0.0) - 0.5) < 1e-9  # the off hand's hits still consume
    assert mechr1.greentusk_keep([{**line, "source": "item:Weapon 2"}], alt, 0.15) == 0.15  # in the off hand: no
    assert mechr1.greentusk_keep([], alt, 0.15) == 0.15

    class Fake:
        def call(self, what, **kw):
            if what == "activeSkills":
                return {"skills": [{"name": "Fangs of Frost", "levelStats": {models.PARRIED_KEEP_STAT: 15}}]}
            if what == "sourceLines":
                return {"lines": [line]}
            return {"MainHandHitChance": 90.0}
    assert models.parried_keep(Fake(), "Fangs of Frost") == 0.99


def test_spectral_volley_stores_one_a_attack(monkeypatch):
    """(MECHR2, GEMR1's find) at 0.75 attacks/s a 3 s volley holds 2.25 Spectral Projectiles, not 5 (one stored a
    attack); at 2 attacks/s still the cap of 5."""
    import pytest

    from builder.search import models
    monkeypatch.setattr(models, "SPECTRAL_STORE", False)  # (R41-15's reading; U608's: tests/test_fix3_spectral.py)
    bow = models.Skill("Lightning Arrow", 1, attack=True, support_stats={models.SPECTRAL_OWN_STAT: -60,
                                                                          models.SPECTRAL_MORE_STAT: 20})
    mods, notes = models.spectral_volley_model(bow, ["Spectral Volley"], {"Speed": 0.75, "TotalDPS": 300.0,
                                                                          "ProjectileCount": 1})
    one = 300.0 / 0.75 / 0.4 * 1.2
    assert mods[0]["value"] == pytest.approx(100 * 2.25 * one / 3.0 / 300.0, abs=0.01)
    assert "2.25 at 0.75 attacks/s" in notes[0]["basis"]
    fast, _ = models.spectral_volley_model(bow, ["Spectral Volley"], {"Speed": 2.0, "TotalDPS": 800.0,
                                                                      "ProjectileCount": 1})
    assert fast[0]["value"] == pytest.approx(100 * 5 * (800.0 / 2.0 / 0.4 * 1.2) / 3.0 / 800.0, abs=0.01)


def test_raw_mod_any_condition():
    """(MECHR2, A67-331 (a)) one mod under ANY of several conditions (the bridge's varList)."""
    from builder.search import models
    m = models.raw_mod("DamageGainAsPhysical", "BASE", 10, any_condition=["UsingSword", "UsingAxe", "UsingDagger"])
    assert m["anyCondition"] == ["UsingSword", "UsingAxe", "UsingDagger"] and "condition" not in m
    assert "anyCondition" not in models.raw_mod("Damage", "MORE", 10)


def test_channel_coats_are_time_shares_of_channel_starts(monkeypatch):
    """(MECHR2, AUDIT98 A67-347) on a channel a coat enhances one start's 6 s window."""
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    after = ["Gain Blood-Soaked after using a Skill from Ready Stance"]
    tb, ts, parts = mechr1.channel_coat_shares(after, "Cyclone", 6.0, 0.05)  # a Ready use every 20 s: 30%
    assert abs(tb - 0.3) < 1e-9 and ts == 0.0
    tb2, _, _ = mechr1.channel_coat_shares(after, "Cyclone", 6.0, 0.05, harvest=0.5)  # 0.5 + 6 x 0.05 x 0.5
    assert abs(tb2 - 0.65) < 1e-9
    tb3, ts3, parts3 = mechr1.channel_coat_shares(["You are Blood-Soaked"], "Cyclone", 6.0, 0.0)
    assert tb3 == 1.0 and "restart the channel every 6 s" in parts3[0]
    _, ts4, _ = mechr1.channel_coat_shares(["Gain Sand-Ingrained after inflicting a total of 50 Wind Blades"], "Cyclone",
                                            6.0, 0.0, blades=2.5)  # a coat every 20 s
    assert abs(ts4 - 0.3) < 1e-9
    assert mechr1.channel_coat_shares(after, "Perforate", 0.0, 0.05) == (0.0, 0.0, [])


def test_wind_blades_activated_a_second():
    """(MECHR2, for GEMR3) activations: hits 2 s+ apart: each hit's blades; faster: 10 every (10 / blades a s + 2 s)."""
    from builder.search import mechr1
    assert mechr1.wind_blades_activated(0.4, 2.0) == 0.8
    assert abs(mechr1.wind_blades_activated(2.0, 1.0) - 10 / (10 / 2.0 + 2.0)) < 1e-12
    assert mechr1.wind_blades_activated(0.0, 2.0) == 0.0


def test_ambush_blood_counts_the_shades_echoes(monkeypatch):
    """(MECHR3, RESEARCH115 A5) a Shade's Echo of a Melee Ambush is an Ambushing Hit by you: it inflicts N% of its own
    (50% less) damage, stealth's ambush_hit "shade_each" beside "each"; none without Shades."""
    from builder import rules10
    from builder.search import bosses, mechr1
    from builder.search import conditions as conditions_mod
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(conditions_mod, "boss_pool", lambda name, reading=None: 1_000_000.0)
    monkeypatch.setattr(bosses, "life_share_of_pool", lambda name=None: 1.0)
    stats = {"TotalDPS": 10_000.0, "Speed": 2.0, "FullDPS": 10_000.0, "Life": 1000}
    line = ["Ambushing Hits inflict Corrupted Blood equal to 30% of Damage"]
    hit = {"rate": 0.25, "each": 1.6, "more": 0.0, "how": "t"}
    _, alone = mechr1.ambush_corrupted_blood(line, stats, hit, "T")
    _, echoed = mechr1.ambush_corrupted_blood(line, stats, {**hit, "shade_each": 1.6 * 0.5 * 2, "shades": 2}, "T")
    assert alone[0]["cb_inflict"] == pytest.approx(0.30 * 5000 * 1.6 * 0.25)
    assert echoed[0]["cb_inflict"] == pytest.approx(0.30 * 5000 * (1.6 + 1.6) * 0.25)
    assert "Echoes" in echoed[0]["basis"] and "without the Echoes" in echoed[0]["basis"]
    assert "no Shade Echoes" in alone[0]["basis"]


def test_stealth_publishes_the_shades_echo_part_with_ambushing_damage_on_echoes():
    """(MECHR3, RESEARCH115 A5) ambush_more's Shade part takes the Ambushing damage factor on the Echoes too (the model's
    kw); shade_each = the whole Ambush minus the player's own hit."""
    from builder.preview import stealth

    own = stealth.ambush_more(1.0, 2.0, 10, 0, ambush=1.2, shade_ambush=1.2)[1]
    full = stealth.ambush_more(1.0, 2.0, 10, 2, ambush=1.2, shade_ambush=1.2)[1]
    dark = 1 + stealth.DARKNESS_MORE * 10
    assert full - own == pytest.approx(dark * 0.5 * 2 * 1.2)


def test_ambush_model_publishes_the_echoes_beside_the_players_hit(monkeypatch):
    """(MECHR3) stealth.ambush_model's build.ambush_hit: "each" the player's own Ambushing hit, "shade_each" the Shades'
    Echoes (0 with no Shade maker / a non-Melee main); each + shade_each = the whole Ambush the DPS row installs."""
    from types import SimpleNamespace

    from builder.preview import duplicity, infiltrator, stealth
    from tests.test_news1_shadow import _assassin_build

    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.0, 0.0, "none"))
    blood = [{"index": 1, "gems": [{"name": "Bloodstalker"}]}]
    stats = {"Speed": 1.0}
    melee = _assassin_build(["First Blood"], blood, stats=stats, gems={"Test Strike": {"skillTypes": ["Attack", "Melee"]}})
    stealth.ambush_model(melee, SimpleNamespace(name="Test Strike"), stats)
    hit = melee.ambush_hit
    monkeypatch.setattr(infiltrator, "scapegoat_shades", lambda build, stats: (1 / 3, "Scapegoat's Shades 0.333/s"))
    stealth.ambush_model(melee, SimpleNamespace(name="Test Strike"), stats)
    assert melee.ambush_hit["shade_each"] > hit["shade_each"] >= 0 and melee.ambush_hit["shades"] > 0
    ranged = _assassin_build(["First Blood"], blood, stats=stats, gems={"Test Shot": {"skillTypes": ["Attack"]}})
    stealth.ambush_model(ranged, SimpleNamespace(name="Test Shot"), stats)
    assert ranged.ambush_hit["shade_each"] == 0  # (Echoes are of Melee Ambushes only, KW 1108)


def test_greentusk_keeps_nothing_when_both_hands_hit_at_once(monkeypatch):
    """(MECHR3, AUDIT98 A67-367) under DualWieldDoubleHits the off hand's simultaneous hit consumes Parried: no keep."""
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    line = {"text": "Hits do not remove the Parried Debuff while in your Main Hand", "source": "item:Weapon 1"}
    both = {"MainHandHitChance": 90.0, "OffHandHitChance": 90.0, "DualWieldDoubleHits": True}
    assert mechr1.greentusk_keep([line], both, 0.15) == 0.15
    assert mechr1.greentusk_keep([line], {**both, "DualWieldDoubleHits": 1}, 0.0) == 0.0


def test_the_1_0_parried_consumers_are_read_as_consumers():
    """(MECHR3, OVER before) Bloodied Blade, Engage and Gladiator's Prowess carry consume_parried_on_hit /
    consume_parry_debuff_on_hit_to_gain_X_frenzy_charges in the 1.0 overlay: each hits a Parried boss once a Parried."""
    from pathlib import Path

    from builder.search import models
    assert {"Bloodied Blade", "Engage", "Gladiator's Prowess", "Fangs of Frost", "Disengage",
            "Frenzied Riposte"} <= models.PARRY_CONSUMERS
    skills = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27404403" / "Data" / "Skills"
    if not skills.exists():
        pytest.skip("no 1.0 overlay here")
    import re
    found = set()
    for f in skills.glob("*.lua"):
        name = None
        for line in f.read_text(encoding="utf-8").splitlines():
            if (m := re.match(r'skills\["[^"]+"\] = \{', line)):
                name = None
            elif name is None and (m := re.match(r'\s+name = "([^"]+)"', line)):
                name = m.group(1)
            if re.search(r'"consume_parr\w*"|"consume_parry_debuff\w*"', line) and name:
                found.add(name)
    assert found and found <= models.PARRY_CONSUMERS, found - models.PARRY_CONSUMERS


def test_sacrifices_deaths_read_the_mains_uses_at_its_share_of_the_fight():
    """(MECHR3, AUDIT98 A67-368's other half; PARSE7's FOR MECH-B) Sacrifice sacrifices a minion per corpse-skill use only
    while that skill is used: its uses at the main skill's share (SACRIFICE_SHARE_STAT or "_main_share"), the cost cut
    taken once (the share holds it); unset: the whole fight, as before."""
    from builder.search import models
    skills = [models.Skill("Sacrifice", group=5),
              models.Skill("Raise Zombie", group=2, summon={"limit": 10, "persistent": True, "duration": 0,
                                                            "undead": True})]
    main = models.Skill("Detonate Dead", group=1, spell=True, corpses=True, cast_time=0.5)
    whole, how = models.minion_deaths(skills, main, {"Speed": 2.0})
    half, half_how = models.minion_deaths(skills, main, {"Speed": 2.0, models.SACRIFICE_SHARE_STAT: 0.5})
    assert whole > 0 and "share of the fight" not in how
    assert half < whole and "50% share of the fight" in half_how
    # the cost cut isn't taken twice: the share holds it
    paid = models.minion_deaths(skills, main, {"Speed": 2.0, models.SACRIFICE_SHARE_STAT: 0.5, models.MAIN_PAID_KEY: 0.5})
    assert paid[0] == pytest.approx(half)
    assert models.minion_deaths(skills, main, {"Speed": 2.0, "_main_share": 0.5})[0] == pytest.approx(half)


def test_curtain_call_entries_follow_the_mark_activations_capped_by_its_cooldown(monkeypatch):
    """(MECHR3) Fidelio's Curtain Call: one Stealth entry per Mark Activation, at most 1 / (0.5 s + the Stealth's
    1 / Speed); no line or no Mark: 0."""
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    line = ["Trigger Curtain Call when your Marks Activate"]
    rate, how = mechr1.curtain_call_entries(line, [(0.2, "Sniper's Mark 0.2/s")], 2.0)
    assert rate == pytest.approx(0.2) and "Sniper's Mark" in how
    rate, how = mechr1.curtain_call_entries(line, [(3.0, "a"), (1.0, "b")], 2.0)
    assert rate == pytest.approx(1 / (0.5 + 0.5)) and "cooldown" in how
    assert mechr1.curtain_call_entries([], [(1.0, "a")], 2.0)[0] == 0
    rate, how = mechr1.curtain_call_entries(line, [], 2.0)
    assert rate == 0 and "no Mark" in how


def test_ambush_model_counts_curtain_call_and_publishes_every_stealth_entry(monkeypatch):
    """(MECHR3) stats["_curtain_call"] alone is a Stealth source: Ambushes, a Shade per entry, and build.stealth_entries
    holds the total entries a second with each part; a non-Attack main still publishes them."""
    from types import SimpleNamespace

    from builder.preview import duplicity, stealth
    from tests.test_news1_shadow import _assassin_build

    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.0, 0.0, "none"))
    stats = {"Speed": 1.0, "_curtain_call": (0.25, "Curtain Call at the Mark Activations")}
    build = _assassin_build([], [], stats=stats, gems={"Test Strike": {"skillTypes": ["Attack", "Melee"]}})
    mods, notes = stealth.ambush_model(build, SimpleNamespace(name="Test Strike"), stats)
    assert build.stealth_entries["rate"] == pytest.approx(0.25)
    assert build.stealth_entries["parts"]["Curtain Call"] == pytest.approx(0.25)
    assert build.ambush_hit["rate"] == pytest.approx(1 / (1 / 0.25 + 1)) and build.ambush_hit["shades"] > 0
    assert "Curtain Call" in notes[0]["basis"]
    none = _assassin_build([], [], stats={"Speed": 1.0}, gems={"Test Strike": {"skillTypes": ["Attack", "Melee"]}})
    stealth.ambush_model(none, SimpleNamespace(name="Test Strike"), {"Speed": 1.0})
    assert none.stealth_entries == {"rate": 0.0, "how": "", "parts": {}}  # (MECHR41, PARSE20: read, none)
    spell = _assassin_build([], [], stats=stats, gems={"Test Bolt": {"skillTypes": ["Spell"]}})
    _, notes = stealth.ambush_model(spell, SimpleNamespace(name="Test Bolt"), stats)
    assert spell.stealth_entries["rate"] == pytest.approx(0.25) and "can't Ambush" in notes[0]["basis"]


def test_cyclone_sand_disk_reads_one_hit_with_an_eight_hit_row(monkeypatch):
    """(MECHR3, AUDIT99 A67-371) a sand disk: one hit on the boss in the headline (how long it stays is UNVERIFIED);
    the row lands each disk's 8 hits (1.2 s / 0.15 s)."""
    from builder import rules10
    from builder.search import mechr1, models
    monkeypatch.setattr(rules10, "on", lambda: True)
    csets = [{"label": "Cyclone", "TotalDPS": 100.0, "Speed": 5.0},
             {"label": "Sand-Enhanced", "TotalDPS": 130.0, "Speed": 5.0}]
    cm, notes = mechr1.stance_variant_model("Cyclone", "Cyclone", csets, {"plain": 0.5, "sand": 0.5}, by_time=True)
    assert abs(cm[0]["value"] - 100 * ((0.5 * 100 + 0.5 * (100 + 26 / 0.333)) / 100 - 1)) < 1e-3
    row = (0.5 * 100 + 0.5 * (100 + 8 * 26 / 0.333)) / 100
    assert f"x{row:.3f} total" in notes[0]["basis"] and "UNVERIFIED" in notes[0]["basis"]
    # (AUDIT99 405d NIT) an any-of-conditions Damage MORE isn't the set's skill-wide factor
    assert models.set_damage([models.raw_mod("Damage", "MORE", 50, "T", any_condition=["UsingSword"])], "T") == 1.0


def test_minion_pacts_deaths_read_the_mains_uses_at_its_share(monkeypatch):
    """(MECHR3, AUDIT99 A67-378's rest) the main's Minion Pact drains a minion per use only while it is used: its uses at
    the main's share (SACRIFICE_SHARE_STAT / "_main_share", the cost cut once); unset: the whole fight, as before."""
    from builder.search import models
    monkeypatch.setattr(models, "PACT_FULL", False)  # (U437: a Pact Kills none now; here it is the killer, as before)
    zombies = models.Skill("Raise Zombie", group=2, summon={"limit": 10, "persistent": True, "duration": 0,
                                                            "undead": True})
    main = models.Skill("Frost Darts", 1, support_stats={models.MINION_PACT_STAT: 150})
    monkeypatch.setattr(models, "pact_uses_per_kill", lambda reviving, pact, stats: (2.0, "two uses a Kill"))
    whole, how = models.minion_deaths([zombies, main], main, {"Speed": 2.0})
    half, half_how = models.minion_deaths([zombies, main], main, {"Speed": 2.0, models.SACRIFICE_SHARE_STAT: 0.5,
                                                                  models.MAIN_PAID_KEY: 0.5})
    assert whole > half > 0 and "1.00 uses/s" in half_how and "2.00 uses/s" in how


def test_consumer_explosions_count_only_on_a_parried_boss_or_a_spent_frenzy_charge(monkeypatch):
    """(MECHR3) Engage / Gladiator's Prowess / Bloodied Blade's Explosion sets are PARRIED_SETS parts: plain + Explosion
    x the share that consumes Parried; Bloodied Blade's also on every hit of a use spending a Frenzy Charge."""
    from builder import rules10
    from builder.search import mechr1, models
    monkeypatch.setattr(rules10, "on", lambda: True)
    for name, plain in (("Engage", "Engage"), ("Gladiator's Prowess", "Strike"), ("Bloodied Blade", "Strikes")):
        assert models.PARRIED_SETS[name][:2] == (plain, "Explosion")
        sets = [{"label": plain, "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Explosion", "TotalDPS": 300.0, "Speed": 1.0}]
        mods, notes = models.shock_set_model(models.Skill(name, 1, attack=True), "Explosion", sets, 0.25, "plan")
        assert notes[0]["value"] == f"x{(100 + 300 * 0.25) / 300:.3f}"  # (the plain set + the Explosion x share)
    # Bloodied Blade: either route
    share, how = mechr1.explosion_share("Bloodied Blade", 0.2, 0.5, 2.0, "plan")
    assert share == pytest.approx(1 - 0.8 * 0.75) and "Frenzy" in how
    assert mechr1.explosion_share("Bloodied Blade", 0.2, 0.0, 2.0)[0] == pytest.approx(0.2)  # (no Frenzy source)
    assert mechr1.explosion_share("Bloodied Blade", 0.0, 5.0, 2.0)[0] == pytest.approx(1.0)  # (capped)
    assert mechr1.explosion_share("Engage", 0.2, 5.0, 2.0)[0] == pytest.approx(0.2)  # (Engage: Parried only)


def test_every_minion_deaths_caller_reads_the_mains_uses_at_its_share(monkeypatch):
    """(MECHR4, the manager's row 1, an OVERCOUNT before) assumptions.minion_death_share gives minion_deaths the main's
    share of the fight; Conditions' minion inputs, gems' Cast on Minion Death ranking and assumptions' own stats-dict
    callers (Grim Feast, the ES reform clock, the revive rates, spent_rates' Sacrifice corpses) pass it, so the main's
    Sacrifice / Minion Pact uses no longer count over the whole fight. Without an objective or a main: {} (whole fight)."""
    import inspect
    import re
    from types import SimpleNamespace

    from builder.search import assumptions, conditions, gems, models
    main = models.Skill("Frost Darts", 1)
    assert assumptions.minion_death_share(SimpleNamespace(), main) == {}  # (no objective: as before)
    monkeypatch.setattr(assumptions, "main_time_share", lambda build, skill, hits=True, cost=True: 0.4)
    build = SimpleNamespace(objective=SimpleNamespace(busy=lambda: 0.0))
    assert assumptions.minion_death_share(build, main) == {models.SACRIFICE_SHARE_STAT: 0.4}
    assert assumptions.minion_death_share(build, None) == {}
    # (every caller that builds its own stats dict passes the share: a source check, so a new caller is caught)
    for module in (assumptions, conditions, gems):
        source = inspect.getsource(module)
        for call in re.finditer(r"models\.(minion_deaths|sacrifice_corpses)\(\w+, \w+, \{", source):
            depth, end = 1, call.end()
            while depth:  # (the dict literal's own closing brace)
                depth += {"{": 1, "}": -1}.get(source[end], 0)
                end += 1
            if re.match(r"\s*\w+: \w+ for ", source[call.end():end]):
                continue  # (a filtered copy of a stats dict that has it: eternal_march's, from Assumptions.models)
            assert "minion_death_share" in source[call.end():end], (module.__name__, source[call.start():end][:160])
    assert "minion_death_share" in inspect.getsource(conditions.Conditions._minion_inputs)


def test_parried_added_seconds_join_the_base_before_the_duration_modifiers():
    """(MECHR4, an UNDERCOUNT before) "Parried (Debuff) lasts for an additional +N second(s)" (sword implicits, the Legacy
    of Greentusk rune, Greentusk, the Master at Arms): added to the 2 s base before PoB's Duration modifiers."""
    from builder.search import mechr1, models
    texts = ["Parried Debuff lasts for an additional +1 second", "Parried lasts for an additional +2 seconds",
             "Parried lasts for an additional 2 seconds per Rage"]  # (the last isn't the line: not read)
    assert mechr1.parried_added_seconds(texts) == 3.0
    got, how = mechr1.with_parried_added(({"Parry": 3.0}, "Parry 2 s x1.50"), texts)
    assert got["Parry"] == pytest.approx(3.0 * 5 / 2) and got["Refutation"] == pytest.approx(5.0) and "+3 s" in how
    assert mechr1.with_parried_added(({"Parry": 3.0}, "x"), ["other"]) == ({"Parry": 3.0}, "x")  # (none: unchanged)
    assert mechr1.with_parried_added(({}, ""), texts[:1])[0] == {"Parry": 3.0, "Refutation": 3.0}
    base, inc = models.raised_parried_base(["Parried Debuff lasts for an additional +1 second",
                                            "50% increased Parried Debuff Duration"])
    assert base == pytest.approx(3.0 * 1.5) and inc == 50


def test_greentusk_off_hand_engage_is_a_parried_source(monkeypatch):
    """(MECHR4, an UNDERCOUNT before) "Engage applies Parried on Hit while in Off-hand": parry_plan's "Engage (Greentusk)"
    option. An Engage main alternates apply / consume with the 1 s Consume immunity; a pressed Engage beside a
    non-consuming main keeps the boss Parried while it attacks, at the presses' time; a consuming main eats it, then 1 s."""
    from builder import rules10
    from builder.search import mechr1, models
    monkeypatch.setattr(rules10, "on", lambda: True)
    key, use, main_key = mechr1.GREENTUSK_ENGAGE_KEY, mechr1.GREENTUSK_ENGAGE_USE, mechr1.GREENTUSK_ENGAGE_MAIN
    # an Engage main at 0.4 s a use, Parried 3 s: consume, two uses in the 1 s immunity (0.4, 0.8), apply at 1.2: 1 in 4
    gain, box, lost, how, _ = mechr1.greentusk_engage_option({key: 3.0, use: 0.4, main_key: 1.0}, 2.5, True, 0.0, 0.5)
    assert box == pytest.approx(1 / 4) and lost == 0 and gain == pytest.approx(1 + 0.5 / 4) and "UNSETTLED" in how
    assert mechr1.greentusk_engage_option({key: 2.0, use: 2.5, main_key: 1.0}, 0.4, True, 0.0, 0.5)[1] == 0.0
    # pressed beside a non-consuming main: Parried all the time it attacks, the press's time lost
    gain, box, lost, _, _ = mechr1.greentusk_engage_option({key: 3.0, use: 0.6, main_key: 0.0}, 2.0, False, 0.0, 0.5)
    assert box == 1.0 and lost == pytest.approx(0.6 / 3.3) and gain == pytest.approx(1.5 * (1 - 0.6 / 3.3))
    # pressed beside a consuming main (2 hits/s): press 0.6 + next hit 0.5 + immunity 1 = 2.1 s, one hit of 3 attacked
    gain, box, lost, _, _ = mechr1.greentusk_engage_option({key: 3.0, use: 0.6, main_key: 0.0}, 2.0, True, 0.0, 0.5)
    assert box == pytest.approx(1 / (2 * 1.5)) and lost == pytest.approx(0.6 / 2.1)
    assert mechr1.greentusk_engage_option({}, 2.0, False, 0.0, 0.5) is None
    # parry_plan takes it with no Parry / Refutation, and only with Engage in the build
    engage, strike = models.Skill("Engage", 2, attack=True), models.Skill("Test Strike", 1, attack=True)
    stats = {"Speed": 2.0, "HitChance": 100, "_parried_seconds": {key: 3.0, use: 0.6, main_key: 0.0}}
    plan = models.parry_plan([strike, engage], stats, True)
    assert plan.box == 1.0 and plan.lost == pytest.approx(0.6 / 3.3) and "Greentusk" in plan.how
    assert models.parry_plan([strike], stats, True).box == 0.0 and not models.parry_sourced([strike], stats)
    assert models.parry_sourced([strike, engage], stats) and not models.parry_sourced([strike, engage], {})
    # the line, from the off hand only
    assert mechr1.GREENTUSK_ENGAGE.match("Engage applies Parried on Hit while in Off-hand")


def test_greentusk_engage_reads_the_off_hand_item_only(monkeypatch):
    """(MECHR4) greentusk_engage: Greentusk as Weapon 2 and an enabled Engage; Weapon 1 or no Engage: none."""
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)

    class B:
        def __init__(self, source, skills):
            self.source, self.skills = source, skills

        def call(self, what, **kw):
            return {"sourceLines": {"lines": [{"text": "Engage applies Parried on Hit while in Off-hand", "source": self.source},
                                              {"text": "Parried lasts for an additional +2 seconds", "source": self.source}]},
                    "activeSkills": {"skills": self.skills},
                    "useRates": {"rates": [{"name": "Other", "speed": 9.0}, {"name": "Engage", "speed": 2.0}]},
                    "stats": {"Speed": 4.0}}[what]

    engage = [{"name": "Engage", "group": 3}]
    texts = ["Parried lasts for an additional +2 seconds"]
    got, how = mechr1.greentusk_engage(B("item:Weapon 2", engage), "Test Strike", texts)
    assert got == {mechr1.GREENTUSK_ENGAGE_KEY: 4.0, mechr1.GREENTUSK_ENGAGE_USE: 0.5, mechr1.GREENTUSK_ENGAGE_MAIN: 0.0}
    assert mechr1.greentusk_engage(B("item:Weapon 2", engage), "Engage", texts)[0][mechr1.GREENTUSK_ENGAGE_USE] == 0.25
    assert mechr1.greentusk_engage(B("item:Weapon 1", engage), "Test Strike", texts)[0] == {}
    assert mechr1.greentusk_engage(B("item:Weapon 2", []), "Test Strike", texts)[0] == {}


def test_void_illusion_shade_stands_its_own_seconds(monkeypatch):
    """(MECHR4, row 2) 1.0 Void Illusion Shades have 1 Life (any boss Hit destroys one: Shade Life moves nothing); how
    long one stands does: PoB's duration (Skill Effect Duration) x the Shade duration lines; "Shade duration is
    infinite": until destroyed. More seconds standing: more destroyed by the boss's uses, more explosions."""
    import math

    from builder import rules10
    from builder.preview import stealth
    from builder.search import mechr1, models
    monkeypatch.setattr(rules10, "on", lambda: True)

    class B:
        def __init__(self, lines):
            self.lines = lines

        def call(self, what, **kw):
            return {"lines": [{"text": t, "source": "tree"} for t in self.lines]}

    monkeypatch.setattr(stealth, "shade_inputs", lambda build: (stealth.SHADE_SECONDS * 1.5, 0.5, "Shade duration +50%"))
    seconds, how = mechr1.void_shade_seconds(B([]), {"duration": 2.4})
    assert seconds == pytest.approx(2.4 * 1.5) and "2.40" in how and "+50%" in how
    assert mechr1.void_shade_seconds(B([]), {})[0] == pytest.approx(3.0)
    assert mechr1.void_shade_seconds(B(["Shade duration is infinite"]), {"duration": 2.0})[0] == math.inf
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert mechr1.void_shade_seconds(B(["Shade duration is infinite"]), {})[0] == models.VOID_COPY_SECONDS
    # the model: longer-standing Shades are destroyed more often; never expiring: one a boss use at most
    base = models.void_illusion_model(100.0, 4.0, fight_gap=3.0, use_every=2.0, charged=True)[0]
    longer = models.void_illusion_model(100.0, 4.0, fight_gap=3.0, use_every=2.0, charged=True, copy=(4.0, "x"))[0]
    never = models.void_illusion_model(100.0, 4.0, fight_gap=3.0, use_every=2.0, charged=True, copy=(math.inf, "inf"))
    # (A67-616: a hair under one a roll, for the Shade Limit of 3 pushes one out now and then)
    assert base < longer < never[0] and never[0] == pytest.approx(100.0 / 4.0, rel=0.01) and "never expiring" in never[2][-1]["basis"]


def test_two_one_hand_swords_grant_parry_to_the_parry_plan(monkeypatch):
    """(MECHR4, found on row 4, an UNDERCOUNT before) 1.0's CharacterMeleeSkills grants Parry to two One Hand Swords;
    PoB's overlay has no such skill, so the plan read none. mechr1.sword_parry puts it in the Parried seconds and
    parry_plan reads it as the buckler Parry when no Parry skill is in the build."""
    from types import SimpleNamespace

    from builder import rules10
    from builder.search import mechr1, models
    monkeypatch.setattr(rules10, "on", lambda: True)
    sword = SimpleNamespace(type="One Hand Sword")
    two = SimpleNamespace(equipped={"Weapon 1": sword, "Weapon 2": sword})
    got, how = mechr1.sword_parry(two, ["Parried Debuff lasts for an additional +1 second"])
    assert got == {mechr1.SWORD_PARRY_KEY: 3.0} and "One Hand Swords" in how
    assert mechr1.sword_parry(SimpleNamespace(equipped={"Weapon 1": sword}), [])[0] == {}
    assert mechr1.sword_parry(SimpleNamespace(equipped={"Weapon 1": sword, "Weapon 2": SimpleNamespace(type="Dagger")}),
                              [])[0] == {}
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert mechr1.sword_parry(two, [])[0] == {}
    monkeypatch.setattr(rules10, "on", lambda: True)
    strike = models.Skill("Test Strike", 1, attack=True)
    stats = {"Speed": 1.0, "HitChance": 100, "_parried_seconds": {mechr1.SWORD_PARRY_KEY: 3.0}}
    plan = models.parry_plan([strike], stats, True)
    assert plan.box > 0 and "Parry the boss's telegraphed hits" in plan.how and "Parried 3 s" in plan.how
    assert models.parry_sourced([strike], stats) and not models.parry_sourced([strike], {})
    assert models.parry_plan([strike], {"Speed": 1.0, "HitChance": 100}, True).box == 0.0


def test_cleaving_stance_reads_the_main_uses_from_a_supported_stance():
    class B:
        def groups(self):
            return [{"gems": [{"name": "Sand Scour"}, {"name": "Cleaving Stance"}]},
                    {"gems": [{"name": "Bloodied Blade"}]},
                    {"enabled": False, "gems": [{"name": "Gladiator's Prowess"}, {"name": "Cleaving Stance"}]}]

    sup = mechr1.cleaving_supported(B(), ("Bloodied Blade", "Sand Scour", "Gladiator's Prowess"))
    assert sup == {"Sand Scour"}
    # another main: half its uses Readied, a quarter of the entries from the supported Sand Scour
    mods, notes = mechr1.cleaving_stance_mods("Cleave", 2.0, 0.5, {"Sand Scour": (0.25, ""), "Bloodied Blade": (0.75, "")},
                                              sup)
    assert len(mods) == 1 and notes and "+3.1% Area" in notes[0]["value"]
    # the supported entering skill as the main: each use from its own stance
    _, notes = mechr1.cleaving_stance_mods("Sand Scour", 1.0, 1.0, {}, sup)
    assert "+25.0% Area" in notes[0]["value"]
    # the main enters it itself but unsupported, a supported other skill shares the entries
    _, notes = mechr1.cleaving_stance_mods("Bloodied Blade", 1.0, 1.0, {"Sand Scour": (1.0, "")}, sup)
    assert "+12.5% Area" in notes[0]["value"]
    assert mechr1.cleaving_stance_mods("Cleave", 2.0, 0.5, {}, set()) == ([], [])
    assert mechr1.cleaving_stance_mods("Cleave", 2.0, 0.0, {"Sand Scour": (1.0, "")}, sup)[0] == []


def test_eroding_sands_breaks_per_sand_disk_from_the_builds_own_disks():
    from builder.search import conditions

    # Sand Scour: 3 disks a use that Consumes a Frenzy Charge, capped at its uses
    assert mechr1.frenzy_disks("Sand Scour", 2.0, 0.5)[0] == pytest.approx(1.5)
    assert mechr1.frenzy_disks("Sand Scour", 0.2, 0.5)[0] == pytest.approx(0.6)
    assert mechr1.frenzy_disks("Sand Scour", 2.0, 0.0)[0] == 0.0
    # the Sand Stance variant sets: a disk a Sand(-and-Blood) use; Cyclone a disk every 0.333 s of its Sand time share
    shares = {"plain": 0.5, "ready": 0.1, "both": 0.1, "blood": 0.1, "sand": 0.2}
    assert mechr1.variant_disks("Sword Slash", 2.0, shares)[0] == pytest.approx(0.6)
    assert mechr1.variant_disks("Cyclone", 2.0, {"sand": 0.5}, by_time=True)[0] == pytest.approx(0.5 / 0.333)
    assert mechr1.variant_disks("Haemorrhage", 2.0, shares)[0] == 0.0
    # the support's line, read per disk hit (one a disk), not per main-skill hit
    line = conditions.BREAK_STATS[mechr1.ERODING_STAT].format("820")
    got = conditions._armour_break_source(line, {"Speed": 5.0, "HitChance": 100.0, "_sand_disks": (1.5, 9.0, "x")})
    assert got[0] == pytest.approx(820 * 1.5)
    got = conditions._armour_break_source(line, {"Speed": 5.0, "HitChance": 100.0})
    assert got[0] == 0.0 and "no Sand Disks" in got[3]
    assert mechr1.eroding_break("Hits Break 50 Armour", {}) is None


def test_buried_disk_supply_reads_sand_scours_disks_from_its_frenzy_uses(monkeypatch):
    from types import SimpleNamespace

    from builder.preview import buried
    from builder.search import conditions

    rates = {"Sand Scour": 2.0, "Gladiator's Prowess": 1.0}
    monkeypatch.setattr(buried, "_uses", lambda build, main, stats, name: (rates.get(name, 0.0), "test", {}))
    monkeypatch.setattr(buried, "sand_stance_rate", lambda build, main, stats: (0.0, "test"))
    frenzy = {"Sand Scour": 0.5, "Gladiator's Prowess": 0.0}
    monkeypatch.setattr(conditions, "charges_reaching", lambda build, kind, name: (frenzy.get(name, 0.0), "test"))
    got = buried.disk_supply(SimpleNamespace(), SimpleNamespace(name="Sword Slash"), {}, only={"Sand Scour",
                                                                                              "Gladiator's Prowess"})
    assert got.rate == pytest.approx(1.5) and [m[0] for m in got.makers] == ["Sand Scour"]
    frenzy["Gladiator's Prowess"] = 4.0  # (capped at its 1 use a second)
    got = buried.disk_supply(SimpleNamespace(), SimpleNamespace(name="Sword Slash"), {}, only={"Sand Scour",
                                                                                              "Gladiator's Prowess"})
    assert got.rate == pytest.approx(1.5 + 3.0)


def test_sand_scour_main_adds_its_three_disks_on_frenzy_uses_only():
    sets = [{"label": "Strike", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Sand Disks", "TotalDPS": 40.0, "Speed": 1.0}]
    assert mechr1.frenzy_shares(2.0, 0.5) == {"plain": 0.75, "frenzy": 0.25}
    assert mechr1.frenzy_shares(2.0, 9.0)["frenzy"] == 1.0 and mechr1.frenzy_shares(0.0, 1.0)["frenzy"] == 0.0
    # scored on the Strike: a quarter of the uses add 3 disks' hits -> (100 + 0.25 x 3 x 40) / 100
    mods, notes = mechr1.stance_variant_model("Sand Scour", "Strike", sets, mechr1.frenzy_shares(2.0, 0.5))
    assert mods[0]["value"] == pytest.approx(30.0) and "Frenzy" in notes[0]["label"]
    # scored on the Sand Disks set (every use read as one disk): brought down to Strike + its Frenzy share's disks
    mods, _ = mechr1.stance_variant_model("Sand Scour", "Sand Disks", sets, mechr1.frenzy_shares(2.0, 0.0))
    assert mods[0]["value"] == pytest.approx(100 * (100 / 40 - 1))


def test_dual_sword_parry_and_greentusk_reach_every_parry_gate():
    import inspect

    from builder.search import assumptions, models, support10

    eng = [Skill("Engage", 1, attack=True)]
    sword = {"_parried_seconds": {mechr1.SWORD_PARRY_KEY: 2.0}}
    tusk = {"_parried_seconds": {mechr1.GREENTUSK_ENGAGE_KEY: 4.0}}
    assert models.parries_made(eng, sword) and models.parry_sourced(eng, sword)
    assert not models.parries_made(eng, tusk) and models.parry_sourced(eng, tusk)  # (Engage applies Parried, no parry)
    assert not models.parries_made(eng, {}) and models.parries_made([Skill("Parry", 1)], {})
    # the Stun-bar plan, the Critical Weakness per-parry line and Retaliate's buildup read the same sources
    assert "parry_sourced" in inspect.getsource(assumptions.stun_bar_plan)
    assert "parries_made" in inspect.getsource(models.critical_weakness_stacks)
    assert "parries_made" in inspect.getsource(support10.stun_buildup_share)
    got = models.critical_weakness_stacks(["Parrying applies 2 Stacks of Critical Weakness"], eng,
                                          {"Speed": 1.0, **sword}, None, 0.0)
    assert "parries/s" in str(got) and "no Parry / Refutation" not in str(got)


def test_dual_sword_parry_sweep_scales_sword_slashs_hit_by_their_multipliers():
    import inspect

    from builder.search import assumptions

    assert len(mechr1.SWORD_PARRY_MULT) == len(mechr1.SWORD_SLASH_MULT) == 40
    hit, how = mechr1.sword_parry_hit(1000.0, 20)
    assert hit == pytest.approx(1000 * 1.16 / 3.12) and "level 20" in how
    assert mechr1.sword_parry_hit(1000.0, 1)[0] == pytest.approx(400.0)
    assert mechr1.sword_parry_hit(1000.0, 99)[0] == pytest.approx(1000 * 2.64 / 8.28)  # (capped at the table's 40)
    src = inspect.getsource(assumptions.parry_retaliation)
    assert "sword_parry_hit" in src and "SWORD_PARRY_KEY" in src
    # (MECHR5, POE2T30129) a dual-wield row has only per-hand hits; the level comes from the group's gem
    row = {"MainHand.AverageHit": 28.3, "OffHand.AverageHit": 28.3, "HitChance": 76}
    hit, level, how = mechr1.sword_slash_row_hit(row, [{"name": "Sword Slash", "level": 20}])
    assert hit == pytest.approx(28.3) and level == 20 and "main hand" in how
    assert mechr1.sword_slash_row_hit({"AverageHit": 50.0}, [])[:2] == (50.0, 1.0)
    assert "sword_slash_row_hit" in src


def test_sandblast_and_blade_plunge_disks_feed_eroding_sands():
    import inspect

    from builder.search import assumptions, conditions

    # Sandblast's disk on you: up min(1, uses x 10 s), a hit every 0.15 s
    assert mechr1.sandblast_disks(0.05)[0] == pytest.approx(0.5 / 0.15)
    assert mechr1.sandblast_disks(1.0)[0] == pytest.approx(1 / 0.15)
    assert mechr1.sandblast_disks(0.0)[0] == 0.0
    # Blade Plunge: a disk a Buried Blade from Sand Stance, hitting while held (MECHR7: see the test below)
    assert mechr1.plunge_disks(2.0, 0.25)[0] == pytest.approx(0.25 * 20 / 3)
    line = conditions.BREAK_STATS[mechr1.ERODING_STAT].format("100")
    got = conditions._armour_break_source(line, {"Speed": 1.0, "_sand_disks": mechr1.sandblast_disks(0.05)})
    assert got[0] == pytest.approx(100 * 0.5 / 0.15)
    assert "sandblast_disks" in inspect.getsource(conditions.break_others)
    assert "plunge_disks" in inspect.getsource(assumptions)


def test_blood_reave_and_sand_and_death_coats_come_from_killing_affected_adds():
    sup = {"Blood Reave": ("Sword Slash", 2.0), "Sand and Death": ("Sword Slash", 2.0)}
    # a lone boss: 0, said
    b, s, parts = mechr1.coat_kill_gains(sup, {"Sword Slash", "Perforate", "Sand Scour"}, [], 0.0, "lone boss")
    assert b == s == 0 and all("no killable adds" in p for p in parts)
    # adds, but nothing else Bleeds / Blinds them (the supports stop the skill's own): 0
    b, s, parts = mechr1.coat_kill_gains(sup, {"Sword Slash"}, [], 0.5, "adds")
    assert b == s == 0 and "nothing else" in parts[0]
    # Perforate Bleeds them, Sand Scour Blinds them: min(kills, the supported skill's uses)
    b, s, _ = mechr1.coat_kill_gains(sup, {"Sword Slash", "Perforate", "Sand Scour"}, [], 0.5, "adds")
    assert b == pytest.approx(0.5) and s == pytest.approx(0.5)
    b, _, _ = mechr1.coat_kill_gains({"Blood Reave": ("Sword Slash", 0.2)}, set(),
                                     ["10% chance to inflict Bleeding on Hit"], 0.5, "adds")
    assert b == pytest.approx(0.2)
    # they feed the per-use coat chances beside the other sources
    pb, ps, parts = mechr1.coat_chances([], "Sword Slash", 0.0, 0.0, 2.0, 0.0, (0.5, 0.5, ("k",)))
    assert pb == pytest.approx(0.25) and ps == pytest.approx(0.25) and "k" in parts
    tb, ts, _ = mechr1.channel_coat_shares([], "Cyclone", 6.0, 0.0, 0.0, 0.0, (0.05, 0.05, ()))
    assert tb == pytest.approx(0.3) and ts == pytest.approx(0.3)


def test_sand_stance_skill_with_eroding_sands_beside_the_main_gets_the_entries_left():
    import inspect

    from builder.search import assumptions, conditions

    # the entries left after the main's own Sand Stance uses
    assert mechr1.sand_left(1.0, 0.4)[0] == pytest.approx(0.6)
    assert mechr1.sand_left(0.3, 0.9)[0] == 0.0
    # the side skill's Sand Stance uses: min(its uses, the entries left); Sword Slash 1 disk, Blade Plunge 3
    assert mechr1.side_stance_disks("Sword Slash", 2.0, 0.5)[0] == pytest.approx(0.5)
    assert mechr1.side_stance_disks("Perforate", 0.2, 0.5)[0] == pytest.approx(0.2)
    assert mechr1.side_stance_disks("Blade Plunge", 1.0, 0.5)[0] == pytest.approx(1.5)
    assert mechr1.side_stance_disks("Cyclone", 1.0, 0.5)[0] == 0.0  # (a time window: not read beside the main)
    # through break_others: a Sword Slash group with Eroding Sands beside the main
    skills = [{"name": "Sword Slash", "group": 2, "supportStats": {mechr1.ERODING_STAT: 100}, "levelStats": {}}]
    rows = {2: {"name": "Sword Slash", "speed": 2.0, "Speed": 2.0, "HitChance": 100.0, "AverageHit": 10.0}}
    groups = [{"index": 2, "enabled": True, "gems": [{"name": "Sword Slash"}, {"name": "Eroding Sands"}]}]
    args = (skills, rows, groups, {"Sword Slash"}, 1, [], {}, {"Sword Slash": 2.0})
    assert conditions.break_others(*args)[0][1] == 0.0
    got = conditions.break_others(*args, sand_left=(0.5, "test"))
    assert got[0][1] == pytest.approx(50.0) and "beside the main" in got[0][2]
    # the main's spend is published before coats, and read only for the same main
    src = inspect.getsource(assumptions)
    assert "build.sand_spent = (" in src and "mechr1.sand_left(" in src and "sand_left=getattr(self.build" in         inspect.getsource(conditions)


@pytest.mark.usefixtures("arbiter_default")
def test_guided_hand_gives_1_0_boost_effects(monkeypatch):
    """MECHR5: 1.0 KeywordPopups 172: a boosted Strike's 2 Ancestors (50% less, ANCESTOR_HITS_BOSS reach the boss); any
    other boosted attack 30% more; a usage-condition Strike no Ancestors; 0.5 keeps the Slam-only 30% more."""
    from builder.search import models

    monkeypatch.setenv("POE2_RULES", "1.0")
    passive = models.Inputs(flags={"GuidedHand"})
    lines = [{"source": "passive:Guided Hand", "text": "Ancestrally Boosted Attacks deal 30% increased Damage"}]
    stats = {"Speed": 2.0, "HitChance": 100, "PhysicalHitAverage": 1000, "HeavyStunBuildupAvg": 10.0}
    strike = models.Skill("Sword Slash", attack=True, melee=True)
    mods, notes = models.guided_hand_model(passive, lines, stats, strike, strike=True)
    more = [m for m in mods if m.get("line") == "1% more Damage"]
    assert len(more) == 1 and more[0]["per"] == "GuidedHand"
    assert more[0]["scale"] == pytest.approx(models.ANCESTOR_HITS_BOSS * 50 / models.UNIT)
    assert "Ancestors" in notes[0]["value"]
    mods, notes = models.guided_hand_model(passive, lines, stats, strike, strike=True, conditioned=True)
    assert not [m for m in mods if m.get("line") == "1% more Damage"] and "usage condition" in notes[0]["value"]
    bow = models.Skill("Lightning Arrow", attack=True)
    mods, _ = models.guided_hand_model(passive, lines, stats, bow)
    more = [m for m in mods if m.get("line") == "1% more Damage"]
    assert len(more) == 1 and more[0]["scale"] == pytest.approx(30 / models.UNIT)
    monkeypatch.setenv("POE2_RULES", "0.5")
    mods, _ = models.guided_hand_model(passive, lines, stats, bow)
    assert not [m for m in mods if m.get("line") == "1% more Damage"]


def test_is_strike_reads_the_gem_tag_when_the_types_miss_it():
    from types import SimpleNamespace

    # (POE2T30132) the tool's gem data gives Sword Slash no "Strike" type; its gem carries the strike tag
    ctx = SimpleNamespace(gems={"Sword Slash": {"tags": {"strike": True, "attack": True}},
                                "Sweep": {"tags": ["attack", "slam"]}})
    assert mechr1.is_strike(ctx, "Sword Slash", ["Attack", "Melee"])
    assert mechr1.is_strike(ctx, "Other", ["Strike"])
    assert not mechr1.is_strike(ctx, "Sweep", ["Attack", "Slam"])


def test_is_strike_reads_pobs_name_for_the_strike_type_and_granted_strikes():
    from types import SimpleNamespace

    # (MECHR6) the bridge's types name the game's Strike by PoB's name MeleeSingleTarget (1.0 Global.lua alias 21);
    # a granted Strike (Maul, from a form) sits in ctx.any_gems, not ctx.gems
    ctx = SimpleNamespace(gems={}, any_gems={"Maul": {"skillTypes": ["Attack", "Melee", "MeleeSingleTarget"],
                                                       "tags": ["attack"]},
                                             "Sweep": {"skillTypes": ["Attack", "Slam"], "tags": ["slam"]}})
    assert mechr1.is_strike(ctx, "Rapid Assault", ["Attack", "Melee", "MeleeSingleTarget"])
    assert mechr1.is_strike(ctx, "Maul", [])
    assert not mechr1.is_strike(ctx, "Sweep", [])
    assert not mechr1.is_strike(ctx, None, ["Attack"])


def test_ashcaller_boosts_the_next_fire_spells_after_each_fire_infusion_gained():
    import inspect

    from builder.search import conditions, r10_models10

    m = r10_models10.ASHCALLER_BOOST.match("The next 3 Fire Spells you cast after gaining a Fire Infusion are "
                                           "Ancestrally Boosted")
    assert m and m.group(1) == "3"
    # min(1, N x gains / casts); no Fire Infusion source: 0, said
    assert r10_models10.ashcaller_share(3, 0.2, 2.0)[0] == pytest.approx(0.3)
    assert r10_models10.ashcaller_share(3, 2.0, 2.0)[0] == 1.0
    s, how = r10_models10.ashcaller_share(3, 0.0, 2.0)
    assert s == 0.0 and "no Fire Infusion source" in how
    # Conditions publishes the gains; the boost supports' share function reads them (one Boost path: 30% more)
    assert "fire_infusion_boost" in inspect.getsource(conditions.Conditions.evidence)
    assert "ashcaller_share" in inspect.getsource(r10_models10.boost_support_shares)
    # (MECHR6) Living Bomb, a Fire Infusion source (assumptions.INFUSION_SOURCES), is counted for the boost
    assert "self._infusion_supply(lines, bomb=True, elements=" in (src := inspect.getsource(conditions.Conditions.evidence))[src.index("ASHCALLER_BOOST"):][:1200]


def test_blade_plunge_disks_count_the_other_makers_blades():
    # (MECHR7: hits while held: the aimed Blade's 20 / 3 hits/s, the others' 5 hits each)
    assert mechr1.plunge_disks(2.0, 0.25, 4.0)[0] == pytest.approx(0.25 * (20 / 3 + 4.0 * 5))
    assert mechr1.plunge_disks(2.0, 0.0, 4.0)[0] == 0.0


def test_parried_more_is_added_only_where_no_pob_skill_applies_the_debuff():
    from builder.search import models

    # (MECHR6; real PoB POE2T30126 / 30127: the dual-sword Parry's box moved no FullDPS) no PoB skill carries the debuff
    plan = models.ParryPlan(0.38, 0.15, "dual swords")
    main = models.Skill(name="Sword Slash", attack=True, melee=True, skill_id="MeleeSwordSwordPlayer")
    mods, notes = models.parried_without_pob_skill(plan, [main], main)
    assert len(mods) == 1 and len(notes) == 1
    assert mods[0]["line"] == "1% more Attack Damage" and mods[0]["skill"] == "Sword Slash"
    assert abs(mods[0]["scale"] - 19.0) < 1e-6  # 50% x 38%
    # with PoB's Parry (or Refutation, Perfect Draw, ...) in the build the box applies it: nothing added
    parry = models.Skill(name="Parry", attack=True, skill_id="ParryPlayer")
    assert models.parried_without_pob_skill(plan, [main, parry], main) == ([], [])
    assert models.parried_without_pob_skill(plan, [main, models.Skill(name="Refutation")], main) == ([], [])
    # no share, no main: nothing
    assert models.parried_without_pob_skill(models.ParryPlan(0.0, 0.0, "x"), [main], main) == ([], [])
    assert models.parried_without_pob_skill(plan, [main], None) == ([], [])


def test_sitting_sand_disks_hit_while_held_and_moving_disks_get_an_every_hit_row():
    """(MECHR7, the manager 16 Dec 13:12 row 1; an UNDERCOUNT before) Blade Plunge's disks don't move and hit every 0.15 s
    while the channel is held (its 150 ms disk = its 150 ms hit interval, the text "for as long as you hold the Skill").
    2 plunges/s, Limit 10: plunge.best_channel takes 3 plunges (0.5 s each); Blades from plunges 1 / 2 / 3 are held
    1.0 / 0.5 / 0 s: 6 / 3 / 1 hits (at least one); 3 Blades each: 30 hits a channel, 20 a second; the aimed Blade's
    (1 of 3) on the boss: 6.67 hits/s x the Sand share. The other makers' Blades: held half the 1.5 s channel, 5 hits."""
    rate, most, how = mechr1.plunge_disks(2.0, 1.0)
    assert rate == pytest.approx(20 / 3) and most == 7.0 and "6/3/1 hits" in how and "all 3: 20.00 hits/s" in how
    assert mechr1.plunge_disks(2.0, 0.5, 1.0)[0] == pytest.approx(0.5 * (20 / 3 + 1.0 * 5))
    # no Sand Stance use / no plunges: no disks
    assert mechr1.plunge_disks(2.0, 0.0)[0] == 0.0 and mechr1.plunge_disks(0.0, 1.0)[0] == 0.0
    # a bigger Limit lets the channel run longer: more hits a plunge
    assert mechr1.plunge_disks(2.0, 1.0, 0.0, 20)[0] > rate
    # Eroding Sands reads hits a second
    line = conditions_mod().BREAK_STATS[mechr1.ERODING_STAT].format("100")
    got = conditions_mod()._armour_break_source(line, {"Speed": 1.0, "_sand_disks": (rate, most, how)})
    assert got[0] == pytest.approx(100 * rate) and "disk hits/s on the boss" in got[3]
    # a moving disk's most hits: a hit at 0, 150, 300 ... ms before it ends (Perforate's 0.4 s mini disk: at most 3)
    assert mechr1.disk_max_hits(0.4) == 3 and mechr1.disk_max_hits(1.2) == 8 and mechr1.disk_max_hits(1.4) == 10
    assert mechr1.variant_disks("Perforate", 2.0, {"sand": 0.5})[1] == 3
    # the every-hit row now covers Perforate's and Sword Slash's added disks too (the headline stays one hit)
    sets = [{"label": "Strikes", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Drill", "TotalDPS": 120.0, "Speed": 1.0},
            {"label": "Sand Disks", "TotalDPS": 10.0, "Speed": 1.0}]
    mods, notes = mechr1.stance_variant_model("Perforate", "Strikes", sets, {"plain": 0.0, "sand": 1.0})
    assert mods[0]["value"] == pytest.approx(30.0)  # (the headline: Drill 120 + one disk hit 10, against 100)
    assert "row, every disk's hits landing: x1.500" in notes[0]["basis"]  # (120 + 3 x 10)


def conditions_mod():
    from builder.search import conditions

    return conditions


def test_buried_blades_ancestrally_boosted_raise_the_blades_own_eruptions_only(monkeypatch):
    """(MECHR7, the manager 16 Dec 13:12 row 2; an UNDERCOUNT before: nothing read the sword implicit) 1.0 KW 172: a
    Boosted non-Strike has 30% more damage; the Buried Blades' own eruptions (Earthrend's, the Blackguard's) get it, Blade
    Plunge's explosions (its own "Explosion" set) don't."""
    import inspect
    from types import SimpleNamespace

    from builder.preview import plunge, skills
    from builder.search import r10_models10

    line = "Buried Blades are Ancestrally Boosted"
    assert mechr1.buried_boost([line])[0] == pytest.approx(1.3) and mechr1.buried_boost(["x"]) == (1.0, "")
    main = SimpleNamespace(name="Earthrend")
    stats = {"AverageHit": 100.0, "Speed": 1.0}
    stub = SimpleNamespace(call=lambda what, **kw: {"groups": []})  # (no Duplicity group; the Blade lines monkeypatched)
    monkeypatch.setattr(r10_models10, "build_lines", lambda build: [])
    mods, notes, _ = skills.skill_model(stub, main, stats)
    assert mods[0]["value"] == pytest.approx(100.0) and notes[0]["value"] == "x2.00"
    monkeypatch.setattr(r10_models10, "build_lines", lambda build: [line])
    mods, notes, _ = skills.skill_model(stub, main, stats)
    assert mods[0]["value"] == pytest.approx(130.0) and notes[0]["value"] == "x2.30" and "KW 172" in notes[0]["basis"]
    # the Blackguard's Blades read it; Blade Plunge's explosions don't
    from builder.preview import master_at_arms

    assert "buried_boost" in inspect.getsource(master_at_arms.maa_model)
    assert "buried_boost" not in inspect.getsource(plunge)


def test_the_dual_sword_parry_sweep_has_its_own_level_from_the_character_level():
    """(MECHR7, the manager 16 Dec 13:12 row 3; RESEARCH117 A8) ParrySwordPlayer is its own skill, levelled by PoB's rule
    (the highest level the character level allows, up to 20); Sword Slash's own level only divides its multiplier out."""
    import inspect

    from builder.search import assumptions

    assert mechr1.sword_parry_level(90) == 20 and mechr1.sword_parry_level(52) == 13 and mechr1.sword_parry_level(1) == 1
    assert mechr1.sword_parry_level(0) == 20  # (unread: the project's level-20 rule)
    # Sword Slash scored at level 1 (its gem's), the sweep at the character's 20: 1000 / 100% x 116%
    hit, how = mechr1.sword_parry_hit(1000.0, 1, 20)
    assert hit == pytest.approx(1160.0) and "the sweep at level 20, the character level's" in how
    assert mechr1.sword_parry_hit(1000.0, 20, 20)[0] == pytest.approx(mechr1.sword_parry_hit(1000.0, 20)[0])
    assert "sword_parry_level(" in inspect.getsource(assumptions.parry_retaliation)


def test_living_bombs_fire_infusions_count_in_every_conditions_infusion_reader():
    """(MECHR7, the manager 16 Dec 13:12 row 4; an UNDERCOUNT before) _infusion_consumed, verisium_shortfall and the
    Ignited Ground reader called _infusion_supply without bomb=True: c269800e6 added the flag off to keep the old
    behaviour, no reason given; Assumptions.infusion_share counts Living Bomb. Every reader now counts it."""
    import inspect

    from builder.search import conditions

    src = inspect.getsource(conditions.Conditions)
    assert "self._infusion_supply(lines)" not in src
    assert src.count("self._infusion_supply(lines, bomb=True, elements=") >= 6


def test_parried_magnitude_lines_scale_the_parried_more_without_a_pob_skill():
    """(MECHR7, the manager 16 Dec 13:12 row 5; an UNDERCOUNT before) PoB reads ParryDebuffMagnitude only through a Parry
    skill; where none applies Parried, the build's Magnitude lines scale the 50% here."""
    from builder.search import models

    assert models.parried_magnitude(["50% increased Parried Debuff Magnitude", "(x)",
                                     "10% reduced Parried Debuff Magnitude"])[0] == pytest.approx(1.4)
    assert models.parried_magnitude([]) == (1.0, "")
    plan = models.ParryPlan(0.4, 0.15, "dual swords")
    main = models.Skill(name="Sword Slash", attack=True, melee=True, skill_id="MeleeSwordSwordPlayer")
    mods, notes = models.parried_without_pob_skill(plan, [main], main, ["50% increased Parried Debuff Magnitude"])
    assert mods[0]["scale"] == pytest.approx(50 * 1.5 * 0.4) and "75% more (+50% Parried Debuff Magnitude" in notes[0]["basis"]
    assert models.parried_without_pob_skill(plan, [main], main)[0][0]["scale"] == pytest.approx(20.0)


def test_bastion_raise_shield_parried_steps_aside_for_any_parried_source():
    """(MECHR7, AUDIT100's NIT on f3528b9f2) Raise Shield's Parried and the dual-sword Parry / Greentusk Engage's own 50%
    line would count one debuff twice: raised_model takes `parried` (parry_sourced) as it takes Parry / Refutation."""
    import inspect

    from builder.search import assumptions, models

    main = models.Skill("Strike", attack=True)
    shield = models.Skill(models.RAISE_SHIELD, attack=True)
    texts = ["Blind Enemies 3 metres in front of you every 0.25 seconds while your Shield is raised",
             "Raise Shield inflicts Parried on Hit"]
    mods, notes = models.raised_model([shield, main], texts, 2.0, main, parried=True)
    assert not any(m.get("line") == "1% more Attack Damage" for m in mods)
    assert any("already Parries the boss" in n["basis"] for n in notes)
    assert "parried=parry_src" in inspect.getsource(assumptions)


def test_blade_plunge_explosions_read_the_1_0_tables_at_its_gem_level():
    from types import SimpleNamespace

    from builder.preview import plunge

    # (MECHR7, an OVERCOUNT: poe2db's provisional 244 / 155 = 1.57 and x2 primed) 1.0's Explosion set over the plunge's
    assert plunge.explosion_ratio(20) == pytest.approx(1.20 / 0.94)
    assert plunge.explosion_ratio(13) == pytest.approx(0.78 / 0.66)
    assert plunge.explosion_ratio(None) == plunge.explosion_ratio(20)
    assert plunge.explosion_ratio(99) == pytest.approx(4.34 / 2.48)
    assert plunge.PRIMED_MORE == 2.5
    stats = {"AverageHit": 1000.0, "Speed": 2.0, "HitChance": 100.0}
    at13 = plunge.plunge_model(None, SimpleNamespace(name="Blade Plunge", gem_level=13), stats)
    at20 = plunge.plunge_model(None, SimpleNamespace(name="Blade Plunge", gem_level=20), stats)
    # (6 unprimed explosions an attack time under 1.0.0's Limit of 10, test_newd1; REL11: under the live build's Limit)
    units = plunge.best_channel(2.0, plunge.blade_limit())[1]
    assert units == 6.0 or plunge.blade_limit() > 10
    assert at13[2] == pytest.approx(2.0 * units / 3 * 1000 * 0.78 / 0.66)
    assert at20[2] / at13[2] == pytest.approx((1.20 / 0.94) / (0.78 / 0.66))
    assert "gem level 13" in at13[1][0]["basis"] and "150% more" in at13[1][0]["basis"]


def test_moving_sand_disks_hit_the_boss_by_their_path(monkeypatch):
    # (MECHR7; the manager's RULING 16 Dec 15:35, RESEARCH118 V1) a moving disk's headline hits from its path: 2.6 m x
    # (1 + the build's Sand Disk Travel Distance), decelerating over its life, against the boss in melee
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert mechr1.disk_travel_pct(["15% increased Sand Disk Travel Distance", "20% reduced Sand Disk Travel Distance",
                                   "10% increased Area of Effect"]) == (-5.0, "+15% -20%")
    # RESEARCH118's worked examples: Sand Scour's 0.7 m disk, 1 m ahead: a big boss takes every tick, a small one fewer
    assert mechr1.disk_path_hits(1.4, 0.7, 1.0, 0.0, 1.5) == 10
    assert 4 <= mechr1.disk_path_hits(1.4, 0.7, 1.0, 0.0, 0.5) <= 6
    # a longer path carries the disk past a small boss sooner; never more ticks than its life holds
    assert mechr1.disk_path_hits(1.4, 0.7, 1.0, 45.0, 0.3) < mechr1.disk_path_hits(1.4, 0.7, 1.0, 0.0, 0.3)
    assert mechr1.disk_path_hits(1.2, 0.9, 0.0, 0.0, 9.0) <= 8 and mechr1.disk_path_hits(0.4, 0.5, 1.0, 0.0, 9.0) <= 3
    hits, how = mechr1.disk_path_model("Sand Scour", [], 1.5)
    assert hits == {"Sand Disks": 10} and "LOW-MEDIUM" in how and "2.6 m" in how
    assert mechr1.disk_path_model("Spark", [], 1.5) == ({}, "")
    # the headline takes the path's hits; the 1-hit and every-hit rows either side
    sets = [{"label": "Strike", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Sand Disk", "TotalDPS": 30.0, "Speed": 1.0}]
    shares = {"plain": 0.5, "sand": 0.5}
    one, _ = mechr1.stance_variant_model("Sword Slash", "Strike", sets, shares)
    assert abs(one[0]["value"] - 15.0) < 1e-6  # 0.5 x 100 + 0.5 x 130 = 115
    mods, notes = mechr1.stance_variant_model("Sword Slash", "Strike", sets, shares, path=({"Sand Disk": 4}, "HOW"))
    assert abs(mods[0]["value"] - 60.0) < 1e-6  # 0.5 x 100 + 0.5 x (100 + 4 x 30) = 160
    basis = notes[0]["basis"]
    assert "HOW" in basis and "ONE hit a disk x1.150" in basis and "x2.500" in basis  # every hit: 10 x 30
    # the path never passes the disk's ticks (DISK_MAX_HITS)
    capped, _ = mechr1.stance_variant_model("Sword Slash", "Strike", sets, shares, path=({"Sand Disk": 99}, "HOW"))
    assert abs(capped[0]["value"] - 150.0) < 1e-6


def test_a_pressed_side_skill_with_no_use_speed_gets_no_presses_not_a_crash():
    # (MECHR7, the manager 16 Dec 16:11; POE2T30143: Gladiator's Prowess pressed as a side skill, use speed 0 ->
    # ZeroDivisionError in inner.press_sync) no presses, a note
    from types import SimpleNamespace
    from builder.search import models
    from builder.search.inner import Search
    prowess = "Gladiator's Prowess"
    groups = [{"index": 1, "main": False, "enabled": True, "fullDPS": False, "fromItem": False,
               "gems": [{"name": prowess, "support": False, "enabled": True}]}]
    gem = {"name": prowess, "support": False, "skillTypes": ["Attack"]}
    objective = SimpleNamespace(full=False, press_busy=0.0, upkeep_busy=0.0, upkeep_rates={})
    setattr(objective, models.PRESS_CHOICES, {prowess: 0.5})
    build = SimpleNamespace(objective=objective, groups=lambda: groups,
                            ctx=SimpleNamespace(gems={prowess: gem}, all_gems={prowess: gem}))
    search = Search.__new__(Search)
    search.build = build
    search.press_rows = {prowess: {"row": {"index": 1, "name": prowess, "speed": 0.0}}}
    search.upkeep_sync = lambda: False
    assert search.press_sync() is True  # (the choice dropped: a change)
    assert objective.press_busy == 0.0 and models.press_choices(build) == {}
    assert objective.press_no_speed == [prowess]
    note = models.press_no_speed_note(objective)
    assert prowess in note["value"] and "UNDERCOUNT" in note["basis"]
    assert models.press_no_speed_note(SimpleNamespace(press_no_speed=[])) is None


def test_eroding_sands_with_sand_scour_as_main_counts_each_disks_path_hits():
    # (MECHR7, the manager 16 Dec 16:11 row 2: one hit a disk was an UNDERCOUNT) frenzy_disks' disks as path hits
    from builder.search import mechr1
    got = mechr1.frenzy_disks("Sand Scour", 1.0, 0.5)  # 3 disks a Frenzy use x 0.5/s
    assert got[0] == 1.5
    big = mechr1.path_disk_hits(got, "Sand Scour", [], 1.5)
    assert big[0] == 1.5 * 10 and "from its path" in big[2]
    small = mechr1.path_disk_hits(got, "Gladiator's Prowess", [], 0.3)
    assert small[0] == 1.5 * mechr1.disk_path_hits(1.4, 0.7, 1.0, 0.0, 0.3)
    assert mechr1.path_disk_hits((0.0, 10, "none"), "Sand Scour", [], 1.5) == (0.0, 10, "none")
    assert mechr1.path_disk_hits(got, "Spark", [], 1.5) == got
    # eroding_break reads the path's hits and doesn't call them one a disk
    text = mechr1.eroding_break("Hits from Sand Disks created by Supported Skills Break 100 Armour",
                                {"_sand_disks": big})
    assert text[0] == 100 * 15 and "read as one hit" not in text[3]


def test_wind_blade_consumer_dash_pops_the_waiting_blades():
    """(MECHR8) Rending Dash / Siege of Sands / Time set the main's Wind Blades off as though they stored m% more."""
    f = mechr1.wind_blade_dash_dps
    # fast hits: 4 hits/s x 1 blade, 200 stored each: F 2.5 s, C 4.5 s. A dash every 4 s (<= C): 10 popped at x4.75
    dps, act, row = f(4.0, 1, 1000, 0.25, 375)
    assert dps == pytest.approx(10 * 200 * 4.75 / 4) and act == pytest.approx(2.5) and row == pytest.approx(dps)
    # a dash every 10 s (> C): the natural cycles go on, one cycle a dash popped at +375%
    dps, act, row = f(4.0, 1, 1000, 0.1, 375)
    assert dps == pytest.approx(2000 / 4.5 + 0.1 * 10 * 200 * 3.75)
    assert row == pytest.approx(2000 / 4.5 + 0.1 * (5 * 2.5 + 20) / 4.5 * 200 * 3.75) and row < dps
    # continuous where the dash gap equals the cycle
    a = f(4.0, 1, 1000, 1 / 4.5 + 1e-9, 375)[0]
    b = f(4.0, 1, 1000, 1 / 4.5 - 1e-9, 375)[0]
    assert a == pytest.approx(b, rel=1e-6)
    # slow hits (2.5 s apart): a dash right after a hit pops its blade at +375%; the row: a random moment
    dps, act, row = f(0.4, 1, 1000, 0.25, 375)
    assert dps == pytest.approx(80 + 0.25 * 200 * 3.75) and row == pytest.approx(80 + 0.25 * 0.8 * 200 * 3.75)
    # no consumer use: the plain blades
    assert f(4.0, 1, 1000, 0.0, 375)[0] == pytest.approx(2000 / 4.5)
    assert f(0.0, 1, 1000, 0.25, 375) == (0.0, 0.0, 0.0)


def test_wind_blade_model_reads_the_side_consumers(monkeypatch):
    from builder import rules10
    monkeypatch.setattr(rules10, "on", lambda: True)
    row = {"TotalDPS": 4000.0, "AverageHit": 1000.0, "CritChance": 0.0, "PhysicalHitAverage": 1000.0,
           "PhysicalCritAverage": 2000.0}
    plain = mechr1.wind_blade_model("Ice Strike", True, 1, [], row)[0][0]["value"]
    mods, notes = mechr1.wind_blade_model("Ice Strike", True, 1, [], row, [("Rending Dash", 0.25, 375.0)])
    assert mods[0]["value"] == pytest.approx(100 * 2375 / 4000, abs=1e-3) and mods[0]["value"] > plain
    assert "Rending Dash" in notes[0]["basis"] and "without it" in notes[0]["play"]
    # an unused consumer adds nothing and says so; the main itself is never its own consumer
    mods, notes = mechr1.wind_blade_model("Ice Strike", True, 1, [], row, [("Rending Dash", 0.0, 375.0)])
    assert mods[0]["value"] == pytest.approx(plain) and "isn't used" in notes[0]["basis"]
    mods, _ = mechr1.wind_blade_model("Siege of Sands", True, 1, [], row, [("Siege of Sands", 0.5, 250.0)])
    assert mods[0]["value"] == pytest.approx(plain)
    # two consumers: one stream, uses summed, magnitude weighted by uses
    mods, _ = mechr1.wind_blade_model("Ice Strike", True, 1, [], row,
                                      [("Rending Dash", 0.125, 375.0), ("Siege of Sands", 0.125, 250.0)])
    assert mods[0]["value"] == pytest.approx(100 * mechr1.wind_blade_dash_dps(4.0, 1, 1000, 0.25, 312.5)[0] / 4000,
                                             abs=1e-3)


def test_rending_dash_consumes_the_boss_blood_loss_as_life_loss():
    """(MECHR8) Rending Dash: 100% of the boss's Blood Loss Consumed a dash, 50% of it lost as Life."""
    dash = [("Rending Dash", 0.2, {mechr1.DASH_CONSUME_STAT: 100, mechr1.DASH_LOSS_STAT: 50})]
    dps, notes = mechr1.dash_blood_loss("Sword Slash", dash, 1000.0, 0.0, 0.0)
    assert dps == pytest.approx(500.0) and "Bleed DPS" in notes[0]["basis"] and "without it" in notes[0]["play"]
    # the "causes Blood Loss" hit lines add their share of the main's Physical hit DPS
    dps, _ = mechr1.dash_blood_loss("Sword Slash", dash, 1000.0, 2000.0, 0.1)
    assert dps == pytest.approx(0.5 * (1000 + 200))
    # any rate above 0 takes it all (READING: no decay); levelStats missing: the 1.0 constants
    assert mechr1.dash_blood_loss("Sword Slash", [("Rending Dash", 0.01, {})], 1000.0, 0.0, 0.0)[0] == pytest.approx(500)
    # not used, no Bleed, a Blood Hunt main, no dash: 0
    assert mechr1.dash_blood_loss("Sword Slash", [("Rending Dash", 0.0, {})], 1000.0, 0.0, 0.0)[0] == 0.0
    assert mechr1.dash_blood_loss("Sword Slash", dash, 0.0, 2000.0, 0.0)[0] == 0.0
    assert mechr1.dash_blood_loss("Blood Hunt", dash, 1000.0, 0.0, 0.0)[0] == 0.0
    assert mechr1.dash_blood_loss("Sword Slash", [], 1000.0, 0.0, 0.0) == (0.0, [])


def test_slicing_winds_buff_adds_wind_blades_on_sword_attacks(monkeypatch):
    """(MECHR8) Slicing Winds' buff: 1 Wind Blade a Sword Attack hit while up (gem-10's uptime, build.slicing_winds_up)."""
    from types import SimpleNamespace
    from builder import rules10
    monkeypatch.setattr(rules10, "on", lambda: True)
    row = {"TotalDPS": 4000.0, "AverageHit": 1000.0, "CritChance": 0.0, "PhysicalHitAverage": 1000.0,
           "PhysicalCritAverage": 2000.0}
    # the buff alone, up half the fight: 0.5 blades a hit on average
    mods, notes = mechr1.wind_blade_model("Sword Slash", True, 0.5, [], row, slicing_up=0.5)
    assert mods[0]["value"] == pytest.approx(100 * mechr1.wind_blade_dps(4.0, 0.5, 1000) / 4000, abs=1e-3)
    assert "Slicing Winds' buff up 50%" in notes[0]["basis"] and "Wind Blades support" not in notes[0]["basis"]
    mods, notes = mechr1.wind_blade_model("Sword Slash", True, 1.5, [], row, slicing_up=0.5)
    assert "the Wind Blades support, Slicing Winds' buff up 50%" in notes[0]["basis"]
    mods, notes = mechr1.wind_blade_model("Sword Slash", True, 1, [], row)
    assert "Slicing Winds' buff not up" in notes[0]["basis"]
    sword = SimpleNamespace(equipped={"Weapon 1": SimpleNamespace(type="One Hand Sword")})
    axe = SimpleNamespace(equipped={"Weapon 1": SimpleNamespace(type="One Hand Axe")})
    attack = Skill("Sword Slash", 1, attack=True)
    assert mechr1.is_sword_attack(sword, attack) and not mechr1.is_sword_attack(axe, attack)
    assert not mechr1.is_sword_attack(sword, Skill("Spark", 1)) and not mechr1.is_sword_attack(SimpleNamespace(), attack)


def test_full_dps_entry_asks_pob_when_build_stats_has_no_skill_dps():
    """(MECHR8; POE2T30166) build.stats holds SkillDPS only under a Full DPS objective: ask PoB otherwise."""
    from builder.search.assumptions import full_dps_entry

    class Fake:
        def __init__(self, stats):
            self.stats, self.calls = stats, 0

        def call(self, what, fields=()):
            self.calls += 1
            return {"SkillDPS": [{"name": "Best Bleed DPS", "dps": 23.0}, {"name": "Blood Hunt", "dps": 54.0}]}

    off = Fake({"FullDPS": 82.0})
    assert full_dps_entry(off, "Best Bleed DPS") == pytest.approx(23.0) and off.calls == 1
    on = Fake({"SkillDPS": [{"name": "Best Bleed DPS", "dps": 40.0}]})
    assert full_dps_entry(on, "Best Bleed DPS") == pytest.approx(40.0) and on.calls == 0
    assert full_dps_entry(on, "Best Poison DPS") == 0.0


def test_queens_procession_built_is_priced_from_pobs_row_at_the_sprint_share(monkeypatch):
    """(MECHR8) The bridge builds the 1.0 swarm from Devotion to the King; its rows price PoB's own hit: per use
    TotalDPS / speed, one hit per repeat interval (PoB's cooldown), x the bout's average stack more, over the bout's share
    of a bout + 6 s cycle, against the main skill; labelled "needs the quest"."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    # level 20 (character 90): self-hit 49; 0.65 x 49 x 1.5 x 2 / T = 1 / 10.5 -> stun at tick 11, 10 ticks a bout. (REL11: the
    # x2 is the live build's own, so the bout stays 10 ticks on 1.0.1, whose self-hits stun more)
    from builder.search import live_stats

    more = 1 + live_stats.value("QueensProcessionReservationPlayer", "locust_dash_self_hit_stun_multiplier_+%_final", 100) / 100
    assert more == 2 or live_stats.since_1_0_1()
    from builder.search import models

    hit = sum(models.queens_procession_row_10(20)[:2]) / 2
    assert hit == 49 or live_stats.since_1_0_1()
    stats = {"StunThreshold": 0.65 * hit * 1.5 * more * 10.5}
    row = {"name": "Queen's Procession", "TotalDPS": 1000.0, "speed": 2.0, "cooldown": 0.33}

    rows = models.queens_procession_model(90, stats, 1000.0, pob_row=row)
    rate = 1 / 0.33
    swarm = 500.0 * 1.09 * rate
    bout = 10 / rate
    share = bout / (bout + 6.0)
    assert rows[0]["added"] == pytest.approx(share * (swarm - 1000.0), abs=1e-6)
    assert "needs the quest" in rows[0]["label"] and "_ticks" not in rows[0] and "_how" not in rows[0]
    # the swarm doesn't beat the main skill: 0
    low = models.queens_procession_model(90, stats, 5000.0, pob_row=row)[0]
    assert low["added"] == 0 and low["value"] == 0
    # unbuilt (no row): the old rows, no private keys left
    old = models.queens_procession_model(90, stats, 1000.0)[0]
    assert "added" not in old and "_mult" not in old


def test_qp_level_ratio_matches_pob_built_row():
    """(MECHR9, POE2T30171) PoB levels the built Queen's Procession 20 -> 23 under "+3 to Level of all Skills"; its row's
    TotalDPS went 10.73 -> 12.36: the BaseMultiplier ratio QP_10 holds for 23 / 20."""
    from builder.search import models

    ratio = (1 + models.QP_10[23][2] / 10000) / (1 + models.QP_10[20][2] / 10000)
    assert abs(ratio - 12.364550289 / 10.726861509) < 0.002


def test_arena_blood_loss_reads_the_skill_stat_or_the_grant():
    """(MECHR9) Blood of the Arena's 20% of Physical hit damage as Blood Loss: from PoB's built skill (its level stats),
    else from the grant line; disabled or absent: 0."""
    stat = mechr1.ARENA_STAT
    got, how = mechr1.arena_blood_loss([{"name": "Blood of the Arena", "levelStats": {stat: 25}}], [])
    assert got == pytest.approx(0.25) and "PoB's skill" in how
    assert mechr1.arena_blood_loss([{"name": "Blood of the Arena", "levelStats": {}}], [])[0] == pytest.approx(0.20)
    assert mechr1.arena_blood_loss([{"name": "Blood of the Arena", "disabled": True}],
                                   ["Grants Skill: Blood of the Arena"])[0] == 0.0
    assert mechr1.arena_blood_loss([], ["Grants Skill: Blood of the Arena"])[0] == pytest.approx(0.20)
    assert mechr1.arena_blood_loss([{"name": "Sand of the Dunes"}], ["20% increased Damage"]) == (0.0, "")


def test_arena_blood_loss_is_off_under_the_0_5_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert mechr1.arena_blood_loss([], ["Grants Skill: Blood of the Arena"]) == (0.0, "")


def test_arena_share_feeds_the_dash_blood_loss():
    """(MECHR9) the share adds to the hit share Rending Dash's Consume reads: 20% of 100 Physical hit DPS x 50%."""
    dps, _ = mechr1.dash_blood_loss("Sword Slash", [("Rending Dash", 0.2, {})], 0.0, 100.0, 0.20)
    assert dps == pytest.approx(10.0)


def test_bloodhound_fill_counts_hit_blood_loss():
    """(MECHR9, the manager 19:22; an UNDERCOUNT) Blood Loss from hits (the HIT_BLOOD_LOSS lines, Blood of the Arena)
    adds to the Mark's buildup: 20% of 100 Physical a hit x 2 hits/s = 40/s beside 60 Bleed DPS."""
    from builder.search import models

    base = {"BleedDPS": 60.0, "HeavyStunPerDamage": 0.01, "PhysicalHitAverage": 100.0, "Speed": 2.0, "HitChance": 100,
            "_main_share": 1.0}
    before, _ = models.bloodhound_fill(base)
    after, how = models.bloodhound_fill({**base, models.HIT_BLOOD_KEY: 0.20})
    assert after == pytest.approx(before * 100 / 60) and "+ hits" in how
    # hits alone, no Bleeding, still fill it
    assert models.bloodhound_fill({**base, "BleedDPS": 0.0, models.HIT_BLOOD_KEY: 0.20})[0] > 0


def test_hit_blood_loss_share_reads_lines_and_arena():
    from builder.search import models

    lines = ["15% of Physical damage dealt by your Hits causes Blood Loss", "20% increased Damage"]
    assert models.hit_blood_loss_share(lines, []) == pytest.approx(0.15)
    assert models.hit_blood_loss_share(lines, [Skill("Blood of the Arena", 5)]) == pytest.approx(0.35)
    assert models.hit_blood_loss_share([], [Skill("Sand of the Dunes", 5)]) == 0.0


def test_mark_model_publishes_the_marks_cast_rate():
    """(MECHR9, POE2T30175) mark_model's Mark note carries the uses it casts the Mark at (MARK_PRESSES_KEY), 1 / its
    application period, so the Mana cost cap charges the Mark at them, not at its cooldown (0.797/s there vs 1 / 8 s)."""
    from builder.search import models

    main = Skill("Boneshatter", group=1, attack=True, melee=True, cast_time=1.0)
    mark = Skill("Bloodhound's Mark", group=2, cast_time=0.5, cooldown=0.5)
    stats = {"BleedDPS": 0.0, "HeavyStunBuildupAvg": 5.0, "CritChance": 0, "PhysicalHitAverage": 2000.0,
             "Speed": 2.0, "HitChance": 100}
    _, notes = models.mark_model([main, mark], stats, main)
    cast = next(n[models.MARK_PRESSES_KEY] for n in notes if models.MARK_PRESSES_KEY in n)
    assert set(cast) == {"Bloodhound's Mark"}
    assert 0 < cast["Bloodhound's Mark"] < 1 / 0.5  # (once an application, never at its 0.5 s cooldown)


def test_side_mana_spend_charges_a_mark_at_its_models_rate():
    """(MECHR9) side_mana_spend reads build.item_presses' rate for the Mark (model_press_rates), not its cooldown."""
    from builder.search import assumptions, models

    class B:
        def __init__(self):
            setattr(self, models.ITEM_PRESSES, {"Bloodhound's Mark": (0.125, "cast as mark_model applies it")})

        def main_group(self):
            return {"index": 1}

        def groups(self):
            return [{"index": 1, "gems": [{"name": "Blood Hunt"}]}, {"index": 2, "gems": [{"name": "Bloodhound's Mark"}]}]

        def call(self, what, **kw):
            return {"rates": [{"index": 2, "name": "Bloodhound's Mark", "manaCost": 79.0, "speed": 0.797,
                               "cooldown": 1.25}]}

    spend, how = assumptions.side_mana_spend(B())
    assert spend == pytest.approx(79.0 * 0.125) and "its own model" in how


def test_a_second_greentusk_gives_each_parried_two_consuming_uses(monkeypatch):
    """(FIX6, U442) One in each hand, alternating: the main hand's hits consume without removing, the off hand's Engage puts Parried
    on and removes it: two uses on a Parried boss for each Parried, where one in the off hand alone has one."""
    from builder import rules10
    from builder.search import mechr1
    monkeypatch.setattr(rules10, "on", lambda: True)
    key, use, main_key = mechr1.GREENTUSK_ENGAGE_KEY, mechr1.GREENTUSK_ENGAGE_USE, mechr1.GREENTUSK_ENGAGE_MAIN
    text, hands = "Hits do not remove the Parried Debuff while in your Main Hand", {"MainHandHitChance": 100.0, "OffHandHitChance": 100.0}
    pair = [{"text": text, "source": "item:Weapon 1"}, {"text": text, "source": "item:Weapon 2"}]
    both, off = mechr1.greentusk_keep(pair, hands, 0.0), mechr1.greentusk_keep(pair[1:], hands, 0.0)
    assert both == 0.5 and off == 0.0
    lasts = {key: 2.0, use: 0.5, main_key: 1.0}
    two, one = (mechr1.greentusk_engage_option(lasts, 2.0, True, keep, 0.5) for keep in (both, off))
    assert two[1] == pytest.approx(2 / 4) and one[1] == pytest.approx(1 / 3)  # (two uses in the 1 s that he is immune)
    assert "a second Greentusk" not in two[3]
