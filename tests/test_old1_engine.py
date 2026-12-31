"""OLD1 on real PoB (the newest 1.0 overlay): old codes, the Wand at loading, share lines on scaled items, the trap's mark, the
shield of the other weapon set."""
from __future__ import annotations

import faulthandler
import json
import os
import re
from pathlib import Path

import pytest

from builder.search import models

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / "data" / "pob-data-1_0" / "game-27643583"
OLD = ROOT / "benchmarks" / "builds"


@pytest.fixture(scope="module")
def engine():
    if not (OVERLAY / "stubs.tsv").exists():
        pytest.skip("no 1.0 PoB data overlay 27643583")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_TREE")}
    os.environ.pop("POE2_RULES", None)
    os.environ.update({"POE2_TREE": "1.0", "POE2_POB_DATA": "1.0", "POE2_POB_DATA_DIR": str(OVERLAY)})
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        made = PobEngine()
        try:
            yield made
        finally:
            made.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def item(base, *lines):
    return f"Rarity: RARE\nTest\n{base}\nItem Level: 82\nImplicits: 0\n" + "\n".join(lines) + "\n"


def start(engine, cls, *items, text=None):
    engine.call("newBuild")
    engine.call("setLevel", level=92)
    engine.call("setClass", className=cls)
    for slot, raw in items:
        engine.call("equip", slot=slot, raw=raw, fields=[])
    if text:
        engine.call("addSkillGroup", text=text, main=True, fullDPS=True)


def stat(engine, name):
    return engine.call("stats", fields=[name]).get(name)


@pytest.mark.parametrize("name", ["boneshatter_titan", "lightning_arrow_deadeye", "spark_stormweaver", "zombie_infernalist"])
def test_a_build_saved_before_1_0_stands_on_the_live_tree(engine, name):
    """(U278 (2)) its passives hold today's words, and what the live tree no longer has is told."""
    xml = (OLD / f"{name}.xml").read_text(encoding="utf-8")
    said = engine.call("loadXml", xml=xml)
    folder = os.environ.get("POE2_TREE10_DIR")
    nodes = json.loads((Path(folder) / "tree.json").read_text(encoding="utf-8"))["nodes"].values() if folder else []
    live = {n["skill"]: n for n in nodes if n.get("skill")}
    taken = {n["id"]: n["name"] for n in engine.call("allocatedNodes")["nodes"]}
    print("PROBE", name, said.get("oldCode"), len(taken), "passives")
    assert said["oldCode"]["tree"] and re.search(r'<Spec[^>]*treeVersion="1_0"', engine.call("exportXml")["xml"])
    before = {int(i) for i in re.search(r'<Spec[^>]*\snodes="([^"]*)"', xml).group(1).split(",") if i}
    assert len(taken) >= 0.8 * len(before)  # (a few have gone from the tree, the ascendancy's aren't in this list)
    if live:
        wrong = {i: (n, live[i].get("name")) for i, n in taken.items() if i in live and live[i].get("name") != n}
        assert not {i: w for i, w in wrong.items() if w[1] and "Attribute" not in w[1]}, wrong


def test_a_renamed_base_and_an_old_penetration_gem_stay(engine):
    """(U278 (1), (3)) both were dropped without a word."""
    start(engine, "Sorceress", ("Helmet", item("Plumed Cap", "+50 to maximum Life")), text="Fireball 20/0 1\nElemental Penetration 1/0 1")
    xml = engine.call("exportXml")["xml"]
    assert "ElementalPenetration" in xml
    old = xml.replace('treeVersion="1_0"', 'treeVersion="0_5"').replace("SupportGemElementalPenetration", "SupportGemFirePenetration")
    old = re.sub(r"(?m)^(\s*)Plumed Cap(\s*)$", r"\1Armoured Cap\2", old)  # (its name before 1.0)
    assert "Armoured Cap" in old
    said = engine.call("loadXml", xml=old)
    print("PROBE", said.get("oldCode"), said.get("skippedItems"))
    assert not said.get("skippedItems") and said["oldCode"].get("gems")
    gems = [g["name"] for group in engine.call("groups")["groups"] for g in group["gems"]]
    assert "Elemental Penetration" in gems and "Helmet" in engine.call("equipped")["slots"]


