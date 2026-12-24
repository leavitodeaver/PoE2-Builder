"""Every thing a player can meet, down to each stat, straight from the game files (INVENTORY1). No row is dropped.

    python tools/inventory/things.py <staging-game folder> <snapshot folder> <PoB dump folder> <out dir> [part ...]

Parts: gems monsters mods items passives world keywords (all by default, two side by side). Each writes
things_<part>.tsv with the columns of COLS. `obtain` is yes / no / unknown with its reason; a thing that can't be
obtained now is still listed. Lines are the game's own English text for the stat's value (its highest roll).
"""
from __future__ import annotations

import json
import re
import struct
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from builder.data.liveness import graph_nodes  # noqa: E402
from builder.engine2 import statdesc  # noqa: E402

COLS = ["kind", "id", "name", "part", "stat", "value", "line", "obtain", "why"]
EQUIP = {"Body Armour", "Helmet", "Gloves", "Boots", "TowerShield", "Buckler", "Focus", "Targe", "CrestShield",
         "One Hand Mace", "Two Hand Mace", "Warstaff", "Crossbow", "Two Hand Sword", "Spear", "Bow", "Talisman",
         "One Hand Sword", "Ring", "Amulet", "Dagger", "TrapTool", "Belt", "One Hand Axe", "Two Hand Axe", "Flail",
         "Wand", "Staff", "Sceptre", "Claw", "Quiver", "Jewel", "UtilityFlask", "ManaFlask", "LifeFlask", "FishingRod",
         "HiddenItem", "Shield", "SoulCore"}
MAPPING = {"Map", "TowerAugmentation", "MapFragment", "Breachstone", "PinnacleKeyStackable", "VaultKey", "Relic",
           "MiscMapItem", "SanctumSpecialRelic", "ItemisedSanctum", "UltimatumKey", "Omen"}
# Mods.Domain -> what carries it. The league names of the domains no 1.0.1 item or area uses are PoE1's.
POE1 = {13: "Leaguestone", 18: "Delve", 19: "Synthesis", 20: "Synthesis", 21: "Synthesis", 22: "Cluster jewel",
        23: "Heist contract", 24: "Heist equipment", 25: "Heist trinket", 27: "Veiled", 33: "Sentinel",
        34: "Memory line", 38: "Reliquary key", 39: "Incursion limb", 10: "Master-crafted"}
DNT = re.compile(r"\bDNT\b|\[UNUSED|DNT-UNUSED", re.I)


class Tables:
    def __init__(self, game: Path, snap: Path):
        self.dirs, self.kept = (game / "tables", snap / "tables"), {}

    def __getitem__(self, name: str) -> list[dict]:
        if name not in self.kept:
            path = next((d / f"{name}.json" for d in self.dirs if (d / f"{name}.json").exists()), None)
            self.kept[name] = json.loads(path.read_text(encoding="utf-8")) if path else []
        return self.kept[name]


class Text:
    """stat ids with values -> the game's English lines."""

    def __init__(self, game: Path, files: list[str]):
        d = game / "files/data/statdescriptions"
        self.index = statdesc.load(str(d), tuple(f for f in files if (d / f).exists()))

    def lines(self, values: dict[str, float]) -> dict[str, str]:
        out: dict[str, str] = {}
        for stat in values:
            if stat in out:
                continue
            for desc in self.index.get(stat, []):
                try:
                    line = statdesc.render_desc(desc, values)
                except (IndexError, ValueError, ZeroDivisionError):
                    line = None
                if line:
                    for s in desc.stats:
                        if s in values:
                            out.setdefault(s, line)
                    break
        return out


def clean(x) -> str:
    return re.sub(r"[\t\r\n]+", " | ", str(x if x is not None else "")).strip()


class Out:
    def __init__(self, path: Path):
        self.f = open(path, "w", encoding="utf-8", newline="\n")
        self.f.write("\t".join(COLS) + "\n")
        self.n = 0

    def add(self, *row) -> None:
        self.f.write("\t".join(clean(x) for x in row) + "\n")
        self.n += 1


def num(v: float) -> str:
    return f"{v:g}"


def psg(path: Path) -> set[int]:
    try:
        return graph_nodes(path.read_bytes())
    except (ValueError, struct.error, FileNotFoundError):
        return set()


