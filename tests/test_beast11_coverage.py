"""BEAST11 (6 Dec 2026): coverage closures in BEAST's ground (ledger/entries/models-beast11.yaml). Engine-free."""
import math

import pytest

from builder.search import models

SLOW_LINE = "40% increased Duration of Poisons you inflict against Slowed Enemies"


def test_herald_hinder_lone_boss_is_zero():
    mods, notes = models.herald_hinder_mods({"AddKillsPerSecond": 0, "PoisonChancePerHit": 100}, 20.0, [])
    assert mods == [] and notes[0]["value"] == "0" and notes[0]["confidence"] == "HIGH"


def test_herald_hinder_no_quality_no_note():
    assert models.herald_hinder_mods({"AddKillsPerSecond": 1, "PoisonChancePerHit": 100}, 0.0, []) == ([], [])


def test_herald_hinder_share_from_spreads():
    rate, up = models.herald_hinder_share(0.5, 0.8, 20.0)
    assert rate == pytest.approx(0.08)
    assert up == pytest.approx(1 - math.exp(-0.08 * 4.0))
    _, longer = models.herald_hinder_share(0.5, 0.8, 20.0, scale=1.5)
    assert longer > up


def test_herald_hinder_mods_slow_and_take_back():
    stats = {"AddKillsPerSecond": 0.5, "PoisonChancePerHit": 80}
    mods, notes = models.herald_hinder_mods(stats, 20.0, [SLOW_LINE])
    up = 1 - math.exp(-0.08 * 4.0)
    move = next(m for m in mods if m["name"] == "MovementSpeed")
    assert move["value"] == pytest.approx(-15.0 * up, abs=1e-3)
    back = next(m for m in mods if m["name"] == "EnemyPoisonDuration")
    assert back["value"] == pytest.approx(-40.0 * (1 - up), abs=1e-3)
    assert notes[0]["entry"] == models.HERALD_HINDER_ENTRY and "Hindered box" in notes[0]["basis"]


def test_herald_hinder_forbidden():
    stats = {"AddKillsPerSecond": 0.5, "PoisonChancePerHit": 80}
    assert models.herald_hinder_mods(stats, 20.0, [], {models.HERALD_HINDER_ENTRY}) == ([], [])


# --- the beasts' helper monsters' damage at the beast's level (models.beast_level_scale) ---

def test_level_scale_matches_magma_barrier_rows():
    """Magma Barrier's own six level rows follow the effectiveness curve the single-row sets are grown by."""
    catalog = models.beast_catalog()
    daemon = next(d for d in catalog["mods"]["MonsterMagmaBarrier1"]["daemon"]
                  if d["skill"] == "MonsterModMagmaBarrierPlayer")
    base = daemon["levels"][0]["hit"]["Fire"][0]
    for row in daemon["levels"]:
        factor, _ = models.beast_level_scale(daemon["growth"], row["actor"])
        assert row["hit"]["Fire"][0] == pytest.approx(base * factor, rel=0.01), row["actor"]
    assert models.beast_level_scale(daemon["growth"], 80)[0] == pytest.approx(35.0, rel=0.01)


def test_level_scale_without_level_is_level_one():
    assert models.beast_level_scale([0.1, 0.0175, 1], None)[0] == 1.0
    assert models.beast_level_scale(None, 80) == (1.0, "")


def test_every_damaging_burst_and_ground_carries_growth():
    catalog = models.beast_catalog()
    for mod_id, m in catalog["mods"].items():
        body = m.get("burst") or m.get("ground")
        if body and (body.get("hit") or body.get("dot")):
            assert body.get("growth"), mod_id


def test_beast_grounds_scaled_to_level():
    one = models.beast_grounds([{"mods": ["MonsterFlameBeacons1"], "group": 1}])
    at80 = models.beast_grounds([{"mods": ["MonsterFlameBeacons1"], "group": 1, "level": 80}])
    lo1, hi1 = one[0]["hit"]["Fire"]
    lo80, hi80 = at80[0]["hit"]["Fire"]
    factor = models.beast_level_scale(one[0]["growth"], 80)[0]
    assert (lo80, hi80) == (pytest.approx(lo1 * factor), pytest.approx(hi1 * factor))
    assert "level 80" in at80[0]["level_how"] and "level-1" in one[0]["level_how"]


# --- Magma Barrier (models.magma_barrier_body / magma_barrier_model) ---

