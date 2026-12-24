"""What the current game can still reach, from the exported game files (builder.data.gamefiles).

The files keep removed content, so nothing counts as live just for being there. The rules, each with the files it
reads (also written into live.json so a result can cite them):

PASSIVES  live if the passive's PassiveSkillGraphId is a node of the current tree graph
          (Metadata/PassiveSkillGraph.psg, parsed here; PassiveSkills.PassiveSkillGraphId).
GEMS      live if any of these reaches it (SkillGems, named by BaseItemTypes.Name):
          - drops: the gem has an uncut-gem tier (the schema's SkillGems.CraftingLevel > 0; it matches poe2db's
            "Uncut ... Gem Tier N" for every gem checked, while the schema's Tier column is 0 for all);
          - a support the game offers: a SupportGems row whose second, unnamed column is above 0 (50 for 620
            supports, 0 for 17; read as the weight it is offered at: an inference, labelled), or IsLineage;
          - a base item: ItemInherentSkills lists it on a base type (Dueling Wand: Spellslinger);
          - a weapon's or a shapeshift form's basic skill: CharacterMeleeSkills, CharacterShapeShiftBasicSkills;
          - a passive: PassiveSkills.GrantedSkill on a node in the current graph (ascendancy notables);
          - a modifier that can roll: ModGrantedSkills, the mod being rollable (MODS below);
          - a unique: ModGrantedSkills on a unique mod (Mods.GenerationType 3). Which unique carries a unique mod is
            server-side, not in the client files, so this needs a unique in the collection (UNIQUES below) whose
            text grants the skill, by the gem's name or its active skill's displayed name (The Last Lament's
            "Grants Skill: Compose Requiem" is the gem Requiem); the unique texts come from PoB's export (the only
            part not from the game files);
          - crafted: an Expedition Runeshape recipe (Expedition2Recipes.Reward, 0.5's Kalguuran skills and supports
            "crafted from Remnants", poe2db's version history; read from the next export on, COVC3 12 Nov 2026).
          Names tagged [DNT] / [UNUSED] (GGG's "do not translate" and unused markers), gems whose own text is so
          tagged (a GemEffects / GrantedEffects text field, e.g. SupportText "[DNT] Description": the lineage
          placeholders Atziri's Call, Dreamer's Knell, Styrn's Anthem and the supports Fusillade, Nadir, Greatwood II
          in 26650308) and placeholder gems (base ids ...GemUnknownN, named "Coming Soon") are never live. The files also hold content not released yet, so a
          gem live only by the support weight is "live (inferred)", and the cross-check lists those PoB lacks.
          - another live skill: GemEffects.AdditionalGrantedEffects (Shred grants Ice Fragments).
          Nothing is removed on the files' word alone (a rule that misses a source would drop a real skill). A gem none
          of these reach is "deprecated" only when a second current source agrees (GONE: poe2db's patch notes, the
          user's in-game check, poe2db's From card with trade listings; a GONE gem live only by the support weight is
          deprecated too) or GGG marks it ([DNT], placeholders); "unresolved", and kept usable, when PoB's export
          carries it (a source these rules don't read yet: 0.5's league content, uniques PoB's text names differently);
          "dead in files" otherwise (in no current source we use, so nothing to remove).
UNIQUES   live if in the unique collection layout (UniqueStashLayout -> Words.Text).
MODS      rollable if Mods.GenerationType is prefix (1) or suffix (2) or any SpawnWeight_Values entry is above 0;
          essence-only if EssenceMods points at it; unique (3) mods are counted apart (carrier server-side).
"""

from __future__ import annotations

import json
import re
import struct
import unicodedata
from pathlib import Path