GEM_TEXT = ["skill_stat_descriptions.csd", "gem_stat_descriptions.csd", "active_skill_gem_stat_descriptions.csd",
            "meta_gem_stat_descriptions.csd", "monster_stat_descriptions.csd", "stat_descriptions.csd"]


def stat_sets(t: Tables) -> dict[int, dict[str, tuple[float, str]]]:
    """stat set -> {stat: (its value at gem level 20, or the highest level below it that has one; where it stands)}"""
    stats = t["Stats"]
    out: dict[int, dict] = defaultdict(dict)
    best: dict[int, tuple[int, dict]] = {}
    for r in t["GrantedEffectStatSetsPerLevel"]:
        k, lvl = r["StatSet"], r["GemLevel"]
        if k is None or lvl > 20 and k in best:
            continue
        if k not in best or lvl > best[k][0]:
            best[k] = (lvl, r)
    for i, s in enumerate(t["GrantedEffectStatSets"]):
        row = out[i]
        for a in s["ImplicitStats"]:
            row[stats[a]["Id"]] = (1, "always")
        for a, v in zip(s["ConstantStats"], s["ConstantStatsValues"]):
            row[stats[a]["Id"]] = (v, "constant")
        lvl, r = best.get(i, (0, None))
        if r:
            for a, v in zip(r["FloatStats"], r["BaseResolvedValues"] or r["FloatStatsValues"]):
                row[stats[a]["Id"]] = (v, f"level {lvl}")
            for a, v in zip(r["AdditionalStats"], r["AdditionalStatsValues"]):
                row[stats[a]["Id"]] = (v, f"level {lvl}")
            for a in r["AdditionalFlags"] or []:
                row.setdefault(stats[a]["Id"], (1, f"level {lvl}"))
    t.kept.pop("GrantedEffectStatSetsPerLevel", None)
    return out


def skill_rows(out: Out, t: Tables, text: Text, sets: dict, kind: str, ge: int, sid: str, name: str, ok: str, why: str,
               seen: set, tag: str = "") -> None:
    if (kind, sid, ge) in seen:
        return
    seen.add((kind, sid, ge))
    g = t["GrantedEffects"][ge]
    for n, s in enumerate([g["StatSet"], *g["AdditionalStatSets"]]):
        if s is None:
            continue
        values = {k: v for k, (v, _) in sets[s].items()}
        lines = text.lines(values)
        label = f"{g['Id']}:{t['GrantedEffectStatSets'][s]['Id']}{tag}"
        if not values:
            out.add(kind, sid, name, label, "", "", "(no stats: only its cost, time and description)", ok, why)
        for k, (v, where) in sets[s].items():
            out.add(kind, sid, name, label, k, num(v) + " " + where, lines.get(k, ""), ok, why)


