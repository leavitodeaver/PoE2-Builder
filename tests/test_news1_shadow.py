"""NEWS1 (R10, the 1.0 Shadow lane): pure tests, no PoB."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from builder import preview
from builder.preview import stealth

ROOT = Path(__file__).resolve().parents[1]


def _row(name: str) -> dict:
    return next(r for r in preview.gem_rows() if r["name"] == name)


def test_shrouds_25_spirit_buff_card_is_the_0_5_prototype_not_1_0s_shroud():
    # 1.0.0.md line 108 "New Skill: Shroud." The 25-Spirit "Gain Stealth after not using Skills or being Hit" card on
    # poe2db's Shroud page is the 0.5 client's "[DNT-UNUSED] Shroud" prototype (SkillGemShroud -> ShroudPlayer); 1.0's
    # Shroud does NOT grant it (RESEARCH101 R101-16, MEDIUM; AUDIT67 A67-2 asked for that evidence): no undercount.
    row = _row("Shroud")
    assert row["model"]["cooldown"] == 7 and row["model"]["damage_pct"] == 94
    buff = [text for text in row["not_modelled"] if "25-Spirit" in text]
    assert len(buff) == 1 and "R101-16" in buff[0] and "NOT 1.0's Shroud" in buff[0] and "no undercount on the 1.0 path" in buff[0]
    assert "R101-16" in json.dumps(_row("Conceal")) and "possible reserved buff" not in json.dumps(_row("Conceal"))
    source = (ROOT / "builder" / "preview" / "stealth.py").read_text(encoding="utf-8")
    assert "SkillGemShroud -> GrantedEffects ShroudPlayer" in source and "R101-16" in source
    assert "possible 25-Spirit" not in source and "different, unused" not in source
    assert stealth.STEALTH_SKILL == "Shroud"


def test_trap_skills_are_scored_on_published_trap_weapons_or_held_with_a_reason():
    # 1.0.0 lines 88-111: the trap skills; AUDIT67 A67-9: score what the unique traps' numbers allow, hold the rest.
    scored = {"Cluster Trap", "Concussive Trap", "Electrocution Trap", "Fire Trap", "Freezing Trap", "Null Trap",
              "Shrapnel Trap"}
    assert scored <= preview.names() and not scored & preview.TRAP_SKILLS
    for name in scored:
        row = _row(name)
        assert row["weaponTypes"] == ["TrapTool"] and row["model"]["cooldown"] > 0, name
    assert _row("Fire Trap")["model"]["damage_pct"] == 352 and _row("Fire Trap")["model"]["storedUses"] == 2
    assert {"Poison Trap", "Weaver's Trap", "Detonate", "Dart Traps"} == preview.TRAP_SKILLS
    assert not preview.TRAP_SKILLS & preview.names()


def test_the_trap_weapons_numbers_are_the_1_0_weapon_rows():
    """(RECHECK2 P3; was the unique cards less their lines) WeaponTypes rows 440 / 438 of the installed 1.0 build 27312575:
    Spike Trap 21-43; Brazier Trap 22-37 with its implicit's hidden 35% as Fire (the split LOW)."""
    from builder.preview import traps

    assert traps.TRAP_BASES["Spike Trap"]["PhysicalMin"] == 21 and traps.TRAP_BASES["Spike Trap"]["PhysicalMax"] == 43
    brazier = traps.TRAP_BASES["Brazier Trap"]
    assert (brazier["PhysicalMin"], brazier["PhysicalMax"]) == pytest.approx((14.3, 24.05))
    assert (brazier["FireMin"], brazier["FireMax"]) == pytest.approx((7.7, 12.95))
    assert traps.BRAZIER_TRAP_SPEED == pytest.approx(1.85 / 1.12, abs=0.01)
    assert traps.SPIKE_TRAP_REQ["level"] == 33 and traps.BRAZIER_TRAP_REQ["level"] == 21
    assert "FireMin" not in traps.TRAP_BASES["Spike Trap"]  # (Rune Gear's card shows no Fire)
    assert not any(b["name"] == "Brazier Trap" for b in preview.base_rows())  # (traps.py makes it, in PoB and GameData)
    assert "ModFlag.Trap" in traps.installer() and '"TrapTool"' in traps.installer()
    # (RECHECK2B A80-16) all 22 1.0 trap bases (WeaponTypes 434-455), offered as plain bases
    assert len(traps.TRAP_BASES) == 22 and traps.TRAP_BASES["Arsonist's Trap"]["FireMax"] == pytest.approx(98 * 0.35)
    assert traps.TRAP_BASES["Voltaic Trap"]["LightningMin"] == pytest.approx(34 * 0.25)
    assert traps.TRAP_BASES["Heavy Trap"]["PhysicalMin"] == 59 and traps.TRAP_BASES["Lethal Trap"]["CritChanceBase"] == 14
    assert traps._reqs()["Masterwork Trap"] == {"str": 0, "level": 78, "dex": 86, "int": 100}
    assert "Clay Trap" not in traps.NEW_BASES and traps.NEW_BASES["Heavy Trap"] == "Spike Trap"
    assert traps.TRAP_BASES["Brazier Trap"] == {**traps.TRAP_BASES["Brazier Trap"], "PhysicalMin": traps.BRAZIER_TRAP_PHYS[0],
                                                 "FireMin": traps.BRAZIER_TRAP_FIRE[0]}


def test_shadow_extraction_is_offered_from_poe2dbs_1_0_numbers():
    # 1.0.0 line 107; poe2db 8 Dec (provisional): level 13, 46 Mana, 55% of base, 122% a hit, "Hitting ... twice".
    row = _row("Shadow Extraction")
    m = row["model"]
    assert (m["shown_level"], m["mana"], m["attack_speed_pct"]) == (13, 46, 55)
    assert m["damage_pct"] == 122  # a HIT's damage: PoB scores one 122% hit (AUDIT67 A67-7: never one 244% hit)
    assert row["weaponTypes"] == ["Dagger"] and "PreviewShades" not in row["skillTypes"]
    assert any("Backstab" in text and "R101-17" in text for text in row["assumptions"])  # (R101-17: modelled now)
    assert preview.gem_rows()[-1]["name"] == "Shadow Extraction" or any(
        r["name"] == "Shadow Extraction" for r in preview.gem_rows())
    from builder.preview.lua import installer

    assert "PreviewShadowExtractionPlayer" in installer()


def test_grim_bargain_fills_darkness_from_the_builds_own_crits():
    # 1.0.0 line 99; poe2db 8 Dec (provisional): 5 Darkness a Critical Hit; Darkness consumed counts 10% more.
    assert stealth.grim_bargain_darkness(0.0, 3.0) == 0  # no crits: no Darkness from it (no flat rate)
    # (RECHECK2 P3, the 1.0 files) 3 Darkness a second while you have Crit Recently (1 - e^(-4 x crits/s)); the consume
    # line by gem level (level + 2 %)
    assert stealth.grim_bargain_darkness(1.5, 2.0) == pytest.approx(3 * 2.0 * (1 - math.exp(-6.0)))
    assert stealth.grim_consume_more(20) == pytest.approx(0.22) and stealth.grim_consume_more(8) == pytest.approx(0.10)
    assert stealth.grim_consume_more(None) == pytest.approx(0.10)
    # an Ambush on every use at 30 Darkness, no Shades: x1.6 (GGG's 2% a Darkness, R103-1), with Grim Bargain's 10% x1.66
    assert stealth.ambush_more(1.0, 1.0, 30, 0)[1] == pytest.approx(1.6)
    assert stealth.ambush_more(1.0, 1.0, 30, 0, consume=1.1)[1] == pytest.approx(1.66)
    assert stealth.ambush_more(1.0, 1.0, 50, 0)[1] == pytest.approx(1.6)  # the pool stays capped at 30


def test_shadow_extractions_second_hit_is_a_second_122_percent_hit_not_a_bigger_one():
    # AUDIT67 A67-7: two hits of 122% a use; an ailment's magnitude and Armour see a 122% hit, the use counts 2 hits.
    from types import SimpleNamespace

    from builder.preview import skills
    from builder.search import models

    build = SimpleNamespace(call=lambda name, **_: {"groups": []})
    mods, notes, added = skills.skill_model(build, SimpleNamespace(name="Shadow Extraction"),
                                            {"AverageHit": 100.0, "Speed": 1.0})
    assert added == 0 and len(mods) == 1 and len(notes) == 1
    assert mods[0]["value"] == pytest.approx(100) and mods[0]["type"] == "MORE"
    assert mods[0][models.HIT_CUT_PER_USE] == 2
    assert "x2.00" == notes[0]["value"]
    assert "no Engulf source" in notes[0]["basis"]  # (R101-17: no Engulf, no Backstab: 0, never a flat rate)


