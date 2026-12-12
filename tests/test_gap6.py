"""GAP6 (11 Dec 2026): AUDIT83 A80-35's 0.5 -> 1.0 corrections that read only the rules switch and so would apply a
second time (or misapply) over PoB's 1.0 data overlay: each now follows models.pob_data_05() (GAP3 / GAP4's one helper),
applied once with PoB's 0.5 data and not at all over the overlay. Plus Pursuit III / Retreat III's 1.0 stat ids."""
from __future__ import annotations

import pytest

from builder.search import models


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    return monkeypatch


def both(monkeypatch, call):
    """(call() with PoB's 0.5 data, call() over the 1.0 overlay)."""
    monkeypatch.setattr(models, "POB_DATA_05", True)
    old = call()
    monkeypatch.setattr(models, "POB_DATA_05", False)
    return old, call()


# --- D2: rare affix tiers -------------------------------------------------------------------------------------------
def test_affix_rows_rescaled_once(rules10):
    """D2: the notes' affix edits apply over PoB's 0.5 rows only; over the overlay its 1.0 rows are returned as they are
    (amulet SpellDamage5 (33-38) became (50-57), above the top tier, when scaled again)."""
    from builder.search import items10

    line, (prefix, tags, (lo, hi), old_hi) = next(iter(items10.AFFIX_SCALE_10.items()))
    tag = sorted(tags)[0]
    rows = [{"id": f"{prefix}1", "level": 1, "1": "(5-8)% increased Thing", "type": "Prefix",
             "weightKey": [tag, "default"], "weightVal": [1000, 0]},
            {"id": f"{prefix}2", "level": 60, "1": f"({old_hi - 4}-{old_hi})% increased Thing", "type": "Prefix",
             "weightKey": [tag, "default"], "weightVal": [1000, 0]}]
    old, new = both(rules10, lambda: items10.mods_10(rows))
    assert old != rows and f"({lo}-{hi})" in old[-1]["1"]
    assert new == rows
    assert both(rules10, lambda: items10.pool_groups_10(rows))[1] is rows
    rules10.setenv("POE2_RULES", "0.5")
    assert both(rules10, lambda: items10.mods_10(rows)) == (rows, rows)


# --- D4: Elemental Discharge -----------------------------------------------------------------------------------------
def test_discharge_int_rescale_once(rules10):
    """D4: the Int rescale and the stand-in label over PoB's 0.5 data only (the overlay's hit is 1.0's per-level one)."""
    hits = {"Fire": 100.0, "Cold": 50.0, "Lightning": 80.0}
    old, new = both(rules10, lambda: models.discharge_hits_10(hits, 300.0))
    assert old[0]["Fire"] == pytest.approx(100.0 * models.DISCHARGE_INT_10 / 300.0)
    assert new == (hits, "")
    old, new = both(rules10, lambda: models.elemental_discharge_model(hits, 2.0, {"Ignite": 0.5}, spell="Spark"))
    assert models.DISCHARGE_STAND_IN_10 in str(old[1]) and models.DISCHARGE_STAND_IN_10 not in str(new[1])


# --- D5: Catalysing Discharge ----------------------------------------------------------------------------------------
def test_catalysing_more_once(rules10):
    """D5: the +25% MORE stand-in over PoB's 0.5 data only (the overlay's damage is 1.0's: x1.25 twice otherwise)."""
    def more(mods):
        return [m for m in mods if m.get("name") == "Damage" and m.get("type") == "MORE"
                and m.get("value") == models.CATALYSING_MORE_10]

    old, new = both(rules10, lambda: models.catalysing_discharge_model(
        2.0, "test", {"Fire": (0.5, "test")}, cooldown=0.5)[0])
    assert len(more(old)) == 1 and more(new) == []


# --- D6: Toxic Domain healing ----------------------------------------------------------------------------------------
def test_toxic_heal_mapped_once(rules10):
    """D6: PoB's per-minute value mapped onto 1.0's range over PoB's 0.5 data only; the overlay's is 1.0's (81.67/s at
    level 20: ~x1.96 again otherwise). With no value read, 0.5's level-20 fallback is mapped either way."""
    from builder.search import assumptions

    old, new = both(rules10, lambda: assumptions.toxic_heal_per_second(2500.0))
    assert old == pytest.approx(81.67, rel=1e-3) and new == pytest.approx(2500.0 / 60)
    old, new = both(rules10, lambda: assumptions.toxic_heal_per_second(4900.0))
    assert new == pytest.approx(4900.0 / 60)
    assert both(rules10, lambda: assumptions.toxic_heal_per_second(0.0)) == (pytest.approx(81.67, rel=1e-3),) * 2


# --- D7: Uhtred's Rite -----------------------------------------------------------------------------------------------
class _NoFlaskBuild:
    equipped: dict = {}

    def main_group(self):
        return {"gems": [{"name": "Uhtred's Rite"}, {"name": "Boneshatter"}]}


def test_uhtred_cancel_once(rules10):
    """D7: the cancel of PoB's flask-gated 20% only over PoB's 0.5 data (the overlay's 1.0 stat is unmapped: nothing to
    cancel, x1/1.2 too little otherwise)."""
    from builder.search import flasks

    old, new = both(rules10, lambda: flasks.uhtred_rite_10(_NoFlaskBuild(), "Boneshatter"))
    assert [m.get("condition") or m.get("tag") for m in old[0]] and len(old[0]) == 1
    assert old[0][0]["value"] == pytest.approx(100 * (1 / 1.2 - 1), abs=1e-3)
    assert new[0] == [] and "applies none" in new[1][0]["basis"]


