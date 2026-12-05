"""MECH138 (5 Dec 2026): Animus Splinters priced (models.animus_splinters_model, Assumptions.animus_splinters)."""
import inspect

import pytest

from builder.search import assumptions, models


def test_animus_cost_percent_matches_the_stat_set_table():
    # MetaAnimusSplintersPlayer's meta_skill_base_costs_equals_% (PoB other.lua = GrantedEffectStatSetsPerLevel)
    table = {1: 200, 2: 198, 3: 195, 4: 193, 16: 163, 17: 160, 18: 158, 20: 153, 21: 150, 39: 105, 40: 103}
    assert {lvl: models.animus_cost_percent(lvl) for lvl in table} == table
    assert models.animus_cost_percent(0) == 200 and models.animus_cost_percent(99) == 103


def slam(**kw):
    return {"name": "Supercharged Slam", "totalDPS": 2000.0, "speed": 0.5, "manaCost": 50.0, "eligible": True, **kw}


def test_presses_bound_by_cooldown_or_ward():
    # level 20 (153%), quality 20: a press costs 1.53 x 50 / 1.2 = 63.75 Ward; one use 4,000 damage
    added, notes = models.animus_splinters_model(20, 20, 8.0, [slam()], income=100.0, spent=0.0, pool=500.0)
    assert added == pytest.approx(4000 / 8)  # Ward pays 1.57 a second: the 8 s cooldown binds
    assert "cooldown" in notes[0]["basis"] and any("opening Ward pool" in r for r in notes[0]["rows"])
    added, notes = models.animus_splinters_model(20, 20, 8.0, [slam()], income=10.0, spent=5.0, pool=0.0)
    assert added == pytest.approx(5.0 / 63.75 * 4000)  # 5 Ward free a second: Ward binds
    assert "Runic Ward (" in notes[0]["basis"]
    # no Ward income: no presses (no flat rate), the opening pool only a row
    assert models.animus_splinters_model(20, 20, 8.0, [slam()], income=0.0, spent=0.0, pool=500.0)[0] == 0.0
    # the build's cooldown recovery: PoB's cooldown read as given
    assert models.animus_splinters_model(1, 0, 4.0, [slam()], 1e6, 0.0, 0.0)[0] == pytest.approx(1000.0)


def test_copy_skips_skills_it_cannot_use_and_takes_the_best():
    shut = slam(name="Herald", eligible=False, why="a Cooldown skill", totalDPS=9e9)
    added, notes = models.animus_splinters_model(1, 0, 8.0, [slam(), shut], 1e6, 0.0, 0.0)
    assert added == pytest.approx(500.0) and "Herald (a Cooldown skill)" in notes[0]["basis"]
    # the shut-out skill's cost still counts in the press (the text: the total cost of Socketed Skills)
    assert "x 100 " in notes[0]["basis"]
    two = [slam(), slam(name="Entangle", totalDPS=1000.0, speed=1.0)]
    added, notes = models.animus_splinters_model(1, 0, 8.0, two, 1e6, 0.0, 0.0)
    assert added == pytest.approx(500.0) and any("averaged" in r for r in notes[0]["rows"])
    assert models.animus_splinters_model(1, 0, 8.0, [shut], 1e6, 0.0, 0.0)[0] == 0.0


def test_assumptions_hook_runs_after_ward_paid():
    src = inspect.getsource(assumptions.Assumptions.wanted)
    assert src.index("self.ward_paid(") < src.index("self.ward_spend_added(") < src.index("self.animus_splinters(")
    body = inspect.getsource(assumptions.Assumptions.animus_splinters)
    assert 'models.added_input("AnimusSplinters", total)' in body and "ward_spend_need" in body


def test_barred_types_are_pob_skill_types():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "vendor/PathOfBuilding-PoE2/src/Data/Global.lua").read_text(encoding="utf-8")
    for kind in models.ANIMUS_BARRED_TYPES:
        assert f"\t{kind} = " in src, kind


def test_djinn_commands_count_as_command_uses():
    kelari = models.Skill(name=models.DJINNS["Kelari"], summon={"limit": 1, "persistent": True})
    ruzhan = models.Skill(name=models.DJINNS["Ruzhan"], summon={"limit": 1, "persistent": True}, cooldown_recovery=1.25)
    # the djinn's own pressed Command with a cooldown: Kelari's Brutality, 5 s (KnifeThrowSandDjinn 5000 ms)
    assert models.COMMANDS[models.DJINNS["Kelari"]] == [("Kelari's Brutality", 5.0, models.DJINN_COMMAND_CAST)]
    assert models.DJINNS["Ruzhan"] not in models.COMMANDS  # Brand: no cooldown; Zealotry: not pressed
    assert models.command_uses([kelari]) == (pytest.approx(0.2), ["Kelari's Brutality every 5 s"])
    # the granted ones need the notable's line
    texts = ["Grants Skill: Ruzhan's Reckoning", "Grants Skill: Kelari's Judgment", "Grants Skill: Ruzhan's Trap"]
    uses, parts = models.djinn_granted_command_uses([kelari, ruzhan], texts)
    assert uses == pytest.approx(1 / 12 + 1.25 / 12 + 1.25 / 8)
    assert sorted(p.split(" every")[0] for p in parts) == ["Kelari's Judgment", "Ruzhan's Reckoning", "Ruzhan's Trap"]
    assert models.djinn_granted_command_uses([kelari, ruzhan], [])[0] == 0.0
    # a djinn not summoned: nothing
    assert models.djinn_granted_command_uses([], texts)[0] == 0.0


def test_spectre_no_number_entries_load():
    from builder.ledger.coverage import gem_stat_pattern_entry
    for stat, eid in (("monster_penalty_against_minions_damage_+%_final_vs_player_minions",
                       "gem-mech138-monster-damage-vs-player-minions"),
                      ("skill_can_fire_wand_projectiles", "gem-mech138-skill-can-fire-wand-projectiles"),
                      ("damage_hit_effect_index", "gem-mech138-damage-hit-effect-index")):
        entry = gem_stat_pattern_entry(stat, "Tail Whip")
        assert entry is not None and entry.id == eid
