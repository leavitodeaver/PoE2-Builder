"""builder.data.build_lines (NINJA1): a build code's lines and their coverage status, offline (no network, no PoB)."""

from builder.data.build_lines import Index, classify, codes_in, parse
from builder.pob.codes import encode

XML = """<?xml version="1.0" encoding="UTF-8"?>
<PathOfBuilding2>
<Build ascendClassName="Stormweaver" className="Sorceress" level="90" mainSocketGroup="2">
<PlayerStat stat="TotalDPS" value="1234.5"/>
</Build>
<Tree activeSpec="1"><Spec nodes="10,20" treeVersion="0_4">
<Sockets><Socket nodeId="20" itemId="3"/></Sockets></Spec></Tree>
<Items activeItemSet="1">
<Item id="1">
Rarity: RARE
Doom Loop
Sapphire Ring
Item Level: 80
Implicits: 1
{crafted}+10% to Cold Resistance
Charm Effect is increased by 10%
Flask Charges gained 5%
Bonded: 20% increased Projectile Damage
Allocates Big Notable
Grants Skill: Level 20 Zap
Twice Corrupted
<ModRange id="1" range="0.5"/>
</Item>
<Item id="2">
Rarity: RELIC
Megalomaniac
Diamond
Item Level: 80
Implicits: 0
Allocates Small Thing
Allocates 2 Sinister Jewel sockets
Has (1-3) Charm Slots
Allocates Not A Node
</Item>
<Item id="3">
Rarity: MAGIC
Glowing Emerald of Sparks
10% increased Lightning Damage
</Item>
<ItemSet id="1"><Slot name="Ring 1" itemId="1"/><Slot name="Ring 2" itemId="2"/><Slot name="Amulet" itemId="0"/></ItemSet>
</Items>
<Skills><SkillSet id="1">
<Skill enabled="true"><Gem nameSpec="Frostbolt" skillId="FrostboltPlayer" gemId="Metadata/Items/Gems/SkillGemFrostbolt" enabled="true"/></Skill>
<Skill enabled="true"><Gem nameSpec="Spark" skillId="SparkPlayer" gemId="Metadata/Items/Gems/SkillGemSpark" enabled="true"/>
<Gem nameSpec="Zarokh&apos;s Pierce" skillId="SupportPiercePlayer" gemId="Metadata/Items/Gems/SupportGemPierce" enabled="true"/></Skill>
<Skill enabled="false"><Gem nameSpec="Off Skill" skillId="OffPlayer" gemId="x" enabled="true"/></Skill>
</SkillSet></Skills>
</PathOfBuilding2>"""

REPORT = {"records": [
    {"category": "affix", "source": "Suffix ColdRes", "source_kind": "affix", "template": "#% to Cold Resistance",
     "line": "+10% to Cold Resistance", "status": "pob", "reason": "", "mechanic": "defence", "group": "g"},
    {"category": "affix", "source": "Prefix Proj", "source_kind": "affix", "template": "#% increased Projectile Damage",
     "line": "", "status": "none", "reason": "PoB ignores the line", "mechanic": "damage", "group": "g"},
    {"category": "passive", "source": "Big Notable", "source_kind": "notable", "template": "Do a thing",
     "line": "Do a thing", "status": "none", "reason": "PoB ignores the line", "mechanic": "damage",
     "group": "Big Notable", "node_id": 10},
    {"category": "gem-stat", "source": "Zap (ZapPlayer)", "source_kind": "active gem", "template": "zap_stat",
     "line": "zap_stat", "status": "none", "reason": "PoB never reads this stat", "mechanic": "damage",
     "group": "ZapPlayer", "gems": ["Zap"]},
    {"category": "gem-stat", "source": "Spark", "source_kind": "active gem", "template": "spark_stat",
     "line": "spark_stat", "status": "model", "reason": "", "mechanic": "damage", "group": "SparkPlayer",
     "gems": ["Spark"]},
    {"category": "gem-stat", "source": "Off", "source_kind": "active gem", "template": "off_stat",
     "line": "off_stat", "status": "none", "reason": "", "mechanic": "damage", "group": "OffPlayer",
     "gems": ["Off Skill"]},
]}
REPORT["records"] += [
    {"category": "affix", "source": "Exclusive UniqueJewelGrantsVoicesJewelSo", "source_kind": "exclusive",
     "template": "Allocates # Sinister Jewel sockets", "line": "Allocates 2 Sinister Jewel sockets", "status": "pob",
     "reason": "", "mechanic": "behaviour", "group": "g"},
    {"category": "affix", "source": "Exclusive BeltImplicitCharmSlots3", "source_kind": "exclusive",
     "template": "Has # Charm Slot", "line": "Has (1-3) Charm Slot", "status": "pob", "reason": "",
     "mechanic": "behaviour", "group": "g"}]
