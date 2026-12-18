"""The game-file datamining (builder.data.gamefiles, builder.data.liveness). The parser test needs nothing; the
others read the export of the installed game (`python -m builder.data.gamefiles`) and skip without it."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from builder.data import liveness

DATA = Path(__file__).resolve().parents[1] / "data"


def test_the_passive_graph_parser_reads_every_node_and_every_byte():
    header = bytes([3, 0, 10, 1, 12, 24, 24, 72, 72, 72, 24, 72, 144])
    roots = struct.pack("<I", 2) + struct.pack("<II", 100, 0) + struct.pack("<II", 200, 0)
    node = lambda nid, links: struct.pack("<IIII", nid, 0, 0, len(links)) + b"".join(  # noqa: E731
        struct.pack("<Ii", link, 0) for link in links)
    group = struct.pack("<ffIIB", 1.0, 2.0, 0, 0, 0) + struct.pack("<I", 2) + node(300, [100, 400]) + node(400, [])
    graph = header + roots + struct.pack("<I", 1) + group
    assert liveness.graph_nodes(graph) == {100, 200, 300, 400}
    with pytest.raises(ValueError):
        liveness.graph_nodes(graph + b"\0")  # a layout change is loud, never a silent partial read


@pytest.fixture(scope="module")
def live() -> dict:
    exports = sorted(DATA.glob("game-*/tables/SkillGems.json"))
    if not exports:
        pytest.skip("no game-file export; run `python -m builder.data.gamefiles`")
    out = exports[-1].parents[1]
    pob = liveness.engine_pob_dump()  # (REL3) the engine's own dump, as liveness.write reads: never the newest pob-*
    return liveness.analyse(out, pob if (pob / "gems.json").exists() else None)


def _fake_analyse(seen: list):
    def analyse(out, pob):
        seen.append(pob)
        return {"gems": {}, "passives": {"live": 0, "rows": 0}, "uniques": {"live": []}, "mods": {}}
    return analyse


def test_live_json_reads_the_engines_pob_dump_not_the_newest_folder(tmp_path, monkeypatch):
    """(REL3, the manager's ruling 11 Dec 19:52) a newer stray data/pob-* dump must not change the gem statuses."""
    import os
    import time

    import builder.data

    engine = tmp_path / "pob-aaaaaaaaaa"
    stray = tmp_path / "pob-aaaaaaaaaa-d10-zzzz"  # sorts after the engine's by name AND is newer by time
    for folder in (engine, stray):
        folder.mkdir()
        (folder / "gems.json").write_text('{"gems": []}', encoding="utf-8")
    later = time.time() + 60
    os.utime(stray, (later, later))
    os.utime(stray / "gems.json", (later, later))
    out = tmp_path / "game-1"
    out.mkdir()
    monkeypatch.setattr(builder.data, "data_dir", lambda: engine)
    seen: list = []
    monkeypatch.setattr(liveness, "analyse", _fake_analyse(seen))
    liveness.write(out)
    assert seen == [engine]
    assert (out / "live.json").exists()
    liveness.write(out, stray)  # an explicit dump is still honoured
    assert seen == [engine, stray]


def test_live_json_refuses_without_the_engines_dump(tmp_path, monkeypatch):
    import builder.data

    (tmp_path / "pob-other").mkdir()
    (tmp_path / "pob-other" / "gems.json").write_text('{"gems": []}', encoding="utf-8")
    monkeypatch.setattr(builder.data, "data_dir", lambda: tmp_path / "pob-missing")
    monkeypatch.setattr(liveness, "analyse", _fake_analyse([]))
    out = tmp_path / "game-1"
    out.mkdir()
    with pytest.raises(FileNotFoundError):
        liveness.write(out)


def test_meta_gems_from_the_game_files(live):
    """Settles the three the user found missing in game (7 Nov) and the item sources MECH1 relied on."""
    gems = live["gems"]
    for dead in ("Curse on Block", "Cast on Melee Stun", "Cast on Melee Kill", "Cast on Shock"):
        assert gems[dead]["status"] == "deprecated" and gems[dead]["gone"], dead  # the files and a second source agree
    # (FIXUP9: STALE: PoB's 1.0 overlay data carries the gem (data/pob-data-1_0/game-27464856/Data/Gems.lua 6306, so the
    # engine's -d10- dump's gems.json), and liveness's rule makes a gem PoB carries but the files don't reach "unresolved"
    # (kept usable; builder/data/liveness.py 266); PoB's 0.5 dump lacks it: "dead in files")
    import json

    pob = liveness.engine_pob_dump()
    carried = (pob / "gems.json").exists() and any(
        g["name"] == "Cast while Channelling" and not g.get("legacy")
        for g in json.loads((pob / "gems.json").read_text(encoding="utf-8"))["gems"])
    assert gems["Cast while Channelling"]["status"] == ("unresolved" if carried else "dead in files")
    assert any("Svalinn" in s for s in gems["Cast on Block"]["sources"])
    assert any("Mjolner" in s for s in gems["Thundergod's Wrath"]["sources"])
    assert "base item: Dueling Wand" in gems["Spellslinger"]["sources"]
    assert "drops (uncut gem tier 8)" in gems["Blasphemy"]["sources"]
    assert "drops (uncut gem tier 14)" in gems["Cast on Critical"]["sources"]
    assert any(s.startswith("passive: Called Shots") for s in gems["Called Shots"]["sources"])
    metas = {n for n, e in gems.items() if e["meta"] and e["status"].startswith("live")}
    # Animus Splinters (0.5.0 notes: one of the "23 Kalguuran Skills that can be crafted from Remnants"; Expedition core
    # since 0.5.5, "Runes of Aldur Moving to Core") is reached once our export has the Runeshape recipes (Expedition2Recipes:
    # in the export list since 30c6657a, first exported with build 26650308; the table isn't new in the game)
    recipes = any(s.startswith("crafted from Expedition Remnants") for e in gems.values() for s in e["sources"])
    assert ("Animus Splinters" in metas) == recipes
    # (FIXUP9: STALE: the 26 were 0.5's (game-26650308/live.json); the newest export is 1.0's (game-27464856), whose
    # SkillGems has no Mirage Archer and adds Demon Magus, Enduring Legacy, Ezomyte Standard, Keeper of the Flame,
    # Projected Mirage, Summon Squire, Weaver's Trap ... : 32 live metas, each with a firm source (liveness.analyse))
    ten = "Mirage Archer" not in gems
    want = 32 if ten else (26 if recipes else 25)
    assert len(metas) == want and {"Pounce", "Cast on Dodge", "Cast on Minion Death", "Spell Totem"} <= metas
    if ten:
        assert {"Demon Magus", "Keeper of the Flame", "Projected Mirage", "Summon Squire", "Weaver's Trap"} <= metas


def test_liveness_rules_on_the_rest(live):
    gems = live["gems"]
    assert gems["Bow Shot"]["status"] == "live"  # a weapon's basic skill
    assert gems["Coming Soon"]["status"] == "deprecated"  # placeholders
    assert "granted by the skill Shred" in gems["Ice Fragments"]["sources"]
    # No source found in the files, but PoB carries them: kept usable, never removed on the files' word alone
    for kept in ("Explosive Transmutation", "Grenade", "Detonate Living"):
        assert gems[kept]["status"] in ("unresolved", "live"), kept
    # 0.5's Kalguuran gems are crafted from Expedition Remnants (Runeshape recipes), once that table is exported
    if any(s.startswith("crafted from Expedition Remnants") for e in gems.values() for s in e["sources"]):
        assert gems["Leylines"]["status"] == "live"
    else:
        assert gems["Leylines"]["status"] == "unresolved"
    # A unique's text names the active skill, not the gem: "Grants Skill: Compose Requiem" (The Last Lament)
    assert gems["Requiem"]["status"] == "live"
    assert any("The Last Lament" in s for s in gems["Requiem"]["sources"])
    # (GGG6) live = the graph's nodes + the choose-one options the game keeps outside it (1.0: 47 ascendancy choices)
    passives = live["passives"]
    assert passives["graph_nodes"] + passives["options_outside_graph"] == passives["live"] > 4000
    check = live["crosscheck"]
    # every node of this game build's own tree (0.5's PoB dump for a 0.5 export, the 1.0 tree for a 1.0 one:
    # liveness.matching_tree) is in the current graph, or an option with its own PassiveSkills row
    assert check["passive_nodes_in_pob_not_in_graph"] == 0, check["passive_tree"]
    assert check["passive_options_outside_graph"] == passives["options_outside_graph"]
    assert "Svalinn" in live["uniques"]["live"]


def test_a_gem_whose_own_text_ggg_tags_dnt_is_never_live(live):
    """(COV67; GEM64's find, the manager 4 Dec 10:07) Three lineage supports with plain names but placeholder texts
    ("[DNT] Description", "[DNT-UNUSED] Ezomyte Four", ...) were 'live' by IsLineage alone. A [DNT] / [UNUSED] tag in the
    gem's own text marks it as a tagged name does (deprecated, no source). Recheck at the 1.0 patch (11 Dec)."""
    gems = live["gems"]
    tagged = {n for n, e in gems.items() if e.get("dead_text")}
    if "Styrn's Anthem" not in gems:
        pytest.skip("an export without the 0.5 lineage placeholders")
    for name in ("Atziri's Call", "Dreamer's Knell", "Styrn's Anthem"):
        assert name in tagged and gems[name]["status"] == "deprecated" and not gems[name]["sources"], name
        assert any(t.startswith("GemEffects.") for t in gems[name]["dead_text"]), name
    for name in tagged:  # the rule only ever takes sources away from the tagged rows themselves
        assert not any(s.startswith("lineage support") for s in gems[name]["sources"]), name
    # a real lineage support beside them stays live
    assert gems["Styrn's Ferocity"]["status"] == "live" and "Styrn's Ferocity" not in tagged