def test_shadow_extractions_backstab_comes_per_engulf_consume_from_the_builds_own_sources(monkeypatch):
    # RESEARCH101 R101-17: a Backstab when the hit consumes an Engulfed in Darkness; (RECHECK2 P3, the installed 1.0
    # files) 181% against the hit's 121% (both L11; 1.50 at every level), 3 Consumes an Engulf on a Unique boss, and each
    # Consume explodes the Engulf (102% / 187% of the hit, LOW).
    from types import SimpleNamespace

    from builder.preview import duplicity as dup
    from builder.preview import skills
    from builder.search import live_stats, models

    assert skills.backstab_share(0.0, 1.0) == 0 and skills.backstab_share(0.25, 0.5, consumes=1) == 0.5
    assert skills.backstab_share(0.1, 1.0) == pytest.approx(0.3)  # (3 Consumes an Engulf on a Unique)
    assert skills.backstab_share(3.0, 1.0) == 1  # (at most one Backstab a use)
    assert skills.extraction_more(0) == pytest.approx(2) and skills.extraction_more(1) == pytest.approx(2 + 181 / 121)
    monkeypatch.setattr(dup, "engulf_applications", lambda build, stats, name: (0.1, ["Blade of Night 0.100/s (x)"]))
    monkeypatch.setattr(models, "immobilise_rate", lambda stats, events: (0.05, "x"))
    build = SimpleNamespace(call=lambda name, **_: {"groups": []})
    mods, notes, added = skills.skill_model(build, SimpleNamespace(name="Shadow Extraction"), {"AverageHit": 100.0, "Speed": 1.0})
    # (MECHR17, A67-407 a: no gem level read -> level 20's Backstab / hit, 1.0 baseMultipliers; REL11: the live build's)
    hit20, back20, boom20 = (live_stats.multipliers(name, typed)[19] for name, typed in (
        ("ShadowExtractionPlayer", skills.EXTRACTION_MULT), ("ShadowExtractionBackstabPlayer", skills.BACKSTAB_MULT),
        ("EngulfedInDarknessPlayer", skills.GRASP_MULT)))
    r20 = back20 / hit20
    assert r20 == pytest.approx(2.81 / 1.87) or live_stats.since_1_0_1()
    assert mods[0]["value"] == pytest.approx(100 * (skills.extraction_more(0.3, r20) - 1), abs=0.01)
    assert mods[0][models.HIT_CUT_PER_USE] == pytest.approx(2.3)
    assert "30% of uses" in notes[0]["basis"] and "without the Backstab x2.00" in notes[0]["basis"]
    assert f"took an Engulf first x{2 + 0.15 * r20:.2f}" in notes[0]["basis"]
    assert added == pytest.approx(0.3 * 100 * boom20 / hit20)
    assert notes[1]["label"].startswith("Engulf explosions from Shadow Extraction's Consumes")


def test_engulf_applications_add_each_side_skills_own_rate_and_skip_the_main(monkeypatch):
    from types import SimpleNamespace

    from builder.preview import duplicity as dup
    from builder.search import conditions, models

    groups = [{"index": 1, "gems": [{"name": "Blade of Night"}]}, {"index": 2, "gems": [{"name": "Null Trap"}]}]
    rates = {1: [{"name": "Blade of Night"}], 2: [{"name": "Null Trap"}]}
    build = SimpleNamespace(call=lambda name, indices=None, **_: {"groups": groups} if name == "groups"
                            else {"rates": rates[indices[0]]})
    monkeypatch.setattr(models, "press_choices", lambda build: None)
    monkeypatch.setattr(conditions, "skill_use_rate",
                        lambda row, presses: ({"Blade of Night": 0.5, "Null Trap": 0.2}[row["name"]], "its rate", True))
    total, parts = dup.engulf_applications(build, {}, "Shadow Extraction")
    assert total == pytest.approx(0.7) and len(parts) == 2
    total, parts = dup.engulf_applications(build, {}, "Null Trap")
    assert total == pytest.approx(0.5) and len(parts) == 1
    empty = SimpleNamespace(call=lambda name, **_: {"groups": []})
    assert dup.engulf_applications(empty, {}, "Shadow Extraction") == (0.0, [])


def test_the_trap_installer_compiles_in_pobs_luajit():
    from builder.pob.engine import POB_DIR
    from builder.pob.lua import LuaState
    from builder.preview import traps

    lua = LuaState(POB_DIR / "runtime")
    try:
        (ok,) = lua.run("local f, err = loadstring(...); return f and 'ok' or err", "check", traps.installer())
    finally:
        lua.close()
    assert ok == b"ok", ok


def test_whispers_of_the_damned_empowers_by_the_bosss_power_from_the_builds_own_cries():
    # 1.0.0 line 113; poe2db 8 Dec (provisional): 1 Attack per 10 Power up to 50; Empowered Attacks gain 42% as Chaos.
    from builder.preview import whispers

    assert [whispers.empowered_per_cry(p) for p in (0, 9, 20, 49, 50, 80)] == [0, 0, 2, 4, 5, 5]
    assert whispers.empowered_share(0.0, 20, 2.0) == 0  # no cries: nothing (no flat rate)
    assert whispers.empowered_share(1 / 6, 20, 2.0) == pytest.approx(1 / 6)  # 2 Attacks a cry every 6 s of 2 a second
    assert whispers.empowered_share(1 / 6, 50, 0.5) == 1.0  # never more than every use
    row = _row("Whispers of the Damned")
    assert row["model"]["damage_pct"] == 0 and row["model"]["cooldown"] == 6 and "warcry" in row["model"]["baseFlags"]


def test_pestilent_volley_scores_its_explosion_plus_the_one_projectile_that_hits():
    # 1.0.0 line 103; poe2db 8 Dec (provisional): 44% projectiles x6, Explosion 548% (Fire) after 0.6 s.
    from types import SimpleNamespace

    from builder.preview import skills
    from builder.search import models

    row = _row("Pestilent Volley")
    assert row["model"]["damage_pct"] == 548 and ["active_skill_base_physical_damage_%_to_convert_to_fire", 100] in (
        row["model"]["constantStats"])
    build = SimpleNamespace(call=lambda name, **_: {"groups": []})
    mods, notes, _ = skills.skill_model(build, SimpleNamespace(name="Pestilent Volley"), {"AverageHit": 100.0, "Speed": 1.0})
    assert mods[0]["value"] == pytest.approx(100 * 44 / 548, abs=0.01) and mods[0][models.HIT_CUT_PER_USE] == 2
    assert "x6.08" in notes[0]["basis"]  # (the row if every explosion caught the boss)
    assert "one explosion per knife, R101-18" in notes[0]["basis"]


def test_shadow_extraction_consumes_duplicitys_engulf_so_only_leftovers_explode_or_feed_darkness():
    # RESEARCH101 R101-34: one consumer per Engulf; Shadow Extraction's next hit takes it (the Backstab), so an
    # Immobilise explodes (and an Impale on the Engulfed boss feeds Darkness from) only the Engulfs beyond its uses.
    from builder.preview import duplicity as dup

    assert dup.engulf_uptime("Shadow Extraction", 0.3, 1.0)[0] == 0
    assert dup.engulf_uptime("Shadow Extraction", 0.15, 0.1)[0] == pytest.approx(0.3)
    assert dup.engulf_uptime("Viper Strike", 0.05, 1.0)[0] == pytest.approx(0.3)  # (other mains: unchanged)


def test_trap_skills_throw_at_the_bases_throw_time_not_the_cards_attack_rate():
    # RESEARCH101 R101-31 (MEDIUM): the trap base's 0.80 s Throw Time, not Rune Gear's 1.70 / Miracle Apparatus's 1.85.
    from builder.preview import traps

    assert traps.TRAP_THROW_TIME == 0.80
    assert all(b["AttackRateBase"] == pytest.approx(1.25) for b in traps.TRAP_BASES.values())
    assert traps.SPIKE_TRAP_SPEED == 1.70  # (kept as the card shows, not used as the throw rate)
    text = traps.note()  # (the wording added after POE2T15116: the base Fire, the throw time, the evidence tag)
    assert "Spike Trap 21-43" in text and "59-98 with 35% as Fire" in text  # (RECHECK2 P3; RECHECK2B A80-16: all 22)
    assert "0.80 s Throw Time (R101-31)" in text and "WeaponTypes rows 434-455, build 27312575" in text
    # (RECHECK2B) the implicits are modelled, the granted skills too (the 1.0 files' ItemInherentSkills)
    assert "Surpassing Rearm" in text and "Urn / Amphora Trap grant Release Toxins" in text
    assert "Not counted yet" not in text and "ItemInherentSkills" in text
    assert traps.TRAP_IMPLICITS_10["Heavy Trap"][1] == traps.REARM_LINE and len(traps.TRAP_IMPLICITS_10) == 17
    assert traps.TRAP_IMPLICITS_10["Voltaic Trap"] == ["Grants Skill: Level (1-20) Conduit"]
    assert traps.TRAP_IMPLICITS_10["Amphora Trap"] == ["Grants Skill: Level (1-20) Release Toxins"]
    # scoped by the held trap weapon and the skill's type, not ModFlag.Trap (skillCfg carries no weapon flags)
    assert 'var = "UsingTrap"' in traps.installer() and "SkillType.ThrowsTrap" in traps.installer()
    assert '"Trap base: Rearm", ModFlag.Trap' not in traps.installer()
    data = traps.add_bases(type("D", (), {"bases": []})())
    lead = next(b for b in data.bases if b["name"] == "Lead Trap")
    assert lead["implicit"].splitlines() == traps.TRAP_IMPLICITS_10["Lead Trap"] and not lead["hidden"]
    assert "Surpassing Chance to Rearm" in traps.installer() and "LedgerImpaleExtraCount" in traps.installer()
    rows = [r for r in preview.gem_rows() if "TrapTool" in (r.get("weaponTypes") or []) and r["name"] != "Contingency Plan"]
    assert len(rows) == 7 and all("R101-31" in json.dumps(r) for r in rows)


