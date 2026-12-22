"""MECHB87 / MECHB88 / MECHB89: the boss's hits killing your minions (MECH124's (1); THE USER's 'aims at you, areas catch'; models.MINION_CATCH's note). Pure tests."""
import math

import pytest

from builder.search import boss_hits, bosses, models

TOUGH = {"FireResist": 75, "ColdResist": 75, "LightningResist": 75, "ChaosResist": 75, "Armour": 50000}
SOFT = {"FireResist": 0, "ColdResist": 0, "LightningResist": 0, "ChaosResist": 0}
MELEE = {"melee": True, "range": 10}
SNIPER = {"melee": False, "range": 80}
ASH = "Arbiter of Ash"


def _rule_reach(preset, ranged, apart, rng, split, pack=None):
    """The mean share of `preset`'s uses that reach a minion (THE USER's rule, each skill's own area, R80-8)."""
    areas = models.boss_skill_areas(preset)
    rows = boss_hits.skill_hits(preset)
    pack = pack or (models.MINION_PACK[0], models.minion_pack_offset("x", apart)[0])  # (MECHB91: a caster's place)
    at = models.boss_area_centres(preset, [r["id"] for r in rows], areas, apart)  # (MECHB91: each area's origin)
    covers = {r["id"]: models.area_catch(areas[r["id"]], ranged, apart, rng, *pack, at.get(r["id"]))
              if models.boss_area_band(preset, r["id"]) is None else models.boss_area_band(preset, r["id"])
              for r in rows if areas[r["id"]]["kind"] == "area"}  # (MECHB92: R83-7's Storm bands)
    mean = sum(covers.values()) / len(covers)
    return sum(split if areas[r["id"]]["kind"] in ("melee_strike", "projectile") else covers.get(r["id"], mean)
               for r in rows) / len(rows)


def test_every_preset_skill_has_its_area_row():
    for preset in bosses.REAL:
        rows = boss_hits.skill_hits(preset)
        if rows:
            areas = models.boss_skill_areas(preset)
            assert all(r["id"] in areas for r in rows), preset


def test_each_shape_catches_what_it_covers():
    circle = {"kind": "area", "shape": "circle", "size_m": 2.0}
    # a ranged minion spread 1.5 m round you: a 2 m circle on you covers all; a 0.75 m one a quarter
    assert models.area_catch(circle, True, 6.0, 8.0) == 1.0
    assert models.area_catch({**circle, "size_m": 0.75}, True, 6.0, 8.0) == pytest.approx(0.25)
    # a melee minion round the boss at 1 m, you at 6 m: a 2 m circle on you misses it, a 5.5 m one catches part
    assert models.area_catch(circle, False, 6.0, 1.0) == 0.0
    part = models.area_catch({**circle, "size_m": 5.5}, False, 6.0, 1.0)
    assert part == pytest.approx(math.acos((36 + 1 - 30.25) / 12) / math.pi)
    # beside you (you 1 m from the boss) the 2 m circle catches it all round
    assert models.area_catch(circle, False, 1.0, 1.0) == 1.0
    # a cone from the boss: its arc's share of the ring round the boss, nothing past its length
    cone = {"kind": "area", "shape": "cone", "size_m": 3.0, "arc_deg": 180}
    assert models.area_catch(cone, False, 6.0, 1.0) == pytest.approx(0.5)
    assert models.area_catch(cone, False, 6.0, 4.0) == 0.0
    assert models.area_catch(cone, True, 6.0, 8.0) == 1.0
    # a rectangle (a beam) 1.8 m wide from the boss: the strip's share
    beam = {"kind": "area", "shape": "rectangle", "size_m": 20.0, "width_m": 1.8}
    assert models.area_catch(beam, False, 6.0, 1.0) == pytest.approx(math.asin(0.9) / math.pi)
    assert 0 < models.area_catch(beam, True, 6.0, 8.0) < 1
    # a ring on you: the cluster between its radii
    ring = {"kind": "area", "shape": "ring", "size_m": 1.5, "width_m": 0.75}
    assert models.area_catch(ring, True, 6.0, 8.0) == pytest.approx(0.75)


