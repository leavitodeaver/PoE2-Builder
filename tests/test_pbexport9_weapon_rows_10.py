"""PBEXPORT9 (ITEMS26's find, an UNDERCOUNT): PoB's base export wrote Runeforged Sturdy Crossbow's Lightning twice
("LightningMax = 230, LightningMax = 67": Lua keeps 67, so 25-67 where the game's row is 25-297). The regen now
makes PoB's script write one sum per type (regen_pob_data.fix_bases_damage_sum); the live overlay's row is put right
at load (engine/data10_patch.lua WEAPON_ROWS_10, only while the row is still the wrong one). The sweep of every 1.0
weapon row (scratch/pbexport9/base_sweep.py) found this row alone."""
from __future__ import annotations

import json
import math
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "pbexport"))
VENDOR_BASES = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Export" / "Scripts" / "bases.lua"


def test_the_regen_fix_writes_one_sum_per_type(tmp_path):
    import regen_pob_data

    if not VENDOR_BASES.exists():
        pytest.skip("no vendor PoB")
    src = tmp_path / "src"
    (src / "Export" / "Scripts").mkdir(parents=True)
    shutil.copy(VENDOR_BASES, src / "Export" / "Scripts" / "bases.lua")
    assert regen_pob_data.fix_bases_damage_sum(src) == "fixed"
    assert regen_pob_data.fix_bases_damage_sum(src) == "already"
    text = (src / "Export" / "Scripts" / "bases.lua").read_text(encoding="utf-8")
    assert "if addedMax[type] ~= 0 then" not in text and "+ addedMax[type]" in text
    crlf = VENDOR_BASES.read_bytes().count(b"\r\n") > 0
    assert ((src / "Export" / "Scripts" / "bases.lua").read_bytes().count(b"\r\n") > 0) == crlf  # (endings kept)
    (src / "Export" / "Scripts" / "bases.lua").write_text("something else", encoding="utf-8")
    assert regen_pob_data.fix_bases_damage_sum(src) == "NOT FOUND"


def _overlay_bases() -> Path | None:
    current = ROOT / "data" / "pob-data-1_0" / "current.txt"
    if not current.exists():
        return None
    path = ROOT / "data" / "pob-data-1_0" / current.read_text().strip() / "Data" / "Bases"
    return path if path.exists() else None


def test_no_unreviewed_duplicate_weapon_key_in_the_live_overlay():
    """A tripwire: a new overlay's weapon row with a key written twice is either in WEAPON_ROWS_10 or the regen fix
    wasn't applied (fix_bases_damage_sum printed NOT FOUND)."""
    bases = _overlay_bases()
    if bases is None:
        pytest.skip("no live 1.0 overlay")
    patch = (ROOT / "engine" / "data10_patch.lua").read_text(encoding="utf-8")
    known = set(re.findall(r'\["([^"]+)"\] = \{ file = "\w+", wrong =', patch))
    dupes = []
    for f in sorted(bases.glob("*.lua")):
        for m in re.finditer(r'itemBases\["([^"]+)"\] = \{(.*?)\n\}', f.read_text(encoding="utf-8"), re.S):
            w = re.search(r"\n\tweapon = \{ (.*?) \},", m.group(2))
            keys = re.findall(r"(\w+) = ", w.group(1)) if w else []
            if len(keys) != len(set(keys)):
                dupes.append(m.group(1))
    assert set(dupes) <= known, f"unreviewed duplicated weapon keys: {sorted(set(dupes) - known)}"


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob import data10
    from builder.pob.engine import PobEngine

    if not data10.active():
        pytest.skip("no live 1.0 overlay")
    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_pob_hits_with_the_crossbows_game_row(engine):
    raw = "Rarity: Rare\nTest Crossbow\nRuneforged Sturdy Crossbow\nItem Level: 82\nImplicits: 0"
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=raw, fields=[])
    engine.call("addSkillGroup", text="Rapid Shot 20/0 1", main=True)
    got = engine.call("stats", fields=["MainHand.LightningHitAverage"])
    print("PROBE", got)
    # ITEMS26's POE2T31669 on this build: 21.75 with PoB's 25-67 row, 75.75 with the game's 25-297 (the averages'
    # 46 -> 161, x3.5); POE2T29541 here: 75.75 from the plain overlay row, fixed at load
    assert float(got.get("MainHand.LightningHitAverage") or 0) == pytest.approx(75.75, rel=0.02)


def test_pob_05_data_hits_with_the_crossbows_game_row():
    """(the manager 17 Dec 12:09 (b)) PoB's OWN 0.5 data has the same fault (26-67 where the game's 0.5 row is 26-301):
    with the overlay off, bridge.installWeaponRows05 puts it right (POE2T29543: 76.75; main 1b61e680c, POE2T29544:
    21.75)."""
    import faulthandler

    from builder.pob.engine import PobEngine

    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("POE2_RULES", "0.5")
        mp.setenv("POE2_POB_DATA", "off")
        enabled = faulthandler.is_enabled()
        faulthandler.disable()
        try:
            engine = PobEngine()
            engine.call("newBuild")
            engine.call("setLevel", level=90)
            engine.call("equip", slot="Weapon 1", raw="Rarity: Rare\nTest Crossbow\nRuneforged Sturdy Crossbow\n"
                                                      "Item Level: 82\nImplicits: 0", fields=[])
            engine.call("addSkillGroup", text="Rapid Shot 20/0 1", main=True)
            got = engine.call("stats", fields=["MainHand.LightningHitAverage"])
        finally:
            if enabled:
                faulthandler.enable()
    assert float(got.get("MainHand.LightningHitAverage") or 0) == pytest.approx(76.75, rel=0.02)


def test_the_05_fix_is_guarded_on_the_wrong_values():
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    block = text.split("bridge.WEAPON_ROWS_05 = {")[1].split("\n}")[0]
    assert "wrong = { LightningMin = 26, LightningMax = 67 }" in block
    assert "right = { LightningMin = 26, LightningMax = 301 }" in block
    assert "bridge.installWeaponRows05()" in text
