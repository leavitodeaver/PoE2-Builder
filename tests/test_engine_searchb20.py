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


def test_rune_line_hooks_run_in_a_real_search(engine):
    """SEARCHB20 batch 3: the Banner regeneration, Heart Ward regeneration and Projectile-hit lines reach their
    Assumptions.models hooks on a real search (Spark Stormweaver, no Banner, no Runic Reprieve): each says why it adds
    nothing here, and the Projectile line counts at the default boss's share."""
    from builder.request.schema import BuildRequest, Choices
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"],
                                        require=Choices(skills=["Mana Tempest"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    gloves = "\n".join(["Rarity: Rare", "Test Gloves", "Stocky Mitts", "Item Level: 82", "Implicits: 0",
                        "Banners also grant 2% of Life Regenerated per second to affected targets",
                        "Enemies you Critically Hit get 100% reduced Life Regeneration Rate for 4 seconds"])
    robe = "\n".join(["Rarity: Rare", "Test Robe", "Hexer's Robe", "Item Level: 82", "Implicits: 0",
                      "1% more Runic Ward Regeneration rate per 2% of maximum Runic Ward lost from Hits Recently, up to "
                      "100% more", "10% reduced Damage taken from Projectile Hits"])
    build.call("equip", slot="Gloves", raw=gloves, fields=[])
    build.call("equip", slot="Body Armour", raw=robe, fields=[])
    search.settle()
    notes = {n["label"]: n for n in search.assumptions.active}
    print("PROBE notes", {k: (v.get("value"), v.get("basis")) for k, v in notes.items()
                          if "Banner" in k or "Heart" in k or "Projectile" in k})
    banner = next(n for k, n in notes.items() if k.startswith("Banners grant 2%"))
    assert "places no Banner" in banner["basis"]
    heart = next(n for k, n in notes.items() if "Warding Rune of Heart" in k)
    assert heart["value"] == "0" and "no Runic Reprieve" in heart["basis"]
    proj = next(n for k, n in notes.items() if "Projectile Hits" in k)
    assert "reduced Damage taken on average" in proj["value"]


def test_grasping_mail_catalyst_scales_its_ring_mod_on_real_pob(engine):
    """SEARCHB20 before / after on a stripped build: a rare Grasping Mail with a ring Mana mod, plain (Quality 20) vs
    Neural Catalyst 20% (defence quality off, the lower reading): maximum Mana +20 of the mod's 100; Armour falls by its
    20% quality."""
    row = json.loads(ET.read_text(encoding="utf-8"))["rows"][0]
    engine.call("loadXml", xml=codes.decode(row["code"]))
    head = ["Rarity: Rare", "Test Mail", "Grasping Mail", "Item Level: 82"]
    tail = ["Implicits: 2", "Can roll Ring Modifiers", "Catalysts can be applied to this item"]
    plain = "\n".join(head + ["Quality: 20"] + tail + ["+100 to maximum Mana"])
    catalysed = "\n".join(head + ["Quality: 0", "Catalyst: Neural", "CatalystQuality: 20"] + tail
                          + ["{tags:mana}+100 to maximum Mana"])
    fields = ["Mana", "Armour"]
    got = engine.call("itemDeltas", cases=[{"slot": "Body Armour", "raw": plain}, {"slot": "Body Armour", "raw": catalysed}],
                      fields=fields)["results"]
    print("PROBE grasping mail plain", got[0], "catalysed", got[1])
    assert 19 <= got[1]["Mana"] - got[0]["Mana"] <= 40  # (+20 base, x the build's increased Mana)
    assert got[1]["Armour"] < got[0]["Armour"]


def test_grasping_mail_keeps_its_defence_quality_with_a_catalyst_on_real_pob(engine):
    """(SEARCHB22; RESEARCH96 R96-2 (c), HIGH: both qualities apply) The trial's item text now keeps "Quality: 20" beside
    the catalyst: PoB must give the catalyst's +20% on the ring Mana mod AND the defence quality's Armour, so the headline
    isn't the old lower reading."""
    row = json.loads(ET.read_text(encoding="utf-8"))["rows"][0]
    engine.call("loadXml", xml=codes.decode(row["code"]))
    head = ["Rarity: Rare", "Test Mail", "Grasping Mail", "Item Level: 82"]
    tail = ["Implicits: 2", "Can roll Ring Modifiers", "Catalysts can be applied to this item"]
    plain = "\n".join(head + ["Quality: 20"] + tail + ["+100 to maximum Mana"])
    both = "\n".join(head + ["Quality: 20", "Catalyst: Neural", "CatalystQuality: 20"] + tail
                     + ["{tags:mana}+100 to maximum Mana"])
    got = engine.call("itemDeltas", cases=[{"slot": "Body Armour", "raw": plain}, {"slot": "Body Armour", "raw": both}],
                      fields=["Mana", "Armour"])["results"]
    print("PROBE grasping mail plain", got[0], "both qualities", got[1])
    assert 19 <= got[1]["Mana"] - got[0]["Mana"] <= 40
    assert got[1]["Armour"] == got[0]["Armour"]