RULES = __doc__.split("reads (also written into live.json so a result can cite them):", 1)[1].strip()
DEAD_TAG = re.compile(r"\[(DNT|UNUSED)[^\]]*\]", re.I)
PLACEHOLDER = re.compile(r"GemUnknown\d+$")
INFERRED = "support the game offers"
# Gone by a second current source, besides the game files (the rule for calling anything deprecated)
GONE = {
    "Curse on Block": "poe2db: no tier, no source; the user found it in no item in game (7 Nov 2026)",
    "Cast on Melee Stun": "poe2db: no tier, no source (legacy page, fixed level 8)",
    "Cast on Melee Kill": "poe2db: no tier, no source (legacy page, fixed level 8)",
    "Cast on Shock": "poe2db, version 0.3.0: merged into Cast on Elemental Ailment",
    "Cast on Freeze": "poe2db, version 0.3.0: merged into Cast on Elemental Ailment",
    "Cast on Ignite": "poe2db, version 0.3.0: merged into Cast on Elemental Ailment",
    # (FIXUP5, the manager 16 Dec 15:58; an OVERCOUNT: the overlay stubs these and the support weight made them "live
    # (inferred)", so the search offered them) No cutting tier / source in the 1.0 files (27404403: CraftingLevel 0,
    # CraftingTypes [], Tier 0, not lineage, no item / passive / quest / recipe source; RESEARCH108), and two current
    # sources agree, 16 Dec 2026: poe2db's page has no "From" card and no Tier (Ancestral Call II, the control, shows
    # "From: Uncut Support Gem (Level 5)", Tier 5), and trade (Conquerors of Wraeclast, any status, by type) lists 0
    # (Ancestral Call II: 238). RECHECK when listings appear.
    "Ahuana's Aid": ("poe2db 16 Dec 2026: no From card, no Tier; trade 16 Dec 2026: 0 listings (Ancestral Call II 238); "
                     "recheck if listings appear"),
    "Frenzied Slicing": ("poe2db 16 Dec 2026: no From card, no Tier; trade 16 Dec 2026: 0 listings (Ancestral Call II "
                         "238); recheck if listings appear"),
    "Mana Burst": ("poe2db 16 Dec 2026: no From card, no Tier; trade 16 Dec 2026: 0 listings (Ancestral Call II 238); "
                   "recheck if listings appear"),
}
UNIQUE_MOD, PREFIX, SUFFIX = 3, 1, 2

# poe2db's Meta gem tag page (https://poe2db.tw/us/Meta, 39 entries, read 7 Nov 2026), for the cross-check only
POE2DB_META = [
    "Blasphemy", "Cast on Dodge", "Pounce", "Ferocious Roar", "Cast on Minion Death", "Spellslinger", "Animus Splinters",
    "Mirage Archer", "Spell Totem", "Feral Invocation", "Reaper's Invocation", "Ancestral Warrior Totem", "Mortar Cannon",
    "Hand of Chayula", "Cast on Melee Kill", "Cast on Block", "Demon Magus", "Cast on Shock", "Cast on Freeze",
    "Cast on Ignite", "Cast on Elemental Ailment", "Cast on Death", "Cast on Critical", "Cast when Stunned",
    "Cast when Damage Taken", "Barrier Invocation", "Cast while Channelling", "Cast on Melee Stun", "Summon Companion",
    "Hydra Familiar", "Elemental Invocation", "Curse on Block", "Hollow Form", "Mirage Deadeye", "Called Shots",
    "Cast on Charm Use", "Thundergod's Wrath", "Fire Spell on Hit", "Spirit Vessel",
]