def test_magma_barrier_body_by_level():
    m = models.beast_catalog()["mods"][models.MAGMA_BARRIER_MOD]
    at80 = models.magma_barrier_body(m, 80)
    assert at80["limit"] == pytest.approx(2000) and at80["absorbed"] == pytest.approx(0.9)
    assert at80["hit"]["Fire"][0] == pytest.approx(10892, rel=0.01)
    mid = models.magma_barrier_body(m, 76)
    assert mid["limit"] == pytest.approx(1750)  # (linear between 72's 1500 and 80's 2000)
    assert models.magma_barrier_body(m, None)["limit"] == pytest.approx(40)


def test_magma_barrier_explodes_at_fill_plus_reform():
    """(A63-27 / R98-12 ruling + A64-2 / A64-24) min(up x 0.9 D / limit, 1 / (fill + 2.5 s), up x landed hits a
    second), up = 1.5 / (1.5 + 1.0) = 60%; rows 1.0 s always up and the 25,000 limit."""
    barrier = {"limit": 2000.0, "absorbed": 0.9, "hit": {"Fire": [10000.0, 14000.0]}, "seconds": 1.5, "level_how": "x"}
    presets = {"Boss": (3.0, [(0.3, 5000.0), (0.2, 1000.0)])}
    damage = (0.3 * 5000 + 0.2 * 1000) / 3.0
    hits = 0.5 / 3.0
    fill = 2000 / (0.9 * damage)
    dps, how, row = models.magma_barrier_model(barrier, presets, {"Fire": 50.0}, True, 1.0)
    assert dps == pytest.approx(min(0.6 * 0.9 * damage / 2000, 1 / (fill + 2.5), 0.6 * hits) * 6000.0)
    assert row == pytest.approx(min(0.9 * damage / 2000, 1 / (fill + 1.0), hits) * 6000.0) and row > dps
    assert "25,000" in how and "UNVERIFIED" in how and "60%" in how
    # (A64-24's example: one 20,000 hit every 3 s on a 2,000 limit: the hits cap, x the 60% up)
    big = models.magma_explosions(20000 / 3, 2000, 0.9, 2.5, 1 / 3, 0.6)
    assert big == pytest.approx(0.6 / 3)
    assert models.magma_explosions(0.0, 2000, 0.9, 2.5) == 0.0
    assert models.magma_barrier_model(barrier, presets, {"Fire": 50.0}, False, 1.0)[0] == 0.0  # (a ranged beast)
    assert models.magma_barrier_model(barrier, {}, {}, True)[0] == 0.0  # (no boss hit read: 0)


def test_magma_barrier_recast_is_time_not_attacking():
    lines, how = models.beast_mod_lines(models.MAGMA_BARRIER_MOD, "Companion: X", 6)
    assert lines == [{"kind": "Line", "line": "Minions deal 1% more Damage", "scale": pytest.approx(-40.0),
                      "tag": models.BEAST_TAG, "group": 6}]
    assert "40% less of its own damage" in how[0]


def test_magma_barrier_in_beast_grounds_and_not_a_ground():
    from builder.search import conditions

    grounds = models.beast_grounds([{"mods": [models.MAGMA_BARRIER_MOD], "group": 3, "level": 80}])
    assert [g["type"] for g in grounds] == ["barrier"]
    assert conditions.beast_ground_damage({}, grounds)[0] == 0.0  # (its explosions: Assumptions.beast_damage_line)


def test_minion_boss_kills_on_rows_leaves_its_answer():
    seen = {}
    args = ({"Armour": 1000, "FireResist": 30}, 5000.0, 0.0, None, "the beast", None)
    plain = models.minion_boss_kills(*args)
    hooked = models.minion_boss_kills(*args, on_rows=lambda p, gap, landed: seen.__setitem__(p, (gap, landed)))
    assert hooked == plain and seen
    assert all(gap > 0 and all(0 <= c <= 1 and h >= 0 for c, h in landed) for gap, landed in seen.values())


# --- Volatile Plants (COVU6's spec + RESEARCH99 R99-3 (d)): a plant every 5 s, TWO seeking orbs ---

def test_volatile_plants_two_seeking_orbs_reach_the_boss_anywhere():
    from builder.search import conditions

    near = models.beast_grounds([{"mods": ["MonsterVolatilePlants2"], "group": 2, "level": 80, "reach": (1.0, True)}])
    far = models.beast_grounds([{"mods": ["MonsterVolatilePlants2"], "group": 2, "level": 80, "reach": (8.0, False)}])
    assert near[0]["type"] == "burst" and near[0]["every"] == 5.0 and near[0]["count"] == 2
    assert near[0]["hit"]["Chaos"][0] == pytest.approx(28 * models.beast_level_scale([0.1, 0.0175, 1], 80)[0])
    dps, how = conditions.beast_ground_damage({}, near)
    assert dps > 0 and "every 5 s" in how[0]
    assert conditions.beast_ground_damage({}, far)[0] == pytest.approx(dps)  # (the orbs seek: not only beside it)
    one = conditions.beast_ground_damage({}, [{**near[0], "count": 1}])[0]
    assert dps == pytest.approx(2 * one)  # (an UNDERCOUNT x2 before)