# --- Pursuit III / Retreat III's 1.0 ids -----------------------------------------------------------------------------
PURSUIT_4 = "support_advancing_assault_melee_damage_+%_final_if_projectile_attack_damage_hit_in_past_4_seconds"
RETREAT_4 = "support_retreating_assault_projectile_damage_+%_final_if_melee_hit_in_past_4_seconds"


def test_pursuit_retreat_iii_read_once_through_the_0_5_ids(rules10):
    """(12 Dec) The tables keep 0.5's ids only: over the overlay the bridge answers the 2 s id with the 1.0 4 s stat's
    value (bridge.statRenamed10), read as 1.0's 35% in 4 s; the 4 s id listed too would count Pursuit / Retreat III
    twice there."""
    assert PURSUIT_4 not in models.PURSUIT_STATS and RETREAT_4 not in models.RETREAT_STATS
    two = next(s for s, w in models.PURSUIT_STATS.items() if w == 2.0)
    mods, notes = models.pursuit_model({"Boneshatter": {two: 35.0}}, {"Spear Throw": (1.0, "test")})
    assert len(mods) == 1 and "past 4 s" in notes[0]["label"]
    skill = models.Skill("Spear Throw", 1)
    skill.support_stats = {next(s for s, w in models.RETREAT_STATS.items() if w == 2.0): 35.0}
    assert models._retreat(skill)[1] == 4.0


# --- crossbow ammo: 1.0 pays every shot (RECHECK6; 1.0.0 line 911) ---------------------------------------------------
def test_crossbow_cost_table_matches_gems_by_id():
    """The shared table: the swapped names by gameId, both versions' costs (level 20: the overlay's / vendor's data)."""
    from builder.search import recovery

    t = recovery.crossbow_cost_table()
    assert t["GalvanicShardsPlayer"]["name10"] == "Shockburst Shards"
    assert t["ShockburstRoundsPlayer"]["name10"] == "Galvanic Rounds"
    assert t["ArmourPiercingBoltsPlayer"]["perReload05"]["20"] == 55
    assert t["ArmourPiercingBoltsPlayer"]["perShot10"]["20"] == 17
    assert t["PlasmaBlastPlayer"]["perShot10"]["20"] == t["PlasmaBlastPlayer"]["perReload05"]["20"] == 122


def test_crossbow_shot_cost_once(rules10):
    """With PoB's 0.5 data: x (shot cost x Speed x cycle / reload cost) on ManaCost; over the overlay, or 0.5 rules,
    nothing (the overlay-ON side is the bridge's)."""
    from builder.search import recovery

    skill = {"name": "Armour Piercing Rounds", "skillId": "ArmourPiercingBoltsPlayer", "gemLevel": 20}
    stats = {"Speed": 2.0, "TotalFiringTime": 2.0, "EffectiveReloadTime": 1.0}  # 6 bolts a 3 s clip
    old, new = both(rules10, lambda: recovery.crossbow_shot_cost_10(skill, stats))
    times = 17 * 2.0 * 3.0 / 55  # 102 Mana a clip in 1.0 against 55 a reload
    assert old[0][0]["name"] == "ManaCost" and old[0][0]["value"] == pytest.approx(100 * (round(times, 2) - 1))
    assert new == ([], [])
    plasma = {"name": "Plasma Blast", "skillId": "PlasmaBlastPlayer", "gemLevel": 20}
    one = {"Speed": 0.5, "TotalFiringTime": 1.0, "EffectiveReloadTime": 1.0}  # one bolt a clip: the same spend
    rules10.setattr(models, "POB_DATA_05", True)
    assert recovery.crossbow_shot_cost_10(plasma, one)[0] == []
    assert recovery.crossbow_shot_cost_10({**skill, "byTotem": True}, stats) == ([], [])
    assert recovery.crossbow_shot_cost_10({**skill, "skillId": "FireballPlayer"}, stats) == ([], [])
    rules10.setenv("POE2_RULES", "0.5")
    assert recovery.crossbow_shot_cost_10(skill, stats) == ([], [])


# --- Parry / Raise Shield's 1.0 levels (1.0.0 lines 881 / 1073) -------------------------------------------------------
def test_shield_skills_take_their_1_0_level_while_pob_reads_level_1(rules10):
    """While PoB reads them at level 1 (a bare "Grants Skill: Parry" over either data): x mult[L] / mult[1] (Parry 171% /
    65% at 20, the notes' line 1073); a rare shield at ENDGAME_LEVEL, a unique at TOP_LEVEL; nothing once PoB reads a
    level above 1, or under the 0.5 rules."""
    from builder.search import granted_rolls, items10

    parry = items10.SHIELD_SKILL_MULT_10["Parry"]
    assert (parry[0], parry[19]) == (0.65, 1.71) and len(parry) == 40
    rows = [{"name": "Parry", "gemLevel": 1}, {"name": "Raise Shield", "gemLevel": 1}, {"name": "Fireball", "gemLevel": 20}]
    mods, notes = items10.shield_skill_level_10(rows, unique_shield=True)
    assert sorted(m["value"] for m in mods) == pytest.approx(sorted([100 * (1.71 / 0.65 - 1), 100 * (2.11 / 0.8 - 1)]),
                                                             abs=0.01)
    assert [n["label"].split(":")[0] for n in notes] == ["Parry", "Raise Shield"]
    rare, _ = items10.shield_skill_level_10(rows[:1], unique_shield=False)
    assert rare[0]["value"] == pytest.approx(100 * (parry[granted_rolls.ENDGAME_LEVEL - 1] / 0.65 - 1), abs=0.01)
    assert items10.shield_skill_level_10([{"name": "Parry", "gemLevel": 18}], True) == ([], [])
    rules10.setenv("POE2_RULES", "0.5")
    assert items10.shield_skill_level_10(rows, True) == ([], [])