def part_gems(t: Tables, game: Path, dump: Path, out: Out) -> None:
    stats, effects, bases = t["Stats"], t["GrantedEffects"], t["BaseItemTypes"]
    live = json.loads((game / "live.json").read_text(encoding="utf-8"))["gems"]
    text, sets, seen = Text(game, GEM_TEXT), stat_sets(t), set()
    lineage = {s["SkillGem"] for s in t["SupportGems"] if s["IsLineage"]}
    spirit = {r["GrantedEffect"] for r in t["GrantedEffectsPerLevel"] if r["Reservation"]}
    level = {r["GrantedEffect"]: r for r in t["GrantedEffectsPerLevel"] if r["Level"] <= 20}
    t.kept.pop("GrantedEffectsPerLevel", None)
    quality = defaultdict(list)
    for q in t["GrantedEffectQualityStats"]:
        quality[q["GrantedEffect"]].append(q)
    for n, gem in enumerate(t["SkillGems"]):
        base = bases[gem["BaseItemType"]]
        name = base["Name"]
        info = live.get(name) or {}
        status, src = info.get("status", "not in live.json"), "; ".join(info.get("sources", []))[:160]
        ok = "yes" if status.startswith("live") else "no" if status in ("deprecated", "dead in files") or DNT.search(name) \
            else "unknown"
        why = f"live.json: {status}" + (f" ({src})" if src else "")
        fx = [t["GemEffects"][e] for e in gem["GemEffects"]]
        main = [e["GrantedEffect"] for e in fx if e["GrantedEffect"] is not None]
        kind = ("lineage support" if n in lineage else "support gem") if gem["GemType"] == 1 else \
            "meta gem" if gem["GemType"] == 2 else "spirit gem" if spirit & set(main) else \
            "item or passive skill" if src and not re.search(r"drops|crafted|weapon basic|shapeshift", src) else "active skill"
        for e in fx:
            for ge in [e["GrantedEffect"], *e["AdditionalGrantedEffects"]]:
                if ge is None:
                    continue
                skill_rows(out, t, text, sets, kind, ge, base["Id"], name, ok, why, seen)
                r = level.get(ge)
                if r:
                    for key in ("CostAmounts", "Cooldown", "StoredUses", "Reservation", "AttackSpeedMultiplier", "AttackTime",
                                "CostMultiplier", "ReservationMultiplier"):
                        v = r[key][0] if isinstance(r[key], list) and r[key] else r[key]
                        if v and not (key.endswith("Multiplier") and v in (100, 0) and key != "AttackSpeedMultiplier"):
                            out.add(kind, base["Id"], name, effects[ge]["Id"] + ":gem", "gem:" + key, v, "", ok, why)
                if effects[ge]["CastTime"]:
                    out.add(kind, base["Id"], name, effects[ge]["Id"] + ":gem", "gem:CastTime", effects[ge]["CastTime"], "", ok, why)
                for q in quality.get(ge, []):
                    for ids, vals, k2 in ((q["Stats"], q["StatsValuesPermille"], "quality"),
                                          (q["AltStats"], q["AltStatValuesPermille"], "alternate quality")):
                        vs = {stats[a]["Id"]: v * 20 / 1000 for a, v in zip(ids, vals)}
                        ls = text.lines({k: (round(v) or v) for k, v in vs.items()})
                        for k, v in vs.items():
                            out.add(k2, base["Id"], name, effects[ge]["Id"], k, num(v) + " at 20%", ls.get(k, ""), ok, why)
    # skills a passive, a buff or a mod grants without a gem of their own
    named = {(k, g) for k, _, g in seen}
    have = {g for _, g in named}
    grants = defaultdict(list)
    for p in t["PassiveSkills"]:
        if p.get("GrantedSkill") is not None:
            grants[p["GrantedSkill"]].append("passive " + (p["Name"] or p["Id"]))
    for g, who in grants.items():
        ids = [e["GrantedEffect"] for e in (t["GemEffects"][x] for x in t["SkillGems"][g]["GemEffects"])] \
            if g < len(t["SkillGems"]) else []
        for ge in ids:
            if ge is not None and ge not in have:
                skill_rows(out, t, text, sets, "item or passive skill", ge, effects[ge]["Id"], effects[ge]["Id"], "unknown",
                           "granted by " + "; ".join(who)[:120], seen)
    # every other player skill in the files (its id names a player), so that none goes unseen
    have = {g for _, _, g in seen}
    for ge, g in enumerate(effects):
        if ge not in have and re.search(r"Player(?:$|[A-Z0-9_])", g["Id"]) and not re.match(r"(?:GS|Minion|EAS|MPS|EG)", g["Id"]):
            skill_rows(out, t, text, sets, "player skill without a gem", ge, g["Id"], g["Id"],
                       "no" if DNT.search(g["Id"]) else "unknown",
                       "a player skill in GrantedEffects that no gem row names (triggered part, twin or leftover)", seen)


