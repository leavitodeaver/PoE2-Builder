"""RECHECK6 (11 Dec): Hexblast under 1.0 as the 1.0 game files build it (HexblastPlayer, build 27312575; PoB's 1.0
overlay act_int.lua the same): a CUT base hit (baseEffectiveness 2.75, was 7.8) and 200% more (+2.5% a 1% quality)
once half the curse has expired (GGG's 11 Dec note edit: "Quality: 50% more damage if over half the duration has
expired, at 20% quality"). PoB reads neither 1.0 stat, so our shares are of whichever hit PoB scored. Pure."""
import pytest

from builder.search import models

SCALE = 2.75 / 7.8


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def pob05(monkeypatch):
    monkeypatch.setattr("builder.pob.data10.active", lambda: False)


def _curse(by_hand=False, duration=9.0):
    return models.CurseUse("Vulnerability", 1.0, "x", by_hand, duration, hexblast=True, delay=1.5)


def test_shares_on_pobs_1_0_data_read_the_waited_stat_with_its_quality():
    # the 1.0 constant 200 + 2.5 x 20 quality = 250, as PoB's buildSkillInstanceStats hands it over
    assert models.hexblast_shares_10({models.HEXBLAST_WAITED_STAT: 250.0}) == (1.0, pytest.approx(3.5))


def test_shares_on_pobs_0_5_data_scale_the_0_5_hit_and_read_the_quality_off_the_0_5_stat():
    early, waited = models.hexblast_shares_10({models.HEXBLAST_REMAINING_STAT: 10.0})  # (20% quality on 0.5 data)
    assert early == pytest.approx(SCALE) and waited == pytest.approx(SCALE * 3.5)
    assert models.hexblast_shares_10({}) == (pytest.approx(SCALE), pytest.approx(SCALE * 3))


def test_no_stats_follow_whether_pobs_1_0_data_is_active(monkeypatch):
    monkeypatch.setattr("builder.pob.data10.active", lambda: True)
    assert models.hexblast_shares_10(None) == (1.0, pytest.approx(3.0))
    monkeypatch.setattr("builder.pob.data10.active", lambda: False)
    assert models.hexblast_shares_10(None) == (pytest.approx(SCALE), pytest.approx(SCALE * 3))


def test_on_1_0_data_a_waited_play_is_3_5x_pobs_hit_not_pobs_hit(rules10):
    # was: waited = PoB's hit (the cut 1.0 base) and no quality: an UNDERCOUNT x3.5
    main = models.Skill("Hexblast", group=1, spell=True)
    stats = {models.HEXBLAST_WAITED_STAT: 250.0, models.HEXBLAST_MAX_STAT: 10.0}
    # a 2 s curse put back by itself: waited 3.5 / 2.5 = 1.4 a second, early 1 / 1.5 = 0.667: waits; 0.4 casts a second
    mods, notes = models.hexblast_model([main], [_curse(duration=2.0)], {"Speed": 0.4}, main, stats)
    more = [m["scale"] for m in mods if m["line"] == "1% more Damage"]
    assert more == [pytest.approx(250.0)] and not [m for m in mods if m["line"] == "1% less Damage"]
    assert "x3.500" == notes[0]["value"] and "200% more" in notes[0]["basis"]


def test_on_0_5_data_the_0_5_per_second_quality_bonus_is_gone(rules10):
    # was: early 0.35 of the 0.5 hit, then 10% more a second left on the curse (quality 20): up to x1.8 on top
    main = models.Skill("Hexblast", group=1, spell=True)
    stats = {models.HEXBLAST_REMAINING_STAT: 10.0, models.HEXBLAST_MAX_STAT: 10.0}
    mods, notes = models.hexblast_model([main], [_curse()], {"Speed": 2.0}, main, stats)
    # early: 1 / 1.5 s at 0.353 against waiting 1.234 / 6 = 0.206 a second; 0.667 / 2 x 0.353 = 0.1175 of PoB's hit
    less = [m["scale"] for m in mods if m["line"] == "1% less Damage"]
    assert less == [pytest.approx(100 * (1 - SCALE / 3), abs=1e-3)]
    assert not [m for m in mods if m["line"] == "1% more Damage"]