TREE = {"nodes": [{"id": 10, "name": "Big Notable", "type": "Notable", "stats": ["Do a thing"]},
                  {"id": 20, "name": "Jewel Socket", "type": "Socket", "stats": []},
                  {"id": 30, "name": "Small Thing", "type": "Normal", "stats": ["5% increased Life"]}]}


def test_parse_reads_the_active_set_jewels_and_gems():
    code = encode(XML)
    assert codes_in(f"some text {code} more") == [code]
    b = parse(code, "k1")
    assert (b.class_name, b.ascendancy, b.level, b.main_skill) == ("Sorceress", "Stormweaver", 90, "Spark")
    assert b.stats["TotalDPS"] == 1234.5
    assert b.nodes == [10, 20]
    lines = [(i["name"], i["line"]) for i in b.items]
    # header lines dropped; "Key: value" only, so "Charm Effect ..." / "Flask Charges ..." mod lines stay
    assert ("Doom Loop", "+10% to Cold Resistance") in lines
    assert ("Doom Loop", "Charm Effect is increased by 10%") in lines
    assert ("Doom Loop", "Flask Charges gained 5%") in lines
    assert not any(l in ("Twice Corrupted", "Diamond", "Sapphire Ring") for _, l in lines)
    assert ("Glowing Emerald of Sparks", "10% increased Lightning Damage") in lines  # the jewel in socket 20
    assert {g["name"] for g in b.gems} >= {"Frostbolt", "Spark", "Zarokh's Pierce"}
    assert [g["enabled"] for g in b.gems if g["name"] == "Off Skill"] == [False]


def test_classify_statuses():
    out = classify(parse(XML, "k1"), Index(REPORT, TREE))
    by = {(o["kind"], o["line"]): o for o in out}
    assert by[("item", "+10% to Cold Resistance")]["status"] == "pob"
    bonded = by[("item", "20% increased Projectile Damage")]
    assert (bonded["status"], bonded["bonded"]) == ("none", True)
    assert by[("anoint", "Do a thing")]["status"] == "none"  # "Allocates Big Notable": the notable's own line
    assert by[("anoint", "5% increased Life")]["status"] == "pob"  # a relic unique's "Allocates": not in the gap lists
    assert by[("gem", "zap_stat")]["where"] == "granted"
    assert by[("gem", "spark_stat")]["status"] == "model"
    assert ("gem", "off_stat") not in by  # a disabled group's gem
    assert by[("passive", "Do a thing")]["status"] == "none"
    assert by[("item", "Charm Effect is increased by 10%")]["status"] == "unlisted"  # a rare's line the audit lacks


def test_socket_allocation_and_plural_lines_are_item_lines():
    """(the manager 27 Nov 16:31 / 19:55, COV63 / COV64) "Allocates N Sinister Jewel sockets" is an item line PoB
    counts, not an anointed notable; "Has (1-3) Charm Slots" matches the game's singular "Charm Slot"."""
    out = classify(parse(XML, "k1"), Index(REPORT, TREE))
    by = {(o["kind"], o["line"]): o for o in out}
    assert by[("item", "Allocates 2 Sinister Jewel sockets")]["status"] == "pob"
    assert not any(o["kind"] == "anoint" and "Sinister" in o["source"] for o in out)
    assert by[("item", "Has (1-3) Charm Slots")]["status"] == "pob"
    assert by[("item", "Allocates Not A Node")]["status"] == "unlisted"  # a unique's notable our tree lacks