BOW = ("Weapon 1", item("Crude Bow", "Adds 40 to 80 Physical Damage"))
WAND = ("Weapon 2", item("Withered Wand", "60% increased Projectile Damage"))
ARCANE_ARCHERY = 55208


@pytest.mark.parametrize("keystone", [True, False])
def test_the_wand_beside_a_bow_survives_loading(engine, keystone):
    """(U276) E3's probe POE2T39314: the keystone there, the off hand empty."""
    start(engine, "Ranger")
    engine.call("setExtraPoints", points=200)
    engine.call("allocate", add=[ARCANE_ARCHERY], fields=[])
    for slot, raw in (BOW, WAND):
        engine.call("equip", slot=slot, raw=raw, fields=[])
    engine.call("addSkillGroup", text="Lightning Arrow 20/0 1", main=True, fullDPS=True)
    dps, xml = stat(engine, "TotalDPS"), engine.call("exportXml")["xml"]
    assert "Weapon 2" in engine.call("equipped")["slots"] and dps > 0
    if not keystone:
        xml = re.sub(rf"\b{ARCANE_ARCHERY},?", "", xml)
    engine.call("loadXml", xml=xml)
    worn, after = engine.call("equipped")["slots"], stat(engine, "TotalDPS")
    print("PROBE wand", keystone, dps, after, sorted(worn))
    assert ("Weapon 2" in worn) == keystone
    assert after == pytest.approx(dps) if keystone else after < dps


@pytest.mark.parametrize("effect", [25, 100])
def test_a_share_line_scales_with_the_items_bonuses(engine, effect):
    """(U277) all of the time on, it is worth what the plain line is worth, on an Amulet with more effect too."""
    got = {}
    for line in ("LedgerShare:RunicWardMissing 16% increased Cast Speed", "16% increased Cast Speed", "+1 to Strength"):
        start(engine, "Sorceress", ("Amulet", item("Crimson Amulet", line)), text="Fireball 20/0 1")
        engine.call("setAssumptions", fields=[], mods=[models.raw_mod("Multiplier:LedgerShareRunicWardMissing", "BASE", 100),
                                                       models.raw_mod("EffectOfBonusesFromAmulet", "INC", effect)])
        got[line[:3]] = stat(engine, "Speed")
    print("PROBE share", effect, got)
    assert got["16%"] > got["+1 "]
    assert got["Led"] == pytest.approx(got["16%"], rel=0.002)


def test_a_trap_is_a_two_handed_weapon(engine):
    """(U278 (4)) it counts lines "with Two Handed Weapons" and none "with One Handed Weapons"."""
    got = {}
    for line in ("", "100% increased Damage with One Handed Weapons", "100% increased Damage with Two Handed Weapons",
                 "100% increased Damage with Melee Weapons"):
        start(engine, "Ranger", ("Weapon 1", item("Spike Trap", "Adds 40 to 80 Physical Damage")))
        group = next(g for g in engine.call("groups")["groups"] if any(s["name"] == "Shrapnel Trap" for s in g.get("skills") or []))
        engine.call("setGroup", index=group["index"], main=True)
        got[line] = engine.call("setConfig", vars={"customMods": line}, fields=["AverageDamage"])["stats"]["AverageDamage"]
    print("PROBE trap", got)
    plain, one, two, melee = got.values()
    assert plain > 0 and one == pytest.approx(plain) and melee == pytest.approx(plain) and two > plain * 1.3


def test_a_shield_skill_is_used_from_the_set_with_the_shield(engine):
    """(U278 (8)) a Buckler in hand, a Tower Shield in the second set: the damage of the second set's shield."""
    mace, tower, buckler = item("Wooden Club", "Adds 50 to 60 Physical Damage"), item("Vaal Tower Shield", "+200 to Armour"), item("Leather Buckler")
    got = {}
    for name, sets in {"tower": (tower, None), "both": (buckler, tower), "buckler": (buckler, None)}.items():
        items = [("Weapon 1", mace), ("Weapon 2", sets[0])]
        items += [("Weapon 1 Swap", mace), ("Weapon 2 Swap", sets[1])] if sets[1] else []
        start(engine, "Warrior", *items, text="Shield Charge 20/0 1")
        got[name] = stat(engine, "TotalDPS") or 0
    print("PROBE shield", got)
    assert got["tower"] > 0 and not got["buckler"]
    assert got["both"] == pytest.approx(got["tower"], rel=0.01)