def test_contingency_plan_speeds_a_trap_main_skills_cooldown_during_its_buff(monkeypatch):
    # (RECHECK2 P3; was R101-32's set-2 Dagger, refresh and Empower) the installed 1.0 files: cast with the Trap, a 6 s
    # Buff (its cooldown waits for it), the level's Trap Cooldown Recovery during it (L13 12%, L20 40%); no Empower.
    from types import SimpleNamespace

    from builder.preview import contingency
    from builder.search import conditions, models

    row = _row("Contingency Plan")
    assert row["model"]["cooldown"] == 50 and row["weaponTypes"] == ["TrapTool"] and row["model"]["constantStats"] == []
    assert contingency.trap_cdr(1) == -36 and contingency.trap_cdr(13) == 12 and contingency.trap_cdr(20) == 40
    assert contingency.trap_cdr(22) == 44
    assert contingency.uptime(1 / 50) == pytest.approx(6 / 56) and contingency.uptime(0) == 0
    groups = [{"index": 3, "gems": [{"name": "Contingency Plan", "level": 20}]}]
    build = SimpleNamespace(call=lambda name, indices=None, **_: {"groups": groups} if name == "groups"
                            else {"items": []} if name == "facts" else {"rates": [{"name": "Contingency Plan"}]})
    monkeypatch.setattr(models, "press_choices", lambda build: None)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, presses: (1 / 50, "its cooldown", False))
    mods, notes = contingency.contingency_model(build, SimpleNamespace(name="Fire Trap"), {"Speed": 1 / 6})
    assert len(mods) == 1 and mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(100 * 6 / 56 * 0.40, abs=0.01)
    assert "no refresh, no Empower" in notes[0]["basis"] and "level 20" in notes[0]["basis"]
    mods, notes = contingency.contingency_model(build, SimpleNamespace(name="Shadow Extraction"), {"Speed": 1.0})
    assert mods == [] and notes[0]["value"] == 0  # (not a trap skill: 0, said)
    empty = SimpleNamespace(call=lambda name, **_: {"groups": []})
    assert contingency.contingency_model(empty, SimpleNamespace(name="Fire Trap"), {"Speed": 1 / 6}) == ([], [])


def test_grim_bargain_cloak_of_darkness_and_scrap_collector_are_spirit_buffs_with_their_models():
    # 1.0.0 lines 99 / 87 / 105; NEWD1's installer takes a Spirit reservation with no damage (1d9f3211a)
    from builder.preview import stealth, traps

    for name, spirit in (("Grim Bargain", 60), ("Cloak of Darkness", 60), ("Scrap Collector", 30)):
        row = _row(name)
        assert row["model"]["spirit"] == spirit and "damage_pct" not in row["model"] and "mana" not in row["model"]
        assert {"Persistent", "HasReservation", "Buff"} <= set(row["skillTypes"]) and row["weaponTypes"] == []
    assert stealth.cloak_guard(20, 1.0, 8.0) == (200, 0.5) and stealth.cloak_guard(0, 1.0, 8.0) == (0, 0)
    assert stealth.cloak_guard(20, 1.1, 2.0) == (pytest.approx(220), 1.0)
    assert traps.scrap_more() == pytest.approx(1 / (1 - 0.58 / 4))
    assert "Assumptions.event_guards" in json.dumps(_row("Cloak of Darkness"))  # (MISSING3 U30: counted with the others)


def test_scrap_collector_adds_ordnance_throws_past_a_trap_main_skills_cooldown_only():
    from types import SimpleNamespace

    from builder.preview import traps
    from builder.search import models

    groups = [{"index": 1, "gems": [{"name": "Fire Trap"}]}, {"index": 2, "gems": [{"name": "Scrap Collector"}]}]
    rate = {"name": "Fire Trap", "cooldown": 6.0}
    build = SimpleNamespace(call=lambda name, **_: {"groups": groups} if name == "groups" else {"rates": [rate]})
    mods, notes = traps.scrap_model(build, SimpleNamespace(name="Fire Trap"), {})
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(100 * (traps.scrap_more() - 1), abs=0.01)
    assert models.HIT_CUT_PER_USE not in mods[0] and "RE-CHECK at 1.0" in notes[0]["basis"]
    rate["cooldown"] = 0.0  # (nothing for an Ordnance to bypass: 0, said)
    mods, notes = traps.scrap_model(build, SimpleNamespace(name="Fire Trap"), {})
    assert mods == [] and notes[0]["value"] == 0
    groups[0]["gems"] = [{"name": "Shadow Extraction"}]  # (not a trap or grenade: 0, said)
    mods, notes = traps.scrap_model(build, SimpleNamespace(name="Shadow Extraction"), {})
    assert mods == [] and "neither" in notes[0]["basis"]
    groups.pop()  # (no Scrap Collector: nothing)
    assert traps.scrap_model(build, SimpleNamespace(name="Fire Trap"), {}) == ([], [])


def test_whirling_blades_added_attack_time_scales_with_attack_speed():
    # 1.0.0 line 852 / R101-5: Added Attack Time goes on the base time (NEWD1's stat, as Sand Scour), not after speed
    from builder.preview import readings

    row = _row("Whirling Blades")
    stats = dict(row["model"]["constantStats"])
    assert stats.get(readings.SCALED) == 600 and "total_attack_time_+_ms" not in stats
    assert row["model"]["added_attack_time_ms"] == 600
    assert "added to the weapon's base time" in readings.rows(row)[0]


def test_blade_vortex_scores_blades_only_from_the_builds_own_impales(monkeypatch):
    # 1.0.0 line 86; (RECHECK2 P3, the 1.0 files) one Impale Extracted a use into a blade of 5 + (level - 1) // 6 Hits
    from types import SimpleNamespace

    from builder.preview import vortex
    from builder.search import live_stats, models

    row = _row("Blade Vortex")
    # (RECHECK2B A80-17) the 1.0 files' damage by level (was the card's 25%): 8 / 16 / 21 / 41 at L1 / 13 / 20 / 40
    # (RECHECK2B, the manager's ruling: the files win) 200% of base (AttackSpeedMultiplier 100, a delta), 30% dual wield
    assert row["model"]["damage_pct"] == 16 and row["model"]["attack_speed_pct"] == 200
    assert row["model"]["constantStats"] == [["active_skill_attack_speed_+%_final_while_dual_wielding", 30]]
    table = row["model"]["damage_by_level"]
    assert len(table) == 40 and (table[0], table[12], table[19], table[24], table[39]) == (8, 16, 21, 25, 41)
    assert vortex.damage_pct(13) == 16 and vortex.damage_pct(20) == 21 and vortex.damage_pct(None) == 16
    assert row["model"]["cost_per_second"] is True and row["weaponTypes"] == ["Dagger"]
    assert vortex.blade_hits_per_use(0.5, 1.0) == pytest.approx(2.5) and vortex.blade_hits_per_use(0.0, 1.0) == 0
    assert vortex.blade_hits_per_use(3.0, 1.0) == pytest.approx(5)  # (one Extraction a use: no more than one blade)
    # (REL11: 1.0.0's hits a blade, plus what the live build adds at every level: 1.0.1 gives each blade one more)
    more = vortex.blade_hits(1) - 5
    assert more == 0 or live_stats.since_1_0_1()
    assert [vortex.blade_hits(n) - more for n in (1, 6, 7, 13, 19, 20, 37)] == [5, 5, 6, 7, 8, 8, 11]
    build = SimpleNamespace(call=lambda name, **_: {"groups": []})
    monkeypatch.setattr(vortex, "impale_inflow", lambda build: (0.8, ["Spear Throw 0.80/s"]))
    mods, notes = vortex.vortex_model(build, SimpleNamespace(name="Blade Vortex"), {"Speed": 2.0})
    assert mods[0]["value"] == pytest.approx(100 * ((7 + more) * 0.8 / 2.0 - 1))
    assert mods[0][models.HIT_CUT_PER_USE] == pytest.approx((7 + more) * 0.4)
    assert "Spear Throw 0.80/s" in notes[0]["basis"] and "gem level 13" in notes[0]["basis"]  # (no level read: the card's 13)
    monkeypatch.setattr(vortex, "impale_inflow", lambda build: (0.0, []))
    mods, notes = vortex.vortex_model(build, SimpleNamespace(name="Blade Vortex"), {"Speed": 2.0})
    assert mods[0]["value"] == pytest.approx(-100) and "no Impale source" in notes[0]["basis"]  # (no blades: 0)
    assert vortex.vortex_model(build, SimpleNamespace(name="Viper Strike"), {"Speed": 2.0}) == ([], [])


def test_impale_inflow_reads_each_other_groups_impales_at_its_use_rate(monkeypatch):
    from types import SimpleNamespace

    from builder.preview import vortex
    from builder.search import conditions, models

    groups = [{"index": 1, "gems": [{"name": "Blade Vortex"}]}, {"index": 2, "gems": [{"name": "Spear Throw"}]}]
    rows = [{"name": "Spear Throw", "speed": 2.0}, {"name": "Blade Vortex", "speed": 3.0}]
    build = SimpleNamespace(call=lambda name, **_: {"groups": groups} if name == "groups" else {"rates": rows},
                            main_group=lambda: groups[0])
    monkeypatch.setattr(models, "press_choices", lambda build: None)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (0.5, "x", False))
    monkeypatch.setattr(models, "impale_parts", lambda row: {"inflict": 1.0 if row["name"] == "Spear Throw" else 0.0,
                                                            "hits": 0.0, "extract": 0.0, "magnitude": 1.0})
    total, parts = vortex.impale_inflow(build)
    assert total == pytest.approx(0.5) and parts == ["Spear Throw 0.50/s"]


def _infiltrator_build(have: list[str], groups: list[dict], rates: dict[int, list[dict]]):
    from types import SimpleNamespace

    passives = [{"name": n, "ascendancy": "Infiltrator"} for n in have] + [{"name": "Precise Point", "ascendancy": None}]
    return SimpleNamespace(call=lambda name, indices=None, **_: {"passives": passives} if name == "facts"
                           else {"groups": groups} if name == "groups" else {"rates": rates[indices[0]]})


