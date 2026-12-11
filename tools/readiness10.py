r"""GAP1 (10 Dec 2026): the 1.0 readiness check. One command over a game-data folder lists what PoB and our layer would
read SILENTLY WRONG on release day: every line or stat that counts for nothing because nobody reads it.

Why: GGG1 loaded GGG's 1.0 tree into PoB and 1,171 of its 6,622 node lines were unread, so every 1.0 build came out low
with no error. The same can happen to every other kind of 1.0 content. This tool finds it per class:

  gems     (GAP1 b) every player skill / support stat id of the NEW data against PoB's SkillStatMap.lua and the
           skill's own statMap (coverage.pob_stat_map_names): `unmapped` = PoB never reads it; `half-read` = mapped to
           modifier names no calculation reads (coverage.unread). A stat our ledger covers (gem_stat entries) is not a
           gap. Only what is NEW against OLD is listed (0.5's own gaps are coverage.py's, already known).
  granted  (GAP1 c) every granted effect a gem, an item mod or a passive grants in NEW, and whether PoB has that
           skill at all (vendor Data/Skills/*.lua); `missing` = PoB can't calculate it.
  types    (GAP1 b) ActiveSkillType ids NEW adds (PoB's SkillType enum lacks them: support legality and the
           search's skill screen can't see them) and GemTags NEW adds.
  mods     (GAP1 a) every player-side mod (items, flasks / charms, jewels, crafted, abyss jewels, limbs) of NEW,
           rendered to its English lines through the game's own stat_descriptions.csd (builder/engine2/statdesc,
           ENGINE1's) at both ends of its rolls; the lines OLD doesn't render are written for the parse step.
  parse    run INSIDE the probe server (real PoB): modLib.parseMod (bridge.parseLines) of a lines file.
  classify the parsed lines against PoB's calculation reads and our ledger: `unread` (PoB parses nothing or leaves
           part over), `half-read` (parsed into names nothing reads), `ledger` / `model` (our layer covers it), `pob`.
  lines    the same parse + classify for any list of text lines (tonight: the 1.0 preview uniques, cards).
  all      gems + granted + types + mods, then the parse through tools/probe.py, then classify and the report.

Release day (DIFF1's RELEASE_DAY step 1b has made data/snapshot-<1.0 build>):

    python -X utf8 tools/readiness10.py all --old data/snapshot-26744644 --new data/snapshot-<build> \
        --out scratch/readiness10/<build> --job POE2T200xx

(UV_NO_SYNC=1, UV_PROJECT_ENVIRONMENT=<the parent .venv>, PYTHONPATH=<this worktree>.) Output in --out:
READINESS.md (ranked, damage first), gems_gaps.tsv, granted_gaps.tsv, types_gaps.tsv, mods_new.tsv, lines_parse.json,
lines_status.tsv. Every row is one claimable gap. Nothing here edits game data, PoB or the ledger.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

POB_SRC = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src"

# Mods.Domain values whose mods a player's character carries (counted on snapshot-26744644: 1 item incl. uniques,
# runes and corruptions; 2 flask / charm; 10 crafted; 11 jewel; 22 an affliction jewel's display mod; 27 veiled;
# 37 incursion limbs). 28 holds the abyss jewels' Historic mods next to map mods, so it is taken by Id. A Domain that
# NEW has and OLD doesn't is reported (types_gaps.tsv) so a new player domain is never skipped silently.
PLAYER_DOMAINS = {1, 2, 10, 11, 22, 27, 37}
PLAYER_ID_IN_OTHER_DOMAINS = re.compile(r"^HistoricAbyssJewel|Jewel", re.I)
STAT_FILES = ("stat_descriptions.csd",)
# The description files a player-side mod's stat can be described in, in the order tried (G1-10; checked on
# snapshot-26744644: of the 194 stats stat_descriptions.csd left unrendered, 39 were a block-choice slip of the first
# version, ~30 sit only in another file, mostly these; the map / atlas / monster / heist / sanctum / expedition /
# sentinel / tablet files describe league content, not a character, and are left out)
PLAYER_STAT_FILES = ("stat_descriptions.csd", "passive_skill_stat_descriptions.csd",
                     "passive_skill_aura_stat_descriptions.csd", "gem_stat_descriptions.csd",
                     "active_skill_gem_stat_descriptions.csd", "skill_stat_descriptions.csd",
                     "meta_gem_stat_descriptions.csd", "utility_flask_buff_stat_descriptions.csd",
                     "advanced_mod_stat_descriptions.csd")

# Ranking: what a gap can move. Weights follow coverage.MECHANIC_WEIGHT (damage first, then defence).
DAMAGE = re.compile(r"damage|crit|penetrat|more|final|speed|projectile|area|chain|fork|pierce|ignite|poison|bleed|"
                    r"shock|electrocute|freeze|chill|exposure|wither|curse|convert|gain.*as|extra|multiplier|hit|"
                    r"cooldown|duration|minion|totem|trigger|charge|infusion|rage|impale|cull|overwhelm|stack|"
                    r"accuracy|attack|spell|cast|strike|slam|combo|glory|empower|ailment|magnitude", re.I)
DEFENCE = re.compile(r"life|energy.shield|armour|evasion|block|resist|deflect|ward|leech|regen|recoup|recover|"
                     r"damage.taken|maximum|stun|guard|mana|spirit|reservation|avoid|flask|charm", re.I)
DISPLAY = re.compile(r"(^|_)(display|visual|cosmetic|hidden|virtual|is_gem|sound|vfx|art|ui|tutorial|ai_|"
                     r"monster_|base_deal_no_damage)|_display_|damage_prediction|hit_effect_index|show_average", re.I)


def weight(text: str) -> tuple[int, str]:
    if DISPLAY.search(text):
        return 0, "display"
    if DAMAGE.search(text):
        return 3, "damage"
    if DEFENCE.search(text):
        return 2, "defence"
    return 1, "other"


# ---------------------------------------------------------------------------------------------------- game tables

class Data:
    """One game-data folder: data/snapshot-* (DIFF1's full snapshot) or data/game-* (the ~60-table export)."""

    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self.tables = self.folder / "tables"
        self.stat_dir = self.folder / "files" / "data" / "statdescriptions"
        if not self.tables.is_dir():
            raise SystemExit(f"{self.folder}: no tables/ folder (not a game-data export)")

    @lru_cache(maxsize=None)
    def table(self, name: str) -> list[dict]:
        path = self.tables / f"{name}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def has(self, name: str) -> bool:
        return (self.tables / f"{name}.json").exists()

    @lru_cache(maxsize=None)
    def stat_ids(self) -> list[str]:
        return [row["Id"] for row in self.table("Stats")]

    def ref(self, table: str, index, key: str = "Id"):
        rows = self.table(table)
        return rows[index][key] if isinstance(index, int) and 0 <= index < len(rows) else None


def full_snapshot(data: Data) -> bool:
    """DIFF1's full snapshot (every table) rather than a data/game-* export of ~60 chosen tables."""
    return (data.folder / "export-report-tables.json").exists()


def player_mods(data: Data) -> list[dict]:
    out = []
    for m in data.table("Mods"):
        if m.get("Domain") in PLAYER_DOMAINS or PLAYER_ID_IN_OTHER_DOMAINS.search(m.get("Id") or "") and \
                m.get("Domain") == 28:
            out.append(m)
    return out


def mod_stats(data: Data, mod: dict) -> list[tuple[str, float, float]]:
    ids = data.stat_ids()
    out = []
    for i in range(1, 9):
        index = mod.get(f"Stat{i}")
        if index is None:
            continue
        lo, hi = (mod.get(f"Stat{i}Value") or [0, 0])[:2]
        out.append((ids[index], float(lo), float(hi)))
    return out


# ---------------------------------------------------------------------------------------------------- PoB side

@lru_cache(maxsize=1)
def pob_skills(src: Path = POB_SRC) -> dict[str, str]:
    """{granted effect id: display name} of every skill in PoB's Data/Skills/*.lua."""
    found = {}
    for path in sorted((src / "Data" / "Skills").glob("*.lua")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'^skills\["([^"]+)"\] = \{\s*\n\s*name = "((?:[^"\\]|\\.)*)"', text, re.M):
            found[m.group(1)] = m.group(2)
    return found


@lru_cache(maxsize=1)
def pob_skill_types(src: Path = POB_SRC) -> set[str]:
    text = (src / "Data" / "Global.lua").read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^SkillType = \{(.*?)^\}", text, re.S | re.M)
    return set(re.findall(r"^\s*(\w+)\s*=", m.group(1), re.M)) if m else set()


KEY = re.compile(r'\["([^"]+)"\]\s*=\s*\{')


@lru_cache(maxsize=1)
def reads() -> dict:
    """coverage.calc_reads() once (it reads PoB's whole source, ~1 s, and isn't cached itself)."""
    from builder.ledger import coverage as cov
    return cov.calc_reads(POB_SRC) if POB_SRC != cov.POB_SRC else cov.calc_reads()


@lru_cache(maxsize=1)
def global_map_keys() -> frozenset[str]:
    from builder.ledger import coverage as cov
    return frozenset(KEY.findall(cov._global_stat_map(POB_SRC)))


@lru_cache(maxsize=None)
def skill_map_keys(skill_id: str) -> frozenset[str]:
    from builder.ledger import coverage as cov
    return frozenset(KEY.findall(cov._pob_skill_blocks(POB_SRC).get(skill_id, "")))


@lru_cache(maxsize=1)
def gem_stat_entries() -> tuple:
    from builder.ledger import entries
    return tuple(e for e in entries() if e.kind == "gem_stat" and e.pattern is not None)


def gem_ledger_entry(stat: str, who: str):
    """coverage.gem_stat_pattern_entry(stat, who) over the gem_stat entries only (cached; same test)."""
    for entry in gem_stat_entries():
        skills = entry.raw.get("skill")
        if entry.pattern.search(stat) and (not skills or who in ([skills] if isinstance(skills, str) else skills)):
            return entry
    return None


def stat_status(stat: str, skill_id: str, gem_name: str | None) -> tuple[str, str]:
    """(status, why) of one skill stat in PoB + our ledger: pob / ledger / unmapped / half-read / flag."""
    from builder.ledger import coverage as cov
    # (gem_stat_pattern_entry(stat, None) takes every skill-limited entry as matching: always name the skill)
    if entry := gem_ledger_entry(stat, gem_name or skill_id):
        return "ledger", entry.id
    if stat in cov.skill_flag_stats(POB_SRC):
        return "pob", "skill flag " + cov.skill_flag_stats(POB_SRC)[stat]
    if stat not in global_map_keys() and stat not in skill_map_keys(skill_id):
        return "unmapped", "neither SkillStatMap.lua nor the skill's statMap holds it"
    mapped = cov.pob_stat_map_names(stat, skill_id)
    if mapped is None:
        return "unmapped", "neither SkillStatMap.lua nor the skill's statMap holds it"
    names, skill_data = mapped
    if not names and skill_data:
        unread = [n for n in skill_data if n not in reads()["skill_data"]]
        return ("half-read", "skill data nothing reads: " + ", ".join(unread)) if unread and len(unread) == len(
            skill_data) else ("pob", "skill data " + ", ".join(skill_data))
    if not names:
        return "half-read", "mapped to nothing"
    if missing := cov.unread(names, reads()):
        return "half-read", "mapped, but no calculation reads " + ", ".join(missing)
    return "pob", ""


# ---------------------------------------------------------------------------------------------------- gems / granted

def player_effects(data: Data) -> dict[str, dict]:
    """{granted effect id: {source, gem}} for every effect a player can have: gems (GemEffects' main + additional),
    item / jewel mods' granted skills, passives' granted skills."""
    effects = data.table("GrantedEffects")
    out: dict[str, dict] = {}

    def add(index, source, gem=None):
        if isinstance(index, int) and 0 <= index < len(effects):
            out.setdefault(effects[index]["Id"], {"source": source, "gem": gem})

    gem_names: dict[int, str] = {}
    bases = data.table("BaseItemTypes")
    for sg in data.table("SkillGems"):
        base = sg.get("BaseItemType")
        for ge in sg.get("GemEffects") or ():
            if isinstance(base, int) and 0 <= base < len(bases):
                gem_names.setdefault(ge, bases[base].get("Name") or bases[base].get("Id"))
    for gi, g in enumerate(data.table("GemEffects")):
        name = g.get("Name") or gem_names.get(gi) or g.get("Id")
        add(g.get("GrantedEffect"), "gem", name)
        for extra in g.get("AdditionalGrantedEffects") or ():
            add(extra, "gem (additional)", name)
    per_level = data.table("GrantedEffectsPerLevel")
    for m in player_mods(data):
        for gel in m.get("GrantedEffectsPerLevel") or ():
            if isinstance(gel, int) and 0 <= gel < len(per_level):
                add(per_level[gel].get("GrantedEffect"), "item mod " + m["Id"])
    # (G1-10 a) PassiveSkills.GrantedSkill is a SkillGems row (schema.min.json, PassiveSkills validFor 2: foreignrow ->
    # SkillGems; checked on snapshot-26744644: Living Weapon -> Manifest Weapon, Jade Heritage -> Encase in Jade, 55
    # nodes). The skill is the gem's GemEffects' granted effects; a passive that grants a skill a gem also grants is
    # named in `passives` either way.
    gems, gem_effects = data.table("SkillGems"), data.table("GemEffects")
    for p in data.table("PassiveSkills"):
        gi = p.get("GrantedSkill")
        if not (isinstance(gi, int) and 0 <= gi < len(gems)):
            continue
        for ge in gems[gi].get("GemEffects") or ():
            if not (isinstance(ge, int) and 0 <= ge < len(gem_effects)):
                continue
            for index in [gem_effects[ge].get("GrantedEffect"), *(gem_effects[ge].get("AdditionalGrantedEffects") or ())]:
                if isinstance(index, int) and 0 <= index < len(effects):
                    info = out.setdefault(effects[index]["Id"], {"source": "passive", "gem": None})
                    if info["gem"] is None:
                        info["gem"] = gem_names.get(ge) or gem_effects[ge].get("Id")
                    info.setdefault("passives", []).append(p.get("Name") or p.get("Id") or "")
    return out


# (G1-10) Every table link the tool follows, as the schema names it: on the 1.0 data a renamed column or a link to
# another table would otherwise read wrong rows with no error. schema_check lists each that no longer holds.
SCHEMA_LINKS = (
    ("PassiveSkills", "GrantedSkill", "SkillGems"), ("Mods", "GrantedEffectsPerLevel", "GrantedEffectsPerLevel"),
    ("GrantedEffectsPerLevel", "GrantedEffect", "GrantedEffects"), ("GemEffects", "GrantedEffect", "GrantedEffects"),
    ("GemEffects", "AdditionalGrantedEffects", "GrantedEffects"), ("SkillGems", "GemEffects", "GemEffects"),
    ("SkillGems", "BaseItemType", "BaseItemTypes"), ("GrantedEffects", "StatSet", "GrantedEffectStatSets"),
    ("GrantedEffects", "AdditionalStatSets", "GrantedEffectStatSets"),
    ("GrantedEffectStatSets", "ImplicitStats", "Stats"), ("GrantedEffectStatSets", "ConstantStats", "Stats"),
    ("GrantedEffectStatSetsPerLevel", "AdditionalStats", "Stats"), ("GrantedEffectStatSetsPerLevel", "StatSet",
                                                                   "GrantedEffectStatSets"),
    ("Mods", "Stat1", "Stats"), ("Mods", "Stat8", "Stats"), ("SoulCoreStats", "SoulCore", "SoulCores"),
    ("SoulCoreStats", "Stats", "Stats"), ("SoulCoreStats", "BondedStats", "Stats"),
    ("SoulCoreStats", "StatCategory", "SoulCoreStatCategories"), ("SoulCores", "BaseItemType", "BaseItemTypes"),
)


def schema_check(data: Data) -> list[dict]:
    """Rows for every SCHEMA_LINKS link the data's schema.min.json doesn't hold (no schema file: one row saying so)."""
    path = data.folder / "schema.min.json"
    if not path.exists():
        return [{"what": "schema", "id": str(path), "new_in_data": True,
                 "why": "no schema.min.json: the tool's table links are unchecked"}]
    tables: dict[str, list] = {}
    for t in json.loads(path.read_text(encoding="utf-8"))["tables"]:
        if t.get("validFor", 2) & 2 or t["name"] not in tables:  # (validFor 2 = PoE2; 1 = PoE1)
            tables[t["name"]] = t["columns"]
    rows = []
    for table, column, target in SCHEMA_LINKS:
        cols = {c.get("name"): c for c in tables.get(table, [])}
        ref = ((cols.get(column) or {}).get("references") or {}).get("table")
        if ref != target:
            rows.append({"what": "schema", "id": f"{table}.{column}", "new_in_data": True,
                         "why": f"the tool reads it as a link to {target}; the schema says "
                                f"{ref or ('no such column' if column not in cols else 'not a link')}: fix readiness10 "
                                "before trusting its rows"})
    return rows


def gem_rows(data: Data) -> list[dict]:
    """One row per (player effect, stat) with PoB's status."""
    from builder.ledger import coverage as cov
    sets = cov.game_set_stats(data.tables)
    pob = pob_skills(POB_SRC)
    rows = []
    for effect, info in sorted(player_effects(data).items()):
        for label, stats in sets.get(effect, ()):
            for stat in stats:
                status, why = stat_status(stat, effect, info["gem"])
                rows.append({"effect": effect, "gem": info["gem"] or "", "source": info["source"],
                     "passives": ", ".join(info.get("passives") or []), "stat_set": label,
                             "stat": stat, "status": status, "why": why, "pob_has_skill": effect in pob})
    return rows


def gems(old: Data | None, new: Data, out: Path) -> list[dict]:
    new_rows = gem_rows(new)
    old_keys = {(r["effect"], r["stat"], r["status"]) for r in gem_rows(old)} if old else set()
    old_stats = {(r["effect"], r["stat"]) for r in gem_rows(old)} if old else set()
    gaps = []
    for r in new_rows:
        if r["status"] in ("pob", "ledger") or (r["effect"], r["stat"], r["status"]) in old_keys:
            continue
        w, kind = weight(r["stat"])
        r.update(rank=w, kind=kind, new=("new stat" if (r["effect"], r["stat"]) not in old_stats else "status changed"))
        gaps.append(r)
    gaps.sort(key=lambda r: (-r["rank"], r["effect"], r["stat"]))
    write_tsv(out / "gems_gaps.tsv", gaps, ["rank", "kind", "status", "effect", "gem", "source", "stat_set", "stat",
                                            "new", "pob_has_skill", "why"])
    return gaps


# Gem names the 0.5 client marks as not live ("[DNT-UNUSED] Axe Chop", "Playtest Attack", "Coming Soon"): listed, ranked 0
UNRELEASED = re.compile(r"\[DNT|Playtest|Coming Soon|\{0\}")


NOTES = ROOT.parent.parent / "manager" / "research" / "patchnotes" / "1.0.0.md"  # (from a scratch/<job>/wt worktree)


def notes_text(path: Path | None = None) -> str:
    """The 1.0.0 patch notes (lower case) where present: a skill they name is live in 1.0 (rank up)."""
    for p in [path, NOTES, Path("C:/PROJECTS/PoE2 Builder/scratch/manager/research/patchnotes/1.0.0.md")]:
        if p and Path(p).exists():
            return Path(p).read_text(encoding="utf-8", errors="replace").lower()
    return ""


def granted(old: Data | None, new: Data, out: Path) -> list[dict]:
    pob = pob_skills(POB_SRC)
    notes = notes_text()
    old_effects = set(player_effects(old)) if old else set()
    rows = []
    for effect, info in sorted(player_effects(new).items()):
        if effect in pob:
            continue
        rows.append({"effect": effect, "gem": info["gem"] or "", "source": info["source"],
                     "passives": ", ".join(info.get("passives") or []),
                     "new_in_data": effect not in old_effects,
                     "pob_same_name": next((k for k, v in pob.items() if info["gem"] and v == info["gem"]), ""),
                     "in_1_0_notes": bool(info["gem"]) and len(info["gem"]) > 3 and info["gem"].lower() in notes,
                     "rank": 0 if UNRELEASED.search(info["gem"] or "") else 3 if info["source"].startswith("gem") else 2})
    for r in rows:  # (PoB holds a skill of that name under another id: likely the same skill, checked by hand)
        if r["pob_same_name"]:
            r["rank"] = min(r["rank"], 1)
    rows.sort(key=lambda r: (-r["rank"], not r["in_1_0_notes"], not r["new_in_data"], r["effect"]))
    write_tsv(out / "granted_gaps.tsv", rows, ["rank", "effect", "gem", "source", "passives", "new_in_data",
                                                  "in_1_0_notes", "pob_same_name"])
    return rows


def types(old: Data | None, new: Data, out: Path) -> list[dict]:
    rows = []
    pob_types = pob_skill_types(POB_SRC)
    old_types = {r["Id"] for r in old.table("ActiveSkillType")} if old else set()
    for r in new.table("ActiveSkillType"):
        if r["Id"] not in pob_types:
            rows.append({"what": "ActiveSkillType", "id": r["Id"], "new_in_data": r["Id"] not in old_types,
                         "why": "PoB's SkillType enum (Data/Global.lua) lacks it: supports requiring / excluding it "
                                "and the search's skill screen can't see it"})
    old_tags = {r["Id"] for r in old.table("GemTags")} if old else set()
    for r in new.table("GemTags"):
        if old and r["Id"] not in old_tags:
            rows.append({"what": "GemTag", "id": r["Id"], "new_in_data": True,
                         "why": "a gem tag 0.5 didn't have: check tag-keyed rules (support legality, the request's "
                                "skill filters, ledger skill: lists)"})
    old_domains = {m.get("Domain") for m in old.table("Mods")} if old else set()
    for d in sorted({m.get("Domain") for m in new.table("Mods")} - old_domains if old else ()):
        ids = [m["Id"] for m in new.table("Mods") if m.get("Domain") == d][:5]
        rows.append({"what": "Mods.Domain", "id": d, "new_in_data": True,
                     "why": "a mod domain 0.5 didn't have (" + ", ".join(ids) + "): add it to PLAYER_DOMAINS if a "
                            "player carries it, then re-run mods"})
    if old and full_snapshot(old) and full_snapshot(new):  # (a ~60-table export can't say a table is new)
        for t in sorted(p.stem for p in new.tables.glob("*.json")):
            if not old.has(t) and re.search(r"Talisman|Idol|Rune|Soul|Augment|Gem|Skill|Passive|Unique|Item|Mod|"
                                            r"Jewel|Charm|Flask|Weapon|Armour|Shield", t):
                rows.append({"what": "table", "id": t, "new_in_data": True,
                             "why": "a game table 0.5 didn't have, in an area the tool reads"})
    rows = schema_check(new) + rows  # (first: a broken link makes every other list here suspect)
    write_tsv(out / "types_gaps.tsv", rows, ["what", "id", "new_in_data", "why"])
    return rows


# ---------------------------------------------------------------------------------------------------- mods

def soul_core_mods(data: Data) -> list[dict]:
    """Runes / Soul Cores / Idols / Talismans' socketed lines (SoulCoreStats: per item and slot category, fixed values;
    Bonded lines apart), as pseudo-mods for render_mod: they are not Mods rows, so the Mods pass never sees them."""
    ids, cores, bases = data.stat_ids(), data.table("SoulCores"), data.table("BaseItemTypes")
    cats = data.table("SoulCoreStatCategories")
    out = []
    for row in data.table("SoulCoreStats"):
        core = cores[row["SoulCore"]] if isinstance(row.get("SoulCore"), int) and row["SoulCore"] < len(cores) else {}
        base = core.get("BaseItemType")
        name = bases[base].get("Name") if isinstance(base, int) and base < len(bases) else str(row.get("SoulCore"))
        at = row.get("StatCategory")
        cat = cats[at]["Id"] if isinstance(at, int) and at < len(cats) else str(at)
        for kind, stats_key, values_key in (("", "Stats", "StatsValues"), ("Bonded ", "BondedStats",
                                                                           "BondedStatsValues")):
            stats = [(ids[i], float(v), float(v)) for i, v in zip(row.get(stats_key) or (), row.get(values_key) or ())
                     if isinstance(i, int) and i < len(ids)]
            if stats:
                out.append({"Id": f"{kind}SoulCore:{name}:{cat}", "Domain": "soulcore", "GenerationType": kind.strip()
                            or "socketed", "_stats": stats})
    return out


@lru_cache(maxsize=4)
def description_index(data: Data) -> list:
    """[(file, {stat: [blocks]})] for the player-side description files present, main file first (G1-10: a stat
    stat_descriptions.csd doesn't describe can be in the passive / gem / skill / flask files)."""
    from builder.engine2 import statdesc
    out = []
    for name in PLAYER_STAT_FILES:
        if (data.stat_dir / name).is_file():
            # (statdesc.load's own cache holds 4 entries: 9 files would re-read every call; this cache holds them)
            out.append((name, statdesc.load.__wrapped__(str(data.stat_dir), (name,))))
    return out


def render_mod(data: Data, mod: dict) -> tuple[list[str], list[str]]:
    """(the lines the game shows for the mod at its low and high rolls, the stats no description renders, each as
    "stat (why)": undescribed = no player-side description file has it; handler:<name> = its description needs a
    lookup statdesc doesn't do (a roll-indexed name: Mage's Legacy, a random keystone, Allocates <passive> ...);
    no-variant = described, but no variant takes its values)."""
    from builder.engine2 import statdesc
    files = description_index(data)
    stats = mod["_stats"] if "_stats" in mod else mod_stats(data, mod)
    lines: list[str] = []
    silent: list[str] = []
    for end in (1, 2):
        values = {s: (lo if end == 1 else hi) for s, lo, hi in stats}
        done: set[int] = set()
        for stat, _, _ in stats:
            blocks = [d for _, index in files for d in sorted(index.get(stat, []),
                                                               key=lambda d: -len(set(d.stats) & set(values)))]
            shown = False
            for desc in blocks:
                if id(desc) in done:
                    shown = True
                    break
                text = statdesc.render_desc(desc, values)
                if text is None:
                    continue
                done.add(id(desc))
                shown = True
                parts = [part for part in text.split("\n") if part]
                # (a multi-line description: PoB's item text holds each part as a line, and Item.lua also reads
                # neighbouring lines joined; the joined form goes to the parse too, joined_cover() uses it)
                if len(parts) > 1:
                    parts.append(" ".join(parts))
                for part in parts:
                    if part not in lines:
                        lines.append(part)
                break
            if not shown and end == 2 and not any(x.split(" (")[0] == stat for x in silent):
                handlers = sorted({h for d in blocks for v in d.variants for h in statdesc.unknown_handlers(v)})
                why = "undescribed" if not blocks else ("handler:" + "+".join(handlers)) if handlers else "no-variant"
                if blocks and not handlers and all(lo == hi == 0 for s2, lo, hi in stats if s2 == stat):
                    why = "zero-value"  # (a 0-0 roll shows nothing in the game either: LocalTrapThrowSpeed1-7 on 0.5)
                silent.append(f"{stat} ({why})")
    return lines, silent


def mods(old: Data | None, new: Data, out: Path) -> list[dict]:
    from builder.engine2 import statdesc  # noqa: F401  (fail early if ENGINE1's module is missing)
    old_lines: set[str] = set()
    if old:
        for m in player_mods(old) + soul_core_mods(old):
            old_lines.update(render_mod(old, m)[0])
    old_ids = {m["Id"]: m for m in player_mods(old) + soul_core_mods(old)} if old else {}
    rows = []
    for m in player_mods(new) + soul_core_mods(new):
        lines, silent = render_mod(new, m)
        fresh = [line for line in lines if line not in old_lines]
        silent = [x for x in silent if not x.endswith("(zero-value)")]  # (a 0-0 roll shows nothing in the game)
        if not fresh and not (silent and m["Id"] not in old_ids):
            continue
        local = any(local_stats(new).get(st) for st, _, _ in (m["_stats"] if "_stats" in m else mod_stats(new, m)))
        rows.append({"mod": m["Id"], "domain": m.get("Domain"), "gen": m.get("GenerationType"), "local": local,
                     "new_mod": m["Id"] not in old_ids, "lines": fresh, "silent_stats": silent})
    write_tsv(out / "mods_new.tsv", [dict(r, lines=" | ".join(r["lines"]), silent_stats=",".join(r["silent_stats"]))
                                     for r in rows], ["mod", "domain", "gen", "new_mod", "local", "lines", "silent_stats"])
    lines = sorted({line for r in rows for line in r["lines"]})
    (out / "lines.json").write_text(json.dumps(lines, indent=0, ensure_ascii=False), encoding="utf-8")
    (out / "sources.json").write_text(json.dumps(line_sources(rows), indent=0, ensure_ascii=False), encoding="utf-8")
    local_lines = sorted({line for r in rows if r["local"] for line in r["lines"]})
    (out / "local_lines.json").write_text(json.dumps(local_lines, indent=0, ensure_ascii=False), encoding="utf-8")
    return rows


@lru_cache(maxsize=4)
def local_stats(data: Data) -> dict[str, bool]:
    return {row["Id"]: bool(row.get("IsLocal") or row.get("IsWeaponLocal")) for row in data.table("Stats")}


def line_sources(rows: list[dict]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        for line in r["lines"]:
            found[line].append(r["mod"])
    return dict(found)


def joined_cover(rows: list[dict]) -> None:
    """A part of a multi-line text that PoB reads only joined with its neighbour counts as read when the joined line
    is read (status pob-joined, the joined line in `why`)."""
    read = [r["line"] for r in rows if r["status"] in ("pob", "ledger", "model")]
    for r in rows:
        if r["status"] in ("unread", "half-read"):
            for line in read:
                if line.startswith(r["line"] + " ") or line.endswith(" " + r["line"]):
                    r.update(status="pob-joined", rank=0, why="read joined: " + line[:150])
                    break


# ---------------------------------------------------------------------------------------------------- parse / classify

# (G1-10 d) Item context. PoB's Item.lua parses a line with the same modLib.parseMod, but BuildModList folds LOCAL
# stats into the item's own weapon / armour numbers: whether a local line counts shows only on a built item. Each line
# from a mod with a local stat (Stats.IsLocal) goes on minimal items of these PoB bases (vendor Data/Bases: a weapon,
# armour + evasion, energy shield, a block shield) and is "read on an item" when any built item differs from the same
# base without it (its modList, weaponData[1] or armourData).
ITEM_BASES = ("Shortsword", "Chain Mail", "Tattered Robe", "Wooden Buckler")
# Local lines whose effect a lone minimal item can't show (on 0.5 the 64 'item-unread' lines were all of these: "in Off
# Hand", "Right ring slot:", requirements, socketed soul cores / augments): status item-context, rank 1
ITEM_CONTEXT = re.compile(r"Off Hand|Main Hand|ring slot|Requirement|Socketed|Augment", re.I)
ITEM_LUA = r"""
local function gap1Item(raw)
	local ok, item = pcall(new, "Item", raw)
	if ok and item and item.base then return item end
	ok, item = pcall(function() return new("Item"):Item(raw) end)
	return ok and item or nil
end
local function gap1Sig(item)
	if not item then return "none" end
	local parts = { }
	local list = item.modList or (item.slotModList and item.slotModList[1]) or { }
	for _, m in ipairs(list) do
		parts[#parts + 1] = tostring(m.name) .. ":" .. tostring(m.type) .. ":" .. tostring(type(m.value) == "table" and "t" or m.value)
	end
	for _, data in ipairs({ item.weaponData and item.weaponData[1] or { }, item.armourData or { } }) do
		for k, v in pairs(data) do
			if type(v) == "number" then parts[#parts + 1] = k .. "=" .. v end
		end
	end
	table.sort(parts)
	return table.concat(parts, "|")
end
bridge.gap1ItemRead = function(args)
	local out = { }
	for i, line in ipairs(args.lines or { }) do
		local read, bases = false, { }
		for _, base in ipairs(args.bases or { }) do
			local head = "Rarity: RARE\nGap Probe\n" .. base .. "\nItem Level: 82\nImplicits: 0\n"
			local a, b = gap1Sig(gap1Item(head)), gap1Sig(gap1Item(head .. line))
			if a ~= b and b ~= "none" then
				read = true
				bases[#bases + 1] = base
			end
		end
		out[i] = { line = line, read = read, bases = bases }
	end
	return { results = out }
end
"""


def parse(lines_file: Path, out_file: Path) -> None:
    """Real PoB: run INSIDE the probe server (tools/probe.py). Writes {line: bridge.parseLines result}."""
    import builder
    print("builder from", builder.__file__, flush=True)
    from builder.pob.engine import PobEngine
    lines = json.loads(lines_file.read_text(encoding="utf-8"))
    started = time.time()
    eng = PobEngine()
    print(f"booted in {time.time() - started:.1f}s; {len(lines)} lines", flush=True)
    results = {}
    for i in range(0, len(lines), 200):
        for res in eng.call("parseLines", lines=lines[i:i + 200])["results"]:
            results[res["line"]] = res
    local_file = lines_file.with_name("local_lines.json")
    if local_file.exists():
        local = [x for x in json.loads(local_file.read_text(encoding="utf-8")) if x in results]
        eng.lua.run(ITEM_LUA, "gap1_item_read")
        for i in range(0, len(local), 100):
            for res in eng.call("gap1ItemRead", lines=local[i:i + 100], bases=list(ITEM_BASES))["results"]:
                results[res["line"]]["item"] = {"read": res["read"], "bases": res.get("bases") or []}
        print(f"item pass: {len(local)} local lines on {', '.join(ITEM_BASES)}", flush=True)
    pin = json.loads((ROOT / "engine" / "pob-pin.json").read_text(encoding="utf-8"))
    out_file.write_text(json.dumps({"pob_pin": pin, "builder_file": builder.__file__,
                                    "recorded": time.strftime("%Y-%m-%d %H:%M:%S"), "results": results},
                                   indent=0, ensure_ascii=False), encoding="utf-8")
    print(f"parsed {len(results)} in {time.time() - started:.1f}s; unsupported "
          f"{sum(1 for v in results.values() if not v.get('supported'))}", flush=True)
    eng.close()


def line_status(line: str, res: dict | None) -> tuple[str, str]:
    from builder import ledger
    from builder.ledger import coverage as cov
    if res is None:
        return "not-parsed", "no PoB answer recorded"
    item = res.get("item")
    if item is not None and not res.get("supported") and item.get("read"):
        return "pob-item", "read only on an item (" + ", ".join(item.get("bases") or []) + ")"
    if entry := ledger.model_entry(line):
        return "model", entry.id
    if not res.get("supported"):
        if found := ledger.translate(line):
            return "ledger", found[0].id
        extra = res.get("extra")
        return "unread", ("PoB left over: " + str(extra)) if extra and res.get("mods") else "PoB parses nothing"
    names = [p.get("name") for p in res.get("parsed") or [] if p.get("name")]
    if missing := cov.unread(names, reads()):
        if entry := ledger.parsed_unused(line):
            return "ledger", entry.id
        return "half-read", "parsed into " + ", ".join(missing) + ", which no calculation reads"
    if item is not None and not item.get("read"):
        if ITEM_CONTEXT.search(line):
            return "item-context", "a local line whose effect needs a slot, sockets or requirements a minimal item lacks"
        return "item-unread", ("a local line: parses, but no built item (" + ", ".join(ITEM_BASES) + ") changes with "
                               "it (its slot may be another class; check by hand)")
    return "pob", ", ".join(sorted(set(names)))[:200]


def classify(parse_file: Path, out: Path, sources: dict[str, list[str]] | None = None) -> list[dict]:
    doc = json.loads(parse_file.read_text(encoding="utf-8"))
    rows = []
    for line, res in sorted(doc["results"].items()):
        status, why = line_status(line, res)
        w, kind = weight(line)
        rows.append({"rank": w if status in ("unread", "half-read", "item-unread") else 1 if status == "item-context"
                     else 0, "kind": kind, "status": status,
                     "line": line, "why": why, "sources": "; ".join((sources or {}).get(line, []))[:300]})
    joined_cover(rows)
    rows.sort(key=lambda r: (-r["rank"], r["status"], r["line"]))
    write_tsv(out / "lines_status.tsv", rows, ["rank", "kind", "status", "line", "why", "sources"])
    return rows


def run_probe(lines_file: Path, parse_file: Path, job: str, label: str) -> int:
    """The parse step through the probe server (one slot; falls back to a queue booking under `job`)."""
    env = dict(os.environ)
    env.setdefault("UV_NO_SYNC", "1")
    env["PYTHONPATH"] = str(ROOT)
    cmd = [sys.executable, str(ROOT / "tools" / "probe.py"), job, "10", label, "--", "uv", "run", "python", "-X",
           "utf8", str(ROOT / "tools" / "readiness10.py"), "parse", "--lines", str(lines_file), "--parse-out",
           str(parse_file)]
    print("probe:", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=str(ROOT), env=env).returncode


# ---------------------------------------------------------------------------------------------------- report

def write_tsv(path: Path, rows: list[dict], cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(cols) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(c, "")).replace("\t", " ").replace("\n", " / ") for c in cols) + "\n")


