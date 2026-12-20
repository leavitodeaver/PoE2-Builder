"""GAP6 on real PoB, under the 1.0 rules over PoB's 0.5 data (the overlay off): (1) PoB reads nothing from 1.0's "Add N%
of maximum Energy Shield to your Stun Threshold", and recovery.indomitable_will's mod adds exactly N% of ES; (2) a crossbow
main's Mana a second becomes 1.0's per-shot spend with recovery.crossbow_shot_cost_10; (3) a buckler's Parry reads
level 1 in PoB, so a stated level gets items10.shield_skill_level_10's lift."""
from __future__ import annotations

import faulthandler
import os

import pytest

ES_LINE = "Add 20% of maximum Energy Shield to your Stun Threshold"


@pytest.fixture(scope="module")
def engine05():
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR")}
    os.environ.pop("POE2_RULES", None)
    os.environ["POE2_POB_DATA"] = "off"
    os.environ["POE2_POB_DATA_DIR"] = "off"
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    yield engine
    engine.close()
    if enabled:
        faulthandler.enable()
    for k, v in keep.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def _fresh(engine):
    engine.call("newBuild")
    engine.call("setLevel", level=90)


def test_es_threshold_line_unread_by_pob_and_given_once(engine05):
    from builder.search import models, recovery

    assert models.pob_data_05()
    _fresh(engine05)
    engine05.call("equip", slot="Body Armour", raw="Rarity: NORMAL\nTattered Robe")
    fields = ["StunThreshold", "EnergyShield", "Mana"]
    bare = engine05.call("stats", fields=fields)
    engine05.call("equip", slot="Body Armour", raw=f"Rarity: MAGIC\nTattered Robe\n{ES_LINE}")
    lined = engine05.call("stats", fields=fields)
    print("BARE", bare, "LINED", lined)
    assert lined["StunThreshold"] == pytest.approx(bare["StunThreshold"])  # PoB reads none of it
    # (MECHR48, TRAIN187A's FIX REQUEST 19 Dec 21:10: STALE since MECHR42 b3a26b42d) every route to PoB runs the ledger
    # (the search's items: ledger.items.corrected_item; a pasted code's: pasted_items; the tree: the gap list), whose
    # tread3-es-to-stun-threshold entry rewrites the line to PoB's own "Gain N% ... as additional Stun Threshold". So the
    # build PoB sees reads the 20% itself, and indomitable_will gives nothing more (counted once).
    from builder.ledger.items import corrected_item

    engine05.call("equip", slot="Body Armour", raw=corrected_item(f"Rarity: Magic\nTattered Robe\n{ES_LINE}"))  # (the ledger's casing)
    read = engine05.call("stats", fields=fields)
    print("LEDGER", read)
    assert read["StunThreshold"] - bare["StunThreshold"] == pytest.approx(0.2 * read["EnergyShield"], abs=1.5)
    assert recovery.indomitable_will([ES_LINE], read)[0] == []
    # a line no ledger entry covers (the ledger switched off here) is still given by indomitable_will, exactly once
    engine05.call("equip", slot="Body Armour", raw=f"Rarity: MAGIC\nTattered Robe\n{ES_LINE}")
    from builder import ledger

    keep = ledger.translate
    ledger.translate = lambda *a, **k: None
    try:
        mods, _ = recovery.indomitable_will([ES_LINE], lined)
    finally:
        ledger.translate = keep
    after = engine05.call("setAssumptions", mods=mods, fields=fields)["stats"]
    print("AFTER", after)
    assert after["StunThreshold"] - lined["StunThreshold"] == pytest.approx(0.2 * lined["EnergyShield"], abs=1.5)


def test_crossbow_main_pays_per_shot(engine05):
    from builder.search import recovery

    _fresh(engine05)
    engine05.call("equip", slot="Weapon 1", raw="Rarity: NORMAL\nMakeshift Crossbow")
    engine05.call("addSkillGroup", text="Armour Piercing Rounds 20/0 1", main=True)
    fields = ["ManaPerSecondCost", "ManaCost", *recovery.CROSSBOW_COST_FIELDS]
    before = engine05.call("stats", fields=fields)
    row = next(s for s in engine05.call("activeSkills")["skills"] if s.get("skillId") in recovery.crossbow_cost_table())
    print("BEFORE", before, "ROW", {k: row.get(k) for k in ("name", "skillId", "gemLevel")})
    mods, rows = recovery.crossbow_shot_cost_10(row, before)
    assert mods, rows
    after = engine05.call("setAssumptions", mods=mods, fields=fields)["stats"]
    print("AFTER", after, rows)
    shot = recovery._at_level(recovery.crossbow_cost_table()[row["skillId"]]["perShot10"], int(row["gemLevel"]))
    assert after["ManaPerSecondCost"] == pytest.approx(shot * before["Speed"], rel=0.03)


def test_buckler_parry_reads_level_1(engine05):
    from builder.search import items10

    _fresh(engine05)
    engine05.call("equip", slot="Weapon 2", raw="Rarity: Normal\nLeather Buckler\nItem Level: 80\nImplicits: 1\nGrants Skill: Parry\n")
    skills = engine05.call("activeSkills")["skills"]
    parry = [s for s in skills if s.get("name") == "Parry"]
    print("PARRY", [{k: s.get(k) for k in ("name", "skillId", "gemLevel")} for s in parry])
    assert parry and all((s.get("gemLevel") or 1) == 1 for s in parry)
    mods, rows = items10.shield_skill_level_10(skills, ["Leather Buckler\nGrants Skill: Level 20 Parry"])
    assert mods  # (a stated level over PoB's 0.5 data; a bare line stays level 1: test_gap6)
