"""MECH124 (MECH-A), pure: AUDIT48 A48-11, the side minions' hits on the boss's bars and ailments
(conditions.side_minion_rows' note)."""

from __future__ import annotations

import math

import pytest

from builder.search import conditions, models


def _skill(name: str, group: int, **summon) -> models.Skill:
    return models.Skill(name, group, summon={"persistent": True, "limit": 3, "duration": 0, **summon})


WARRIOR_MINION = {"HitChance": 90.0, "CritChance": 5.0, "Speed": 1.5, "HeavyStunBuildupAvg": 2.0,
                  "PhysicalHitAverage": 1000.0, "PhysicalCritAverage": 2000.0}
MAGE_MINION = {"HitChance": 100.0, "Speed": 0.8, "ShockChancePerHit": 25.0, "ShockDuration": 4.0,
               "ShockEffectMod": 1.0, "FreezeBuildupAvg": 3.0, "ColdHitAverage": 500.0}


def test_a_persistent_side_minion_groups_hits_are_its_count_x_pobs_minion_speed():
    rates = [{"index": 2, "active": 1, "name": "Skeletal Warrior", "minion": WARRIOR_MINION}]
    rows, groups, how = conditions.side_minion_rows(rates, {(2, 1): _skill("Skeletal Warrior", 2)}, main_index=1)
    row = rows[(2, "minions")]
    assert row["triggered"] is True and row["speed"] == pytest.approx(3 * 1.5)
    assert row["HeavyStunBuildupAvg"] == 2.0 and row["name"] == "Skeletal Warrior (minions)"
    assert groups == [{"index": (2, "minions"), "gems": [{"name": "Skeletal Warrior (minions)"}]}]
    assert "its minion limit 3" in how


def test_the_main_group_and_groups_without_a_scored_minion_are_left_out():
    rates = [{"index": 1, "active": 1, "minion": WARRIOR_MINION}, {"index": 3, "active": 1}]
    skills = {(1, 1): _skill("Skeletal Warrior", 1), (3, 1): _skill("Skeletal Brute", 3)}
    assert conditions.side_minion_rows(rates, skills, main_index=1)[0] == {}


def test_temporary_minions_stand_by_their_uses_and_none_without_uses():
    skill = models.Skill("Summon Thing", 2, summon={"persistent": False, "limit": 4, "duration": 10.0})
    rates = [{"index": 2, "active": 1, "triggered": True, "speed": 0.2, "minion": WARRIOR_MINION}]
    rows, _, how = conditions.side_minion_rows(rates, {(2, 1): skill}, main_index=1)
    assert rows[(2, "minions")]["speed"] == pytest.approx(min(4, 0.2 * 10) * 1.5)
    rates = [{"index": 2, "active": 1, "speed": 0.0, "minion": WARRIOR_MINION}]
    rows, _, how = conditions.side_minion_rows(rates, {(2, 1): skill}, main_index=1, choices={})
    assert rows == {} and "0 minions" in how


def test_raise_zombie_is_a_labelled_gap_here():
    skill = models.Skill(models.RAISE_ZOMBIE, 2, summon={"persistent": False, "limit": 10, "duration": 20.0})
    rows, _, how = conditions.side_minion_rows([{"index": 2, "active": 1, "minion": WARRIOR_MINION}],
                                               {(2, 1): skill}, main_index=1)
    assert rows == {} and "GAP" in how


def test_side_minions_fill_the_bosss_bars_and_shock_it():
    rates = [{"index": 2, "active": 1, "minion": WARRIOR_MINION}, {"index": 3, "active": 1, "minion": MAGE_MINION}]
    skills = {(2, 1): _skill("Skeletal Warrior", 2), (3, 1): _skill("Skeletal Storm Mage", 3, limit=2)}
    rows, groups, _ = conditions.side_minion_rows(rates, skills, main_index=1)
    names = {g["gems"][0]["name"] for g in groups}
    fill = conditions.buildup_others(rows, groups, names, 1)
    # (Heavy Stun: 4.5 uses/s x 90% hit x 2% a hit, all Physical; Freeze: 1.6 x 100% x 3%)
    assert fill["HeavyStun"] == pytest.approx(4.5 * 0.9 * 0.02)
    assert fill["Freeze"] == pytest.approx(1.6 * 0.03)
    shocks, mags, _ = conditions.shock_others(rows, groups, names, 1)
    assert shocks == [("Skeletal Storm Mage (minions)", pytest.approx(1.6), pytest.approx(0.25), 4.0)]