def plain(text: str) -> str:
    """Accents dropped, for matching names across sources (Mjölner, Mjolner)."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def graph_nodes(psg: bytes) -> set[int]:
    """Node ids of a PoE2 passive graph (.psg): a short header, root nodes (u32 id, u32 0), then groups of
    (f32 x, f32 y, u32, u32, u8, u32 count, count x (u32 id, u32 radius, u32 position, u32 links, links x (u32 id,
    i32 curvature))). Read to the last byte, or it raises."""
    for start in range(1, 64):
        roots = struct.unpack_from("<I", psg, start)[0]
        if 0 < roots < 64 and all(struct.unpack_from("<I", psg, start + 8 + 8 * i)[0] == 0 for i in range(roots)):
            break
    else:
        raise ValueError("no root list in the passive graph")
    pos = start + 4 + 8 * roots
    nodes = {struct.unpack_from("<I", psg, start + 4 + 8 * i)[0] for i in range(roots)}
    groups = struct.unpack_from("<I", psg, pos)[0]
    pos += 4
    for _ in range(groups):
        pos += 17
        count = struct.unpack_from("<I", psg, pos)[0]
        pos += 4
        for _ in range(count):
            node, _radius, _position, links = struct.unpack_from("<IIII", psg, pos)
            nodes.add(node)
            pos += 16 + 8 * links
    if pos != len(psg):
        raise ValueError(f"passive graph layout changed: read {pos} of {len(psg)} bytes")
    return nodes


class Tables:
    def __init__(self, out: Path):
        self.dir = out / "tables"
        self._cache: dict[str, list[dict]] = {}

    def __getitem__(self, name: str) -> list[dict]:
        if name not in self._cache:
            self._cache[name] = json.loads((self.dir / f"{name}.json").read_text(encoding="utf-8"))
        return self._cache[name]

    def optional(self, name: str) -> list[dict]:
        """A table added to gamefiles.TABLES after the last export: [] until the next export writes it."""
        return self[name] if (self.dir / f"{name}.json").exists() else []


def as_list(value) -> list:
    return value if isinstance(value, list) else [] if value is None else [value]


def analyse(out: Path, pob: Path | None = None) -> dict:
    t = Tables(out)
    base, gems, mods = t["BaseItemTypes"], t["SkillGems"], t["Mods"]
    meta_type = next(r["_index"] for r in t["ActiveSkillType"] if r["Id"] == "Meta")

    nodes = graph_nodes((out / "files" / "Metadata" / "PassiveSkillGraph.psg").read_bytes())
    passives = t["PassiveSkills"]
    tree_path, tree_ids, options = matching_tree(pob, nodes, {p["PassiveSkillGraphId"] for p in passives})
    live_passive = {p["_index"]: p["PassiveSkillGraphId"] in nodes or p["PassiveSkillGraphId"] in options
                    for p in passives}

    words = t["Words"]
    uniques = sorted({words[r["WordsKey"]]["Text"] for r in t["UniqueStashLayout"]})
    live_uniques = {plain(n) for n in uniques}

    essence_mods = {m for r in t["EssenceMods"] for k, v in r.items() if k != "_index" and isinstance(v, int)
                    and k.lower().endswith("mod") for m in [v]}

    def mod_kind(m: dict) -> str:
        if m["GenerationType"] == UNIQUE_MOD:
            return "unique"
        if m["GenerationType"] in (PREFIX, SUFFIX) or any(w > 0 for w in as_list(m.get("SpawnWeight_Values"))):
            return "rollable"
        return "essence" if m["_index"] in essence_mods else "other"

    # Unique texts (PoB's export): which skills each unique grants
    unique_grants: dict[str, list[str]] = {}
    if pob is not None and (pob / "uniques.json").exists():
        for u in unique_texts(pob):
            if plain(u["name"]) not in live_uniques:
                continue
            for skill in re.findall(r"Grants Skill: (?:Level \S+ )?([^\n{]+)", u.get("raw", "")):
                unique_grants.setdefault(plain(skill.strip()), []).append(u["name"])

    inherent: dict[int, list[str]] = {}
    for r in t["ItemInherentSkills"]:
        for g in as_list(r["SkillsGranted"]):
            inherent.setdefault(g, []).append(base[r["BaseItemType"]]["Name"])
    basic: dict[int, str] = {}
    for r in t["CharacterMeleeSkills"]:
        for g in as_list(r["SkillGems"]):
            basic[g] = "weapon basic skill"
    for r in t["CharacterShapeShiftBasicSkills"]:
        for g in as_list(r["Skill"]):
            basic[g] = "shapeshift basic skill"
    crafted: dict[int, list[str]] = {}  # base item -> Expedition Runeshape recipe ids rewarding it
    for r in t.optional("Expedition2Recipes"):
        if r.get("Reward") is not None:
            crafted.setdefault(r["Reward"], []).append(r["Id"])
    by_mod: dict[int, list[dict]] = {}
    for r in t["ModGrantedSkills"]:
        by_mod.setdefault(r["Skill"], []).append(mods[r["Mod"]])
    effect_gem = {}
    for g in gems:
        for e in as_list(g["GemEffects"]):
            effect_gem.setdefault(t["GemEffects"][e]["GrantedEffect"], g["_index"])
    granted_by: dict[int, list[str]] = {}
    for g in gems:
        for e in as_list(g["GemEffects"]):
            for extra in as_list(t["GemEffects"][e].get("AdditionalGrantedEffects")):
                if extra in effect_gem and effect_gem[extra] != g["_index"]:
                    granted_by.setdefault(effect_gem[extra], []).append(base[g["BaseItemType"]]["Name"])
    by_passive: dict[int, list[dict]] = {}
    for p in passives:
        if p.get("GrantedSkill") is not None:
            by_passive.setdefault(p["GrantedSkill"], []).append(p)

    offered_support = {r["SkillGem"]: r for r in t["SupportGems"]}
    effects, granted, active = t["GemEffects"], t["GrantedEffects"], t["ActiveSkills"]
    out_gems: dict[str, dict] = {}
    for g in gems:
        name = base[g["BaseItemType"]]["Name"]
        if not name:
            continue
        entry = out_gems.setdefault(name, {"sources": [], "meta": False, "support": False, "ids": []})
        entry["ids"].append(base[g["BaseItemType"]]["Id"].rsplit("/", 1)[-1])
        for e in as_list(g["GemEffects"]):
            effect = granted[effects[e]["GrantedEffect"]]
            entry["support"] |= bool(effect["IsSupport"])
            if effect.get("ActiveSkill") is not None and meta_type in as_list(active[effect["ActiveSkill"]]["ActiveSkillTypes"]):
                entry["meta"] = True
        sources = entry["sources"]
        tagged = dead_text(g, effects, granted)  # (COV67: this row's sources are skipped, as a tagged name's are)
        if tagged:
            entry.setdefault("dead_text", {}).update(tagged)
        if DEAD_TAG.search(name) or PLACEHOLDER.search(entry["ids"][-1]) or tagged:
            continue
        if (g.get("CraftingLevel") or 0) > 0:
            sources.append(f"drops (uncut gem tier {g['CraftingLevel']})")
        support = offered_support.get(g["_index"])
        if support is not None and support["IsLineage"]:
            sources.append("lineage support (drops)")
        elif support is not None and (support.get("_unnamed1") or 0) > 0:
            sources.append(f"support the game offers (weight {support['_unnamed1']})")
        if g["_index"] in basic:
            sources.append(basic[g["_index"]])
        for item in inherent.get(g["_index"], []):
            sources.append(f"base item: {item}")
        for recipe in crafted.get(g["BaseItemType"], []):
            sources.append(f"crafted from Expedition Remnants (Runeshape recipe {recipe})")
        for other in granted_by.get(g["_index"], []):
            sources.append(f"granted by the skill {other}")
        for p in by_passive.get(g["_index"], []):
            if live_passive[p["_index"]]:
                sources.append(f"passive: {p['Name']} ({p['Id']})")
        for m in by_mod.get(g["_index"], []):
            kind = mod_kind(m)
            if kind == "unique":
                shown = {plain(active[granted[effects[e]["GrantedEffect"]]["ActiveSkill"]]["DisplayedName"] or "")
                         for e in as_list(g["GemEffects"])
                         if granted[effects[e]["GrantedEffect"]].get("ActiveSkill") is not None}
                carriers = [u for n in {plain(name)} | shown for u in unique_grants.get(n, [])]
                if carriers:
                    sources.append(f"unique: {', '.join(sorted(set(carriers)))} (mod {m['Id']})")
            elif kind in ("rollable", "essence"):
                sources.append(f"{kind} mod {m['Id']}")
    pob_carries: set[str] = set()  # any gem in PoB's export, socketable or granted (legacy ones aside)
    if pob is not None and (pob / "gems.json").exists():
        pob_carries = {plain(g["name"]) for g in json.loads((pob / "gems.json").read_text(encoding="utf-8"))["gems"]
                       if not g.get("legacy")}
    for name, entry in out_gems.items():
        entry["sources"] = list(dict.fromkeys(entry["sources"]))
        firm = [x for x in entry["sources"] if not x.startswith(INFERRED)]
        marked = bool(DEAD_TAG.search(name)) or bool(PLACEHOLDER.search(entry["ids"][-1])) or bool(entry.get("dead_text"))
        # (FIXUP5) a GONE gem with only the support-weight inference is deprecated: the weight can't tell a live support
        # from a removed one (context.py's AUDIT30 note); a FIRM source still wins
        entry["status"] = ("live" if firm else "deprecated" if name in GONE else "live (inferred)" if entry["sources"]
                           else "deprecated" if marked else "unresolved" if plain(name) in pob_carries else "dead in files")
        if name in GONE and not firm:
            entry["gone"] = GONE[name]

    kinds: dict[str, int] = {}
    for m in mods:
        kinds[mod_kind(m)] = kinds.get(mod_kind(m), 0) + 1
    dead_named = sorted({p["Name"] for p in passives if not live_passive[p["_index"]] and (p["IsNotable"] or p["IsKeystone"])
                         and p["Name"] and p.get("AtlasSubTree") is None})
    result = {
        "rules": RULES,
        "passives": {"graph_nodes": len(nodes), "rows": len(passives), "live": sum(live_passive.values()),
                     "options_outside_graph": len(options),
                     "tree": f"{tree_path.parent.name}/{tree_path.name}" if tree_path else None,
                     "dead_notables_and_keystones": dead_named},
        "gems": out_gems,
        "uniques": {"live": uniques},
        "mods": kinds,
    }
    if pob is not None:
        result["crosscheck"] = crosscheck(result, pob, nodes, tree_ids if tree_path else None, options)
    return result


def unique_texts(pob: Path) -> list[dict]:
    """(FIXUP5, the manager 16 Dec 16:34; a LABEL gap) The unique texts the engine itself reads: GameData(pob).uniques
    (PoB's export with the 1.0 lines builder.data applies under the 1.0 rules, plus the tool's own uniques), so a 1.0
    "Grants Skill:" line PoB's text lacks counts (Icetomb's Arctic Tomb, Obern's Bastion's Bastion of Light: their
    unique mods UniqueArcticTombSkill1 / UniqueGrantsBastionOfLight1 are in ModGrantedSkills and both uniques in
    UniqueStashLayout, but PoB's dump has no grant line, so both read "dead in files"). PoB's raw export when GameData
    can't read the folder."""
    try:
        from builder.data import GameData

        return [{"name": u["name"], "raw": u.get("raw") or ""} for u in GameData(pob).uniques]
    except Exception:  # (a dump GameData can't read: the export as it is, the old reading)
        return json.loads((pob / "uniques.json").read_text(encoding="utf-8"))["uniques"]


