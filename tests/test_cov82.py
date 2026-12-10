"""COV82 (9 Dec 2026): flavour closes on main's coverage report re-read by meaning; pure tests."""
from __future__ import annotations

import pytest

from builder.data import GameData
from builder.search import models


@pytest.fixture(scope="module")
def data():
    try:
        return GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")


def test_annihilation_converts_to_the_supported_curse_gems_damage_tags(data):
    """display_annihilation_tag_conversion: "100% of Physical Damage Converted to other Damage Types matching the
    Supported Curse Gem's Tags". Despair -> all Chaos; Elemental Weakness -> a third each of Fire, Cold, Lightning;
    Vulnerability (Physical) and Temporal Chains (no damage tag) -> nothing converted."""
    lines, how = models.annihilation_conversion("Despair")
    assert [(m["name"], m["value"]) for m in lines] == [("SkillPhysicalDamageConvertToChaos", 100.0)]
    assert all(m.get("skill") == models.ANNIHILATION or models.ANNIHILATION in str(m) for m in lines)
    lines, how = models.annihilation_conversion("Elemental Weakness")
    assert sorted(m["name"] for m in lines) == ["SkillPhysicalDamageConvertToCold", "SkillPhysicalDamageConvertToFire",
                                                "SkillPhysicalDamageConvertToLightning"]
    assert sum(m["value"] for m in lines) == pytest.approx(100.0, abs=0.01)
    assert models.annihilation_conversion("Vulnerability")[0] == []
    assert models.annihilation_conversion("Temporal Chains")[0] == []


def test_bone_offering_losses_are_each_walks_own():
    """(AUDIT67's MINOR, the manager 9 Dec 21:45) the shield losses go from the shielded walk to its caller explicitly:
    a stale value left by an earlier minion is cleared, and a minion with no Life reads 0 losses."""
    from builder.search import bosses

    place = {"melee": True, "range": 10.0}
    models._SHIELD_LOSSES[0] = 99.0  # (as an earlier minion's walk could have left it)
    rate, _, losses = models._shielded_kills({}, 0.0, 0.0, place, "Skeletal Warrior", bosses.DEFAULT, 1.0, None, 1.5,
                                             1.0, None, (1.0, 0.75, 150.0, 8.0))
    assert rate == 0 and losses == 0
    _, _, losses = models._shielded_kills({}, 3000.0, 0.0, place, "Skeletal Warrior", bosses.DEFAULT, 1.0, None, 1.5,
                                          1.0, None, (1.0, 0.75, 1.0, 8.0))
    assert 0 < losses <= 1 / 8.0 + 1e-9
    assert models._SHIELD_NOW == [1.0, 0.0, 0.0]


def test_an_empty_pob_parse_is_not_a_parse(tmp_path):
    """(POBA3's finding 5) ModCache's {{},nil} (ModParser's `= { }` rules: "reflects (%d+) physical damage to melee
    attackers") is PoB reading nothing; it no longer counts the template as parsed (it counted 18 Reflects lines `pob`)."""
    from builder.ledger import coverage

    data = tmp_path / "Data"
    data.mkdir()
    (data / "ModCache.lua").write_text(
        'c["Reflects 106 Physical Damage to Melee Attackers"]={{},nil}\n'
        'c["10% increased Damage"]={{[1]={flags=0,keywordFlags=0,name="Damage",type="INC",value=10}},nil}\n'
        'c["Unknown 5 line"]={nil,"Unknown 5 line"}\n', encoding="utf-8")
    found = coverage.cached_templates.__wrapped__(tmp_path)
    assert found == {"Reflects # Physical Damage to Melee Attackers": False, "#% increased Damage": True,
                     "Unknown # line": False}


def test_wind_serpents_fury_pushes_a_unique_further_so_more_time_is_walked_back():
    """(COV82) knockback_distance_+%_final_vs_unique_enemies (+200, WSF) and active_skill_knockback_distance_+%_final
    (WSF's quality, +1.5 a point) are "final" multipliers on COV78's walk-back push: the share attacking falls."""
    from builder.search import models

    main = models.Skill(name="Wind Serpent's Fury", attack=True, melee=True)
    stats = {"Speed": 1.0, "MovementSpeedMod": 1.0}
    plain = models.knockback_model(main, {"Attack", "Melee"}, 100.0, [], stats)
    wsf = models.knockback_model(main, {"Attack", "Melee"}, 100.0, [], stats,
                                 {models.KNOCKBACK_VS_UNIQUE_STAT: 200, models.KNOCKBACK_FINAL_STAT: 30})
    assert models.knockback_more({models.KNOCKBACK_VS_UNIQUE_STAT: 200, models.KNOCKBACK_FINAL_STAT: 30})[0] == \
        pytest.approx(3.9)
    assert models.knockback_more({}) == (1.0, "")
    from builder.search.usage import BASE_RUN
    expect = 1 / (1 + 1.0 * 1.0 * 1.0 * 0.25 * 3.9 / BASE_RUN)
    assert wsf[0][0]["value"] == pytest.approx(100 * (expect - 1), abs=1e-3)
    assert wsf[0][0]["value"] < plain[0][0]["value"] < 0
    assert "COV82" in wsf[1][0]["basis"]