def test_the_infiltrators_nodes_carry_ggg_official_text():
    # RESEARCH103 R103-2: the notables word for word from GGG's post 683 screenshots (MEDIUM-HIGH, RE-CHECK at 11 Dec);
    # (NEWD4) the fan wiki's two small nodes are gone: GGG's tree export 73854d1's smalls are shadow.PATH_SMALLS;
    # Leave No Trace is the node the fan list missed
    from builder.preview import infiltrator, shadow

    data = json.loads((ROOT / "builder" / "preview" / "infiltrator.json").read_text(encoding="utf-8"))
    assert "OFFICIAL" in data["about"] and "post 683" in data["source"] and "R103-2" in data["source"]
    nodes = {n["name"]: n for n in infiltrator.nodes()}
    assert len(nodes) == 8 and all(n["lines"] and n["dps"] and n["model"] for n in nodes.values())
    assert not {"Dissimulation", "Deceptive Coin"} & set(nodes) and not hasattr(infiltrator, "shade_limit_bonus")
    assert all(n["confidence"].startswith("MEDIUM-HIGH") for n in nodes.values())
    assert "Non-Instant Skills with Cooldowns have +1 Cooldown Use" in nodes["Expert Planning"]["lines"]
    # every Shadow notable (both ascendancies) has its route's small; The Grand Heist by its held Target
    assert set(shadow.LAYOUT[shadow.INFILTRATOR]) <= set(shadow.PATH_SMALLS)
    assert set(shadow.LAYOUT[shadow.ASSASSIN]) <= set(shadow.PATH_SMALLS)
    heist = shadow.path_smalls(["Maligaro's Workshop", "The Grand Heist"])
    assert heist[1] == ("The Grand Heist", 37563, "15% increased Impale Magnitude", "15% increased Impale Effect")
    assert nodes["Leave No Trace"]["lines"] == ["Non-Persistent Area Fire Skills are Detonators",
                                                "Skills detonated by Detonators deal 20% more Damage"]
    assert any("Pulses every 2.5 seconds" in x and "Detonated Hazards deal 30% less Damage" in x for x in nodes["The Grand Heist"]["lines"])
    assert any("cooldown 3.00 s" in x for x in nodes["Perfect Crime"]["lines"])
    assert any("60% of the stored damage" in x for x in nodes["Maligaro's Workshop"]["lines"])
    assert set(infiltrator.NOT_SCORED) <= set(nodes)


def test_the_1_0_trap_rows_are_hazards_and_fire_trap_a_detonator():
    # poe2db 1.0's trap cards (re-read 9 Dec): every one tagged Hazard; Fire Trap also Detonator (PoB SkillType names)
    rows = {r["name"]: r for r in json.loads((ROOT / "builder" / "preview" / "gems.json").read_text(encoding="utf-8"))
            ["gems"] if "TrapTool" in (r.get("weaponTypes") or []) and r["name"] != "Contingency Plan"}
    assert len(rows) == 7 and all("Hazard" in r["skillTypes"] and "hazard" in r["tags"] for r in rows.values())
    assert [n for n, r in rows.items() if "Detonator" in r["skillTypes"]] == ["Fire Trap"]
    assert all("is_hazard" in r["model"]["stats"] for r in rows.values())


def test_infiltrator_shade_limit_and_expert_planning_come_from_the_builds_own_nodes(monkeypatch):
    from types import SimpleNamespace

    from builder.preview import infiltrator, stealth
    from builder.search import conditions, models

    # (NEWD4) Dissimulation / Deceptive Coin aren't Infiltrator nodes; (NEWD5, A67-119) they are main-tree notables,
    # read by meaning with every '+N to Shade Limit' line (test_the_shade_limit_is_read_from_passives_and_items)
    both = _infiltrator_build(["Stolen Sight", "Perfect Crime"], [], {})
    assert infiltrator.allocated(both) == {"Stolen Sight", "Perfect Crime"} and stealth.shades_alive(0.5) == 3
    assert infiltrator.allocated(SimpleNamespace(call=lambda *a, **k: 1 / 0)) == frozenset()  # (a stand-in: none)
    # Expert Planning's +1 Cooldown Use (RECHECK2 P3: Contingency Plan no longer refreshes, so the use adds no sustained
    # throw there; the count itself is still read)
    passives = [{"name": "Expert Planning", "ascendancy": "Infiltrator"}]
    build = SimpleNamespace(call=lambda name, **_: {"passives": passives, "items": []})
    assert infiltrator.extra_cooldown_uses(build) == 1


def test_the_lords_labyrinth_fires_dart_traps_on_every_hazard_the_build_uses(monkeypatch):
    # AUDIT68 A67-50: every Hazard skill (by the game data's tag, plus the 1.0 traps), main and side, x Rearm; the cap
    # sped by the build's Cooldown Recovery; a non-Hazard Attack main still gets the side Hazards' darts
    from types import SimpleNamespace

    from builder.preview import infiltrator
    from builder.search import conditions, models

    assert infiltrator.darts_per_use(1 / 6, 1 / 6) == pytest.approx(1)
    # (RECHECK2 P3: the 1.0 files' 0.30 s cooldown, 6 uses; 116% at level 20; was poe2db's 0.4 s / 120%)
    assert infiltrator.DART_COOLDOWN == 0.30 and infiltrator.DART_PCT == 116.0
    assert infiltrator.darts_per_use(2.0, 4.0) == pytest.approx((1 / 0.3) / 2)  # (Dart Traps' 0.3 s cooldown caps it)
    assert infiltrator.darts_per_use(2.0, 5.0, recovery=1.3) == pytest.approx((1 / 0.3) * 1.3 / 2)  # (Expert Planning's 30%)
    assert infiltrator.darts_per_use(0.0, 1.0) == 0
    ctx = SimpleNamespace(gems={"Caltrops": {"tags": ["attack", "hazard"], "skillTypes": ["Attack"]},
                                "Spearfield": {"tags": ["attack"], "skillTypes": ["Attack", "Hazard"]},
                                "Shadow Extraction": {"tags": ["attack"], "skillTypes": ["Attack", "Melee"]}})
    probe = SimpleNamespace(ctx=ctx)
    assert infiltrator.is_hazard(probe, "Caltrops") and infiltrator.is_hazard(probe, "Spearfield")
    assert infiltrator.is_hazard(probe, "Conductive Runes")  # (models.HAZARD_SKILLS: the game files' is_hazard)
    assert infiltrator.is_hazard(probe, "Fire Trap") and not infiltrator.is_hazard(probe, "Shadow Extraction")
    assert infiltrator.rearm_chance({"gems": [{"name": "Caltrops"}, {"name": "Rearm II"}]}) == pytest.approx(0.35)
    # (A67-51) one shared reader: rearm from every source (the tree's / items' lines too), 0 on a Hazard cone; Dart Traps
    # never feeds itself
    lines = ["Hazards have 15% chance to rearm after they are triggered"]
    assert models.hazard_rearm(lines, {"gems": [{"name": "Rearm I"}]}, "Caltrops") == pytest.approx(0.40)
    assert models.hazard_rearm(lines, {"gems": []}, "Permafrost Bolts") == 0
    assert not models.hazard_skill({"tags": ["hazard"], "weaponTypes": ["TrapTool"]}, "Dart Traps")
    assert models.hazard_skill({"weaponTypes": ["TrapTool"]}, "Shrapnel Trap")
    groups = [{"index": 1, "gems": [{"name": "Fire Trap"}]},
              {"index": 2, "gems": [{"name": "Caltrops"}, {"name": "Rearm I"}]}]
    # (A67-52: PoB's global Cooldown Recovery, the least on the build's cooldown skills)
    rates = {1: [{"name": "Fire Trap", "cooldown": 6 / 1.3, "cooldownRecoveryMod": 1.3}], 2: [{"name": "Caltrops"}]}
    build = _infiltrator_build(["The Lord's Labyrinth", "Stolen Sight"], groups, rates)
    build.ctx = ctx
    monkeypatch.setattr(models, "press_choices", lambda build: None)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, presses: (0.2, "its rate", False))
    mods, notes = infiltrator.infiltrator_model(build, SimpleNamespace(name="Fire Trap"), {"Speed": 1 / 6})
    darts = (1 / 6 + 0.2 * 1.25) / (1 / 6)  # (Fire Trap's own detonations + Caltrops' x (1 + Rearm I's 25%))
    assert mods[0]["value"] == pytest.approx(100 * darts * 116 / 352, abs=0.01)
    assert mods[0][models.HIT_CUT_PER_USE] == pytest.approx(1 + darts)
    assert "Caltrops 0.250/s (x1.25 Rearm)" in notes[0]["basis"] and "x 1.30 recovery" in notes[0]["basis"]
    assert "Stolen Sight" in notes[1]["basis"] and notes[1]["value"] == 0
    # a non-Hazard Attack main: the side Hazards' darts still count, against its own 122%
    groups[0]["gems"] = [{"name": "Shadow Extraction"}]
    mods, notes = infiltrator.infiltrator_model(build, SimpleNamespace(name="Shadow Extraction"), {"Speed": 1.0})
    assert mods[0]["value"] == pytest.approx(100 * 0.25 * 116 / 122, abs=0.01)
    # no Hazard skill: 0, with a note and a play line (never silent)
    groups.pop()
    mods, notes = infiltrator.infiltrator_model(build, SimpleNamespace(name="Shadow Extraction"), {"Speed": 1.0})
    assert mods == [] and notes[0]["value"] == 0 and "Add a Hazard skill" in notes[0]["play"]
    assert infiltrator.infiltrator_model(_infiltrator_build([], [], {}), SimpleNamespace(name="Fire Trap"),
                                         {"Speed": 1 / 6}) == ([], [])