def dead_text(gem: dict, effects: list[dict], granted: list[dict]) -> dict[str, str]:
    """(COV67; GEM64's find, the manager 4 Dec 10:07) The gem's own texts that carry GGG's [DNT] / [UNUSED] tag: its
    SkillGems row's, its GemEffects rows' and their GrantedEffects rows' string fields, as {"Table.Field": text}. In game
    26650308 six gems are tagged this way though their names are plain (all six by GemEffects.SupportText): the lineage
    placeholders Atziri's Call ("[DNT-UNUSED] Supports [Spell|Spells] ..."), Dreamer's Knell ("[DNT-UNUSED] Ezomyte
    Four") and Styrn's Anthem ("[DNT] Description"), and the weight-only supports Fusillade, Nadir ("[DNT-UNUSED] ...")
    and Greatwood II ("[DNT] ..."). Second sources (checked 4 Dec 2026): poe2db shows Fusillade's and Nadir's pages with
    the same [DNT-UNUSED] text and no uncut tier or drop source, and has no Atziri's Call page (404); GEM64 found no drop
    source on poe2db for the three lineage ones; the patch notes: 0.4.0 "Disabled the Greatwood II support", no hit for
    the other five (no hit is not absence); none of the six is in PoB's gem export. Recheck at the 1.0 patch (11 Dec)."""
    out: dict[str, str] = {}
    rows = [("SkillGems", gem)]
    for e in as_list(gem.get("GemEffects")):
        rows.append(("GemEffects", effects[e]))
        rows.append(("GrantedEffects", granted[effects[e]["GrantedEffect"]]))
    for table, row in rows:
        for key, value in row.items():
            if isinstance(value, str) and DEAD_TAG.search(value):
                out[f"{table}.{key}"] = value
    return out


