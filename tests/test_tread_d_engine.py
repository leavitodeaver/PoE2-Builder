"""TREAD4, real PoB: the bridge's tagged ledger lines (engine/bridge.lua "Tagged ledger lines") give the tag, and a game
line is never read that way."""

from __future__ import annotations


def test_engine_tagged_ledger_lines():
    from builder.pob.engine import PobEngine

    engine = PobEngine()
    try:
        engine.call("newBuild")
        lines = ["LedgerCond:UsingMartialWeapon 15% increased Spell Damage",
                 "LedgerSkillType:RequiresShield 3% increased Damage per 2% Chance to Block Attack Damage",
                 "LedgerSlot:Boots 50% more Armour while you have a Totem",
                 "LedgerEnemyCond:Pinned Hits have 100% chance to ignore Enemy Monster Physical Damage Reduction",
                 "LedgerCond:UsingMartialWeapon 15% increased nonsense words",
                 "15% increased Spell Damage while wielding a Martial Weapon"]
        got = engine.call("parseLines", lines=lines)["results"]
        tags = [[t for p in r.get("parsed") or [] for t in p.get("tags") or []] for r in got]
        assert got[0]["supported"] and "Condition:UsingMartialWeapon" in tags[0]
        assert got[0]["parsed"][0]["name"] == "Damage" and got[0]["parsed"][0]["flags"] == 2  # (Spell)
        assert got[1]["supported"] and "SkillType:10" in tags[1]  # (RequiresShield)
        assert got[2]["supported"] and "Condition:HaveTotem" in tags[2] and any(t.startswith("SlotName") for t in tags[2])
        assert got[3]["supported"] and "ActorCondition:Pinned" in tags[3]
        assert not got[4]["supported"]  # the rest must parse whole
        assert not got[5]["supported"]  # the game's own words: still PoB's gap (the ledger rewrites them)
    finally:
        engine.close()
