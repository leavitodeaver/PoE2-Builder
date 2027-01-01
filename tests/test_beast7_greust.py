"""BEAST7: Idol of Greust's "N% more Damage for each different type of dead Companion" (models.companion_dead_type_model)."""
from builder.search import models

LINE = "Companions deal 10% more Damage for each different type of dead Companion you have"


def test_no_line_no_mods():
    assert models.companion_dead_type_model(["Companions deal 10% increased damage"], [(1, "A", ["A"], 0.5)]) == ([], [])


def test_each_type_gets_the_others_dead_share_not_its_own():
    kept = [(1, "Companion: A", ["Companion: A"], 0.8), (2, "Companion: B", ["Companion: B"], 0.6),
            (3, "Wolf Pack", ["Wolf Pack"], 1.0)]
    mods, notes = models.companion_dead_type_model([LINE], kept)
    by_group = {m["group"]: m["scale"] for m in mods}
    assert by_group[1] == 4.0   # 10 x B's 0.4 dead (+ the wolves' 0)
    assert by_group[2] == 2.0   # 10 x A's 0.2
    assert by_group[3] == 6.0   # 10 x (0.2 + 0.4)
    assert all(m["line"] == "Minions deal 1% more Damage" for m in mods)
    assert "0.60 of 3 kept" in notes[0]["basis"] and "+20%" in notes[0]["basis"]


def test_one_companion_never_pays_and_lines_add():
    mods, notes = models.companion_dead_type_model([LINE], [(1, "A", ["A"], 0.5)])
    assert mods == [] and "second Companion type" in notes[0]["play"]
    mods, _ = models.companion_dead_type_model([LINE, LINE], [(1, "A", ["A"], 0.5), (2, "B", ["B"], 0.5)])
    assert {m["group"]: m["scale"] for m in mods} == {1: 10.0, 2: 10.0}


def test_shield_text_is_not_matched():
    assert not models.GREUST_LINE.match("+25% of Armour also applies to Elemental Damage")
    assert models.GREUST_LINE.match(LINE)


def test_tamed_beast_reads_the_minion_rows_r90_3():
    """RESEARCH90 R90-3 (the manager's ruling, 4 Dec 22:13): a tamed beast carries PlayerMonster<x>Minion<n> where it exists;
    the plain player row's values are a row."""
    mods = models.beast_catalog()["mods"]
    haste, es, bubble = mods["MonsterIncreasedSpeedAura1"], mods["MonsterEnergyShieldAura1"], mods["MonsterTemporalAura1"]
    assert haste["twin"] == "PlayerMonsterIncreasedSpeedAuraMinion1"
    assert haste["twin_stats"] == {"attack_and_cast_speed_+%": 20, "base_movement_velocity_+%": 10}
    assert haste["player_twin_stats"] == {"attack_and_cast_speed_+%": 25, "base_movement_velocity_+%": 25}
    assert es["twin_stats"] == {"base_maximum_life_%_to_gain_as_total_energy_shield": 20}
    slow = "action_speed_-%_final_from_temporal_bubble"  # (MON1: 1.0's id; 0.5's was action_speed_-%)
    assert "slows the boss 12%, 6% on a Unique" in models.beast_enemy_gap(slow, 12)
    assert bubble["twin_stats"][slow] == 12 and bubble["twin_stats"]["base_cooldown_speed_+%"] == -20
    assert bubble["twin_stats"]["debuff_time_passed_+%"] == -40
    lines, how = models.beast_mod_lines("MonsterIncreasedSpeedAura1", "C", 3, {("C", 3): True}, True)
    assert any(m.get("line") == "Minions have 1% increased Attack and Cast Speed" and m["scale"] == 20 for m in lines)
    assert any("plain player row" in h and "25" in h for h in how)
    _, how = models.beast_mod_lines("MonsterTemporalAura1", "C", 3, reach=(2.1, True))
    assert any("slows the boss 12%, 6% on a Unique" in h for h in how)
    assert any("recover 20% slower" in h for h in how)


def test_enrage_minion_row_always_on_with_periodic_row_r91_3():
    m = models.beast_catalog()["mods"]["MonsterPeriodicEnrage2"]
    assert m["twin"] == "PlayerMonsterPeriodicEnrageMinion2" and m["text_share"] == 1.0
    assert "ALWAYS ON" in m["basis"] and "5 s of every 10 s" in m["basis"]
    lines, how = models.beast_mod_lines("MonsterPeriodicEnrage2", "C", 3)
    assert any(x.get("line") == "Minions deal 1% increased Damage" and x["scale"] == 30 for x in lines)
    assert any("periodic 5 s of every 10 s" in h for h in how)