def test_a_hit_at_or_above_the_pool_kills_and_the_rate_follows_the_cadence_and_catch():
    # a 1-Life melee minion round the boss at 1 m, you at 1 m: every hit that reaches it kills it
    rate, how = models.minion_boss_kills(SOFT, 1.0, 0.0, MELEE, "Summon Skeletal Warriors", ASH, player=1.0,
                                         split=0.25)
    reach = _rule_reach(ASH, False, 1.0, 1.0, 0.25)
    assert rate == pytest.approx(reach / bosses.USE_EVERY[ASH])
    assert "kills it in one hit at 100%" in how and "aims at you, areas catch" in how and "R80-8" in how
    # (the build's Slow on the boss lengthens the cadence; a row's flat share replaces the rule)
    assert models.minion_boss_kills(SOFT, 1.0, 0.0, MELEE, "x", ASH, slow=2.0, player=1.0, split=0.25)[0] ==         pytest.approx(rate / 2)
    assert models.minion_boss_kills(SOFT, 1.0, 0.0, MELEE, "x", ASH, catch=1.0)[0] ==         pytest.approx(1 / bosses.USE_EVERY[ASH])
    assert models.minion_boss_kills(SOFT, 1.0, 0.0, MELEE, "x", ASH, catch=0.0)[0] == 0.0
    assert models.minion_boss_kills(SOFT, 0.0, 0.0, MELEE, "x", ASH)[0] == 0.0  # (no Life read: 0, said)


def test_area_hits_aimed_at_you_catch_ranged_minions_with_you_more_than_melee_ones_at_the_boss():
    # a ranged player at 6 m: melee minions round the boss (1 m range) are 5 m from you
    far = models.minion_boss_kills(SOFT, 1.0, 0.0, MELEE, "x", ASH, player=6.0, split=0.25)
    assert far[0] == pytest.approx(_rule_reach(ASH, False, 6.0, 1.0, 0.25) / bosses.USE_EVERY[ASH])
    # a ranged caster (8 m range) closes in to 1.5 m from the boss on your side (R83-1, MECHB91)
    near = models.minion_boss_kills(SOFT, 1.0, 0.0, SNIPER, "x", ASH, player=6.0, split=0.25)
    assert near[0] == pytest.approx(_rule_reach(ASH, True, 6.0, 6.0, 0.25) / bosses.USE_EVERY[ASH])
    assert "3 m disc centred 4.50 m from you toward the boss" in near[1] and "R83-1" in near[1]
    # an Arsonist stays near you (0.275 of the way), a Sniper halfway
    arson = models.minion_boss_kills(SOFT, 1.0, 0.0, SNIPER, "Skeletal Arsonist Minion", ASH, player=6.0, split=0.25)
    assert "centred 1.65 m from you" in arson[1] and arson[0] != near[0]
    assert models.minion_pack_offset("Skeletal Sniper Minion", 6.0)[0] == pytest.approx(3.0)
    # the rows (MECHB91): R82-1's disc 2 m from you, all on you
    for key, pack in models.MINION_PACK_ROWS.items():
        row = models.minion_boss_kills(SOFT, 1.0, 0.0, SNIPER, "x", ASH, catch=key, player=6.0, split=0.25)
        assert row[0] == pytest.approx(_rule_reach(ASH, True, 6.0, 6.0, 0.25, pack) / bosses.USE_EVERY[ASH])
    # the row: the Sniper at its attack range round the boss (capped at your distance)
    row = models.minion_boss_kills(SOFT, 1.0, 0.0, SNIPER, "x", ASH, catch=models.MINION_CATCH_RANGE, player=6.0,
                                   split=0.25)
    assert row[0] == pytest.approx(_rule_reach(ASH, False, 6.0, 6.0, 0.25) / bosses.USE_EVERY[ASH])
    # no distance read: you at MINION_STANDOFF (3 m, LOW) from the boss
    unread = models.minion_boss_kills(SOFT, 1.0, 0.0, MELEE, "x", ASH, split=0.25)
    assert unread[0] == pytest.approx(_rule_reach(ASH, False, 3.0, 1.0, 0.25) / bosses.USE_EVERY[ASH])
    assert "MINION_STANDOFF, LOW" in unread[1]


def test_defences_regeneration_and_standing_off_cut_the_deaths():
    soft = models.minion_boss_kills(SOFT, 3000, 0.0, MELEE, "x", ASH)[0]
    tough = models.minion_boss_kills(TOUGH, 3000, 0.0, MELEE, "x", ASH)[0]
    shielded = models.minion_boss_kills({**SOFT, "EnergyShield": 3000}, 3000, 0.0, MELEE, "x", ASH)[0]
    assert 0 < tough < soft and shielded < soft
    # (taken multipliers: "Minions take 50% less damage" halves every part)
    halved = models.minion_boss_kills({**SOFT, **{f"{t}Taken": 0.5 for t in boss_hits.TYPES}}, 3000, 0.0, MELEE, "x",
                                      ASH)[0]
    assert halved < soft
    # (evade cuts only attacks; full evade + full spell block: nothing lands)
    assert models.minion_boss_kills({**SOFT, "EvadeChance": 100, "SpellBlockChance": 100}, 3000, 0.0, MELEE, "x",
                                    ASH)[0] == 0.0
    # (regeneration offsets the chip damage below the pool, not the one-hit kills)
    regen = models.minion_boss_kills(TOUGH, 3000, 1e6, MELEE, "x", ASH)
    assert regen[0] == pytest.approx(0.0, abs=1e-9) or regen[0] < tough