def _heist_build(have, groups, rates, stats=None, sets=None, items=(), config=None, taken=None, phys=None):
    from types import SimpleNamespace

    passives = [{"name": n, "ascendancy": "Infiltrator"} for n in have]

    def call(name, indices=None, **kw):
        if name == "facts":
            return {"passives": passives, "items": list(items)}
        if name == "groups":
            return {"groups": groups}
        if name == "stats":
            return dict(stats or {})
        if name == "setRates":
            return {"sets": sets or []}
        if name == "getConfig":
            return {"input": dict(config or {})}
        if name == "enemyTaken":
            return {"found": taken is not None, "hit": taken, "phys": phys}
        return {"rates": rates[indices[0]]}
    return SimpleNamespace(call=call, ctx=SimpleNamespace(gems={}))


def test_the_cooldown_recovery_is_the_builds_global_one_not_a_skills_local_one():
    # AUDIT68 A67-52: a skill's local recovery (a support in its group) raises only its own: the least is the global
    from types import SimpleNamespace

    from builder.preview import infiltrator

    rows = [{"name": "Fire Trap", "cooldown": 4.0, "cooldownRecoveryMod": 1.5},
            {"name": "Shroud", "cooldown": 5.0, "cooldownRecoveryMod": 1.2}, {"name": "Fireball", "cooldownRecoveryMod": 9}]
    build = SimpleNamespace(call=lambda name, **_: {"rates": rows})
    ratio, how = infiltrator.recovery_ratio(build, [{"index": 1}, {"index": 2}])
    assert ratio == pytest.approx(1.2) and "Shroud" in how
    assert infiltrator.recovery_ratio(build, [])[0] == 1.0


def test_izaros_prototype_detonates_and_rearms_hazards_from_their_own_duration(monkeypatch):
    # R103-2: a pulse every 2.5 s / Cooldown Recovery (GGG's tree export 73854d1, NEWD4; the screenshots read 2 s) sets
    # off every Hazard lying within 4 m and rearms it, each detonation at 30% less damage
    from types import SimpleNamespace

    from builder.preview import infiltrator
    from builder.search import conditions, models

    assert (infiltrator.IZARO_PULSE, infiltrator.IZARO_DETONATED_LESS) == (2.5, 0.30)

    assert infiltrator.izaro_factor(0.5, 1.0, 6.0) == pytest.approx(3.0)  # (6 lying, 0.5 pulses / s, over 1 a second)
    assert infiltrator.izaro_factor(0.5, 1.0, 6.0, limit=2) == pytest.approx(1.0)  # (the Limit holds 2: as without)
    assert infiltrator.izaro_factor(0.5, 1.0, 0.0) == 1.0  # (no duration from PoB: the lower bound)
    # the option by its node name, its granted skill or its item
    assert infiltrator.heist_option(_heist_build(["The Grand Heist"], [{"index": 1, "gems": [
        {"name": "Izaro's Prototype"}]}], {})) == infiltrator.IZAROS_PROTOTYPE
    assert infiltrator.heist_option(_heist_build(["The Grand Heist"], [], {}, items=[
        {"name": "Maligaro's Perfection"}])) == infiltrator.MALIGAROS_PERFECTION
    assert infiltrator.heist_option(_heist_build(["Leave No Trace"], [{"index": 1, "gems": [
        {"name": "Izaro's Prototype"}]}], {})) is None
    # Dart Traps' count: a side Caltrops lasting 8 s, placed 0.2 a second, pulsed every 2.5 s: x3.2 its detonations
    # (the count: the 30% less is on their damage, not their number)
    groups = [{"index": 1, "gems": [{"name": "Shadow Extraction"}]}, {"index": 2, "gems": [{"name": "Caltrops"}]},
              {"index": 3, "gems": [{"name": "Izaro's Prototype"}]}]
    rates = {1: [{"name": "Shadow Extraction"}], 2: [{"name": "Caltrops", "duration": 8.0}],
             3: [{"name": "Izaro's Prototype"}]}
    build = _heist_build(["The Lord's Labyrinth", "The Grand Heist"], groups, rates)
    build.ctx.gems.update({"Caltrops": {"tags": ["hazard"], "skillTypes": ["Attack"]},
                           "Shadow Extraction": {"skillTypes": ["Attack"]}})
    monkeypatch.setattr(models, "press_choices", lambda build: None)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, presses: (0.2, "its rate", False))
    total, parts, _ = infiltrator.detonations(build, SimpleNamespace(name="Shadow Extraction"), {"Speed": 1.0})
    assert total == pytest.approx(0.2 * 3.2) and "Izaro's pulses" in parts[0]
    # on a main Hazard skill's own hits: over its Rearm (PoB's)
    groups[1]["gems"].append({"name": "Rearm I"})
    build = _heist_build(["The Grand Heist"], groups, rates, stats={"Duration": 8.0})
    build.ctx.gems.update({"Caltrops": {"tags": ["hazard"], "skillTypes": ["Attack"]}})
    mods, notes = infiltrator.izaro_model(build, SimpleNamespace(name="Caltrops", group=2), {"Speed": 0.2})
    # x3.2 detonations at 30% less (x2.24), over Rearm I's x1.25
    assert mods[0]["value"] == pytest.approx(100 * (3.2 * 0.7 / 1.25 - 1), abs=1e-3)
    assert "Izaro's Prototype" in notes[0]["play"] and "30% less" in notes[0]["basis"]
    # (A67-55) its casts are charged to your time: 0.2 a second (the stub's rate) x its 0.6 s fallback cast (RECHECK2 P3:
    # GrantedEffects IzarosPrototypePlayer CastTime 600)
    assert mods[-1][models.PLAYER_TIME_KEY] == "Izaro's Prototype's casts" and mods[-1]["value"] == pytest.approx(-12)
    mods, notes = infiltrator.izaro_model(build, SimpleNamespace(name="Shadow Extraction", group=1), {"Speed": 1.0})
    assert len(mods) == 1 and models.PLAYER_TIME_KEY in mods[0] and notes[0]["value"] == 0
    # the option taken but the totem not among the build's skills: nothing, and no pulses for Dart Traps
    groups.pop()
    mods, notes = infiltrator.izaro_model(build, SimpleNamespace(name="Caltrops", group=2), {"Speed": 0.2})
    assert mods == [] and "doesn't use the skill" in notes[0]["basis"]
    total, parts, _ = infiltrator.detonations(build, SimpleNamespace(name="Shadow Extraction"), {"Speed": 1.0})
    assert "Izaro's pulses" not in " ".join(parts)


def test_leave_no_trace_makes_fire_area_skills_detonators_and_adds_20_more(monkeypatch):
    # R103-2: a Fire area skill beside Storm Lance sets off its Lodged Spears; what Detonators set off deals 20% more
    from types import SimpleNamespace

    from builder.preview import infiltrator
    from builder.search import conditions, models

    groups = [{"index": 1, "skills": [{"name": "Storm Lance"}], "gems": [{"name": "Storm Lance"}]},
              {"index": 2, "gems": [{"name": "Fireball"}]}]
    rates = {2: [{"name": "Fireball"}]}
    sets = [{"label": "Projectile", "TotalDPS": 1000.0}, {"label": "Detonation", "TotalDPS": 2000.0}]
    build = _heist_build(["Leave No Trace"], groups, rates, sets=sets)
    build.ctx.gems.update({"Fireball": {"skillTypes": ["Spell", "Area", "Fire", "Projectile"]}})
    monkeypatch.setattr(models, "press_choices", lambda build: None)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, presses: (0.5, "pressed", False))
    main = SimpleNamespace(name="Storm Lance", group=1)
    mods, notes = infiltrator.leave_no_trace_model(build, main, {"Speed": 1.0})
    s_all = models.detonated_share("Storm Lance", 1.0, 0.5)
    assert mods[0]["value"] == pytest.approx(100 * ((1000 + s_all * 2000 * 1.2) / 1000 - 1), abs=1e-3)
    assert "Fireball 0.50/s (a Detonator by Leave No Trace)" in notes[0]["basis"]
    # (AUDIT68 NIT) a Fire area skill socketed in the main's own group is read too
    groups[0]["gems"].append({"name": "Fireball"})
    groups.pop()
    rates[1] = [{"name": "Fireball"}]
    mods, notes = infiltrator.leave_no_trace_model(build, main, {"Speed": 1.0})
    assert mods and "Fireball 0.50/s (a Detonator by Leave No Trace)" in notes[0]["basis"]
    groups[0]["gems"].pop()
    groups.append({"index": 2, "gems": [{"name": "Fireball"}]})
    # a Persistent Fire area skill isn't one; nothing then sets the spears off: 0 with a play line
    build.ctx.gems["Fireball"]["skillTypes"].append("Persistent")
    mods, notes = infiltrator.leave_no_trace_model(build, main, {"Speed": 1.0})
    assert mods == [] and notes[0]["value"] == 0 and "Fire area skill" in notes[0]["play"]
    # a main with nothing to set off: 0, the grenade gap named
    mods, notes = infiltrator.leave_no_trace_model(build, SimpleNamespace(name="Shadow Extraction", group=1), {})
    assert mods == [] and "grenades" in notes[0]["basis"]
    # the named undercount: a grenade main, its grenades set off before their 1.5 s fuse by the Fireball (0.5/s)
    build.ctx.gems["Fireball"]["skillTypes"].remove("Persistent")
    build.ctx.gems["Gas Grenade Test"] = {"skillTypes": ["Attack", "Grenade", "Area"]}
    grenade = SimpleNamespace(name="Gas Grenade Test", group=1)
    mods, notes = infiltrator.leave_no_trace_model(build, grenade, {"Speed": 1.0, "DetonationTime": 1.5})
    assert mods[0]["value"] == pytest.approx(20 * min(1.0, 0.5 * 1.5), abs=1e-3) and "grenades wait 1.50 s" in notes[0]["basis"]
    mods, notes = infiltrator.leave_no_trace_model(build, grenade, {"Speed": 1.0, "DetonationTime": 0.0})
    assert mods == [] and "no fuse read" in notes[0]["basis"]


