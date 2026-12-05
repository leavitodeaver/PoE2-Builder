"""SEARCHB20 coverage on real PoB: bridge.weaponWard reads the Warding Rune of Armature on the active weapon, and the
model's Ward BASE reaches PoB's Runic Ward pool (the 2b75b delivered build of test_engine_cost_whatif: Runic Ward 0)."""
from __future__ import annotations

import faulthandler
import json
from pathlib import Path

import pytest

from builder.data import GameData
from builder.pob import codes
from builder.search import models

ET = Path(__file__).resolve().parents[1] / "benchmarks" / "results" / "gate4-20261112-152004.json"
CLUB = ["Rarity: Rare", "Test Club", "Wooden Club", "Item Level: 82", "Quality: 0"]


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_weapon_ward_reads_the_armature_rune_and_its_ward_reaches_the_pool(engine):
    row = json.loads(ET.read_text(encoding="utf-8"))["rows"][0]
    engine.call("loadXml", xml=codes.decode(row["code"]))
    engine.call("equip", slot="Weapon 1", raw="\n".join(CLUB + ["Implicits: 0", "Adds 10 to 20 Physical Damage"]))
    plain = engine.call("weaponWard")
    print("without the rune", plain)
    assert not plain.get("weapons")
    engine.call("equip", slot="Weapon 1", raw="\n".join(
        CLUB + ["Sockets: S", "Rune: Warding Rune of Armature", "Implicits: 0", "Adds 10 to 20 Physical Damage"]))
    read = engine.call("weaponWard")
    print("with the rune", read)
    weapons = read.get("weapons") or []
    assert len(weapons) == 1 and weapons[0]["slot"] == "Weapon 1" and weapons[0]["pct"] == 15
    assert weapons[0]["max"]["Physical"] > 20  # (the base's maximum plus the local 20)
    mods, notes = models.weapon_ward_mods(read)
    before = float(engine.call("stats", fields=["Ward"]).get("Ward") or 0)
    after = float(engine.call("setAssumptions", mods=mods, fields=["Ward"])["stats"].get("Ward") or 0)
    print("Ward", before, "->", after, notes[0]["basis"])
    assert after == pytest.approx(before + mods[0]["value"] * float(read.get("scale") or 1), rel=0.02, abs=1.0)
