"""(R10 ITEMS6, the manager 12 Dec 06:14 / 06:46) Ancestral Arbalest (a new 1.0 unique Piercing Crossbow) in the 1.0 pool
from its live listing; Bonemeld's "Minions Revive (30-50)% slower" through the ledger's ranged stand-in; the Unleash
collision (PoB grants the support gem's id for "Grants Skill: Unleash") re-mapped; the totem Reservation Efficiency line
PoB part-parses given a tagged stand-in. Pure (the real-PoB checks: tests/test_engine_items6.py)."""
from __future__ import annotations

import os

import pytest

from builder.data import GameData


def _with_rules(rules: str, fn):
    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = rules
    try:
        return fn()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


ARBALEST_LINES = [
    "Bolts Pierce 1 additional target",
    "(75-110)% increased Physical Damage",
    "+(30-50) to Spirit",
    "(25-50)% increased Totem Life",
    "Hits with this weapon have (1-2) to (3-4) Added Physical Damage per 10 Spirit",
    "100% increased Reservation Efficiency of Totem Skills",
    "Place up to your Totem Limit when placing a Ballista Totem",
    "Ancestral Bond",
]


def test_ancestral_arbalest_is_in_the_1_0_pool_only():
    ten = _with_rules("1.0", lambda: {u["name"]: u for u in GameData().uniques})
    old = _with_rules("0.5", lambda: {u["name"] for u in GameData().uniques})
    row = ten["Ancestral Arbalest"]
    assert row["base"] == "Piercing Crossbow" and row["type"] == "Crossbow"
    body = row["raw"].splitlines()
    # (ITEMS16: since ITEMS15's e9fb42757 / 265c424e5 the 1.0 implicit "Bolts Pierce 1 additional target", which PoB
    # parses under neither data, carries its ledger stand-in items15-bolts-pierce as a second implicit line)
    assert body[:4] == ["Ancestral Arbalest", "Piercing Crossbow", "LevelReq: 50", "Implicits: 2"]
    assert body[4:] == ARBALEST_LINES[:1] + ["Bolts fired by Crossbow Attacks have 100% chance to Pierce an Enemy"] + (
        ARBALEST_LINES[1:])  # (the listing's lines; the per-Spirit ranges are the item data's, not its roll)
    assert "Ancestral Arbalest" not in old


def test_arbalest_gap_rows_are_the_unread_lines():
    from builder.ledger.coverage import tool_unique_gaps

    gaps = tool_unique_gaps()["Ancestral Arbalest"]
    # (probe POE2T15230) PoB reads these: no gap rows
    assert "Hits with this weapon have (1-2) to (3-4) Added Physical Damage per 10 Spirit" not in gaps
    assert "Ancestral Bond" not in gaps
    # unread: the totem efficiency (the ledger's tagged stand-in), the placement and the base's Pierce
    assert gaps == frozenset({"100% increased Reservation Efficiency of Totem Skills",
                              "Place up to your Totem Limit when placing a Ballista Totem",
                              "Bolts Pierce 1 additional target"})


def test_totem_reservation_efficiency_stand_in():
    from builder.ledger import item_lines, translate

    entry, lines = translate("100% increased Reservation Efficiency of Totem Skills")
    assert entry.id == "items-totem-reservation-efficiency" and entry.on_items
    assert item_lines(lines) == ["LedgerSkillType:SummonsTotem 100% increased Reservation Efficiency of Skills"]


def test_unleash_grant_is_re_mapped_to_the_castable_skill():
    from builder.ledger import wrong
    from builder.ledger.coverage import tool_unique_gaps

    assert wrong("Grants Skill: Level (1-20) Unleash", "Screamcatcher")[1] == \
        "{tags:LedgerSkill_UnleashPlayer}Grants Skill: Level (1-20) Unleash"
    assert wrong("Grants Skill: Level 12 Unleash")[1] == "{tags:LedgerSkill_UnleashPlayer}Grants Skill: Level 12 Unleash"
    assert wrong("Grants Skill: Unleash")[1] == "{tags:LedgerSkill_UnleashPlayer}Grants Skill: Unleash"
    assert "Grants Skill: Level (1-20) Unleash" not in tool_unique_gaps()["Screamcatcher"]


def test_bonemeld_revive_slower_reaches_pob_as_a_ranged_raw_mod():
    # (probe POE2T15230) PoB's itemLib.applyRange rolls "mod:MinionRevivalSpeed INC (-30--50)" to -30 / -40 / -50 at
    # range 0 / 0.5 / 1, and the bridge's parseMod hook reads the rolled "mod:" line: no new reader was needed
    from builder.ledger import item_lines, translate
    from builder.ledger.coverage import tool_unique_gaps

    assert "Minions Revive (30-50)% slower" in tool_unique_gaps()["Bonemeld"]
    entry, lines = translate("Minions Revive (30-50)% slower")
    assert entry.id == "items-minions-revive-slower"
    assert item_lines(lines) == ["mod:MinionRevivalSpeed INC (-30--50)"]


def test_solerai_ignite_faster_on_blinded_stand_in():
    from builder.ledger import item_lines, translate
    from builder.ledger.coverage import tool_unique_gaps

    line = "Ignites you inflict on Blinded targets deal Damage (80-100)% faster"
    assert line in tool_unique_gaps()["Solerai's Radiance"]
    entry, lines = translate(line)
    assert entry.id == "items-ignite-faster-on-blinded"
    assert item_lines(lines) == ["LedgerEnemyCond:Blinded Ignites you inflict deal Damage (80-100)% faster"]


def test_feral_flag_stand_in():
    from builder.ledger import item_lines, translate

    entry, lines = translate("Feral")
    assert entry.id == "items-feral-keystone" and item_lines(lines) == ["LedgerMod:Feral FLAG 1"]