def part_monsters(t: Tables, game: Path, dump: Path, out: Out) -> None:
    """The skills of the monsters a player can own (PoB's minion, spectre and beast lists name them) and of the bosses."""
    text, sets, seen = Text(game, ["monster_stat_descriptions.csd", *GEM_TEXT]), stat_sets(t), set()
    dumped = {s["id"]: s["name"] for s in json.loads((dump / "coverage.json").read_text(encoding="utf-8"))["skills"]}
    index = {g["Id"]: i for i, g in enumerate(t["GrantedEffects"])}
    gemmed = {e["GrantedEffect"] for e in t["GemEffects"]} | {a for e in t["GemEffects"] for a in e["AdditionalGrantedEffects"]}
    owners = defaultdict(list)
    for m in t["MonsterVarieties"]:
        for g in m["GrantedEffects"]:
            owners[g].append(m["Id"].rsplit("/", 1)[-1])
    for sid, name in dumped.items():
        ge = index.get(sid)
        if ge is None:
            out.add("minion skill", sid, name, "", "", "", "(in PoB's data, not in the game's)", "unknown", "no GrantedEffects row")
        elif ge not in gemmed:
            skill_rows(out, t, text, sets, "minion skill", ge, sid, name, "yes",
                       "PoB lists it for a minion, spectre or triggered part; used by " + ", ".join(owners.get(ge, ["?"])[:2]), seen)
    bosses = re.compile(r"Boss|Pinnacle|Arbiter|Xesht|Kulemak|Olroth|Atziri|KingInTheMist|Uber|Simulacrum|Zarokh|Trialmaster")
    done = {g for _, _, g in seen}
    for m in t["MonsterVarieties"]:
        if m["Name"] and bosses.search(m["Id"]) and "Playtest" not in m["Id"]:
            for ge in m["GrantedEffects"]:
                if ge not in done:
                    done.add(ge)
                    skill_rows(out, t, text, sets, "boss skill", ge, t["GrantedEffects"][ge]["Id"], m["Name"], "yes",
                               "on " + m["Id"].rsplit("/", 1)[-1], seen)


def mod_kind(m: dict) -> tuple[str, str, str]:
    """(kind, obtain, why) of one Mods row."""
    d, g, mid = m["Domain"], m["GenerationType"], m["Id"]
    weight = any(v > 0 for v in m["SpawnWeight_Values"])
    if DNT.search(mid):
        return "item modifier", "no", "marked DNT / UNUSED by the game"
    if d in POE1:
        return f"PoE1 modifier ({POE1[d]})", "no", f"domain {d}: a Path of Exile 1 league's; no 1.0.1 base in this domain is on sale or drops (INFERRED from BaseItemTypes)"
    if d == 1 or d == 28 or d == 30:
        if g == 3:
            return "unique or implicit modifier", "unknown", "GenerationType unique: its carrier isn't in the client files"
        kind = {5: "corruption modifier"}.get(g, "desecrated modifier" if d == 28 else "influence modifier" if d == 30 else "item modifier")
        if mid.startswith("GenesisTree"):
            kind = "Genesis Tree modifier"
        if re.search(r"^(?:Map|InstilledMap)", mid):
            kind = "map modifier"
        return kind, "yes" if weight else "unknown", "it has a spawn weight" if weight else "no spawn weight: an Essence, Alloy, rune, vendor or craft may still give it"
    table = {2: "flask or charm modifier", 3: "monster modifier", 4: "chest modifier", 5: "strongbox modifier", 6: "map modifier",
             8: "relic modifier (Sekhemas)", 11: "jewel modifier", 12: "atlas modifier", 15: "map fragment modifier",
             16: "other modifier", 29: "other modifier", 31: "expedition modifier", 36: "tablet modifier",
             37: "Trial of Chaos modifier", 40: "coin modifier (Prospero)"}
    kind = table.get(d, f"other modifier (domain {d})")
    return kind, "yes" if weight else "unknown", "it has a spawn weight" if weight else "no spawn weight in the files"


def mod_stats(m: dict, stats: list) -> dict[str, tuple[float, float]]:
    out = {}
    for i in range(1, 9):
        s = m.get(f"Stat{i}")
        if s is not None:
            lo, hi = m.get(f"Stat{i}Value") or (0, 0)
            out[stats[s]["Id"]] = (lo, hi)
    return out


MOD_TEXT = ["stat_descriptions.csd", "advanced_mod_stat_descriptions.csd", "map_stat_descriptions.csd", "endgame_map_stat_descriptions.csd",
            "tablet_stat_descriptions.csd", "monster_stat_descriptions.csd", "sanctum_relic_stat_descriptions.csd",
            "expedition_relic_stat_descriptions.csd", "chest_stat_descriptions.csd", "atlas_stat_descriptions.csd",
            "utility_flask_buff_stat_descriptions.csd", "passive_skill_stat_descriptions.csd", "gem_stat_descriptions.csd",
            "skill_stat_descriptions.csd"]


