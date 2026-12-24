"""COV80 (coverage list B, continuing COV79 on cov-r10d): pure tests, no PoB."""


def test_boss_scaling_innates_are_no_effect_rulings_with_a_life_row():
    """RESEARCH101 R101-86: the boss per-level curve selectors and the boss reward tag move nothing on a player minion."""
    from builder.ledger.coverage import INNATE_RULINGS
    for stat in ("set_use_boss_incremental_stats", "set_additional_life_scaling_index", "i_am_boss_of_tier"):
        status, kind, _, why = INNATE_RULINGS[stat]
        assert status == "ledger" and why.startswith("no effect on a player minion")
        assert "R101-86" in why and "checked" in why
    # the one alternative reading kept as a row: the boss Life curve, Life only
    assert "Life only" in INNATE_RULINGS["set_use_boss_incremental_stats"][3]
    assert "RE-CHECK at 1.0" in INNATE_RULINGS["set_additional_life_scaling_index"][3]


CB_SAMPLE = '''minions["Metadata/Monsters/Bird2/MutantBird2Minion1"] = {
\tname = "Chetza, the Feathered Plague",
\tmodList = {
\t\t-- TamedMonsterCorruptedBloodOnHit [corrupted_blood_on_hit_num_stacks = 1]
\t\t-- TamedMonsterCorruptedBloodOnHit [corrupted_blood_on_hit_duration = 4000]
\t\t-- TamedMonsterCorruptedBloodOnHit [corrupted_blood_on_hit_%_average_damage_to_deal_per_minute_per_stack = 600]
\t\tmod("StunDuration", "OVERRIDE", 4, 0, 0), -- set_base_heavy_stun_duration_ms [set_base_heavy_stun_duration_ms = 4000]
\t},
}
'''


def test_monster_innate_stats_reads_every_rows_comment():
    from builder.search import models
    got = models.monster_innate_stats(CB_SAMPLE)["Metadata/Monsters/Bird2/MutantBird2Minion1"]
    assert got == {"corrupted_blood_on_hit_num_stacks": 1.0, "corrupted_blood_on_hit_duration": 4000.0,
                   "corrupted_blood_on_hit_%_average_damage_to_deal_per_minute_per_stack": 600.0,
                   "set_base_heavy_stun_duration_ms": 4000.0}  # (a translated row's trailing comment too)


def test_minion_corrupted_blood_stacks_to_the_cap_at_10_percent_of_the_hit_a_second():
    from builder.search import models
    innate = models.monster_innate_stats(CB_SAMPLE)["Metadata/Monsters/Bird2/MutantBird2Minion1"]
    hit = {"AverageHit": 1000.0, "Speed": 1.0, "HitChance": 100.0}
    # no fight length: the climb isn't counted, refresh-all holds the cap of 10: 10 x 10% x 1000 = 1000 DPS
    dps, mods, notes = models.minion_corrupted_blood_model("Tamed Companion", innate, hit, None, True, key=3)
    assert abs(dps - 1000.0) < 1e-6 and mods[0]["name"].endswith("MinionCorruptedBlood3")
    assert "own 4 s: 4.00 stacks" in notes[0]["basis"]  # (the own-timers row: 1 hit/s x 4 s)
    # half alive halves it; misses land no stack
    assert abs(models.minion_corrupted_blood_model("x", innate, {**hit, "HitChance": 50.0}, None, True, 0.5)[0] - 500.0) < 1e-6
    # a long fight counts the climb (below the cap on average), a short gap-free one far below
    long = models.minion_corrupted_blood_model("x", innate, hit, 100.0, True)[0]
    assert 900.0 < long < 1000.0
    # not counted by the score, or no hit: 0 with a note
    for args in ((hit, None, False), ({}, None, True)):
        dps, mods, notes = models.minion_corrupted_blood_model("x", innate, *args)
        assert dps == 0 and mods == [] and notes[0]["value"] == 0
    # a monster without the mod: nothing at all
    assert models.minion_corrupted_blood_model("x", {}, hit, None, True) == (0.0, [], [])