def report(out: Path, old: str, new: str, parts: dict[str, list[dict]]) -> None:
    md = [f"# 1.0 readiness: {new} against {old}", "", f"Made {time.strftime('%Y-%m-%d %H:%M')} by tools/readiness10.py "
          "(GAP1). Every row of the TSVs here is one gap that counts for NOTHING today without an error. "
          "Ranked damage (3) > defence (2) > other (1) > display (0).", ""]
    if g := parts.get("gems"):
        c = Counter((r["status"], r["kind"]) for r in g)
        md += ["## Gem stats PoB doesn't read (gems_gaps.tsv)", "",
               f"{len(g)} (effect, stat) rows: " + ", ".join(f"{k[0]} {k[1]} {v}" for k, v in sorted(c.items())), ""]
        md += [f"- {r['status']} `{r['stat']}` on {r['effect']} ({r['gem'] or r['source']}; {r['new']})"
               for r in g[:40] if r["rank"] >= 2]
        md.append("")
    if gr := parts.get("granted"):
        md += ["## Skills PoB doesn't have (granted_gaps.tsv)", "",
               f"{len(gr)} effects ({sum(1 for r in gr if r['new_in_data'])} new in the data):", ""]
        md += [f"- {r['effect']} ({r['gem'] or r['source']})" for r in gr if r["new_in_data"]][:60]
        md.append("")
    if t := parts.get("types"):
        md += ["## New skill types / tags / domains / tables (types_gaps.tsv)", ""]
        md += [f"- {r['what']} {r['id']}{'' if r['new_in_data'] else ' (already in 0.5)'}" for r in t][:80]
        md.append("")
    if m := parts.get("mods"):
        md += ["## Mods with lines 0.5 didn't render (mods_new.tsv)", "",
               f"{len(m)} mods, {sum(len(r['lines']) for r in m)} lines; {sum(1 for r in m if r['silent_stats'])} "
               "mods with a stat no description renders (hidden: check by hand).", ""]
        silent = Counter(s for r in m for s in r["silent_stats"] if "zero-value" not in s)
        ranked = sorted(silent, key=lambda s: (-weight(s.split(" (")[0])[0], s))
        md += ["Stats no line shows (a hidden stat moves numbers only if PoB's own mod data or our ledger has it; "
               "handler:<x> = a roll-indexed name statdesc can't look up), damage / defence first:", ""]
        md += [f"- {s} on {silent[s]} mod(s)" for s in ranked if weight(s.split(" (")[0])[0] >= 2][:40]
        md.append("")
    if ls := parts.get("lines"):
        c = Counter(r["status"] for r in ls)
        md += ["## The lines through PoB and our ledger (lines_status.tsv)", "",
               ", ".join(f"{k} {v}" for k, v in sorted(c.items())), ""]
        md += [f"- {r['status']} [{r['kind']}] {r['line']}  ({r['why'][:120]})" for r in ls
               if r["status"] in ("unread", "half-read") and r["rank"] >= 2][:80]
        md.append("")
    (out / "READINESS.md").write_text("\n".join(md), encoding="utf-8")
    print("wrote", out / "READINESS.md")