def part_mods(t: Tables, game: Path, dump: Path, out: Out) -> None:
    stats, text = t["Stats"], Text(game, MOD_TEXT)
    essence, implicit = set(), defaultdict(list)
    for e in t["EssenceMods"]:
        essence |= {x for x in (e["Mod"], *e["OutcomeMods"]) if x is not None}
    for b in t["BaseItemTypes"]:
        for i in b["Implicit_Mods"]:
            implicit[i].append(b["Name"])
    skills = {x["Mod"]: x["Skill"] for x in t["ModGrantedSkills"]}
    for i, m in enumerate(t["Mods"]):
        kind, ok, why = mod_kind(m)
        if i in essence:
            kind, ok, why = "essence modifier", "yes", "EssenceMods names it"
        elif i in implicit:
            kind, ok, why = "base implicit modifier", "yes" if kind != "map fragment modifier" else ok, "implicit of " + ", ".join(implicit[i][:3])
        values = mod_stats(m, stats)
        lines = text.lines({k: (hi or lo) for k, (lo, hi) in values.items()})
        name = m["Name"] or m["Id"]
        if not values and i not in skills:
            out.add(kind, m["Id"], name, "", "", "", "(no stats of its own)", ok, why)
        for k, (lo, hi) in values.items():
            out.add(kind, m["Id"], name, "", k, num(lo) if lo == hi else f"{num(lo)} to {num(hi)}", lines.get(k, ""), ok, why)
        if i in skills:
            g = t["SkillGems"][skills[i]] if skills[i] < len(t["SkillGems"]) else None
            nm = t["BaseItemTypes"][g["BaseItemType"]]["Name"] if g else "?"
            out.add(kind, m["Id"], name, "grants", "grants_skill", nm, f"Grants Skill: {nm}", ok, why)