def test_side_minions_chill_through_their_own_rows_only():
    chill = {"HitChance": 100.0, "Speed": 1.0, "ChillChanceOnHit": 100.0, "ChillEffectMod": 1.0,
             "ChillHitDamage": 1e9, "ChillCritDamage": 1e9, "ColdHitAverage": 1e9}
    rows, groups, _ = conditions.side_minion_rows([{"index": 2, "active": 1, "minion": chill}],
                                                  {(2, 1): _skill("Skeletal Frost Mage", 2, limit=1)}, main_index=1)
    side = conditions.side_hit_rows(rows, groups, {"Skeletal Frost Mage (minions)"}, 1, threshold=1000.0)
    assert side and side[0]["chill"] > 0
    share, how = conditions.side_chill_share({"_side_minion_rows": side})
    assert share > 0.9 and "Skeletal Frost Mage (minions)" in how
    assert conditions.side_chill_share({"_side_rows": []}) == (0.0, "")


# (R75-4) Repulsion's Fragility: whole stacks rounded to the nearest (MECHD26: PoB's curse rounding; down a row); the
# unrounded count and the build's own curse-effect
# modifiers only (no Unique 50%) as rows; a level-capped Repulsion gives no Fragility, wave or wave damage.
BLASPHEMY = {"found": True, "inc": 16, "more": 0.59, "bossInc": 0, "bossMore": 0.5}


def test_fragility_is_whole_stacks_rounded_to_the_nearest_with_its_rows():
    count, how = conditions.repulsion_fragility(BLASPHEMY)
    assert count == 7.0  # (20 x 1.16 x 0.59 x 0.5 = 6.84)
    assert "7 Fragility" in how and "rounded to the nearest whole stack" in how
    assert "row: unrounded 6.84 (x1.68)" in how and "row: rounded down 6 (x1.6)" in how
    assert "your own curse-effect modifiers only" in how and ": 14 (x2.4)" in how  # (20 x 1.16 x 0.59 = 13.69)


def test_a_whole_count_shows_no_rounding_row():
    count, how = conditions.repulsion_fragility({"found": True, "inc": 0, "more": 1, "bossMore": 0.5})
    assert count == 10.0 and "rounded" not in how and "unrounded" not in how
    assert ": 20 (x3)" in how  # (the own-modifiers row: the Unique's 50% left out)


def test_a_level_capped_repulsion_puts_no_wave_on_the_boss():
    use = models.CurseUse(models.REPULSION, 1.0, "cast by hand", by_hand=True)
    capped = models.curse_level_capped(use, {"_curse_level_caps": {models.REPULSION: 40}, "_boss_level": 84})
    assert capped.share == 0.0 and capped.by_hand is False
    stand_in = type("C", (), {"build": None})()
    assert conditions.Conditions._repulsion_waves(stand_in, {"_curse_uses": [capped]}) is None
    assert conditions.Conditions._repulsion_waves(stand_in, {"_curse_uses": []}) is None


# (A45-20) Saitha's Spear fires on every Aggravation its hits cause, whatever the source (models' AGGRAVATE_OLDER note).
SAITHA = "Aggravating any Bleeding with this Weapon also Aggravates all Ignites on the target"
SPEAR_STATS = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "BleedChancePerHit": 50.0, "IgniteChancePerHit": 50.0,
               "IgniteDuration": 4.0, "IgniteDPS": 1000.0, "BleedDuration": 5.0}


def test_deep_wounds_aggravates_each_bleed_once_it_is_older_than_its_seconds():
    older = "Attack Hits Aggravate any Bleeding on targets which is older than 4 seconds"
    assert models.saitha_aggravation([SAITHA], SPEAR_STATS, "Spear Throw", True)["share"] == 0.0
    got = models.saitha_aggravation([SAITHA, older], SPEAR_STATS, "Spear Throw", True)
    rate = 2.0 * 0.5  # (every Bleed, h x c, reaches 4 s within its 5 s: no chance line to fire first)
    assert got["share"] == pytest.approx(models._aggravated_share(rate, 4.0))
    assert "older than 4 s" in got["note"]["basis"]
    short = models.saitha_aggravation([SAITHA, older], dict(SPEAR_STATS, BleedDuration=3.0), "Spear Throw", True)
    assert short["share"] == 0.0


