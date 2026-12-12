"""RECHECK3E (11 Dec 2026): the 1.0 re-check's fix lane, successor of RECHECK3D. Each test names the 1.0 row it rests on."""
import pytest

from builder.search import models, recovery


# --- the manager 14:06 ruling 3: the generic totem-cost fallback stops charging placement for free placers ----------
# The 1.0 export (snapshot-27312575 GrantedEffects): SummonMetaTotemSpellTotemPlayer, SummonMetaTotemBallistaPlayer and
# AncestralWarriorTotemPlayer have CostTypes [] (RECHECK3D 6d15745e4: models.TOTEM_PLACE_COST_1_0 x0).
STATS = {"ManaCost": 20.0, "ManaPerSecondCost": 10.0, "LifeCost": 0.0, "Speed": 2.0, "TotemsSummoned": 3.0,
         "TotemPlacementSpeed": 0.5}


def test_free_placer_fallback_charges_the_uses_alone(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    kept, _ = recovery.totem_cost_10(STATS, "Fireball")
    assert kept[0]["value"] == pytest.approx(100 * (130.0 / 10.0 - 1))  # (20 x 2 x 3 = 120/s + PoB's 10/s placements)
    free, rows = recovery.totem_cost_10(STATS, "Fireball", free_placer="Spell Totem")
    assert len(free) == 1 and free[0]["name"] == "ManaCost"
    assert free[0]["value"] == pytest.approx(100 * (120.0 / 10.0 - 1))  # (the uses alone: an OVERCOUNT of 10/s gone)
    assert "Spell Totem places for no cost in 1.0" in rows[0]["value"]


def test_totem_free_placer_finds_the_placer_in_the_group(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    main = models.Skill("Fireball", group=2, spell=True)
    skills = [main, models.Skill("Spell Totem", group=2), models.Skill("Shockwave Totem", group=3)]
    assert models.totem_free_placer(skills, main) == "Spell Totem"
    assert models.totem_free_placer(skills, skills[2]) is None  # (Shockwave Totem places at x0.3, not free)
    awt = models.Skill("Ancestral Warrior Totem", group=4)
    assert models.totem_free_placer([awt], awt) == "Ancestral Warrior Totem"
    assert models.totem_free_placer([models.Skill("Fireball", group=5)], models.Skill("Fireball", group=5)) is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.totem_free_placer(skills, main) is None


# --- the manager 14:06 ruling 2: Storm Caster (Byrnabas, 1.0) a named UNDERCOUNT, not a silent 0 -------------------------
BYRNABAS_RAW = ("Rarity: UNIQUE\nByrnabas\nWide Belt\nImplicits: 1\nHas 2 Charm Slots\n+(30-40)% to Lightning Resistance\n"
                "Cannot be Shocked\n")


def test_byrnabas_storm_caster_is_a_named_gap_under_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    row = models.storm_caster_gap_row({"Belt": BYRNABAS_RAW, "Ring 1": "Rarity: RARE\nGale Loop\nRuby Ring\n"})
    assert row is not None and "UNDERCOUNT" in row["value"] and row["confidence"] == "LOW"
    assert models.storm_caster_gap_row({"Ring 1": "Rarity: RARE\nGale Loop\nRuby Ring\nCannot be Shocked\n"}) is None
    assert models.BYRNABAS_GATE.match("Cannot be Shocked") and models.BYRNABAS_GATE.match("+1 to Limit of Storm Skills")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.storm_caster_gap_row({"Belt": BYRNABAS_RAW}) is None  # (0.5's Byrnabas grants no skill)


# --- the pustule thresholds (MECHBB3 line 62's 1.0 VERDICT: the 1.0 shape) ------------------------------------------------
# The 1.0 export (snapshot-27312575 GrantedEffectStatSetsPerLevel; poe2db the same): Toxic Domain at 20: the full bonus
# at 10,355 Poison damage taken, 1% sooner per 17,605 millidamage, 11,650 a minute Overgrown; Poison Spores 17,605 /
# 11,650 / 10,355; Toxic Growth 2,071 / 3,521 / 11,650.
def test_pustule_1_0_table_reads_the_export():
    assert models.PUSTULE_LEVELS_1_0["Toxic Domain"][20] == (10355, 17605, 11650)
    assert models.PUSTULE_LEVELS_1_0["Toxic Domain"][13] == (1915, 3260, 1900)
    assert models.PUSTULE_LEVELS_1_0["Poison Spores"][20] == (17605, 11650, 10355)
    assert models.PUSTULE_LEVELS_1_0["Toxic Growth"][20] == (2071, 3521, 11650)
    # (R10 MODEL19: 1.0's Poison Pustule reads the Spores' table, PUSTULE_TABLE_OF)
    assert set(models.PUSTULE_LEVELS_1_0) == {models.PUSTULE_TABLE_OF.get(n, n) for n in models.PUSTULE_SKILLS}


def test_pustule_rows_take_1_0_stats_by_gem_level(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    old = {"index": 3, "speed": 1.0, "storedPoisonPerPercent": 969, "pustuleExpirePer": 466, "detonationTime": 15}
    groups = {3: {"gems": [{"name": "Toxic Domain", "level": 13}]}}
    row = models.pustule_rates_1_0([old], "Toxic Domain", [3], groups)[0]
    assert row["storedPoisonPerPercent"] == pytest.approx(1915 / 300) and row["pustuleRadiusPer"] == pytest.approx(1915 / 15)
    assert row["pustuleExpirePer"] == pytest.approx(3.26) and row["pustuleExpireScale"] == 1.0
    assert row["pustuleGrowPerMinute"] == 1900 and "gem level 13" in row["_level10"]
    unread = models.pustule_rates_1_0([old], "Toxic Domain", [3], {})[0]  # (no level read: 20, said)
    assert unread["storedPoisonPerPercent"] == pytest.approx(10355 / 300) and "20 taken" in unread["_level10"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.pustule_rates_1_0([old], "Toxic Domain", [3], groups) == [old]


def test_pustule_growth_model_uses_1_0_units(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    base = {"index": 3, "speed": 0.2, "detonationTime": 15}
    row = models.pustule_row_1_0(base, "Toxic Domain", 20)
    mods, notes = models.pustule_growth_model([row], "Toxic Domain", 2000.0, 0.0, 1.0)
    assert mods and "(1.0's stat)" in notes[0]["basis"] and "x sixty" not in notes[0]["basis"]
    # 1% sooner per 17.6 damage: 2,000 Poison a second bursts it well before 15 s
    t = models.pustule_fuse_with_store(2000.0, 15.0, row["pustuleExpirePer"])
    assert t == pytest.approx(4.333, abs=0.01)  # (t + 2000 t^2 / (200 x 17.605) = 15)
    assert f"bursts at ~{t:.1f} s" in notes[0]["basis"]


def test_poison_spores_pustule_takes_the_supported_skills_level(monkeypatch):
    """PoB gives the Spores support one level (1): the supported skill's gem level is read (UNVERIFIED, the cautious one)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    groups = {2: {"gems": [{"name": "Lightning Arrow", "level": 18},
                           {"name": "Poison Spores", "support": True, "level": 1}]}}
    row = models.pustule_rates_1_0([{"index": 2}], "Poison Spores", [2], groups)[0]
    assert row["storedPoisonPerPercent"] == pytest.approx(11070 / 300) and "gem level 18" in row["_level10"]


# --- Explosive Shot's 1.0 explosion on an Ignited boss (the 1.0 export: 50% of the Ignite's Magnitude, explosive_shot.csd)
def test_explosive_shot_explosion_reads_the_strongest_ignite_up(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    # two sources: 1,000/s up 50% (absent 0.5), 400/s up 80% (absent 0.2): expected 1000 x 0.5 + 400 x 0.8 x 0.5 = 660
    mods, rows = models.explosive_shot_explosion_1_0(2.0, [("Weak", 400.0, 0.2), ("Strong", 1000.0, 0.5)])
    assert rows[0]["value"] == pytest.approx(0.5 * 660 * 2.0, abs=0.1)
    assert models.added_total(mods) == pytest.approx(660.0, rel=1e-6)
    none_mods, none_rows = models.explosive_shot_explosion_1_0(2.0, [])
    assert none_mods == [] and none_rows[0]["value"] == 0 and "no other group" in none_rows[0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.explosive_shot_explosion_1_0(2.0, [("Strong", 1000.0, 0.5)]) == ([], [])


def test_ignite_source_magnitudes_match_rows_by_name():
    from builder.search import conditions

    rows = {2: {"name": "Flame Wall", "IgniteDPS": 900.0}, 3: {"name": "Spark", "IgniteDPS": 0.0}}
    got = conditions.ignite_source_magnitudes(rows, [("Flame Wall", 1.0, 0.5, 4.0), ("Spark", 2.0, 0.1, 4.0)])
    assert got == [("Flame Wall", 900.0, conditions.periodic_absent(0.5, 4.0))]