def test_corrupted_blood_rows_are_modelled_with_one_ledger_entry():
    from builder.ledger import entries
    from builder.ledger.coverage import INNATE_RULINGS
    from builder.search import models
    for stat in models.MONSTER_CB_STATS:
        assert INNATE_RULINGS[stat][:3] == ("model", "damage", models.MINION_CB_ENTRY)
    found = [e for e in entries() if e.id == models.MINION_CB_ENTRY]
    assert len(found) == 1 and set(found[0].raw["stats"]) == set(models.MONSTER_CB_STATS)


def test_minion_innate_hit_lines_reads_a_chetza_companion(monkeypatch):
    """The assumptions wiring: a Tamed Companion group whose monster carries the mod, counted as the main group."""
    from builder.search import assumptions, models
    # (BEAST13, A67-48: the 0.5 rules; under 1.0 a tamed Chetza / Scourge has no Corrupted Blood (1.0.0 lines 735 /
    # 737): tests/test_beast13.py pins that side)
    monkeypatch.setenv("POE2_RULES", "0.5")
    mid = "Metadata/Monsters/Bird2/MutantBird2Minion1"
    sample = {mid: {"corrupted_blood_on_hit_num_stacks": 1.0, "corrupted_blood_on_hit_duration": 4000.0,
                    "corrupted_blood_on_hit_%_average_damage_to_deal_per_minute_per_stack": 600.0}}
    monkeypatch.setattr(models, "monster_innate_stats", lambda text=None: sample)
    monkeypatch.setattr(models, "counted_minion_skill", lambda *a, **k: ("MeleeAtAnimationSpeedUnique", {}))
    group = {"index": 2, "enabled": True, "skills": [{"name": "Tamed Companion", "id": "SummonBeastPlayer", "minion": mid}]}
    calls = []

    class Fake:
        objective = None
        minion_alive = None

        def groups(self):
            return [group]

        def main_group(self):
            return group

        def call(self, name, **kw):
            calls.append((name, kw))
            if name == "stats":
                return {"FullDPS": 0.0}
            return {"AverageHit": 600.0, "Speed": 2.0, "HitChance": 100.0}

    monkeypatch.setattr(assumptions, "pob_disabled", lambda build: set())
    holder = type("H", (), {"build": Fake()})()
    mods, notes = assumptions.Assumptions.minion_innate_hit_lines(holder)
    assert ("minionSkillHit", {"index": 2, "active": 1, "skill": "MeleeAtAnimationSpeedUnique"}) in calls
    assert abs(mods[0]["value"] - 600.0 * 100) < 1  # (10 stacks x 10% x 600 = 600 DPS, in hundredths)


def test_a_minions_innate_impales_join_the_pool_your_attacks_extract():
    from builder.search import models
    innate = {"impale_on_hit_%_chance": 50.0, "impale_magnitude_+%": 50.0, "cannot_consume_impale": 1.0}
    hit = {"AverageHit": 1000.0, "Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "PhysicalHitAverage": 800.0,
           "ImpaleEffectInc": 0.0, "ImpaleEffectMore": 1.0}
    name, lands, row = models.minion_impale_row("Tamed Companion", innate, hit)
    assert lands == 2.0 and row["LedgerImpaleExtract"] == 0.0 and row["LedgerImpaleEffect"] == 1.5
    part = models.impale_parts(row)
    assert abs(part["magnitude"] - 0.3 * 1.5 * 800.0) < 1e-6 and part["inflict"] == 0.5
    # no Attack to Extract: nothing; your main Attack Extracting 3 hits a second takes the minion's 1 Impale a second
    assert models.impale_others(None, [(name, lands, row)])[0] == 0.0
    main = {"AverageHit": 100.0, "TotalDPS": 300.0, "LedgerImpaleExtract": 1.0, "LedgerImpaleChance": 0.0}
    extra, how = models.impale_others(main, [(name, lands, row)])
    assert abs(extra - 1.0 * 360.0) < 1e-6 and "Impales 1.00/s" in how
    # half alive halves its Impales; a monster without the mod or without a hit: no row
    assert models.minion_impale_row("x", innate, hit, 0.5)[1] == 1.0
    assert models.minion_impale_row("x", {}, hit) is None and models.minion_impale_row("x", innate, {}) is None