def part_items(t: Tables, game: Path, dump: Path, out: Out) -> None:
    stats, text, bases, classes = t["Stats"], Text(game, MOD_TEXT), t["BaseItemTypes"], t["ItemClasses"]
    inherent = {r["BaseItemType"]: r["SkillsGranted"] for r in t["ItemInherentSkills"]}
    props = {}
    for table, keys in (("ArmourTypes", ("Armour", "Evasion", "EnergyShield", "IncreasedMovementSpeed", "Ward")),
                        ("WeaponTypes", ("DamageMin", "DamageMax", "CritChance", "Speed", "RangeMax", "ReloadTime")),
                        ("ShieldTypes", ("Block",)), ("Flasks", ("LifePerUse", "ManaPerUse", "RecoveryTime", "UtilityBuff"))):
        for r in t[table]:
            props.setdefault(r["BaseItemType"], []).extend((k, r[k]) for k in keys if r[k])
    for i, b in enumerate(bases):
        cls = classes[b["ItemClass"]]["Id"]
        if cls not in EQUIP and cls not in MAPPING:
            continue
        kind = "map item" if cls in MAPPING else "socketable" if cls == "SoulCore" else "flask or charm base" if "Flask" in cls else "base item"
        dead = DNT.search(b["Name"]) or not b["Name"] or "INCOMPLETE" in b["Name"]
        ok, why = ("no", "no name, or marked unused by the game") if dead else ("yes", f"BaseItemTypes, class {cls}, drop level {b['DropLevel']}")
        if kind == "socketable":
            continue  # their lines come from SoulCoreStats below
        rows = 0
        for k, v in props.get(i, []):
            out.add(kind, b["Id"], b["Name"], cls, "base:" + k, v, "", ok, why)
            rows += 1
        for im in b["Implicit_Mods"]:
            m = t["Mods"][im]
            values = mod_stats(m, stats)
            lines = text.lines({k: (hi or lo) for k, (lo, hi) in values.items()})
            for k, (lo, hi) in values.items():
                out.add(kind + " implicit", b["Id"], b["Name"], m["Id"], k, f"{num(lo)} to {num(hi)}", lines.get(k, ""), ok, why)
                rows += 1
        for g in inherent.get(i, []):
            nm = bases[t["SkillGems"][g]["BaseItemType"]]["Name"]
            out.add(kind + " implicit", b["Id"], b["Name"], "grants", "grants_skill", nm, f"Grants Skill: {nm}", ok, why)
            rows += 1
        if not rows:
            out.add(kind, b["Id"], b["Name"], cls, "", "", "(no numbers or implicit of its own)", ok, why)
    cats = t["SoulCoreStatCategories"]
    for r in t["SoulCoreStats"]:
        core = t["SoulCores"][r["SoulCore"]]
        b = bases[core["BaseItemType"]]
        what = t["SoulCoreTypes"][core["Type"]]["Id"] if core["Type"] is not None else "Rune"
        ok = "no" if DNT.search(b["Name"]) or not b["Name"] else "yes"
        for ids, vals, tag in ((r["Stats"], r["StatsValues"], ""), (r["BondedStats"], r["BondedStatsValues"], " bonded")):
            values = {stats[a]["Id"]: v for a, v in zip(ids, vals)}
            lines = text.lines(values)
            for k, v in values.items():
                out.add(f"socketable ({what})", b["Id"], b["Name"], cats[r["StatCategory"]]["Id"] + tag, k, num(v), lines.get(k, ""),
                        ok, "SoulCoreStats")
    have = {t["SoulCores"][r["SoulCore"]]["BaseItemType"] for r in t["SoulCoreStats"]}
    for core in t["SoulCores"]:
        if core["BaseItemType"] not in have:
            b = bases[core["BaseItemType"]]
            out.add("socketable (Rune)", b["Id"], b["Name"], "", "", "", clean(core["Description"]) or "(no stats in SoulCoreStats)",
                    "no" if DNT.search(b["Name"]) else "unknown", "SoulCores without SoulCoreStats")
    # uniques: the client files name them, their lines come from PoB's list and ours (server-side: a claim to check)
    names = json.loads((game / "live.json").read_text(encoding="utf-8"))["uniques"]["live"]
    lines = defaultdict(list)
    for u in json.loads((dump / "coverage.json").read_text(encoding="utf-8"))["uniques"]:
        lines[u["unique"]].append((u["line"], "PoB's list"))
    for u in json.loads((dump / "gaps.json").read_text(encoding="utf-8"))["uniques"]:
        lines[u["unique"]].append((u["line"], "PoB's list, a line it ignores"))
    for u in json.loads((ROOT / "builder/data/tool_uniques.json").read_text(encoding="utf-8"))["uniques"]:
        body = u["raw"].splitlines()[2:]
        lines[u["name"]] += [(x, "our own list (tool_uniques.json)") for x in body if x and not re.match(r"(?:Implicits|LevelReq|Variant|Selected|Quality|Source|League)\b", x)]
    new = json.loads((ROOT / "builder/preview/uniques.json").read_text(encoding="utf-8"))
    for u in new["uniques"]:
        body = u["raw"].splitlines()[2:]
        lines[u["name"]] += [(x, "our own list (preview/uniques.json)") for x in body if x and not re.match(r"(?:Implicits|LevelReq|Variant|Selected|Quality|Source|League)\b", x)]
    for n in sorted(set(names) | set(lines)):
        ok = "yes" if n in names else "unknown"
        why = "live.json: in the unique collection layout" if n in names else "not in the collection layout (PoB or our list has it)"
        for x, src in dict.fromkeys(lines.get(n, [])):
            x = re.sub(r"\{[^}]*\}", "", x).strip()
            if x:
                out.add("unique", n, n, src, "", "", x, ok, why)
        if n not in lines:
            out.add("unique", n, n, "no lines known", "", "", "(its lines are in no list we hold)", ok, why)


