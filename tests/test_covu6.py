"""COVU6 (the affix / unique coverage lane after COVU5, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
import math
from pathlib import Path

import yaml

from builder.search import models

ROOT = Path(__file__).resolve().parents[1]  # (COVU7: absolute; PobEngine() in a run's engine test moves the working folder)

PERMAFROST = models.Skill.of({"name": "Permafrost Bolts", "group": 1})
HAZ = ["32% increased Hazard Damage", "16% increased Hazard Damage", "Hazards have 15% chance to rearm after they are triggered",
       "Hazards have 5% chance to rearm after they are triggered", "10% reduced Hazard Damage", "20% increased Hazard Duration"]


def test_hazard_lines():
    assert models.hazard_lines(HAZ) == (38.0, 20.0)
    assert models.hazard_lines(["Hazards have 80% chance to rearm after they are triggered"] * 2) == (0.0, 100.0)
    assert models.hazard_lines(["50% increased Damage"]) == (0.0, 0.0)


def test_cone_hazard_scale():
    factor, rearm, rows = models.cone_hazard_scale(PERMAFROST, HAZ, {"found": True, "cold": 100})
    # (COVU7, R95-10: rearm is 0 on the cone, an instant area never triggered; COVU6 had x1.2 for the 20% here)
    assert rearm == 0.0 and math.isclose(factor, 2.38 / 2.0) and len(rows) == 3 and "x1" in rows[2]
    assert "rearm 20%: 0 on the cone" in rows[1]
    factor, _, rows = models.cone_hazard_scale(PERMAFROST, HAZ, {"found": False})  # (PoB's sum not read: 0, said)
    assert math.isclose(factor, 1.38) and "upper reading" in rows[0]
    assert models.cone_hazard_scale(PERMAFROST, ["50% increased Damage"], {"found": True}) == (1.0, 0.0, [])
    rearm_only = ["Hazards have 15% chance to rearm after they are triggered"]  # (rearm alone: nothing on the cone)
    assert models.cone_hazard_scale(PERMAFROST, rearm_only, {"found": True, "cold": 100}) == (1.0, 0.0, [])
    incendiary = models.Skill.of({"name": "Incendiary Shot", "group": 1})  # (its cone has no is_hazard)
    assert models.cone_hazard_scale(incendiary, HAZ, {"found": True, "cold": 0}) == (1.0, 0.0, [])


def test_cone_set_model_with_hazard():
    plain, _ = models.cone_set_model(PERMAFROST, 3.0, "big")
    assert plain[0]["value"] == 100.0 and plain[0][models.HIT_CUT_PER_USE] == 2.0  # (COVU5's reading unchanged)
    hz = models.cone_hazard_scale(PERMAFROST, HAZ, {"found": True, "cold": 100})
    mods, notes = models.cone_set_model(PERMAFROST, 3.0, "big", frozenset(), hz)
    assert math.isclose(mods[0]["value"], round(100 * hz[0], 4), rel_tol=1e-3)
    assert math.isclose(mods[0][models.HIT_CUT_PER_USE], 2.0)  # (COVU7, R95-10: no rearmed cone hit)
    assert "Hazard cone" in notes[0]["basis"]
    half, _ = models.cone_set_model(PERMAFROST, 1.0, "man", frozenset(), hz)
    assert math.isclose(half[0]["value"], round(50 * hz[0], 4), rel_tol=1e-3)


SHRED = ["Enemies affected by your Hazards Recently have 25% reduced Armour",
         "Enemies affected by your Hazards Recently have 25% reduced Evasion Rating"]


def test_hazard_shred_model():
    spear = models.Skill.of({"name": "Caltrops", "group": 2})
    mods, notes = models.hazard_shred_model(SHRED, {"Speed": 0.5}, None, {"Caltrops": 0.5})
    share = 1 - math.exp(-0.5 * 4)
    assert {m["name"] for m in mods} == {"Armour", "Evasion"} and all(m.get("enemy") for m in mods)
    assert all(math.isclose(m["value"], round(-25 * share, 4), rel_tol=1e-3) for m in mods)
    assert math.isclose(notes[0]["value"], round(share, 3))
    mods, notes = models.hazard_shred_model(SHRED, {"Speed": 2.0}, models.Skill.of({"name": "Ice Shards", "group": 1}), {})
    assert math.isclose(mods[0]["value"], round(-25 * (1 - math.exp(-8)), 4), rel_tol=1e-3)  # (the main's own uses)
    mods, notes = models.hazard_shred_model(SHRED, {"Speed": 2.0}, models.Skill.of({"name": "Spark", "group": 1}), {})
    assert mods == [] and notes[0]["value"] == 0 and "Add a Hazard skill" in notes[0]["play"]  # (no Hazard: 0, said)
    assert models.hazard_shred_model(["25% increased Damage"], {}, spear, {}) == ([], [])
    assert models.hazard_shred_model(SHRED, {}, spear, {}, {models.HAZARD_SHRED_ENTRY}) == ([], [])


def test_ledger_entries():
    entries = yaml.safe_load((ROOT / "ledger" / "entries" / "items-covu6.yaml").read_text(encoding="utf-8"))
    ids = {e["id"] for e in entries}
    assert ids == {"model-covu6-permafrost-cone-hazard", "model-covu6-hazard-shred", "unreachable-covu6-summon-companion-alt-quality",
                   "model-covu6-ruzhan-trap-runes-tornado-ticks", "gem-stat-covu6-deception-clone-cast-speed",
                   "gem-stat-covu6-geal-trigger-flag", "model-read-covu6-fireball-alt-quality-nova"}
    assert all(e["status"] in ("proposed", "pending_hook") and (e.get("stats") or e.get("match")) for e in entries)


def test_ruzhan_trap_factor():
    hits, how = models.ruzhan_trap_factor(0.3)
    assert math.isclose(hits, 8 * (1.1 / 5) ** 2 * 4000 / 700) and "level-2 tick" in how and "0.00 if the runes" in how
    big, how = models.ruzhan_trap_factor(1.5)  # (r + 0.8 >= 2 m: the clear-distance row keeps the hits)
    assert math.isclose(big, 8 * (2.3 / 5) ** 2 * 4000 / 700) and f"{big:.2f} if the runes" in how
    assert math.isclose(models.ruzhan_trap_factor(0.3, 2)[0], 8 * (1.1 / 5) ** 2 * 4000 / 510)
    assert models.ruzhan_trap_factor(10.0)[0] == 8 * 4000 / 700  # (at most the 8 runes)
