"""(R10 REL10, patch 1.0.1) The numbers 1.0.1 changes are read from the newest export: on 1.0.0's data they are exactly the
typed ones, on a small made-up 1.0.1 export the notes' new ones. No PoB."""

import json
import types

import pytest

from builder.preview import assassin, buried, contingency, intimidate, plunge, skills, vortex
from builder.search import conditions, live_stats, mechr1, models, r10_gemr1

A = "active_skill_aftershock_damage_+%_final"
BLADES = "base_maximum_number_of_blade_pillars_allowed"
LEVELS = range(1, 41)


def _export(root, build, sets, keywords):
    """A data/game-<build> folder: sets = {stat set: ({stat: constant}, {stat: {level: value}}, {level: BaseMultiplier})}."""
    folder = root / f"game-{build}"
    (folder / "tables").mkdir(parents=True)
    ids = sorted({s for const, rows, _ in sets.values() for s in (*const, *rows)} | {"unused"})
    at = {s: i for i, s in enumerate(ids)}
    stat_sets, per_level = [], []
    for n, (name, (const, rows, base)) in enumerate(sets.items()):
        stat_sets.append({"_index": n, "Id": name, "ConstantStats": [at[s] for s in const],
                          "ConstantStatsValues": list(const.values()), "ImplicitStats": []})
        for lv in LEVELS:
            per_level.append({"StatSet": n, "GemLevel": lv, "BaseMultiplier": base.get(lv, 0),
                              "AdditionalStats": [at[s] for s in rows], "AdditionalStatsValues": [r[lv] for r in rows.values()],
                              "FloatStats": [], "BaseResolvedValues": []})
    for name, table in (("Stats", [{"Id": s} for s in ids]), ("GrantedEffectStatSets", stat_sets),
                        ("GrantedEffectStatSetsPerLevel", per_level),
                        ("KeywordPopups", [{"Id": k, "Definition": v} for k, v in keywords.items()])):
        (folder / "tables" / f"{name}.json").write_text(json.dumps(table), encoding="utf-8")
    return str(folder)


@pytest.fixture
def rules10(monkeypatch):
    from builder import rules10 as rules

    monkeypatch.setattr(rules, "on", lambda: True)