def test_spectral_impale_explodes_for_60_percent_through_the_bosss_chaos_resistance(monkeypatch):
    # AUDIT68 A67-54 (R101-56: 'unscalable' blocks only your modifiers): the Extracted Chaos and the 60% explosion take
    # the boss's Chaos resistance and damage taken, against the Physical part's Armour; Neurotoxin from its build-up
    from types import SimpleNamespace

    from builder.preview import infiltrator
    from builder.search import models

    assert infiltrator.chaos_against_physical(25.0, 1.1, 0.0, 100.0) == pytest.approx((0.75 * 1.1, 1.0))
    assert infiltrator.chaos_against_physical(0.0, 1.0, 1000.0, 100.0)[1] == pytest.approx(0.5)  # (A / (A + 10 x hit))
    # 1% a second per 5% of the threshold as Chaos: 1000 Chaos/s vs a 10000 threshold builds 100% in 50 s, then 5 + 12
    assert infiltrator.neurotoxin_uptime(1000.0, 10000.0) == pytest.approx(5 / (50 + 17))
    assert infiltrator.neurotoxin_uptime(0.0, 10000.0) == 0 and infiltrator.neurotoxin_uptime(10.0, 0.0) == 0
    monkeypatch.setattr(models, "impale_model", lambda row: (100.0, "x"))
    monkeypatch.setattr(models, "impale_parts", lambda row: {"inflict": 1.5, "extract": 1.0})
    main = SimpleNamespace(name="Spear Throw", group=1)
    build = _heist_build(["Maligaro's Workshop"], [], {}, stats={"TotalDPS": 900.0}, config={"enemyChaosResist": 25})
    mods, notes = infiltrator.spectral_model(build, main, {})
    assert mods[0]["value"] == pytest.approx(100 * (100 * 0.75 * 1.6 - 100) / 1000, abs=1e-3)
    assert "no mitigation" in notes[0]["basis"] and "best case" in notes[0]["basis"]
    # Maligaro's Perfection: two Impales an Extracting hit, the 1.5 inflicted the cap: x1.5
    build = _heist_build(["Maligaro's Workshop", "The Grand Heist"], [], {}, stats={"TotalDPS": 900.0},
                         items=[{"name": "Maligaro's Perfection"}], config={"enemyChaosResist": 25})
    mods, notes = infiltrator.spectral_model(build, main, {})
    assert mods[0]["value"] == pytest.approx(100 * (150 * 0.75 * 1.6 - 100) / 1000, abs=1e-3)
    # (AUDIT69 A67-66) a Physical-taken debuff PoB put in the Impale comes off the part that becomes Chaos
    build = _heist_build(["Maligaro's Workshop"], [], {}, stats={"TotalDPS": 900.0}, config={"enemyChaosResist": 25},
                         taken=1.0, phys=1.25)
    mods, _ = infiltrator.spectral_model(build, main, {})
    assert mods[0]["value"] == pytest.approx(100 * (100 / 1.25 * 0.75 * 1.6 - 100) / 1000, abs=1e-3)
    monkeypatch.setattr(models, "impale_model", lambda row: (0.0, ""))
    mods, notes = infiltrator.spectral_model(build, main, {})
    assert mods == [] and notes[0]["value"] == 0


def _assassin_build(have, groups=(), stats=None, gems=None):
    from types import SimpleNamespace

    passives = [{"name": n, "ascendancy": "Assassin"} for n in have]

    def call(name, **_):
        if name == "facts":
            return {"passives": passives, "items": []}
        if name == "groups":
            return {"groups": list(groups)}
        if name == "stats":
            return dict(stats or {})
        if name == "activeSkills":
            return {"skills": []}
        return {"rates": []}
    return SimpleNamespace(call=call, ctx=SimpleNamespace(gems=dict(gems or {}), request=None))


def test_the_assassins_nodes_carry_ggg_official_text():
    # RESEARCH103 R103-1 (MEDIUM-HIGH, RE-CHECK at 11 Dec): no node list existed before
    from builder.preview import assassin

    data = json.loads((ROOT / "builder" / "preview" / "assassin.json").read_text(encoding="utf-8"))
    assert "OFFICIAL" in data["about"] and "R103-1" in data["source"]
    nodes = {n["name"]: n for n in assassin.nodes()}
    assert len(nodes) == 8 and all(n["lines"] and n["dps"] and n["model"] for n in nodes.values())
    # (NEWD4: GGG's tree export 73854d1 node 12799: Rare AND Unique; PoB's ModParser 2094 reads it, RareOrUnique)
    assert nodes["Reaper's Touch"]["pob_text"] == ["15% more Damage against Rare and Unique enemies"]
    assert "15% more Damage against Rare and Unique enemies" in nodes["Reaper's Touch"]["lines"]
    assert nodes["Lethal Venom"]["pob_text"] == ["Poisons you inflict deal Damage 30% faster"]
    assert "Regenerate 3 Darkness per second" in nodes["Dark Fortune"]["lines"]
    assert "GAP" in nodes["Prospero's Blade"]["model"]


def test_lethal_venom_holds_one_poison_and_brings_some_back_necrotic():
    from builder.preview import assassin

    # (R10 NEWD4: GGG's tree export 73854d1 node 22050: 50% for 16 s, was the screenshots' 20% / 20 s)
    assert (assassin.NECROTIC_CHANCE, assassin.NECROTIC_SECONDS) == (0.5, 16.0)
    # a limit of 4 and 3 Poisons' worth: one held, 50% of those expiring every 2 s back for 16 s: 4 Necrotic: x5/3
    factor, necrotic = assassin.lethal_venom_factor(300.0, 0.75, 4.0, 2.0)
    assert necrotic == pytest.approx(4.0) and factor == pytest.approx(5 / 3)
    # the default limit of 1, a 4 s Poison 30% faster: 0.5 x 16 / (4 / 1.3) Necrotic beside the one
    factor, necrotic = assassin.lethal_venom_factor(100.0, 1.0, 1.0, 4 / 1.3)
    assert necrotic == pytest.approx(2.6) and factor == pytest.approx(3.6)
    assert assassin.lethal_venom_factor(0.0, 1.0, 1.0, 4.0) == (1.0, 0.0)  # (no Poison: nothing)
    # a stacking build (limit 10, 10 Poisons' worth) loses its stacks: the OVERCOUNT trap
    factor, _ = assassin.lethal_venom_factor(1000.0, 1.0, 10.0, 4.0)
    assert factor == pytest.approx((1 + 2.0) / 10)


def test_the_assassins_stealth_entries_come_from_its_skills_and_the_bosss_hits(monkeypatch):
    from builder.preview import assassin, duplicity

    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.5, 0.6, "every 2 s"))
    blood = [{"index": 1, "gems": [{"name": "Bloodstalker"}]}]
    rate, how, play = assassin.stealth_entries(_assassin_build(["First Blood", "Veil of Night"], blood), {})
    assert rate == pytest.approx(1 / 9 + 1 / 8) and "Bloodstalker" in how[0] and "Into The Shadows" in how[1]
    # (A67-56) First Blood taken but Bloodstalker not among the build's skills (a pressed Spell: a button): none from it
    assert assassin.stealth_entries(_assassin_build(["First Blood"]), {})[0] == 0
    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.05, 0.05, "every 20 s"))
    rate, _, _ = assassin.stealth_entries(_assassin_build(["Elusive Shade"]), {})
    assert rate == pytest.approx(0.05)  # (the boss's Hits bind before the 8 s cooldown)
    assert assassin.stealth_entries(_assassin_build([]), {})[0] == 0
    assert assassin.dark_fortune_regen(_assassin_build(["Dark Fortune"])) == 3.0
    assert assassin.dark_fortune_regen(_assassin_build(["First Blood"])) == 0.0


def test_dark_fortune_fills_the_darkness_bloodstalkers_ambush_spends(monkeypatch):
    from types import SimpleNamespace

    from builder.preview import duplicity, stealth

    # (R10 NEWS4) no boss Hits read: no Stealth broken before its Ambush (stealth_breaks; tests/test_news4_tree10.py)
    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.0, 0.0, "no boss cadence read"))

    gems = {"Test Strike": {"skillTypes": ["Attack", "Melee"]}}
    main = SimpleNamespace(name="Test Strike")
    stats = {"Speed": 1.0}
    blood = [{"index": 1, "gems": [{"name": "Bloodstalker"}]}]
    with_df = stealth.ambush_model(_assassin_build(["First Blood", "Dark Fortune"], blood, stats=stats, gems=gems), main,
                                   stats)
    cycle = 9.0 + 1.0  # (Bloodstalker every 9 s, the Ambush one use later)
    dark = min(30, 3 * cycle)
    assert "Dark Fortune +" in with_df[1][0]["basis"] and "Bloodstalker" in with_df[1][0]["basis"]
    shades = stealth.shades_alive(cycle)
    _, each, share = stealth.ambush_more(1 / cycle, 1.0, dark, shades)
    assert with_df[0][0]["scale"] == pytest.approx(100 * share * (each - 1), abs=0.01)
    assert "Bloodstalker on cooldown" in with_df[1][0]["play"]
    # no Dark Fortune, no Conceal: no Darkness; the Shade still repeats it
    bare = stealth.ambush_model(_assassin_build(["First Blood"], blood, stats=stats, gems=gems), main, stats)
    assert bare[0][0]["scale"] < with_df[0][0]["scale"]