def tree_files(pob: Path | None) -> list[Path]:
    """(GGG6) The passive trees a game build may have: PoB's dump (pob/tree.json, 0.5's tree) and GGG's 1.0 export as
    builder/data/tree10.py converts it (data/tree-1_0-<commit>/tree.json), each when present. (PATCH101) After a patch, before
    GGG's next export, the 1.0 tree in use is the interim one (tools/tree_from_client.py): its dump sits in PoB's own dump
    folder (tree-1_0-<stamp>.json, builder.data dump-tree10). Without it a build that dropped a passive (1.0.1: Shaper of
    Winter) was checked against GGG's older tree and counted that passive as missing from the game."""
    from builder.data import DATA_ROOT
    from builder.data.tree10 import SOURCE_COMMIT

    files = [pob / "tree.json"] if pob is not None else []
    files.append(DATA_ROOT / f"tree-1_0-{SOURCE_COMMIT[:7]}" / "tree.json")
    files += sorted(pob.glob("tree-1_0-*.json")) if pob is not None else []
    return [f for f in files if f.is_file()]


def matching_tree(pob: Path | None, nodes: set[int], rows: set[int]) -> tuple[Path | None, set[int], set[int]]:
    """(GGG6; REL3's / TRAIN176E's test_gamefiles failure, the manager 12 Dec 06:08 item 2) (tree file, its node ids,
    its choose-one options the game keeps outside its graph) for the tree that fits this game build's passive graph
    best (the fewest nodes the graph lacks): 0.5's tree for a 0.5 export, the 1.0 tree for a 1.0 one. Before, the
    crosscheck always read PoB's 0.5 dump, so on the 1.0 game it counted 128 "missing" nodes (113 main-tree nodes 1.0
    removed, 15 choose-one options), and every passive was live only if it sat in the graph. An option counts as in the
    game when the tree marks it isMultipleChoiceOption and the game has its PassiveSkills row: the 1.0 game
    (game-27312575 .. 27335028) keeps 47 of the 1.0 tree's 50 options (Bannerlord's Standards, Brew Concoction's,
    Implanted Gems', Lucid Dreaming's ...; every one an ascendancy choice) outside PassiveSkillGraph.psg, each with its
    own row (checked: scratch/ggg6/tree47b.py, all 47; 0.5's game keeps all 15 of 0.5's tree's options in its graph:
    scratch/ggg6/tree_vs_graph.py, 0 outside). (None, set(), set()) with no tree file."""
    best = None
    for path in tree_files(pob):
        listed = [n for n in json.loads(path.read_text(encoding="utf-8"))["nodes"] if "id" in n]
        options = {n["id"] for n in listed if n.get("isMultipleChoiceOption") and n["id"] not in nodes and n["id"] in rows}
        missing = sum(1 for n in listed if n["id"] not in nodes and n["id"] not in options)
        if best is None or missing < best[0]:
            best = (missing, path, {n["id"] for n in listed}, options)
    return (best[1], best[2], best[3]) if best else (None, set(), set())