def part_passives(t: Tables, game: Path, dump: Path, out: Out) -> None:
    stats = t["Stats"]
    text = Text(game, ["passive_skill_stat_descriptions.csd", "stat_descriptions.csd", "passive_skill_aura_stat_descriptions.csd",
                       "atlas_stat_descriptions.csd", "map_stat_descriptions.csd", "endgame_map_stat_descriptions.csd",
                       "passive_skill_variant_stat_descriptions.csd", "gem_stat_descriptions.csd", "skill_stat_descriptions.csd"])
    live = graph_nodes((game / "files/Metadata/PassiveSkillGraph.psg").read_bytes())
    snap = t.dirs[1].parent / "files/metadata/atlasskillgraphs"
    atlas = psg(snap / "atlasskillgraph.psg")
    asc = t["Ascendancy"]
    options = {o["Override"] for o in t["ClassPassiveSkillOverrides"]}
    for i, p in enumerate(t["PassiveSkills"]):
        node = p["PassiveSkillGraphId"]
        a = asc[p["Ascendancy"]] if p["Ascendancy"] is not None else None
        if p["SkillType"] == 0:
            kind = "keystone" if p["IsKeystone"] else "ascendancy passive" if a else "notable" if p["IsNotable"] else \
                "jewel socket" if p["IsJewelSocket"] else "small passive"
            if p["IsMultipleChoiceOption"]:
                kind = "passive choice"
            ok, why = ("yes", "a node of PassiveSkillGraph.psg") if node in live else \
                ("yes", "a class's own version of a node (ClassPassiveSkillOverrides)") if i in options else \
                ("unknown", "an option outside the graph") if p["IsMultipleChoiceOption"] or p["IsAnointmentOnly"] else \
                ("no", "its node isn't in the current tree graph")
        else:
            kind = "atlas passive" if p["SkillType"] == 1 else "Genesis Tree or other passive"
            ok, why = ("yes", "a node of the atlas graph") if node in atlas else ("unknown", "not in the atlas graph read here")
        if DNT.search(p["Name"] or ""):
            ok, why = "no", "marked DNT by the game"
        ids = p["Stats"] or []
        values = {stats[s]["Id"]: p.get(f"Stat{n}Value") or 0 for n, s in enumerate(ids, 1)}
        lines = text.lines({k: v or 1 for k, v in values.items()})
        name, part = p["Name"] or p["Id"], (a["Id"] if a else "")
        for k, v in values.items():
            out.add(kind, p["Id"], name, part, k, num(v), lines.get(k, ""), ok, why)
        if p.get("GrantedSkill") is not None and p["GrantedSkill"] < len(t["SkillGems"]):
            nm = t["BaseItemTypes"][t["SkillGems"][p["GrantedSkill"]]["BaseItemType"]]["Name"]
            out.add(kind, p["Id"], name, part, "grants_skill", nm, f"Grants Skill: {nm}", ok, why)
        elif not values:
            out.add(kind, p["Id"], name, part, "", "", "(no stats)", ok, why)
    for table in ("AlternatePassiveSkills", "AlternatePassiveAdditions"):
        for p in t[table]:
            v = t["AlternateTreeVersions"][p["AlternateTreeVersion"]] if p["AlternateTreeVersion"] is not None else {}
            who = v.get("ConquerorType") or v.get("Id") or "?"
            ok = "yes" if who in ("Kalguur", "Kalguuran", "Abyss", "Abyssal") else "unknown"
            values = {stats[s]["Id"]: (p.get(f"Stat{n}") or [0, 0])[-1] for n, s in enumerate(p["Stats"], 1)}
            lines = text.lines({k: x or 1 for k, x in values.items()})
            for k, x in values.items():
                out.add("Timeless jewel passive", p["Id"], p.get("Name") or p["Id"], who, k, num(x), lines.get(k, ""), ok,
                        f"AlternateTreeVersions {who}")
    gems, bases = t["SkillGems"], t["BaseItemTypes"]
    for r in t["QuestRewards"]:
        nm = bases[r["Reward"]]["Name"] if r["Reward"] is not None else "(set by the class or the act)"
        out.add("quest reward", f"QuestRewards {r['_index']}", nm, f"offer {r['RewardOffer']}", "", r["RewardStack"], nm, "yes", "QuestRewards")
    for r in t["QuestStaticRewards"]:
        for n, s in enumerate(r["RewardStats"]):
            vals = r["RewardStatsValues"]
            sid, v = stats[s]["Id"], vals[n] if n < len(vals) else 1
            out.add("quest reward", f"QuestStaticRewards {r['_index']}", sid, "permanent", sid, v, text.lines({sid: v}).get(sid, ""), "yes", "QuestStaticRewards")