def test_0_5_rules_unchanged(rules05):
    main = models.Skill("Hexblast", group=1, spell=True)
    stats = {models.HEXBLAST_REMAINING_STAT: 10.0, models.HEXBLAST_MAX_STAT: 10.0}
    mods, _ = models.hexblast_model([main], [_curse(by_hand=True, duration=7.4)], {"Speed": 1.0}, main, stats)
    assert models.hexblast_play(_curse(), 0.0) == (pytest.approx(6.0), 1.0, False)
    assert [m["scale"] for m in mods if m["line"] == "1% more Damage"] == [pytest.approx(37.0)]


# ---- Ravenous Swarm (GGG's 10 Dec note edit: up to (3-5) Swarms at gem levels 4-20) ----
def _swarm(duration, gem_level, cap=3):
    return models.Skill(name="Ravenous Swarm", cooldown_recovery=1.0, summon={"duration": duration}, gem_level=gem_level,
                        level_stats={models.REPEAT_STAT: 6000, models.SWARM_MAX_STAT: cap, models.SWARM_RADIUS_STAT: 40})


def test_swarm_cap_follows_the_1_0_rows():
    # RavenousSwarmPlayer 27312575: 3 at 1-8, 4 at 9-16, 5 at 17-24, 6 at 25-32, 7 at 33-40
    assert [models.swarm_cap_10(n) for n in (1, 8, 9, 16, 17, 20, 24, 25, 33, 40)] == [3, 3, 4, 4, 5, 5, 5, 6, 7, 7]
    assert models.swarm_cap_10(None) == 3


def test_swarm_on_05_data_counts_1_0s_cap_by_gem_level(rules10):
    melee = models.Skill(name="Boneshatter", melee=True, attack=True)
    assert models.repeat_interval_model([_swarm(9.8, 20)], melee, {}, {})[1][0]["value"] == "x5.00"
    assert models.repeat_interval_model([_swarm(9.8, 5)], melee, {}, {})[1][0]["value"] == "x3.00"
    # 1.0 data (no duration): PoB's own level row (here 4) stands
    assert models.repeat_interval_model([_swarm(0.0, 20, cap=4)], melee, {}, {})[1][0]["value"] == "x4.00"


def test_swarm_05_rules_unchanged(rules05):
    melee = models.Skill(name="Boneshatter", melee=True, attack=True)
    assert models.repeat_interval_model([_swarm(9.8, 20)], melee, {}, {})[1][0]["value"] == "x1.63"


# ---- Impale extraction on a Poisoned target (GGG's 11 Dec note edit; 1.0 KeywordPopups Impale / FesteringWounds) ----
def test_the_eruption_is_20_percent_of_the_stored_damage(rules10):
    assert models.impale_explosion_factor(1.0) == pytest.approx(1.2)  # (was 2.0: an OVERCOUNT x5 of the explosion)
    assert models.impale_explosion_factor(0.5) == pytest.approx(1.1)


def test_festering_wounds_follow_the_builds_extractions(rules10):
    # 2 Extractions a second on a boss Poisoned 75% of the time: 2 x 0.75 x 4 s = 6 wounds -> Poison 12% more
    assert models.festering_wounds(2.0, 0.75) == (pytest.approx(6.0), pytest.approx(12.0))
    assert models.festering_wounds(20.0, 1.0) == (20.0, 40.0)  # (at most 20 wounds)
    assert models.festering_wounds(0.0, 1.0) == (0.0, 0.0) and models.festering_wounds(3.0, 0.0) == (0.0, 0.0)


def test_impale_05_unchanged(rules05):
    assert models.impale_explosion_factor(1.0) == 1.0 and models.festering_wounds(5.0, 1.0) == (0.0, 0.0)


# ---- Legacy of Lifesprig Rune (GGG's 11 Dec note edit): its wand line under 1.0 ----
def test_legacy_of_lifesprig_rune_is_the_overgrown_line_under_1_0(monkeypatch):
    from builder.data import GameData
    from builder.search import items10

    monkeypatch.delenv("POE2_RULES", raising=False)
    entry = next(r for r in GameData().runes if r["name"] == "Legacy of Lifesprig")["slots"]["wand"]
    assert entry["1"] == "After spending 200 mana your next Plant skill will be Overgrown"
    assert "+2 to Level of all Spell Skills" not in [v for k, v in entry.items() if k.isdigit()]
    assert models.OVERGROW_MANA.match(entry["1"]).group(1) == "200"
    assert "Legacy of Lifesprig" in items10.RUNE_TEXT_10