def crosscheck(result: dict, pob: Path, nodes: set[int], tree_ids: set[int] | None = None,
               options: set[int] = frozenset()) -> dict:
    """Against PoB's export and poe2db's Meta list: what the files mark live that the others lack, and the reverse."""
    gems = result["gems"]
    live = {plain(n) for n, e in gems.items() if e["status"].startswith("live")}
    dead = {plain(n) for n, e in gems.items() if e["status"] == "deprecated"}
    pob_gems = json.loads((pob / "gems.json").read_text(encoding="utf-8"))["gems"]
    pob_names = {plain(g["name"]) for g in pob_gems}
    pob_offered = {plain(g["name"]) for g in pob_gems if not (g.get("fromItem") or g.get("fromTree") or g.get("legacy"))}
    pob_uniques = {plain(u["name"]) for u in json.loads((pob / "uniques.json").read_text(encoding="utf-8"))["uniques"]}
    live_uniques = {plain(n) for n in result["uniques"]["live"]}
    # (GGG6) the tree of this game build (matching_tree), its options outside the graph counted as in the game
    pob_nodes = (tree_ids if tree_ids is not None else
                 {n["id"] for n in json.loads((pob / "tree.json").read_text(encoding="utf-8"))["nodes"] if "id" in n})
    in_game = nodes | set(options)
    meta_live = sorted(n for n, e in gems.items() if e["meta"] and e["status"].startswith("live"))
    return {
        "gems_live_not_in_pob": sorted(live - pob_names),
        "gems_in_pob_marked_dead": sorted(pob_names & dead),
        "gems_pob_offers_as_socketable_marked_dead": sorted(pob_offered & dead),
        "gems_unresolved": sorted(n for n, e in gems.items() if e["status"] == "unresolved"),
        "gems_inferred_not_in_pob": sorted(n for n, e in gems.items() if e["status"] == "live (inferred)"
                                           and plain(n) not in pob_names),
        "uniques_live_not_in_pob": sorted(live_uniques - pob_uniques),
        "uniques_in_pob_not_live": sorted(pob_uniques - live_uniques),
        "passive_tree": result["passives"].get("tree"),
        "passive_nodes_in_pob_not_in_graph": len(pob_nodes - in_game),
        "passive_options_outside_graph": len(set(options) & pob_nodes),
        "passive_nodes_in_graph_not_in_pob": len(nodes - pob_nodes),
        "meta_live": {n: gems[n]["sources"] for n in meta_live},
        "meta_poe2db_marked_dead": sorted(n for n in POE2DB_META if plain(n) in dead),
        "meta_poe2db_not_in_files": sorted(n for n in POE2DB_META if plain(n) not in live | dead),
    }