def test_the_worst_case_reads_every_real_preset_and_takes_the_most_deaths():
    worst = models.minion_boss_kills(SOFT, 3000, 0.0, MELEE, "x", bosses.WORST)
    each = [models.minion_boss_kills(SOFT, 3000, 0.0, MELEE, "x", n)[0] for n in bosses.REAL
            if boss_hits.skill_hits(n)]
    assert worst[0] == pytest.approx(max(each)) and "the worst case" in worst[1]


def test_minion_deaths_and_the_alive_share_take_the_boss_kills_with_rows():
    skeletons = models.Skill("Summon Skeletal Warriors", group=3,
                             summon={"limit": 6, "persistent": True, "undead": True})
    main = models.Skill("Spark", group=1, spell=True)
    plain = models.minion_deaths([skeletons, main], main, {})
    assert plain[0] == 0.0 and "the boss killing your minions" in plain[1]
    stats = {models.MINION_BOSS_KILLS_STAT: {skeletons.name: (0.05, "five hundredths", {0.0: 0.0, 1.0: 0.1})}}
    rate, how = models.minion_deaths([skeletons, main], main, stats)
    k = 6 * 0.05
    t = models.shared_wait(6, k, models.revive_seconds([skeletons])[0])  # (MECHR60: one timer for all)
    assert rate == pytest.approx(min(k, k * 6 / (6 + t * k))) and "the boss's hits" in how
    assert "the boss killing your minions" not in how
    mods, notes = models.minion_alive_model([skeletons, main], main, stats)
    alive = 1 - rate * t / 6
    assert (models.minion_alive_share(mods[0]) - 1.0) * 100.0 == pytest.approx(-100 * (1 - alive), abs=0.01)  # (MECHR45: DPS MORE)
    assert notes[0]["confidence"] == "LOW" and "never (PoB's: all alive): 100% alive" in notes[0]["basis"]
    assert "every use:" in notes[0]["basis"] and "half of uses:" in notes[0]["basis"] and "the boss" in notes[0]["label"]
    # (Umbilicus Immortalis: no Kill through 0 Life while the Life flask is up)
    guarded = models.minion_deaths([skeletons, main], main, {**stats, models.MINION_DEATHLESS_STAT: (0.5, "flask")})
    assert guarded[0] < rate


def test_the_alive_note_shows_the_one_target_a_use_row():
    skeletons = models.Skill("Summon Skeletal Warriors", group=3, summon={"limit": 3, "persistent": True})
    main = models.Skill("Spark", group=1, spell=True)
    stats = {models.MINION_BOSS_KILLS_STAT: {skeletons.name: (0.05, "x", {0.0: 0.0, 1.0: 0.1, 0.25: 0.025})}}
    basis = models.minion_alive_model([skeletons, main], main, stats)[1][0]["basis"]
    assert "one target per use (1 / (N + 1) = 0.25 of every use)" in basis and "never (PoB's: all alive): 100% alive" in basis


def test_the_alive_note_shows_the_ranged_at_attack_range_row():
    snipers = models.Skill("Summon Skeletal Snipers", group=3, summon={"limit": 3, "persistent": True})
    main = models.Skill("Spark", group=1, spell=True)
    rows = {0.0: 0.0, 1.0: 0.1, 0.25: 0.025, models.MINION_CATCH_RANGE: 0.01}
    stats = {models.MINION_BOSS_KILLS_STAT: {snipers.name: (0.05, "x", rows)}}
    basis = models.minion_alive_model([snipers, main], main, stats)[1][0]["basis"]
    assert "ranged minions at their attack range round the boss (not with you)" in basis


def test_the_pack_disc_off_centre_catches_less_of_a_circle_on_you():
    circle = {"kind": "area", "shape": "circle", "size_m": 2.0}
    at_you = models.area_catch(circle, True, 6.0, 8.0, 3.0, 0.0)
    assert at_you == pytest.approx(4 / 9)
    assert models.area_catch(circle, True, 6.0, 8.0, 3.0, 2.0) < at_you
    assert models.area_catch(circle, True, 6.0, 8.0, 1.5, 0.0) == 1.0
    beam = {"kind": "area", "shape": "rectangle", "size_m": 20.0, "width_m": 1.8}
    assert models.area_catch(beam, True, 6.0, 8.0, 3.0, 2.0) < models.area_catch(beam, True, 6.0, 8.0, 1.5, 0.0)