def part_world(t: Tables, game: Path, dump: Path, out: Out) -> None:
    stats, text = t["Stats"], Text(game, [*MOD_TEXT[2:4], *MOD_TEXT])
    words = t["Words"]

    def emit(kind, rid, name, ids, vals, fallback, ok="yes", why=""):
        values = {stats[s]["Id"]: (vals[n] if n < len(vals) else 1) for n, s in enumerate(ids or []) if s is not None}
        lines = text.lines({k: v or 1 for k, v in values.items()})
        for k, v in values.items():
            out.add(kind, rid, name, "", k, v, lines.get(k, "") or clean(fallback), ok, why)
        if not values:
            out.add(kind, rid, name, "", "", "", clean(fallback) or "(no text)", ok, why)

    for r in t["UltimatumModifiers"]:
        emit("Trial of Chaos modifier", r["Id"], r["Name"], [], [], r["Description"], why="UltimatumModifiers")
    for r in t["SanctumPersistentEffects"]:
        emit("Trial of the Sekhemas effect", r["Id"], r["Name"], r["Stats"], r["StatValues"], "", why="SanctumPersistentEffects")
    for r in t["Shrines"]:
        d = words[r["Description"]]["Text"] if isinstance(r.get("Description"), int) and r["Description"] < len(words) else r.get("Description")
        n = words[r["Name"]]["Text"] if isinstance(r.get("Name"), int) and r["Name"] < len(words) else r.get("Name")
        emit("shrine", r["Id"], n, [], [], d, "unknown", "Shrines")
    for r in t["EndgameMapContent"]:
        emit("map content", r["Id"], r["Name"], r["Stats"], r["StatValues"], r["Description"], why="EndgameMapContent")
    for r in t["GroundEffectTypes"]:
        emit("ground effect", r["Id"], r["Id"], [r["Stat"]] if r["Stat"] is not None else [], [1], "", "unknown", "GroundEffectTypes")
    for r in t["BuffDefinitions"]:
        ids = list(dict.fromkeys([*(r.get("Stats") or []), *(r.get("GrantedStats") or [])]))
        dead = "no" if DNT.search((r["Name"] or "") + r["Id"]) else "unknown"
        emit("buff or debuff", r["Id"], r["Name"] or r["Id"], ids, [], r["Description"], dead, "BuffDefinitions: who gives it isn't read here")
    from builder.search import bosses

    for name, b in bosses.PRESETS.items():
        for field in b._fields:
            v = getattr(b, field)
            out.add("boss preset", name, name, "adds" if field == "kills" else "", "boss:" + field, str(v)[:120], "", "yes", "builder/search/bosses.py PRESETS")
    for m in t["StandaloneBosses"]:
        v = t["MonsterVarieties"][m["Monster"]] if m["Monster"] is not None else None
        if v:
            out.add("boss in the game", v["Id"].rsplit("/", 1)[-1], v["Name"], "", "", "", "a boss the game lists (StandaloneBosses)", "yes", "StandaloneBosses")


def part_keywords(t: Tables, game: Path, dump: Path, out: Out) -> None:
    for r in t["KeywordPopups"]:
        body = re.sub(r"\[([^\]|]*)(?:\|([^\]]*))?\]", lambda m: m.group(2) or m.group(1), r["Definition"] or "")
        dead = DNT.search((r["Term"] or "") + body)
        out.add("keyword", r["Id"], r["Term"], "", "", "", body or "(no text)", "no" if dead else "unknown",
                "marked DNT by the game" if dead else "KeywordPopups")


PARTS = {"gems": part_gems, "monsters": part_monsters, "mods": part_mods, "items": part_items, "passives": part_passives,
         "world": part_world, "keywords": part_keywords}


def run(job: tuple) -> str:
    part, game, snap, dump, outdir = job
    out = Out(Path(outdir) / f"things_{part}.tsv")
    PARTS[part](Tables(Path(game), Path(snap)), Path(game), Path(dump), out)
    out.f.close()
    return f"{part}: {out.n} rows"


if __name__ == "__main__":
    game, snap, dump, outdir, *parts = sys.argv[1:]
    with ProcessPoolExecutor(2) as pool:
        for line in pool.map(run, [(p, game, snap, dump, outdir) for p in (parts or PARTS)]):
            print(line, flush=True)