# ---- changed uniques (GGG's 11 Dec note edits; the 1.0 export's unique mods) ----
def _unique(name):
    from builder.data import GameData

    return next(u for u in GameData().uniques if u.get("name") == name)


def test_sunsplinter_fairgraves_original_sin_1_0_text(monkeypatch):
    from builder.search import items10

    monkeypatch.delenv("POE2_RULES", raising=False)
    sun = _unique("Sunsplinter")["raw"]  # (GameData applies unique_10 once)
    assert items10.unique_10(_unique("Sunsplinter"))["raw"] == sun  # (and again changes nothing: UNIQUE_TEXT_10_IF)
    import re

    levels = re.findall(r"\+(\d) to Level of all (?:Fire|Cold|Lightning) Skills", sun)
    assert levels and set(levels) == {"1", "2"} and levels.count("2") * 2 == levels.count("1")  # (each order 2 / 1 / 1)
    fair = _unique("Fairgraves' Curse")["raw"]
    assert "(200-300)% increased Flammability Magnitude" in fair and "(75-100)% increased Ignite Magnitude" in fair
    sin = _unique("Original Sin")["raw"]
    assert "Chaos Resistance of Enemies in your Presence is 0" in sin and "Chaos Resistance is zero" not in sin
    red = _unique("Redblade Banner")["raw"]  # (the 10 Dec rework's block; the overlay's Armour)
    assert "(10-15)% increased Block chance" not in red and "(80-120)% increased Armour" in red
    assert "double Power" in red  # (kept: the 1.0 export keeps a doubled-Power row, UniqueEnemiesInPresenceMonsterPowerDoubled1)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "+3 to Level of all" in _unique("Sunsplinter")["raw"]


def test_flesh_crucible_keystones_under_1_0_drop_dance_with_death(rules10):
    # 1.0's PassiveKeystoneList: 38 rows, Withering Disintegration at Dance with Death's index 16 (the 11 Dec note edit)
    from builder.search import cultivated

    table = cultivated.keystone_table()
    assert len(table) == 38 and table[16] == "Withering Disintegration" and "Dance with Death" not in table
    index = next(o for o in cultivated.outcomes("Flesh Crucible", offered=False) if o["mod"] in cultivated.KEYSTONE_OUTCOMES)
    keystones = cultivated._keystones(index)
    assert len(keystones) == 38 and all(o["share"] == pytest.approx(1 / 38) for o in keystones)
    trarthan = next(o for o in keystones if o["lines"] == ["Trarthan Rebellion Technique"])
    assert not trarthan["pob_reads"] and trarthan["pob_unread_lines"] == ["Trarthan Rebellion Technique"]
    # offered: the 37 PoB reads (Trarthan's line waits for a stand-in, like every unread outcome)
    offered = [o for o in cultivated.outcomes("Flesh Crucible") if o["mod"].startswith(index["mod"] + ":")]
    assert len(offered) == 37 and ["Withering Disintegration"] in [o["lines"] for o in offered]


def test_flesh_crucible_keystones_05_unchanged(rules05):
    from builder.search import cultivated

    assert cultivated.keystone_table() == cultivated.KEYSTONE_TABLE and "Dance with Death" in cultivated.KEYSTONE_TABLE


def test_raging_spirits_raise_husk_and_dead_ringer_are_undead_in_1_0():
    # the 1.0 data's CreatesUndeadMinion skills (the notes' 10 Dec edit added Raging Spirits to line 873's list)
    for name in ("Raging Spirits", "Raise Husk", "Dead Ringer", "Raise Zombie", "Unearth"):
        assert models.undead_minion(models.Skill(name=name, summon={"limit": 1}))
    assert not models.undead_minion(models.Skill(name="Azmerian Wolf", summon={"limit": 1}))


def test_bow_and_spear_speeds_from_the_note_edits(rules10):
    from builder.search import items10

    table = items10.base_overrides_10()
    assert table["Tribal Bow"]["AttackRateBase"] == 1.15 and table["Obliterator Bow"]["AttackRateBase"] == 1.15
    assert table["Cultist Bow"] == {"CritChanceBase": 6.5}
    assert table["Helix Spear"]["AttackRateBase"] == 1.45 and table["Sword Spear"]["AttackRateBase"] == 1.5