# ---------------------------------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("step", choices=["gems", "granted", "types", "mods", "parse", "classify", "lines", "all"])
    ap.add_argument("--old", help="the 0.5 data folder (data/snapshot-26744644)")
    ap.add_argument("--new", help="the new data folder")
    ap.add_argument("--out", help="output folder")
    ap.add_argument("--lines", help="a JSON list of lines (parse / lines)")
    ap.add_argument("--parse-out", help="where parse writes PoB's answers")
    ap.add_argument("--job", default="POE2T20000", help="queue id if the probe falls back to a booking")
    ap.add_argument("--pob-src", help="a PoB src folder to read skills / stat maps from (default: the vendor pin; e.g. "
                                      "PBEXPORT1's regenerated data). The parse step always uses the engine's own PoB.")
    a = ap.parse_args(argv)
    if a.pob_src:
        global POB_SRC
        POB_SRC = Path(a.pob_src)
        if not (POB_SRC / "Data" / "SkillStatMap.lua").exists():
            raise SystemExit(f"{POB_SRC}: no Data/SkillStatMap.lua (not a PoB src folder)")
    if a.step == "parse":
        parse(Path(a.lines), Path(a.parse_out))
        return 0
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    old = Data(a.old) if a.old else None
    new = Data(a.new) if a.new else None
    parts: dict[str, list[dict]] = {}
    if a.step in ("gems", "all"):
        parts["gems"] = gems(old, new, out)
    if a.step in ("granted", "all"):
        parts["granted"] = granted(old, new, out)
    if a.step in ("types", "all"):
        parts["types"] = types(old, new, out)
    if a.step in ("mods", "all"):
        parts["mods"] = mods(old, new, out)
    lines_file = Path(a.lines) if a.lines else out / "lines.json"
    parse_file = out / "lines_parse.json"
    sources_file = lines_file.with_name("sources.json")
    sources = json.loads(sources_file.read_text(encoding="utf-8")) if sources_file.exists() else None
    if a.step in ("lines", "all"):
        if run_probe(lines_file.resolve(), parse_file.resolve(), a.job, f"GAP1: readiness10 parse {out.name}") != 0:
            print("the parse step failed: see the probe output above; re-run with step classify once it has run")
        else:
            parts["lines"] = classify(parse_file, out, sources)
    if a.step == "classify":
        parts["lines"] = classify(parse_file, out, sources)
    report(out, a.old or "-", a.new or (a.lines or "-"), parts)
    for k, v in parts.items():
        print(f"{k}: {len(v)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
