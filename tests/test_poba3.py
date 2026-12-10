"""POBA3 (pob-audit): an item's "N% chance to gain Onslaught for N seconds on Hit" no longer switches PoB's
"while you have Onslaught" lines on at 100% (probes POE2T18200-18202: Spark + "50% increased Damage while you have
Onslaught" + the 10% line, 132.7 -> 88.4 DPS, buffOnslaught off); our onslaught_uptime decides the buff instead."""
import re
from pathlib import Path

BRIDGE = Path(__file__).resolve().parent.parent / "engine" / "bridge.lua"


def test_onslaught_hit_flag_drop_installed():
    text = BRIDGE.read_text(encoding="utf-8")
    body = text[text.index("function bridge.installOnslaughtHitFlagDrop()"):]
    body = body[:body.index("\nend\n")]
    assert 'mod.name == "Condition:Onslaught"' in body and "mod.flags == ModFlag.Hit" in body and "not mod[1]" in body
    assert "\tbridge.installOnslaughtHitFlagDrop()" in text  # called with the other item installs


def test_bridge_adds_no_top_level_local():
    # engine/bridge.lua is at Lua's 200-local limit (R10_COMMON): the fix is a bridge.* field
    text = BRIDGE.read_text(encoding="utf-8")
    assert len(re.findall(r"^local\b", text, re.M)) == 190  # (main 519eca693 has 190)


def test_our_uptime_reads_the_line():
    from builder.search.conditions import onslaught_uptime

    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 10, "enemySkillTime": 0.7, "EvadeChance": 100,
             "_main_types": {"Attack"}}
    up = onslaught_uptime(["10% chance to gain Onslaught for 4 seconds on Hit"], stats)
    assert "57%" in up[1]  # 1 - 0.9^(2 hits/s x 4 s): the line counts at its share, not at 100%