def test_crystalline_barrier_twelve_mines_is_a_row_only():
    from builder.search import conditions

    grounds = models.beast_grounds([{"mods": ["MonsterAbyssalCrystalMineWall1"], "group": 1, "level": 80}])
    dps, how = conditions.beast_ground_damage({}, grounds)
    assert grounds[0]["count_row"][0] == 12 and dps > 0
    assert f"{dps * 12:.1f} a second" in how[0]  # (the row; the headline stays one mine)


# --- Final Gasp (models.final_gasp_alive) ---

def test_final_gasp_ghost_parts_are_rows_only():
    # alive 60% with a 7.5 s revive: 11.25 s alive between deaths; the ghost's +10 s -> 21.25 / 28.75, a ROW (A64-8)
    after, how, row = models.final_gasp_alive(0.6, 7.5, 10.0)
    assert after == pytest.approx(21.25 / 28.75)
    assert row == pytest.approx(1.0)  # (the revive running during a longer ghost: never down)
    assert "HEADLINE" in how and "ROWS" in how and "UNVERIFIED" in how and "(60% of the fight" in how
    assert models.final_gasp_alive(1.0, 7.5, 10.0)[0] == 1.0  # (never killed: no change)


def test_final_gasp_headline_keeps_the_plain_alive_share():
    from builder.search.assumptions import Assumptions

    a = Assumptions.__new__(Assumptions)
    a.build = type("B", (), {"minion_alive": {"Companion: X": 0.6}, "call": lambda self, *x, **k: {"skills": []}})()
    a.beast_choices = {3: {"mods": [models.FINAL_GASP_MOD], "skill": "Companion: X"}}
    share, how = a.beast_alive("Companion: X", 3)  # (auras / grounds: the plain share, the ghost a row)
    assert share == pytest.approx(0.6) and "ROWS" in how and "; ;" not in how
    acting = a.beast_life(0.6, "", 3, hits=True)[0]  # (its hits: +10 s acting a death, R99-3 (a))
    # (MECHR60: a Companion's own 15 s timer, 1.0.0 line 593; 60% alive = 22.5 s a life, and 10 s as a ghost)
    assert acting == pytest.approx(32.5 / 47.5)


# --- RESEARCH99 R99-3 (a) / (b): models.beast_life_share ---

def test_beast_life_share_final_gasp_and_kurgal():
    # 60% alive, 7.5 s revive: T = 11.25 s alive a life
    assert models.beast_life_share(0.6, 7.5, 10.0)[0] == pytest.approx(21.25 / 28.75)
    out, how = models.beast_life_share(0.6, 7.5, 0.0, kurgal=True)  # (two lives, a 1.5 s pause, then the revive)
    assert out == pytest.approx(22.5 / (22.5 + 1.5 + 7.5)) and "Kurgal" in how
    both = models.beast_life_share(0.6, 7.5, 10.0, kurgal=True)[0]
    assert both == pytest.approx(42.5 / (42.5 + 9.0))
    assert models.beast_life_share(1.0, 7.5, 10.0, True)[0] == 1.0  # (never killed: no change)
    assert models.beast_life_share(0.6, 7.5)[0] == 0.6  # (neither mod)


def test_kurgal_raises_the_auras_share_too():
    from builder.search.assumptions import Assumptions

    a = Assumptions.__new__(Assumptions)
    a.build = type("B", (), {"minion_alive": {"Companion: X": 0.6}, "call": lambda self, *x, **k: {"skills": []}})()
    a.beast_choices = {3: {"mods": [models.KURGAL_MOD], "skill": "Companion: X"}}
    share, how = a.beast_alive("Companion: X", 3)
    # (MECHR60: two lives of 22.5 s with a 1.5 s pause between them, then the Companion's own 15 s timer)
    assert share == pytest.approx(45 / 61.5) and "Kurgal" in how


# --- Soulflame Geysers: (MECHB118, the manager's 8 Dec ruling from R101-25b's clip) a line every 8 s burning 6 s,
# aimed at the boss: an added source through the boss's Fire resistance and the beast's alive share; rows 10 s and 0 ---