def test_impale_rows_are_modelled_with_one_ledger_entry():
    from builder.ledger import entries
    from builder.ledger.coverage import INNATE_RULINGS
    from builder.search import models
    for stat in (models.MINION_IMPALE_MAGNITUDE, *models.MINION_NO_EXTRACT):
        assert INNATE_RULINGS[stat][:3] == ("model", "damage", models.MINION_IMPALE_ENTRY)
    found = [e for e in entries() if e.id == models.MINION_IMPALE_ENTRY]
    assert len(found) == 1


def test_navira_is_pressed_on_cooldown_only_where_it_feeds_something():
    from builder.search import models
    well, oasis = ["Grants Skill: Navira's Well"], ["Grants Skill: Navira's Oasis"]
    # the Well with Energy Shield: its rate at the 6 s of 12 up, the Command's 0.4 s every 12 s off the main skill
    mods, notes, presses = models.navira_model(well, 100.0, None, main="Spark", es=500.0)
    es_line = next(m for m in mods if "Energy Shield Recharge Rate" in str(m))
    time_line = next(m for m in mods if m.get(models.PLAYER_TIME_KEY) == "Navira's Well")
    assert abs(es_line["scale"] - 109 * 0.5) < 1e-6
    assert abs(time_line["scale"] + 100 * 0.4 / 12) < 1e-3 and time_line["skill"] == "Spark"
    assert abs(presses["Navira's Well"][0] - 1 / 12) < 1e-9 and "without it" in notes[0]["basis"]
    # no Energy Shield: not pressed, nothing charged; a minion main skill: pressed, no time charged
    assert models.navira_model(well, 100.0, None, main="Spark", es=0.0)[0] == []
    mods, _, presses = models.navira_model(well, 100.0, None, main="Raise Zombie", es=500.0, minion_main=True)
    assert presses and not any(m.get(models.PLAYER_TIME_KEY) for m in mods)
    # the Oasis at the build's Chilled Ground share; none: not pressed
    mods, notes, presses = models.navira_model(oasis, 1.0, (0.25, "Frost Wall"), main="Spark")
    charges = next(m for m in mods if "Life Flasks gain" in str(m))
    assert abs(charges["scale"] - 0.5 * 0.25) < 1e-9 and "Navira's Oasis" in presses
    assert models.navira_model(oasis, 1.0, None, main="Spark") [0] == []
    assert models.navira_model(well + oasis, 100.0, (0.5, ""), {models.NAVIRA_ENTRY}, "Spark", 500.0) == ([], [], {})


def test_small_innate_stats_are_ruled_with_their_evidence():
    from builder.ledger.coverage import INNATE_RULINGS
    for stat in ("base_heavy_stun_duration_ms", "base_presence_radius", "start_at_zero_energy_shield"):
        status, _, _, why = INNATE_RULINGS[stat]
        assert status == "ledger" and why.startswith("no effect") and "checked" in why
    assert "12%" in INNATE_RULINGS["start_at_zero_energy_shield"][3]  # (the bounded row)
    assert INNATE_RULINGS["how_stunning"][0] == "ledger" and "R101-89" in INNATE_RULINGS["how_stunning"][3]


# --- COV80 build test bt2 (09 Dec): the relaxation hints' stale "Phase 3" text, and a gear round the deadline cut ---
def test_relaxations_no_phase3_and_gear_cut():
    from builder.search.run import relaxations
    failing = [{"label": "Life + Energy shield", "requested": "≥ 5,000", "delivered": "2,668"},
               {"label": "DPS gate", "requested": "≥ 10,000", "delivered": "889"}]
    plain = relaxations(failing)
    assert all("Phase 3" not in h and "Continue" not in h for h in plain)
    assert plain[0].startswith("lower the life + energy shield floor to 2,668, the most found in this search")
    cut = relaxations(failing, [{"step": "gear round", "part": "Helmet and the slots after it"}])
    assert all("the gear round didn't finish" in h for h in cut)
    other = relaxations(failing, [{"step": "skill screen", "part": "main skill choice"}])
    assert other == plain