def engine_pob_dump() -> Path:
    """The PoB dump the engine itself reads: builder.data.data_dir() (data/pob-<pin commit>, plus the 1.0 overlay's
    dump suffix only while its APPROVED gate is on). (REL3, the manager's ruling 11 Dec 19:52) The gem statuses read
    PoB's export ("unresolved" when PoB carries a gem the files mark dead), so they must read the SAME dump as the
    engine: the newest data/pob-* folder by time was any lane's d10 dump (11 Dec 13:25: one switched 101 gems from
    "dead in files" to "unresolved" and 1 to "live")."""
    from builder.data import data_dir

    return data_dir()


def write(out: Path, pob: Path | None = None) -> dict:
    """live.json for the export in `out`, cross-checked against `pob` (default: the engine's own dump; never the newest
    data/pob-* folder). A missing dump is an error, not a silent switch of gem statuses."""
    pob = pob if pob is not None else engine_pob_dump()
    if not (pob / "gems.json").exists():
        raise FileNotFoundError(f"no gems.json in {pob} (the engine's PoB dump): run `python -m builder.data` first, "
                                f"or pass the dump to use")
    result = analyse(out, pob)
    (out / "live.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    gems = result["gems"]
    return {"passives_live": result["passives"]["live"], "passive_rows": result["passives"]["rows"],
            "gems_live": sum(e["status"] == "live" for e in gems.values()), "gems": len(gems),
            "gems_live_inferred": sum(e["status"] == "live (inferred)" for e in gems.values()),
            "gems_unresolved": sum(e["status"] == "unresolved" for e in gems.values()),
            "metas_live": sum(e["meta"] and e["status"].startswith("live") for e in gems.values()),
            "uniques_live": len(result["uniques"]["live"]), "mods": result["mods"]}
