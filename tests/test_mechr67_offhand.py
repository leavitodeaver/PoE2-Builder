"""MECHR67 (FRESHFIX1 D114): what a skill needs in the off hand, against the live files (no Path of Building)."""
import re
from pathlib import Path

import pytest

from builder.search import offhand

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data" / "pob-data-1_0"


def test_the_shield_kinds():
    for name in ("Shield Wall", "Shield Charge", "Resonating Shield", "Fortifying Cry", "Raise Shield"):
        assert offhand.off_hand_ok(name, "Shield") and offhand.off_hand_ok(name, "Shield", {"targe"})
        assert not offhand.off_hand_ok(name, "Shield", {"buckler"}) and not offhand.off_hand_ok(name, "Focus")
        assert not offhand.off_hand_ok(name, None)
    assert offhand.off_hand_ok("Duplicity", "Dagger") and offhand.off_hand_ok("Duplicity", "Shield", {"buckler"})
    assert offhand.off_hand_ok("Duplicity", "Shield", {"targe"}) and not offhand.off_hand_ok("Duplicity", "Shield")
    assert not offhand.off_hand_ok("Duplicity", "Focus") and not offhand.off_hand_ok("Duplicity", None)
    assert offhand.off_hand_ok("Fireball", None)


def test_the_engine_refuses_by_the_same_list():
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    block = text[text.index("bridge.OFF_HAND_KINDS = {"):]
    block = block[:block.index("}\n")]
    assert set(re.findall(r'^\t\["([^"]+)"\] = function', block, re.M)) == set(offhand.OFF_HAND_KINDS.values())


@pytest.mark.skipif(not (BASE / "current.txt").exists(), reason="no 1.0 export here")
def test_every_live_requirement_naming_an_off_hand_is_read_by_someone():
    """The class test: a new or reworded off-hand requirement in the live Gems.lua fails here, by name."""
    text = (BASE / (BASE / "current.txt").read_text(encoding="utf-8").strip() / "Data" / "Gems.lua").read_text(encoding="utf-8")
    live = {}
    for block in re.findall(r'^\t\["[^"]+"\] = \{(.*?)^\t\}', text, re.S | re.M):
        need = re.search(r'weaponRequirements = "([^"]*)"', block)
        if need and re.search(r"Shield|Dual|&|Buckler|Targe|Focus|Off.?hand|Quiver", need.group(1), re.I):
            live[re.search(r'name = "([^"]*)"', block).group(1)] = need.group(1)
    assert live, "no requirement was read: the file's form changed"
    ours = {name: need for name, need in live.items() if need not in offhand.READ_ELSEWHERE}
    assert ours == offhand.OFF_HAND_KINDS
