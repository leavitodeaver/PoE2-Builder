"""OLD1 on real PoB (the newest 1.0 overlay): old codes, the Wand at loading, share lines on scaled items, the trap's mark, the
shield of the other weapon set, its lasting skills, the anoints with a shared name, tattooed Runes."""
from __future__ import annotations

import faulthandler
import json
import os
import re
from pathlib import Path

import pytest

from builder.pob import tree10
from builder.preview import traps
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
        traps.install(made)  # (this PoB has no trap base of its own)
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
    folder = tree10.ensure()
    nodes = json.loads((folder / "tree.json").read_text(encoding="utf-8"))["nodes"].values() if folder else []
    live = {n["skill"]: n for n in nodes if n.get("skill")}
    taken = {n["id"]: n["name"] for n in engine.call("allocatedNodes")["nodes"]}
    print("PROBE", name, said.get("oldCode"), len(taken), "passives")
    assert said["oldCode"]["tree"] and re.search(r'<Spec[^>]*treeVersion="1_0"', engine.call("exportXml")["xml"])
    before = {int(i) for i in re.search(r'<Spec[^>]*\snodes="([^"]*)"', xml).group(1).split(",") if i}
    # (joined by the live tree's paths within the build's own points; the ascendancy's aren't in this list)
    assert len(before) - 12 <= len(taken) <= len(before) and len(before & set(taken)) >= 0.7 * len(taken)

    def names(node):
        ways = node.get("options") or []  # (one a class; the live tree's file holds a list)
        return {node.get("name"), *(o.get("name") for o in (ways.values() if isinstance(ways, dict) else ways) if isinstance(o, dict))}
    wrong = {i: (n, names(live[i])) for i, n in taken.items() if i in live and n not in names(live[i]) and "Attribute" not in names(live[i])}
    assert not wrong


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


def test_a_lasting_skill_of_the_second_set_does_nothing_for_the_bow(engine):
    """(U293) a Chronal Sceptre's Transience, in the second set beside a Bow (MISSING13: 69.3 against 66.5 before)."""
    sceptre = item("Chronal Sceptre").replace("Implicits: 0\n", "Implicits: 1\nGrants Skill: Level 18 Transience\n")
    got = {}
    for name, slot in (("alone", None), ("second set", "Weapon 1 Swap")):
        start(engine, "Ranger", BOW, *([(slot, sceptre)] if slot else []), text="Lightning Arrow 20/0 1")
        got[name] = (stat(engine, "Speed"), stat(engine, "TotalDPS"))
        names = [s["name"] for g in engine.call("groups")["groups"] for s in [*(g.get("skills") or []), *(g.get("gems") or [])]]
        assert ("Transience" in names) == bool(slot)
    print("PROBE idle set", got)
    assert got["alone"][0] > 0 and got["second set"] == pytest.approx(got["alone"])


@pytest.mark.parametrize("name,line", [("Devastation", "15% increased Attack Area Damage"), ("Strike True", "+10 to Dexterity")])
def test_an_anoint_with_a_shared_name_grants_the_passive_that_is_priced(engine, name, line):
    """(U278 (5)) two notables of the 1.0 tree have each name."""
    start(engine, "Ranger", ("Amulet", item("Crimson Amulet").replace("Implicits: 0\n", f"Implicits: 1\n{{enchant}}Allocates {name}\n")))
    lines = [e["text"] for e in engine.call("sourceLines")["lines"] if e["source"] == f"passive:{name}"]
    print("PROBE shared name", name, lines)
    assert line in lines and len(lines) == 2


def test_a_tattooed_rune_counts_as_a_socketed_one(engine):
    """(U278 (12)) Stone Rune's both Thresholds, Emergent Possibility's damage per Rune, and the lines that our models read."""
    from builder.ledger.items import tattoo_corrections

    engine.call("newBuild")
    engine.call("setClass", className="Monk", ascendancy="Martial Artist")
    engine.call("setLevel", level=90)
    engine.call("allocate", add=[39552])
    engine.call("addSkillGroup", text="Fireball 20/0 1", main=True, fullDPS=True)
    fields = ["StunThreshold", "AilmentThreshold", "AverageDamage"]

    def tried(slot, rune):
        return engine.call("characterRuneDeltas", cases=[{"slot": slot, "rune": rune}], fields=fields)["results"][0]

    plain = engine.call("stats", fields=fields)
    before = {r: tried(s, r) for s, r in (("Boots Rune #1", "Stone Rune"), ("Gloves Rune #1", "Emergent Possibility"))}
    engine.call("applyPassiveCorrections", nodes=[], runes=tattoo_corrections())
    after = {r: tried(s, r) for s, r in (("Boots Rune #1", "Stone Rune"), ("Gloves Rune #1", "Emergent Possibility"))}
    print("PROBE tattoo", {k: plain.get(k) for k in fields}, before, after)
    assert after["Stone Rune"]["StunThreshold"] >= plain["StunThreshold"] + 80
    assert after["Emergent Possibility"]["AverageDamage"] > plain["AverageDamage"] * 1.005
    engine.call("setCharacterRune", slot="Body Armour Rune #1", rune="Emergent Vigour", fields=[])
    lines = {e["text"] for e in engine.call("sourceLines")["lines"] if e["source"] == "tattoo:Body Armour Rune #1"}
    assert "Strength Requirements of Equipped Armour Items" in lines