def test_a_skill_with_its_own_knockback_distance_knocks_back_every_hit():
    """(POE2T17410) PoB gives Wind Serpent's Fury no KnockbackChanceOnHit; its own base_knockback_distance means every
    hit knocks back, so the walk back applies without a PoB flag."""
    from builder.search import models

    main = models.Skill(name="Wind Serpent's Fury", attack=True, melee=True)
    stats = {"Speed": 0.4, "MovementSpeedMod": 1.0}
    assert models.knockback_model(main, {"Attack", "Melee"}, 0.0, [], stats, {}) == ([], [])
    mods, notes = models.knockback_model(main, {"Attack", "Melee"}, 0.0, [], stats, {"base_knockback_distance": 1500})
    assert mods and mods[0]["value"] < 0 and "own base_knockback_distance" in notes[0]["basis"]
    charge = models.Skill(name="Shield Charge", attack=True, melee=True)
    assert models.knockback_model(charge, {"Attack", "Melee", "Travel"}, 0.0, [], stats,
                                  {"base_knockback_distance": 900})[0] == []


def test_movement_speed_is_behaviour_not_flavour():
    """(the manager's ruling, 10 Dec 03:55) movement speed moves DPS through coverage.MOVEMENT_READERS: its lines and
    gem stats are "behaviour" (covered where PoB parses them into MovementSpeedMod, open otherwise)."""
    from builder.ledger import coverage

    assert coverage.mechanic("10% increased Movement Speed") == "behaviour"
    assert coverage.mechanic("10% increased Movement Speed if you've Killed Recently") == "behaviour"
    assert coverage.mechanic("20% increased Rarity of Items found") == "flavour"
    assert coverage.stat_mechanic("rhoa_movement_speed_penalty_+%_final_while_performing_action") != "flavour"
    assert len(coverage.MOVEMENT_READERS) >= 10


def test_blocked_past_10s_counts_the_boss_hits_blocked():
    """(COV82) multiplierBlockedPast10Sec from the boss's hits x the build's block share (no flat rate)."""
    from builder.search import bosses, boss_hits, conditions

    stats = {"EffectiveBlockChance": 50, "EvadeChance": 0, "enemySkillTime": 0}
    every, block = bosses.benefit_skill_time(stats), boss_hits.block_share(stats)
    count, how = conditions._blocked_past_10s([], stats)
    assert count == pytest.approx(10.0 / every * block) and (count > 0) == (block > 0)
    assert conditions._blocked_past_10s([], {"EffectiveBlockChance": 0})[0] == 0.0
    names = {c.var for c in conditions.CONDITIONS}
    assert {"multiplierBlockedPast10Sec", "conditionPinnedEnemyRecently"} <= names


def test_movement_speed_per_poison_on_you_is_applied():
    from builder.search import recovery

    stats = {"PoisonStacksMax": 3, "PoisonStackPotential": 1.0, "SelfPoisonDuration": 100}
    mods, rows = recovery.per_poison_lines(["10% increased Movement Speed for each Poison on you up to a maximum of 50%",
                                            "Poison you inflict is Reflected to you"], stats)
    assert mods and "30.0% increased Movement Speed" in rows[0]["value"]


def test_rhoa_mount_cancels_the_action_move_penalty_for_mounted_skills():
    """(COV82, R104-26) Rhoa Mount's -100 cancels a Bow / Mark / thrown-Spear skill's penalty; others keep PoB's."""
    from builder.search import models

    got, row = models.rhoa_action_move(-70.0, {"Attack", "Bow", "Projectile"}, -100.0)
    assert got == 0.0 and row and "unmounted -70%" in row["basis"]
    assert models.rhoa_action_move(-70.0, {"Spear", "Projectile"}, -100.0)[0] == 0.0
    assert models.rhoa_action_move(-70.0, {"Spear", "Melee"}, -100.0) == (-70.0, None)  # (a melee Spear skill)
    assert models.rhoa_action_move(-70.0, {"Bow"}, 0.0) == (-70.0, None)  # (no Rhoa Mount)
    assert models.rhoa_penalty(object()) == 0.0  # (a stand-in build)


def test_used_a_mark_recently_from_the_builds_own_mark_uses():
    """(COV82) conditionCastMarkRecently on when the build's Mark uses come once in any 4 s; none: off."""
    from builder.search import conditions

    assert conditions._marked_recently({"_mark_uses": 0.3}) and not conditions._marked_recently({"_mark_uses": 0.2})
    assert not conditions._marked_recently({})
    assert conditions.MARK_USED_RECENTLY.search("10% increased Movement Speed if you've used a Mark Recently")
    assert "conditionCastMarkRecently" in {c.var for c in conditions.CONDITIONS}