def test_soulflame_geysers_headline_a_line_every_eight_seconds():
    lines, how = models.beast_mod_lines(models.GEYSER_MOD, "Companion: X", 4, level=80)
    assert len(lines) == 1 and lines[0]["kind"] == "Derived" and "RE-CHECK at 1.0" in how[0]
    full = models.added_total(lines)
    assert full > 0
    half, _ = models.beast_mod_lines(models.GEYSER_MOD, "Companion: X", 4, level=80, alive=0.5, fire_resist=50.0)
    assert models.added_total(half) == pytest.approx(full * 0.5 * 0.5, rel=1e-3)
    assert "every 10 s" in how[0] and f"{full * 8 / 10:,.1f} DPS" in how[0]
    assert models.beast_mod_lines(models.GEYSER_MOD, "Companion: X", 4, level=80, roles=("defence",))[0] == []



def test_final_gasp_in_the_catalog_is_ten_seconds():
    twin = models.beast_catalog()["mods"][models.FINAL_GASP_MOD]["twin_stats"]
    assert twin[models.FINAL_GASP_STAT] == 10000


# --- Armoured / Evasive (models.beast_ratio_base) ---

def test_armour_and_evasion_ratio_lines_at_the_beast_level():
    lines, how = models.beast_mod_lines("MonsterExtraArmour1", "Companion: X", 4, level=80)
    assert lines and lines[0]["name"] == "Armour"
    assert lines[0]["value"] == pytest.approx(models.pob_monster_table("monsterArmourTable", 80))
    assert lines[0]["group"] == 4 and "level 80" in how[0]
    lines, how = models.beast_mod_lines("MonsterExtraEvasion1", "Companion: X", 4, level=80)
    assert lines[0]["value"] == pytest.approx(models.pob_monster_table("monsterEvasionTable", 80))
    assert models.pob_monster_table("monsterArmourTable", 80) == 4803  # (PoB Misc.lua's 80th entry)
    lines, how = models.beast_mod_lines("MonsterExtraArmour1", "Companion: X", 4)  # (no level read: none)
    assert lines == [] and "wasn't read" in how[0]


def test_object_readers_hook_calls_mechd19s_reader_when_it_exists(monkeypatch):
    seen = []
    monkeypatch.setattr(models, "BEAST_OBJECT_READERS", ("MonsterHinderAura1",), raising=False)
    monkeypatch.setattr(models, "beast_object_lines", lambda *a: (seen.append(a) or ([], ["read"])), raising=False)
    assert models.beast_mod_lines("MonsterHinderAura1", "Companion: X", 5) == ([], ["read"])
    assert seen and seen[0][0] == "MonsterHinderAura1" and seen[0][1] == 5


def test_death_mods_say_where_they_are_read():
    for mod in (models.KURGAL_MOD, models.FINAL_GASP_MOD):
        lines, how = models.beast_mod_lines(mod, "Companion: X", 4, level=80)
        assert lines == [] and "beast_life" in how[0] and "not read" not in how[0]


# --- Volatile Crag (BEAST12; RESEARCH94 R93-23): one burst every 5.5 s beside the boss, LOW; rows 4 s / 7 s / 0 ---

def test_volatile_crag_bursts_beside_the_boss_every_five_and_a_half_seconds():
    from builder.search import conditions

    for mod in ("MonsterVolatileRocks1", "MonsterVolatileRocks2", "MonsterAbyssVolatileRocks1"):
        assert models.beast_catalog()["mods"][mod]["kind"] == "burst"
    near = models.beast_grounds([{"mods": ["MonsterVolatileRocks1"], "group": 2, "level": 80, "reach": (1.0, True)}])
    far = models.beast_grounds([{"mods": ["MonsterVolatileRocks1"], "group": 2, "level": 80, "reach": (8.0, False)}])
    assert near[0]["every"] == 5.5 and near[0]["count"] == 1 and near[0]["radius"] == 2.0
    assert near[0]["hit"]["Fire"][0] == pytest.approx(19 * models.beast_level_scale([0.1, 0.0175, 1], 80)[0])
    dps, how = conditions.beast_ground_damage({}, near)
    assert dps > 0 and "every 5.5 s" in how[0]
    assert f"{dps * 5.5 / 4.0:.1f} a second" in how[0] and "row, 0 (" in how[0]
    assert conditions.beast_ground_damage({}, far)[0] == 0.0  # (the lower reading: the spawner by the beast)
    abyss = models.beast_grounds([{"mods": ["MonsterAbyssVolatileRocks1"], "group": 2, "level": 80, "reach": (1.0, True)}])
    assert abyss[0]["hit"]["Fire"][0] > near[0]["hit"]["Fire"][0]  # (31-47 vs 19-28 at level 1)
