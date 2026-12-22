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
    from builder.ledger.items import unparsed_templates
    from builder.pob.engine import PobEngine

    # (TRAIN189, an order leak) unparsed_templates is cached on directory=None: a 1.0 test earlier in the process left the
    # 1.0 dump's coverage in it, so this 0.5 test read the 1.0 list (POE2T36514 / 36579 fail, 36580 alone passes)
    unparsed_templates.cache_clear()
    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    # (TRAIN189, AUDIT107's find) try / finally: a PobEngine() that raises (RealPobRefused outside the queue) left the 1.0
    # overlay off for every later test of the process (test_cov75's failure in q155)
    try:
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        unparsed_templates.cache_clear()  # (and the 0.5 list isn't left for a later 1.0 test)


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
    # (FIXUP14, TRAIN187 gap6, real PoB POE2T35630) the ledger's tread3-es-to-stun-threshold rewrite reaches PoB only
    # where an item route adds its stand-in ("Gain N% ... as additional Stun Threshold"). corrected_item adds it only for
    # a template coverage.json lists as unparsed; this test runs PoB's 0.5 data, whose list holds 0.5's wording, so the
    # 1.0 line gets NO stand-in and PoB reads none of it: indomitable_will gives it, exactly once, from PoB's own lines.
    from builder.ledger.items import ADDED, corrected_item, unparsed_templates, template

    assert template(ES_LINE) not in unparsed_templates()  # (this mode: 0.5 data's coverage)
    ledgered = corrected_item(f"Rarity: Magic\nTattered Robe\n{ES_LINE}")  # (the ledger's casing)
    assert ADDED not in ledgered
    engine05.call("equip", slot="Body Armour", raw=ledgered)
    read = engine05.call("stats", fields=fields)
    print("LEDGER", read)
    assert read["StunThreshold"] == pytest.approx(bare["StunThreshold"])
    lines = engine05.call("sourceLines")["lines"]
    mods, rows = recovery.indomitable_will([e["text"] for e in lines], read, lines)
    assert rows and rows[0]["label"] == "Energy Shield to Stun / Ailment Threshold (1.0)*"
    after = engine05.call("setAssumptions", mods=mods, fields=fields)["stats"]
    print("AFTER", after)
    assert after["StunThreshold"] - read["StunThreshold"] == pytest.approx(0.2 * read["EnergyShield"], abs=1.5)
    engine05.call("setAssumptions", mods=[], fields=fields)
    # where the stand-in IS beside the line (the 1.0 overlay's coverage lists the template: corrected_item adds it), PoB
    # reads the 20% itself and indomitable_will gives nothing more (counted once, never twice)
    stand = f"{ADDED}Gain 20% of maximum Energy Shield as additional Stun Threshold"
    engine05.call("equip", slot="Body Armour", raw=f"Rarity: Magic\nTattered Robe\n{ES_LINE}\n{stand}")
    stood = engine05.call("stats", fields=fields)
    lines = engine05.call("sourceLines")["lines"]
    print("STAND-IN", stood, [e for e in lines if "Threshold" in str(e.get("text"))])
    assert stood["StunThreshold"] - bare["StunThreshold"] == pytest.approx(0.2 * stood["EnergyShield"], abs=1.5)
    assert recovery.indomitable_will([e["text"] for e in lines], stood, lines) == ([], [])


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