def test_the_assassins_unscored_parts_each_carry_a_note():
    from types import SimpleNamespace

    from builder.preview import assassin

    have = ["Soul Collector", "Marked for Death", "Prospero's Blade", "Dark Fortune"]
    mods, notes = assassin.assassin_model(_assassin_build(have), SimpleNamespace(name="Test Strike"), {})
    labels = " | ".join(n["label"] for n in notes)
    assert mods == [] and "Killstreak" in labels and "Assassin's Mark" in labels
    # (ITEMS25: the coins are worn by the search now, coins.py; Soul Contracts stay a GAP, named in the note)
    coin_note = next(n for n in notes if n["label"].startswith("Prospero's Coins"))
    assert coin_note["value"] == 0 and "Soul Contracts" in coin_note["basis"] and "GAP" in coin_note["basis"]
    assert "Dark Fortune" in labels  # (no Stealth entry: 0 with a play line, never silent)
    # (NEWD4) Death's Dagger: its level-1 265% from GGG's tree export 73854d1 (node 19530); 0 on a lone boss, no GAP
    _, dagger_notes = assassin.assassin_model(_assassin_build(["First Blood"]), SimpleNamespace(name="Test Strike"), {})
    dagger = next(n for n in dagger_notes if n["label"].startswith("Death's Dagger"))
    assert dagger["value"] == 0 and "265%" in dagger["basis"] and "GAP" not in dagger["label"]
    # (A67-57) a Rage build: Darkness pushes Rage out: labelled
    rage = _assassin_build(["Dark Fortune"], stats={"Rage": 20})
    assert any("vs Rage" in n["label"] for n in assassin.assassin_model(rage, SimpleNamespace(name="T"), {})[1])
    assert next(n for n in notes if "Killstreak" in n["label"])["value"] == 0
    assert assassin.assassin_model(_assassin_build([]), SimpleNamespace(name="x"), {}) == ([], [])
    # (A67-56) Bloodstalker used: one 0.6 s cast every 9 s charged to your time (the ledger's key)
    from builder.search import models

    blood = [{"index": 1, "gems": [{"name": "Bloodstalker"}]}]
    mods, notes = assassin.assassin_model(_assassin_build(["First Blood"], blood), SimpleNamespace(name="Test Strike"), {})
    assert mods[0][models.PLAYER_TIME_KEY] == "Bloodstalker's casts"
    assert mods[0]["value"] == pytest.approx(-100 * 0.6 / 9, abs=1e-3)
    mods, notes = assassin.assassin_model(_assassin_build(["First Blood"]), SimpleNamespace(name="Test Strike"), {})
    assert mods == [] and any("doesn't use Bloodstalker" in n["basis"] for n in notes)


def test_assassins_mark_gives_critical_weakness_at_the_builds_own_immobilise_rate(monkeypatch):
    # the named undercount (R103-1's card): 10 Critical Weakness at 42% increased Magnitude per Activation, Activated by
    # the build's own Freeze / Electrocute / Pin / Heavy Stun on the Marked boss, at most one a Mark (1 s + 0.5 s).
    # (NEWS2, AUDIT69 A67-64) its stacks go into the shared Critical Weakness model (one 10-stack cap with every other
    # source), never a second application beside it: mark_cw_hits -> assumptions' cw_hits
    from types import SimpleNamespace

    from builder.preview import assassin
    from builder.search import models

    seconds, most = models.crit_weakness_rules()[:2]
    mark = [{"index": 1, "gems": [{"name": "Assassin's Mark"}]}]
    monkeypatch.setattr(models, "immobilise_rate", lambda stats, events: (0.05, "Heavy Stun 0.050/s"))
    build = _assassin_build(["Marked for Death"], mark)
    hits = assassin.mark_cw_hits(build, SimpleNamespace(name="Test Strike"), {})
    assert len(hits) == 1 and hits[0][1] == pytest.approx(10 * 0.05 * 1.42) and "shared cap" in hits[0][0]
    # the shared model caps the Mark with another source at the one cap (10 under 1.0)
    together, _ = models.critical_weakness_stacks([], [], {}, None, 1.0, on_hit=[*hits, ("other", 100.0)])
    assert together == pytest.approx(most)
    mods, notes = assassin.assassins_mark_model(build, SimpleNamespace(name="Test Strike"), {})
    assert not any(m.get("name") == "SelfCritChance" for m in mods)  # (no second application: A67-64)
    assert "Critical Weakness on the boss" in notes[0]["basis"]
    # its presses: a re-mark at each Activation or when the 4 s Mark lapses: max(0.05, 1 / 4) x 0.5 s
    assert mods[-1][models.PLAYER_TIME_KEY] == "Assassin's Mark presses"
    assert mods[-1]["value"] == pytest.approx(-100 * 0.25 * 0.5, abs=1e-3)
    # capped by the Mark: a fast Immobiliser Activates at most 1 / 1.5 s
    monkeypatch.setattr(models, "immobilise_rate", lambda stats, events: (5.0, "Freeze 5/s"))
    _, notes = assassin.assassins_mark_model(build, SimpleNamespace(name="T"), {})
    assert "Activated 0.667/s" in notes[0]["basis"]
    # no Immobilise: 0 with a play line, nothing pressed; the Mark not used: 0
    monkeypatch.setattr(models, "immobilise_rate", lambda stats, events: (0.0, ""))
    mods, notes = assassin.assassins_mark_model(build, SimpleNamespace(name="T"), {})
    assert mods == [] and "Heavy Stuns" in notes[0]["play"]
    assert assassin.mark_cw_hits(build, SimpleNamespace(name="T"), {}) == []
    mods, notes = assassin.assassins_mark_model(_assassin_build(["Marked for Death"]), SimpleNamespace(name="T"), {})
    assert mods == [] and "doesn't use Assassin's Mark" in notes[0]["basis"]


def test_scapegoats_shades_join_the_ambushs_repeaters(monkeypatch):
    # the named undercount (R103-2: Scapegoat, 3 s cooldown, a Shade each time you're Hit)
    from types import SimpleNamespace

    from builder.preview import duplicity, infiltrator, stealth

    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (1.0, 1.0, "every 1 s"))
    goat = _infiltrator_build(["Perfect Crime"], [], {})
    rate, how = infiltrator.scapegoat_shades(goat, {})
    assert rate == pytest.approx(1 / 3) and "Scapegoat" in how  # (the 3 s cooldown binds)
    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.1, 0.1, "every 10 s"))
    assert infiltrator.scapegoat_shades(goat, {})[0] == pytest.approx(0.1)
    assert infiltrator.scapegoat_shades(_infiltrator_build([], [], {}), {})[0] == 0
    # in the Ambush: more Shade makers, more Shades alive at each Ambush
    gems = {"Test Strike": {"skillTypes": ["Attack", "Melee"]}}
    blood = [{"index": 1, "gems": [{"name": "Bloodstalker"}]}]
    stats = {"Speed": 1.0}
    build = _assassin_build(["First Blood"], blood, stats=stats, gems=gems)
    plain = stealth.ambush_model(build, SimpleNamespace(name="Test Strike"), stats)
    monkeypatch.setattr(infiltrator, "scapegoat_shades", lambda build, stats: (1 / 3, "Scapegoat's Shades 0.333/s"))
    more = stealth.ambush_model(build, SimpleNamespace(name="Test Strike"), stats)
    assert more[0][0]["scale"] > plain[0][0]["scale"] and "Scapegoat" in more[1][0]["basis"]