def test_rupture_aggravates_while_the_boss_is_heavy_stunned():
    supports = {models.RUPTURE_AGGRAVATE: 1}
    got = models.saitha_aggravation([SAITHA], SPEAR_STATS, "Spear Throw", True, {"HeavyStunned": 0.2}, supports)
    assert got["share"] == pytest.approx(models._aggravated_share(2.0 / (1 / 0.5 + 1 / 0.2), 4.0))
    none = models.saitha_aggravation([SAITHA], SPEAR_STATS, "Spear Throw", True, {"HeavyStunned": 0.0}, supports)
    assert none["share"] == 0.0


def test_rusted_spikes_aggravates_on_the_main_skills_pins():
    supports = {models.RUSTED_SPIKES_AGGRAVATE: 50}
    got = models.saitha_aggravation([SAITHA], SPEAR_STATS, "Spear Throw", True, None, supports, pins=0.2)
    present = 1 - math.exp(-2.0 * 0.5 * 5.0)
    assert got["share"] == pytest.approx(models._aggravated_share(0.2 * 0.5 * present, 4.0))
    assert models.saitha_aggravation([SAITHA], SPEAR_STATS, "Spear Throw", True, None, supports)["share"] == 0.0


def test_the_empowered_form_is_a_labelled_gap():
    line = "20% chance to Aggravate Bleeding on targets you Hit with Empowered Attacks"
    got = models.saitha_aggravation([SAITHA, line], SPEAR_STATS, "Spear Throw", True)
    assert got["share"] == 0.0 and "GAP" in got["note"]["basis"]


# (A48-17) side skills' hits a use (conditions.side_hits_a_use's note)
def test_pobs_repeats_and_unleash_seals_are_hits_a_use():
    assert conditions.side_hits_a_use({"repeats": 2}, 1.0)[0] == pytest.approx(2.0)  # (Spell Echo: one Echo)
    assert conditions.side_hits_a_use({"repeats": 1}, 1.0) == (1.0, "")
    # (Unleash: a Seal each 1.5 s, at most 2; cast 0.5 times a second: 1 / (1.5 x 0.5) = 1.33 Seal Repeats a use)
    hits, how = conditions.side_hits_a_use({"SealCooldown": 1.5, "SealMax": 2}, 0.5)
    assert hits == pytest.approx(1 + 1 / 0.75) and "Seal" in how
    assert conditions.side_hits_a_use({"SealCooldown": 1.5, "SealMax": 2}, 0.1)[0] == pytest.approx(3.0)  # (capped)


def test_spell_cascade_areas_reach_a_boss_at_the_target():
    row = {"AreaOfEffectRadius": 25}  # (2.5 m: the side areas reach a boss of 2 m hit radius)
    hits, how = conditions.side_hits_a_use(row, 1.0, cascades=1, boss=(2.0, "a 2 m boss"), name="Fireball")
    assert hits == pytest.approx(3.0) and "Spell Cascade" in how
    assert conditions.side_hits_a_use(row, 1.0, cascades=0, boss=(2.0, ""))[0] == 1.0


def test_hits_a_use_fill_the_bars_linearly_and_raise_an_ailments_chance_a_use():
    rows = {2: {"name": "Spark", "triggered": True, "speed": 1.0, "HitChance": 100.0, "FreezeBuildupAvg": 10.0,
                "ShockChancePerHit": 20.0, "hitsPerUse": 3.0}}
    groups = [{"index": 2, "gems": [{"name": "Spark"}]}]
    assert conditions.buildup_others(rows, groups, {"Spark"}, 1)["Freeze"] == pytest.approx(3 * 0.10)
    shocks = conditions.shock_others(rows, groups, {"Spark"}, 1)[0]
    assert shocks[0][1] == pytest.approx(1.0) and shocks[0][2] == pytest.approx(1 - 0.8 ** 3)
    side = conditions.side_hit_rows(rows, groups, {"Spark"}, 1)
    assert side[0]["per_use"] == 3.0 and side[0]["hits"] == pytest.approx(1.0)