@pytest.fixture
def patch_101(tmp_path, monkeypatch):
    """The newest export is a 1.0.1 one with the notes' numbers (levels the notes don't give: made up, rising)."""
    flat = lambda v: {lv: v for lv in LEVELS}  # noqa: E731
    folder = _export(tmp_path, 28000000, {
        "VolcanicFissurePlayer": ({A: -40}, {}, {}),
        "BladeVortexStormPlayer": ({}, {"blade_vortex_maximum_number_of_hits_per_blade": {lv: 6 + (lv - 1) // 6 for lv in LEVELS}}, {}),
        "ShadowExtractionPlayer": ({}, {}, flat(8700)),
        "ShadowExtractionBackstabPlayer": ({}, {}, {**flat(20000), 7: 9700, 20: 27400}),
        "EngulfedInDarknessPlayer": ({}, {}, flat(200)),
        "IntimidatePlayer": ({"warcry_empowers_per_X_monster_power_mp_cap": 50},
                             {"insulting_cry_max_triggered_shockwaves_per_action": {lv: 5 if lv < 10 else 7 for lv in LEVELS}}, {}),
        "TriggeredBladePillarPlayer": ({BLADES: 12}, {}, {}),
        "TriggeredBladePillarPlayerHighLimit": ({BLADES: 17}, {}, {}),
        "ContingencyPlanPlayer": ({"contingency_plan_additional_traps_to_attempt_to_throw": 2}, {}, {}),
        "QueensProcessionReservationPlayer": ({"locust_dash_self_hit_stun_multiplier_+%_final": 300}, {}, {}),
        "CyclonePlayer": ({"channel_end_duration_as_%_of_use_time": 60}, {}, {}),
        "ArcticCyclonePlayer": ({"unused": 1}, {}, {}),  # (MECHR67: the real 1.0.1 export drops the stat from both)
        "ClusterTrapBombletPlayer": ({"base_skill_detonation_time": 3000}, {}, {}),
        "CobraLashPlayer": ({"unused": 1}, {}, {}),
    }, {"Trap": "By default:\r\n• Your Trap [Limit] is 7\r\n"})
    monkeypatch.setattr(live_stats, "_folder", lambda: folder)


@pytest.fixture
def no_export(monkeypatch):
    monkeypatch.setattr(live_stats, "_folder", lambda: None)


def _typed_answers():
    assert live_stats.trap_limit() == r10_gemr1.TRAP_LIMIT == mechr1.STEALTH_TRAP_LIMIT == 5
    assert plunge.blade_limit() == plunge.LIMIT == 10 and mechr1.blade_zap_limit(["Earthrend"]) == 10
    assert mechr1.blade_zap_limit(["Rain of Steel"]) == 15
    assert [vortex.blade_hits(n) for n in (1, 6, 7, 13, 19, 20, 37)] == [5, 5, 6, 7, 8, 8, 11]
    assert models.molten_aftershock_scale_1_0("Volcanic Fissure") == 0.3
    assert intimidate.empowered(100.0) == intimidate.empowered(100.0, 20) == 5 and intimidate.empowered(20.0, 20) == 2
    assert intimidate.power_cap(20) == 50 and intimidate.most_waves(20) == 5
    assert contingency.extra_traps()[0] == 1 and "spends a Cooldown use" in contingency.extra_traps()[1]
    assert contingency.trap_cdr(1) == -36 and contingency.trap_cdr(20) == 40 and contingency.trap_cdr(22) == 44
    assert r10_gemr1.channel_end_row_pct("Cyclone") == 180 and r10_gemr1.channel_end_row_pct("Blade Plunge") == 80
    assert r10_gemr1.channel_end_row_pct("Spark") == 0
    assert "30% increased Damage" not in assassin.soul_collector_note()["basis"]


def test_without_an_export_the_typed_numbers_stand(rules10, no_export):
    assert live_stats.build_number() == 0 and not live_stats.since_1_0_1()
    _typed_answers()


def test_on_1_0_0_data_nothing_moves(rules10, monkeypatch):
    folder = live_stats.support10_data.ROOT / f"game-{live_stats.LAST_1_0_0_BUILD}"
    if not (folder / "tables").is_dir():
        pytest.skip("the 1.0.0c export isn't here")
    monkeypatch.setattr(live_stats, "_folder", lambda: str(folder))
    assert live_stats.build_number() == live_stats.LAST_1_0_0_BUILD and not live_stats.since_1_0_1()
    _typed_answers()
    for stat_set, typed in (("ShadowExtractionPlayer", skills.EXTRACTION_MULT),
                            ("ShadowExtractionBackstabPlayer", skills.BACKSTAB_MULT),
                            ("EngulfedInDarknessPlayer", skills.GRASP_MULT),
                            ("TriggeredIntimidateShockwavePlayer", intimidate.SHOCKWAVE_MULT)):
        assert live_stats.multipliers(stat_set, typed) == typed
    # the stats the 1.0.1 readers ask for are really there (a renamed one would answer the typed number in silence)
    for name, stat_set in models.MOLTEN_AFTERSHOCK_SETS_1_0.items():
        assert live_stats.value(stat_set, models.MOLTEN_AFTERSHOCK_STAT_1_0, 0) == -70, name
    assert live_stats.value("TriggeredBladePillarPlayerHighLimit", BLADES, 0) == 15
    assert live_stats.value("RainOfSteelPlayer", "dummy_+_maximum_number_of_blade_pillars_allowed", 0) == buried.RAIN_LIMIT_BONUS
    assert live_stats.value("QueensProcessionReservationPlayer", "locust_dash_self_hit_stun_multiplier_+%_final", 0) == 100
    # (REL11) Queen's Procession's self damage and multiplier, every level read from the files, none typed
    for stat in ("active_skill_minimum_physical_self_damage_to_take", "active_skill_maximum_physical_self_damage_to_take",
                 "BaseMultiplier"):
        assert len(live_stats._series(str(folder), "QueensProcessionReservationPlayer", stat)) == len(models.QP_10) == 40
    assert all(models.queens_procession_row_10(level) == row for level, row in models.QP_10.items())
    assert live_stats.flag("CobraLashPlayer", r10_gemr1.CL_STAT, False)
    for name, stat_set in r10_gemr1.CHANNEL_END_SETS.items():
        assert live_stats.value(stat_set, "channel_end_duration_as_%_of_use_time", 0) == r10_gemr1.CHANNEL_END_ROWS[name]


def test_on_1_0_1_data_the_notes_numbers(rules10, patch_101):
    assert live_stats.since_1_0_1()
    assert live_stats.trap_limit() == 7
    assert plunge.blade_limit() == 12 and mechr1.blade_zap_limit(["Earthrend"]) == 12
    assert mechr1.blade_zap_limit(["Rain of Steel"]) == 17
    assert [vortex.blade_hits(n) for n in (1, 20)] == [6, 9]  # one more hit at every level
    gap, scale, _, how = models.molten_aftershock_1_0("Volcanic Fissure")
    assert (gap, scale) == (0.5, 0.6) and "40% less damage (x0.6" in how
    assert models.molten_aftershock_1_0("Molten Crash")[1] == 0.3  # (this made-up export lacks its set: the typed number)
    # (MISSING6, U157: the real 1.0.1 export keeps the 50 Power; what rises is how many Shockwaves one Empowered attack sends)
    assert intimidate.empowered(100.0, 20) == 5 and intimidate.empowered(20.0, 20) == 2
    assert intimidate.most_waves(20) == 7 and intimidate.most_waves(1) == 5
    assert contingency.extra_traps()[0] == 2 and "one Trap a throw is counted" in contingency.extra_traps()[1]
    assert r10_gemr1.channel_end_row_pct("Cyclone") == 60
    assert r10_gemr1.channel_end_row_pct("Arctic Cyclone") == 0  # (gone from a set the export holds: not the old 180)
    assert r10_gemr1.channel_end_row_pct("Blade Plunge") == 80  # (a set this made-up export lacks: the typed number)
    assert live_stats.value("ArcticCyclonePlayer", "channel_end_duration_as_%_of_use_time", 180.0) == 180.0  # (no `gone`)
    assert "30% increased Damage (150)" in assassin.soul_collector_note()["basis"]
    back = live_stats.multipliers("ShadowExtractionBackstabPlayer", skills.BACKSTAB_MULT)
    assert back[6] == 1.97 and back[19] == 3.74


def test_cobra_lash_makes_no_necrotic_poison_from_1_0_1(rules10, patch_101):
    mods, added, notes = r10_gemr1.cobra_lash(None, types.SimpleNamespace(name="Cobra Lash"), {}, {}, [("Poison Trap", 100.0, 5.0)])
    assert mods == [] and added == 0 and notes[0]["value"] == 0 and "1.0.1" in notes[0]["basis"]


def _leave_the_old_stat(folder, description, line=None):
    """The made-up 1.0.1 export with Cobra Lash's old stat still there, its description, and its own text file's line."""
    import pathlib

    tables = pathlib.Path(folder) / "tables"
    stats = json.loads((tables / "Stats.json").read_text(encoding="utf-8"))
    stats += [{"Id": r10_gemr1.CL_STAT}, {"Id": "skill_specific_stat_description_mode"}]
    sets = json.loads((tables / "GrantedEffectStatSets.json").read_text(encoding="utf-8"))
    row = next(r for r in sets if r["Id"] == "CobraLashPlayer")
    row["ImplicitStats"] = [len(stats) - 2, len(stats) - 1]
    for name, table in (("Stats", stats), ("GrantedEffectStatSets", sets), ("ActiveSkills", [
            {"Id": "cobra_lash", "Description": description, "StatDescription": "Data/StatDescriptions/x/cobra_lash.csd"}])):
        (tables / f"{name}.json").write_text(json.dumps(table), encoding="utf-8")
    if line:
        path = pathlib.Path(folder) / "files" / "data" / "statdescriptions" / "x" / "cobra_lash.csd"
        path.parent.mkdir(parents=True)
        path.write_text(f'description\n\t1 skill_specific_stat_description_mode\n\t1\n\t\t1 "{line}"\n', encoding="utf-16")
    for cached in (live_stats._sets, live_stats._stat_ids, live_stats._constants, live_stats._series, live_stats._skill_texts,
                   live_stats._own_lines, live_stats.support10_data._table):
        cached.cache_clear()


def _lash(row):
    lash = types.SimpleNamespace(name="Cobra Lash")
    return r10_gemr1.cobra_lash(None, lash, {}, row, [("Poison Trap", 100.0, 5.0)])


def test_cobra_lash_old_stat_left_behind_still_makes_none(rules10, patch_101):
    # (AUDIT111 A67-578) GGG may leave the stat in the files: the notes and the skill's own text decide
    _leave_the_old_stat(live_stats._folder(), "Spreads [Poison] from the first [Poison|Poisoned] target Hit.")
    assert live_stats.flag("CobraLashPlayer", r10_gemr1.CL_STAT, False) and not r10_gemr1.cobra_lash_necrotic()
    mods, added, notes = _lash({"PoisonDPS": 50.0})
    assert mods == [] and added == 0 and "Its own chance to Poison counts" in notes[0]["basis"]


def test_cobra_lash_the_games_own_words_outrank_the_notes(rules10, patch_101):
    _leave_the_old_stat(live_stats._folder(), "it replaces their regular [Poison] with [NecroticPoison|Necrotic Poison]")
    assert r10_gemr1.cobra_lash_necrotic()


def test_cobra_lash_that_cannot_poison_by_its_text_gets_none_of_its_own(rules10, patch_101):
    _leave_the_old_stat(live_stats._folder(), "Spreads [Poison].", "Cannot otherwise inflict [Poison]")
    assert not r10_gemr1.cobra_lash_own_poison()
    mods, added, notes = _lash({"PoisonDPS": 50.0})
    assert [m["name"] for m in mods] == ["CannotPoison"] and added == 0 and "taken out" in notes[0]["basis"]


def test_cobra_lash_reads_its_real_text_file(rules10, monkeypatch):
    folder = live_stats.support10_data.ROOT / f"game-{live_stats.LAST_1_0_0_BUILD}"
    if not (folder / "files").is_dir():
        pytest.skip("the 1.0.0c export isn't here")
    monkeypatch.setattr(live_stats, "_folder", lambda: str(folder))
    assert "Necrotic" in live_stats.skill_text("cobra_lash") and r10_gemr1.cobra_lash_necrotic()
    assert not r10_gemr1.cobra_lash_own_poison()  # ("Cannot otherwise inflict [Poison]", in 1.0.0c's own file)


def test_winters_bite_freezes_a_boss_once_from_1_0_1(rules10, monkeypatch):
    stats = {"_main_types": {"Attack"}, "_enemy_full_life": (0.2,), "_daze_fight_seconds": 100.0, "Speed": 2.0}
    line = ["Freezes targets with Opening Blows"]
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: False)
    before = conditions.opening_blow_frozen(line, stats)
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: True)
    after = conditions.opening_blow_frozen(line, stats)
    freeze = models.immobilise_duration(stats, "Freeze")
    assert before[0] == pytest.approx(0.2 + freeze / 100) and after[0] == pytest.approx(freeze / 100)
    assert after[2:] == (pytest.approx(freeze), 100.0, 1) and "once" in after[1]