def test_perfect_crime_shades_live_until_the_bosss_hits_wear_them_down(monkeypatch):
    # (NEWS2, AUDIT69 A67-65) Perfect Crime: 20% of each landing boss Hit comes off the nearest Shade's 1433 Life, so a
    # Shade's life comes from the boss preset's Hits, never a flat 6 s; every Shade, not only Scapegoat's
    from types import SimpleNamespace

    from builder.preview import duplicity, infiltrator, stealth

    # no Hits: the 6 s life (with the Ambush's delay); huge Life: the same as shades_alive
    assert stealth.shades_at_ambush(2, 0.5, 0, 0) == 3.0 == stealth.shades_at_ambush(2, 0.5, 1, 1000)
    # a Shade made every 10 s, the Ambush 1 s later, a killing Hit every 3 s: it survives to the Ambush 2/3 of the time
    assert stealth.shades_at_ambush(10, 1, 3, 1) == pytest.approx(2 / 3)
    assert stealth.shades_at_ambush(10, 1, 3, 3) == 1.0  # (three Hits to kill: it lives past the Ambush)
    assert stealth.shades_at_ambush(1, 0.5, 0.5, 1) == 0.0  # (a Hit always lands before the Ambush)
    # the soak: 20% of the average landed Hit after mitigation against 1433 Life
    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.5, 0.5, "every 2 s"))
    stats = {"_boss": None, "PhysicalTakenHit": 10000.0}
    monkeypatch.setattr("builder.search.boss_hits.type_taken", lambda read: 10000.0)
    pc = _infiltrator_build(["Perfect Crime"], [], {})
    kill, every, how = infiltrator.perfect_crime_soak(pc, stats)
    assert (kill, every) == (1, 2.0) and "2,000 off" in how
    monkeypatch.setattr("builder.search.boss_hits.type_taken", lambda read: 3000.0)
    # (R10 NEWS4) Shade Life by meaning: no "Shades have N% increased maximum Life" line, 1433; the route small 60377's
    # 20% (GGG's tree export 73854d1; on the 0.5 path stealth.tree_lines adds the virtual route's smalls): 1433 x 1.2
    assert infiltrator.perfect_crime_soak(pc, stats)[0] == 3  # (600 a Hit: 3 Hits for 1433)
    assert "1,433 Life" in infiltrator.perfect_crime_soak(pc, stats)[2]
    # (PARSE10, RESEARCH117 A22) Sorrowshroud with no Helmet: the soak still drains the Shade in the headline
    monkeypatch.setattr(infiltrator, "unharmed_shades", lambda build: True)
    assert infiltrator.perfect_crime_soak(pc, stats)[0] == 3 and "A22" in infiltrator.perfect_crime_soak(pc, stats)[2]
    monkeypatch.setattr(infiltrator, "unharmed_shades", lambda build: False)
    monkeypatch.setattr(stealth, "tree_lines", lambda build: [
        {"source": "passive:60377", "text": "Shades have 20% increased maximum Life"}])
    assert infiltrator.perfect_crime_soak(pc, stats)[0] == 3  # (600 a Hit: 3 Hits for 1433 x 1.2)
    assert "1,720 Life" in infiltrator.perfect_crime_soak(pc, stats)[2]
    monkeypatch.undo()
    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.5, 0.5, "every 2 s"))
    monkeypatch.setattr("builder.search.boss_hits.type_taken", lambda read: 3000.0)
    assert infiltrator.perfect_crime_soak(_infiltrator_build([], [], {}), stats) is None
    # in the Ambush: Bloodstalker's Shades under Perfect Crime's soak are fewer than the 6 s reading, rows both ways
    gems = {"Test Strike": {"skillTypes": ["Attack", "Melee"]}}
    blood = [{"index": 1, "gems": [{"name": "Bloodstalker"}]}]
    sp = {"Speed": 1.0}
    build = _assassin_build(["First Blood"], blood, stats=sp, gems=gems)
    plain = stealth.ambush_model(build, SimpleNamespace(name="Test Strike"), sp)
    monkeypatch.setattr(infiltrator, "allocated", lambda b: frozenset({"Perfect Crime"}))
    monkeypatch.setattr(infiltrator, "scapegoat_shades", lambda b, s: (0.0, ""))  # (Bloodstalker's Shades alone)
    monkeypatch.setattr(infiltrator, "perfect_crime_soak", lambda b, s: (1, 0.5, "Perfect Crime: 1 Hit(s) kill one"))
    worn = stealth.ambush_model(build, SimpleNamespace(name="Test Strike"), sp)
    assert worn[0] == []  # (a killing Hit every 0.5 s: no Shade lives to the Ambush, no Darkness: 0)
    monkeypatch.setattr(infiltrator, "perfect_crime_soak", lambda b, s: (1, 3.0, "Perfect Crime: 1 Hit(s) kill one"))
    worn = stealth.ambush_model(build, SimpleNamespace(name="Test Strike"), sp)
    basis = worn[1][0]["basis"]
    assert 0 < worn[0][0]["scale"] < plain[0][0]["scale"]  # (2/3 of a Shade, against the 6 s reading's 1)
    assert "Perfect Crime" in basis and "Shades survive their 6 s" in basis and "one Hit kills one" in basis


def test_the_shade_limit_is_read_from_passives_and_items():
    """(R10 NEWD5, AUDIT75 A67-119) "+N to Shade Limit" by meaning from the build's sourceLines: GGG's tree export
    73854d1's main-tree notables 5207 Dissimulation / 19206 Deceptive Coin (+1 each, the export's "[Shade]" markup too)
    and ITEMS2's Nightwalker (+2); no line: 3; the lines unread: 3, said. Shadow Assault's dashes use the same limit."""
    from types import SimpleNamespace

    from builder.preview import stealth
    from builder.preview.skills import shade_dashes

    lines = [{"source": "passive:Dissimulation", "text": "+1 to Shade Limit"},
             {"source": "passive:Deceptive Coin", "text": "+1 to [Shade] Limit"},
             {"source": "Boots: Nightwalker", "text": "+2 to Shade Limit"},
             {"source": "passive:Shade Duration", "text": "15% increased Shade duration"}]
    build = SimpleNamespace(call=lambda name, **_: {"lines": lines})
    limit, how = stealth.shade_limit(build)
    assert limit == 7 and "Nightwalker" in how and "Dissimulation" in how
    assert stealth.shade_limit(SimpleNamespace(call=lambda name, **_: {"lines": lines[3:]})) == (3, "limit 3")
    limit, how = stealth.shade_limit(SimpleNamespace(call=lambda *a, **k: 1 / 0))
    assert limit == 3 and "not read" in how
    assert stealth.shades_alive(0.5, limit=7) == 7 and stealth.shades_alive(0.5) == 3
    assert shade_dashes(3.0, 7) == (1.0, 6) and shade_dashes(3.0) == (1.0, 3)  # (a Final Strike a second, 6 s)


def test_a_trap_weapons_granted_skill_fires_at_the_builds_own_trap_triggers():
    # (RECHECK2B, the manager's 12:50 NEXT; THE USER's no-flat-rates rule) Conduit / Release Toxins fire when a trap
    # triggers: the main trap skill's throws x the re-arm, at most one a cooldown; no trap skill: 0, never a flat rate
    from builder.preview import traps

    assert traps.granted_rate(0.5, 0, 1.0) == (0.5, 0.5)
    assert traps.granted_rate(0.5, 100, 1.0) == (1.0, 1.0)  # (Lead Trap's re-arm: two triggers a throw)
    assert traps.granted_rate(0.5, 100, 4.0) == (0.25, 1.0)  # (Release Toxins' 4 s cooldown binds)
    assert traps.granted_rate(0.0, 100, 1.0) == (0.0, 0.0)
    assert traps.TRAP_GRANTED_10 == {"Conduit": 1.0, "Release Toxins": 4.0}

    class Main:
        name = "Fire Trap"

    def build(full: bool = False):
        groups = [{"index": 1, "main": True, "fromItem": False, "gems": [{"name": "Fire Trap"}], "skills": []},
                  {"index": 2, "main": False, "fromItem": True, "fullDPS": full, "gems": [{"name": "Conduit", "level": 11}],
                   "skills": [{"name": "Conduit"}]}]

        class B:
            ctx = None

            @staticmethod
            def call(name, **_):
                if name == "groups":
                    return {"groups": groups}
                return {"rates": [{"name": "Conduit", "speed": 2.0, "cooldown": 1.0, "totalDPS": 400.0}]}
        return B()

    stats = {"Speed": 0.4, "HazardRearmChance": 100}
    mods, notes, added = traps.granted_model(build(), Main(), stats)
    assert added == pytest.approx(200 * 0.8) and mods and "0.800 uses a second" in notes[0]["basis"]
    assert "middle roll, LOW" in notes[0]["basis"] and "boss that moves off" in notes[0]["basis"]
    # (A80-32) the rate is the trap skill's USES (one trap a throw), not its hits: a use landing 0.5 hits (the hit
    # factor is capped at 1, so only a factor below 1 moved it) still triggers its trap once
    _, _, per_hit = traps.granted_model(build(), Main(), {**stats, "_hits_per_use": 0.5})
    assert per_hit == pytest.approx(added)
    _, notes, added = traps.granted_model(build(full=True), Main(), stats)
    assert added == 0 and notes[0]["value"] == "in Full DPS"  # (PoB counts it already: not twice)

    class Strike:
        name = "Ice Strike"

    _, notes, added = traps.granted_model(build(), Strike(), stats)
    assert added == 0 and "no source: 0" in notes[0]["basis"]


def test_a_held_lead_or_clockwork_trap_labels_its_re_arm_and_stored_use_in_the_notes():
    # (RECHECK2B, the manager's 12:50) the re-arm's "boss stays 4 s" (LOW) and the stored-use recharge (UNVERIFIED)
    # sit in the result's notes, with what changes them
    from builder.preview import traps

    class Main:
        name = "Fire Trap"

    def build(base: str):
        class Held:
            pass
        held = Held()
        held.base = base

        class B:
            equipped = {"Weapon 1": held}
        return B()

    lead = traps.held_base_notes(build("Lead Trap"), Main())
    assert len(lead) == 1 and lead[0]["confidence"] == "LOW" and "moves off the trap within 4 s x1" in lead[0]["basis"]
    clock = traps.held_base_notes(build("Mechanised Trap"), Main())
    assert len(clock) == 1 and clock[0]["confidence"] == "UNVERIFIED" and "one at a time" in clock[0]["basis"]
    assert traps.held_base_notes(build("Spike Trap"), Main()) == []


def test_a_1_0_trap_s_granted_skill_rate_comes_from_its_throw_skill():
    # (RECHECK2B, POE2T21070) on PoB's 1.0 data the main skill is the trap's damage (cast rate, no cooldown); the throw
    # skill (<X>TrapThrowPlayer) holds the cooldown, so the triggers are its uses
    from builder.preview import traps

    class Main:
        name = "Fire Trap"

    groups = [{"index": 1, "main": True, "fromItem": False, "gems": [{"name": "Fire Trap"}],
               "skills": [{"name": "Fire Trap", "id": "FireTrapThrowPlayer"}, {"name": "Fire Trap", "id": "FireTrapPlayer"}]},
              {"index": 2, "main": False, "fromItem": True, "gems": [{"name": "Conduit", "level": 11}],
               "skills": [{"name": "Conduit"}]}]

    class B:
        ctx = None

        @staticmethod
        def call(name, indices=None, actives=None, **_):
            if name == "groups":
                return {"groups": groups}
            if indices == [1]:
                assert actives == [1]
                return {"rates": [{"name": "Fire Trap", "speed": 0.25}]}
            return {"rates": [{"name": "Conduit", "speed": 1.0, "cooldown": 1.0, "totalDPS": 100.0}]}

    assert traps.throw_speed(B(), groups) == 0.25
    _, notes, added = traps.granted_model(B(), Main(), {"Speed": 1.75})
    assert added == pytest.approx(100 * 0.25) and "0.250 throws a second" in notes[0]["basis"]