# (MECH123's part 5 (1)) no_physical_bleed's row on a weapon-attack main: its hit read from the hands
def test_the_no_physical_bleed_row_reads_an_attacks_hands():
    stats = {"BleedChancePerHit": 5.0, "Speed": 2.0, "HitChance": 100.0, "BleedDuration": 5.0,
             "MainHand.ColdHitAverage": 300.0}
    up, text = conditions.no_physical_bleed(stats)
    assert "R69-5" in text
    assert conditions.no_physical_bleed({**stats, "MainHand.PhysicalHitAverage": 50.0}) == (0.0, "")
    assert conditions.no_physical_bleed({k: v for k, v in stats.items() if k != "MainHand.ColdHitAverage"}) == (0.0, "")


# (probe POE2T0904) a MINION MAIN's own minions: PoB leaves its top-level hit fields empty, so its group's row is made
# as a side minion group's (SIDE_MINION_LABEL's note)
class _MinionBuild:
    def __init__(self, main_group: int):
        self.main_group = main_group

    def call(self, name, **args):
        if name == "activeSkills":
            return {"skills": [{"name": "Skeletal Warrior Minion", "group": self.main_group,
                                "summon": {"persistent": True, "limit": 2, "duration": 0}},
                               {"name": "Skeletal Storm Mage", "group": 3,
                                "summon": {"persistent": True, "limit": 1, "duration": 0}}]}
        if name == "useRates":
            return {"rates": [{"index": i, "active": a, "minion": dict(WARRIOR_MINION)}
                              for i, a in zip(args["indices"], args["actives"])]}
        return {}


def _minion_conditions(main: str, main_group: int):
    stand_in = type("C", (), {})()
    stand_in.build, stand_in.main_skill = _MinionBuild(main_group), main
    return stand_in


# (PoB names a summon gem's skill "<gem> Minion"; the main skill keeps the gem's name: probes POE2T0908 / 0909)
GROUPS = [{"index": 1, "mainActiveSkill": 1, "skills": [{"name": "Skeletal Warrior Minion"}]},
          {"index": 3, "skills": [{"name": "Skeletal Storm Mage"}]}]


def test_a_minion_mains_own_minions_get_a_row(monkeypatch):
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    rows, groups, _ = conditions.Conditions._side_minions(_minion_conditions("Skeletal Warrior", 1), GROUPS, 1)
    assert set(rows) == {(1, "minions"), (3, "minions")}
    assert rows[(1, "minions")]["speed"] == pytest.approx(2 * 1.5)


def test_a_non_minion_mains_group_stays_out(monkeypatch):
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    groups = [{"index": 1, "mainActiveSkill": 1, "skills": [{"name": "Spark"}, {"name": "Skeletal Warrior Minion"}]},
              GROUPS[1]]
    rows, _, _ = conditions.Conditions._side_minions(_minion_conditions("Spark", 1), groups, 1)
    assert set(rows) == {(3, "minions")}


# conditions.minion_hits (Repulsion's removal hits, Madness): persistent minions counted by their summon limit
class _HitsBuild:
    def main_group(self):
        return {"index": 1, "mainActiveSkill": 1, "skills": [{"name": "Skeletal Warrior Minion"}]}

    def call(self, name, **args):
        if name == "activeSkills":
            return {"skills": [{"name": "Skeletal Warrior Minion", "group": 1,
                                "summon": {"persistent": True, "limit": 3, "duration": 0}},
                               {"name": "Skeletal Storm Mage Minion", "group": 3,
                                "summon": {"persistent": True, "limit": 2, "duration": 0}}]}
        if name == "useRates":
            return {"rates": [{"index": 3, "name": "Skeletal Storm Mage Minion", "minionSpeed": 1.0,
                               "minion": {"HitChance": 50.0}}]}
        return {}


def test_minion_hits_counts_persistent_minions_main_and_side():
    total, how = conditions.minion_hits(_HitsBuild(), {"Minion.Speed": 2.0, "Minion.HitChance": 100.0})
    assert total == pytest.approx(3 * 2.0 + 2 * 1.0 * 0.5)
    assert "3 minions" in how and "50% hit" in how
