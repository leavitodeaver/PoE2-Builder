"""Compare two game-data folders (DIFF1, 10 Dec 2026): what a new game build changed, so nothing gets overlooked.

    python tools/gamediff.py OLD NEW --out DIR [--notes 1.0.0.md] [--recheck DIR] [--code builder --code tools]

OLD / NEW: a data/game-<build> export (python -m builder.data.gamefiles: ~60 tables) or a data/snapshot-<build> full
snapshot (tools/datamine/export_full.mjs: every table the dat-schema covers, the client's text files, the file index).
Writes DIR/gamediff.json (everything, machine-readable) and DIR/gamediff.md (readable, grouped by domain).

What it compares:
- tables (tables/*.json): rows matched by a natural key: the Id column, else a column the dat-schema marks unique,
  else a pair (first column + an integer column, e.g. GrantedEffectsPerLevel's effect + level), each only if unique on
  BOTH sides; else rows are matched by content (ADDED / REMOVED only). Every foreign-row value is RESOLVED to the
  referenced row's key before comparing, so rows inserted in another table don't show as changes. ADDED / REMOVED /
  CHANGED rows, field by field (old -> new). Schema changes: columns added / removed / retyped between the two schemas,
  columns one side's exporter left out, row width.
- stat descriptions (files/**/*.csd): per description (keyed by its stat ids), the English lines (ranges, text,
  handlers): ADDED / REMOVED / CHANGED; no_description lines.
- the passive tree graph (files/**/passiveskillgraph.psg): nodes added / removed / moved (group position, orbit,
  orbit position) / relinked.
- other text files both sides exported (.ot / .it / .act / .gt / ...): changed files with their changed lines.
- the file index (index/paths.tsv, full snapshots only): files added / removed / resized, by folder.
Each table / field is tagged with whether OUR CODE reads it (its name is a word in the --code folders' .py / .lua /
.mjs / .js files: a name match, not a proof of use). With --notes / --recheck, each change is matched by the names it
carries (its key, name fields, and the names of the rows it points to, two steps deep) to patch-note lines and re-check
lines; changes neither mentions are listed as the ones to look at first.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import struct
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME_FIELDS = ("Id", "Name", "DisplayedName", "DisplayName", "Text", "Title", "Text2")
MAX_NOTE_HITS = 12  # a name found on more note lines than this is too generic to tie a change to a line
TEXT_EXTS = {".ot", ".it", ".act", ".gt", ".geal", ".slg", ".json", ".pjd"}

DOMAINS = [
    ("skills & supports", r"^(SkillGem|GrantedEffect|ActiveSkill|SupportGem|IndexableSupport|GemEffects|GemTags|"
                          r"UncutGems|ItemInherentSkills|ModGrantedSkills|CharacterShapeShift|CharacterMeleeSkills|"
                          r"Buff|Skill|Gem|Minion|Projectile|Totem|Trigger|Ailment|Aura|Curse|EffectDriven)"),
    ("mods & item affixes", r"^(Mods|ModType|ModFamily|ModSell|ModEquivalenc|Tags|SoulCore|Expedition2Runes|Essence|"
                            r"Rune|Idol|Implicit|Corruption|Desecrat|Abyss|Weighting)"),
    ("uniques", r"^(Unique|Words|Incursion2MutatedUnique)"),
    ("bases", r"^(BaseItemTypes|ItemClass|ArmourTypes|WeaponTypes|ShieldTypes|Flask|UtilityFlask|Charm|ItemSpirit|"
              r"ItemSet|Item)"),
    ("passives & ascendancies", r"^(Passive|Ascendancy|Characters|Alternate|ClassPassive|AscendancyPassive)"),
    ("stats", r"^(Stats|KeywordPopups|Stat)"),
    ("monsters / bosses", r"^(Monster|Boss|Pinnacle|GeometryAttack|GroundEffect|RogueExile|Beast|Spectre|Tamed|NPC)"),
    ("crafting", r"^(Craft|Currency|Blight|Harvest|Recipe|Salvage|Ritual|Omen|Distilled|Catalyst|Expedition2Recipe|"
                 r"Incursion2Crafting|Reforg|Vaal)"),
]


def domain_of(table: str) -> str:
    for name, pattern in DOMAINS:
        if re.match(pattern, table, re.IGNORECASE):
            return name
    return "other"


# ---------------------------------------------------------------- folders

class Side:
    """One game-data folder: its tables (loaded on demand), schema, export reports and exported files."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.tables_dir = self.folder / "tables"
        self.tables = {p.stem: p for p in self.tables_dir.glob("*.json")} if self.tables_dir.is_dir() else {}
        self._lower = {k.lower(): k for k in self.tables}
        schema_path = self.folder / "schema.min.json"
        self.schema = {}
        if schema_path.exists():
            raw = json.loads(schema_path.read_text(encoding="utf-8"))
            for t in raw["tables"]:
                if t["name"] not in self.schema or t.get("validFor", 0) & 2:
                    self.schema[t["name"]] = t
        self.report = {}
        for name in ("export-report.json", "export-report-tables.json"):
            p = self.folder / name
            if p.exists():
                self.report.update(json.loads(p.read_text(encoding="utf-8")).get("tables", {}))
        files = self.folder / "files"
        self.files = {}
        if files.is_dir():
            for p in files.rglob("*"):
                if p.is_file():
                    self.files[p.relative_to(files).as_posix().lower()] = p
        self._rows: dict[str, list] = {}
        self._text: dict[str, str] = {}

    def knows_absent(self, table: str) -> bool:
        """True when this side's export proves the game lacks the table: a full snapshot (it read the whole index), or
        a table export that asked for it and found it missing."""
        if (self.folder / "index" / "paths.tsv").exists():
            return True
        return "not in the game files" in str(self.report.get(table, {}).get("error", ""))

    def table_name(self, name: str) -> str | None:
        return self._lower.get(name.lower())

    def text(self, table: str) -> str:
        if table not in self._text:
            self._text[table] = self.tables[table].read_text(encoding="utf-8")
        return self._text[table]

    def rows(self, table: str) -> list[dict]:
        if table not in self._rows:
            self._rows[table] = json.loads(self.text(table))
        return self._rows[table]

    def drop(self, table: str) -> None:
        self._rows.pop(table, None)
        self._text.pop(table, None)

    def columns(self, table: str) -> list[dict]:
        """The schema's columns: name (or _unnamed<i>), type, array, interval, references (a table name or None)."""
        t = self.schema.get(table)
        if t is None:
            return []
        out = []
        for i, c in enumerate(t["columns"]):
            ref = (c.get("references") or {}).get("table")
            if c["type"] == "row" and not ref:
                ref = table
            out.append({"name": c["name"] or f"_unnamed{i}", "type": c["type"], "array": c["array"],
                        "interval": c.get("interval", False), "unique": c.get("unique", False),
                        "references": ref if c["type"] in ("row", "foreignrow") else None})
        return out


# ---------------------------------------------------------------- keys and labels

class Pair:
    """The two sides, the key chosen for each table (the same on both), and every row's label (its resolved key)."""

    def __init__(self, old: Side, new: Side):
        self.old, self.new = old, new
        self.keys: dict[str, dict] = {}
        self.labels: dict[tuple[int, str], list[str]] = {}
        self._busy: set = set()

    def side(self, s: int) -> Side:
        return self.old if s == 0 else self.new

    def refs(self, table: str) -> dict[str, str]:
        """Column -> referenced table, from the new schema, else the old."""
        cols = self.new.columns(table) or self.old.columns(table)
        return {c["name"]: c["references"] for c in cols if c["references"]}

    def present(self, table: str) -> list[int]:
        return [s for s in (0, 1) if table in self.side(s).tables]

    def key(self, table: str) -> dict:
        """{"kind": "Id" | "unique" | "pair" | "content", "cols": [...]} chosen on every side that has the table."""
        if table in self.keys:
            return self.keys[table]
        self.keys[table] = {"kind": "content", "cols": []}  # a guard while it is worked out (cycles)
        sides = self.present(table)
        cols = self.new.columns(table) or self.old.columns(table)
        rows = {s: self.side(s).rows(table) for s in sides}
        names_everywhere = [c for c in cols if all(rows[s] == [] or c["name"] in rows[s][0] for s in sides)]
        # a key column must not point into a table either side lacks (its raw row numbers aren't comparable)
        scalar = [c for c in names_everywhere if not c["array"] and not c["interval"] and not (
            c["references"] and (self.old.table_name(c["references"]) is None
                                 or self.new.table_name(c["references"]) is None))]
        candidates = []
        if any(c["name"] == "Id" for c in scalar):
            candidates.append(("Id", ["Id"]))
        candidates += [("unique", [c["name"]]) for c in scalar if c["unique"] and c["name"] != "Id"]
        candidates += [("text", [c["name"]]) for c in scalar if c["type"] == "string" and c["name"] != "Id"]
        if scalar:
            first = scalar[0]["name"]
            ints = [c for c in scalar[1:] if c["type"] in ("i32", "u32", "i16", "u16", "enumrow")]
            # a Level / *Level / Index column first (AUDIT74 NIT): the natural second half of a per-level key
            ints.sort(key=lambda c: not re.search(r"Level$|^Index$", c["name"]))
            candidates += [("pair", [first, c["name"]]) for c in ints]
        chosen = {"kind": "content", "cols": []}
        for kind, kc in candidates:
            if all(self._unique(s, table, kc) for s in sides):
                chosen = {"kind": kind, "cols": kc}
                break
        self.keys[table] = chosen
        return chosen

    def _unique(self, s: int, table: str, kc: list[str]) -> bool:
        rows = self.side(s).rows(table)
        if not rows:
            return True
        raw = [tuple(r.get(c) for c in kc) for r in rows]
        if any(v is None or v == "" for t in raw for v in t[:1]):
            return False
        if len(set(raw)) != len(raw):
            return False
        refs = self.refs(table)
        if any(refs.get(c) for c in kc):  # resolved labels must stay unique too
            labels = [self._key_label(s, table, r, kc) for r in rows]
            return len(set(labels)) == len(labels)
        return True

    def _key_label(self, s: int, table: str, row: dict, kc: list[str]) -> str:
        refs = self.refs(table)
        parts = []
        for c in kc:
            v = row.get(c)
            parts.append(self.ref_label(s, refs[c], v) if refs.get(c) else str(v))
        return "|".join(parts)

    def ref_label(self, s: int, table: str, idx) -> str:
        """The label of row idx of table on side s; "#<idx>" when that table isn't exported (blind: compared raw)."""
        if idx is None:
            return "null"
        side = self.side(s)
        name = side.table_name(table)
        # a table EITHER side lacks: raw row numbers on both sides, so both read alike (blind, said in the report)
        if name is None or not isinstance(idx, int) or self.old.table_name(table) is None                 or self.new.table_name(table) is None:
            return f"{table}#{idx}"
        labels = self.row_labels(s, name)
        return labels[idx] if 0 <= idx < len(labels) else f"{name}#{idx}(out of range)"

    def row_labels(self, s: int, table: str) -> list[str]:
        k = (s, table)
        if k in self.labels:
            return self.labels[k]
        if k in self._busy:  # a reference cycle: raw indexes inside it
            return [f"{table}#{i}" for i in range(len(self.side(s).rows(table)))]
        self._busy.add(k)
        try:
            key = self.key(table)
            rows = self.side(s).rows(table)
            if key["kind"] == "content":
                out = []
                common = self.common_columns(table)
                counted = {c["name"] for c in (self.new.columns(table) or self.old.columns(table)) if c["type"] == "array"}
                for r in rows:
                    body = self.resolve_row(s, table, r)  # references resolved (a cycle: raw row numbers)
                    body = {c: (f"len={len(v)}" if c in counted and isinstance(v, list) else v)
                            for c, v in body.items() if common is None or c in common}
                    body = json.dumps(body, sort_keys=True, ensure_ascii=False)
                    out.append(f"{table}~{hashlib.sha1(body.encode('utf-8')).hexdigest()[:10]}")
            else:
                out = [self._key_label(s, table, r, key["cols"]) for r in rows]
            self.labels[k] = out
            return out
        finally:
            self._busy.discard(k)

    def common_columns(self, table: str) -> set | None:
        """The columns both sides exported (None: one side has no rows to tell)."""
        ro = self.old.rows(table) if table in self.old.tables else []
        rn = self.new.rows(table) if table in self.new.tables else []
        if not ro or not rn:
            return None
        return set(ro[0]) & set(rn[0])

    def resolve_row(self, s: int, table: str, row: dict, shallow: bool = False) -> dict:
        """The row with every foreign-row value replaced by the referenced row's label (shallow: raw "T#i" labels,
        used for content hashes so a hash never waits on another table's labels)."""
        refs = self.refs(table)
        out = {}
        for c, v in row.items():
            if c == "_index":
                continue
            t = refs.get(c)
            if t:
                f = (lambda i, t=t: f"{t}#{i}") if shallow else (lambda i, t=t: self.ref_label(s, t, i))
                v = [f(i) for i in v] if isinstance(v, list) else f(v) if v is not None else None
            out[c] = v
        return out


# ---------------------------------------------------------------- table diff

def diff_table(pair: Pair, table: str) -> dict:
    sides = pair.present(table)
    out = {"table": table, "domain": domain_of(table), "added": [], "removed": [], "changed": [], "schema": [],
           "key": None, "rows": {}, "blind_changed": {"count": 0, "fields": [], "examples": []}}
    # a table one side lacks was added / removed by the GAME only if that side's export saw the whole game (a full
    # snapshot) or looked for it and didn't find it; else that side's export just didn't ask for it
    if sides == [1]:
        out["status"] = "table added" if pair.old.knows_absent(table) else "only the new side exported it"
    elif sides == [0]:
        out["status"] = "table removed" if pair.new.knows_absent(table) else "only the old side exported it"
    else:
        out["status"] = "both"
    out["schema"] = schema_changes(pair, table)
    for s in sides:
        out["rows"]["old" if s == 0 else "new"] = len(pair.side(s).rows(table))
    if out["status"] != "both":
        return out
    if pair.old.text(table) == pair.new.text(table) and all(
            pair.side(0).table_name(t) is None or pair.side(1).table_name(t) is None
            or pair.row_labels(0, pair.side(0).table_name(t)) == pair.row_labels(1, pair.side(1).table_name(t))
            for t in set(pair.refs(table).values())):
        out["key"] = pair.key(table)
        return out  # same bytes and every table it points to has the same labels: nothing changed
    key = pair.key(table)
    out["key"] = key
    lo, ln = pair.row_labels(0, table), pair.row_labels(1, table)
    ro, rn = pair.old.rows(table), pair.new.rows(table)
    common = [c for c in ro[0] if c != "_index" and rn and c in rn[0]] if ro else []
    if key["kind"] == "content":
        left_new, left_old = Counter(ln), Counter(lo)  # multisets: a row matched once per copy
        for i, label in enumerate(lo):
            if left_new[label] > 0:
                left_new[label] -= 1
            else:
                out["removed"].append({"key": f"#{i}", "row": pair.resolve_row(0, table, ro[i])})
        for i, label in enumerate(ln):
            if left_old[label] > 0:
                left_old[label] -= 1
            else:
                out["added"].append({"key": f"#{i}", "row": pair.resolve_row(1, table, rn[i])})
        return out
    # a column pointing into a table one side didn't export compares raw row numbers, which shift when that table
    # gains a row: a change found ONLY in such columns is counted apart (blind_changed), not listed as a change
    refs = pair.refs(table)
    blind = {c for c, t in refs.items() if pair.old.table_name(t) is None or pair.new.table_name(t) is None}
    out["blind_changed"]["fields"] = sorted(blind & set(common))
    io = {label: i for i, label in enumerate(lo)}
    inew = {label: i for i, label in enumerate(ln)}
    for label, i in io.items():
        if label not in inew:
            out["removed"].append({"key": label, "row": pair.resolve_row(0, table, ro[i])})
    for label, i in inew.items():
        if label not in io:
            out["added"].append({"key": label, "row": pair.resolve_row(1, table, rn[i])})
            continue
        a = pair.resolve_row(0, table, ro[io[label]])
        b = pair.resolve_row(1, table, rn[i])
        fields = [{"field": c, "old": a.get(c), "new": b.get(c)} for c in common if not same(a.get(c), b.get(c))]
        if fields and all(f["field"] in blind for f in fields):
            out["blind_changed"]["count"] += 1
            if len(out["blind_changed"]["examples"]) < 5:
                out["blind_changed"]["examples"].append({"key": label, "fields": fields})
        elif fields:
            for f in fields:
                if f["field"] in blind:
                    f["blind"] = True
            out["changed"].append({"key": label, "fields": fields})
    return out


def same(a, b) -> bool:
    """Equal values, where an array of unknown element type exported as "len=N" (export_full.mjs) equals any list of
    N elements (export.mjs reads such an array as [] when it is empty)."""
    if a == b:
        return True
    for x, y in ((a, b), (b, a)):
        if isinstance(x, str) and x.startswith("len=") and isinstance(y, list):
            return x == f"len={len(y)}"
    return False


def schema_changes(pair: Pair, table: str) -> list[dict]:
    out = []
    co = {c["name"]: c for c in pair.old.columns(table)}
    cn = {c["name"]: c for c in pair.new.columns(table)}
    if co and cn:
        for n in cn:
            if n not in co:
                out.append({"kind": "column added", "column": n, "type": cn[n]["type"]})
        for n in co:
            if n not in cn:
                out.append({"kind": "column removed", "column": n, "type": co[n]["type"]})
            elif (co[n]["type"], co[n]["array"], co[n]["references"]) != (cn[n]["type"], cn[n]["array"], cn[n]["references"]):
                out.append({"kind": "column retyped", "column": n,
                            "old": [co[n]["type"], co[n]["array"], co[n]["references"]],
                            "new": [cn[n]["type"], cn[n]["array"], cn[n]["references"]]})
    for s, word in ((0, "old"), (1, "new")):
        side = pair.side(s)
        if table in side.tables and side.rows(table):
            exported = set(side.rows(table)[0])
            other = pair.side(1 - s)
            if table in other.tables and other.rows(table):
                missing = sorted(set(other.rows(table)[0]) - exported - {"_index"})
                if missing:
                    out.append({"kind": f"columns only the other side's export has (not in {word})", "columns": missing})
    ro, rn = pair.old.report.get(table, {}), pair.new.report.get(table, {})
    if ro.get("rowLength") and rn.get("rowLength") and ro["rowLength"] != rn["rowLength"]:
        out.append({"kind": "row width", "old": ro["rowLength"], "new": rn["rowLength"]})
    # a column both export but under the same name meaning something else can't be told from here
    return [c for c in out if not (c["kind"].startswith("columns only") and not c.get("columns"))]


# ---------------------------------------------------------------- stat descriptions

def parse_csd(text: str) -> dict:
    """{"descriptions": {stat ids joined by spaces: [English lines]}, "no_description": set, "includes": [...]}."""
    lines = text.splitlines()
    out = {"descriptions": {}, "no_description": set(), "includes": []}
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("no_description"):
            out["no_description"].add(line.split(None, 1)[1] if " " in line else "")
            i += 1
        elif line.startswith("include"):
            out["includes"].append(line)
            i += 1
        elif line.startswith("description"):
            i += 1
            while i < len(lines) and not lines[i].strip():
                i += 1
            if i >= len(lines):
                break
            head = lines[i].split()
            stats = " ".join(head[1:]) if head and head[0].isdigit() else lines[i].strip()
            i += 1
            english = []
            while i < len(lines):
                s = lines[i].strip()
                if s.startswith("lang ") or s.startswith("description") or s.startswith("no_description") \
                        or s.startswith("include"):
                    break
                if s:
                    english.append(s)
                i += 1
            while i < len(lines) and not (lines[i].strip().startswith("description")
                                          or lines[i].strip().startswith("no_description")
                                          or lines[i].strip().startswith("include")):
                i += 1
            key = stats
            n = 2
            while key in out["descriptions"]:  # a stat set described twice (rare): keep both
                key = f"{stats} (#{n})"
                n += 1
            out["descriptions"][key] = english
        else:
            i += 1
    return out


def diff_csd(old_text: str, new_text: str) -> dict:
    a, b = parse_csd(old_text), parse_csd(new_text)
    da, db = a["descriptions"], b["descriptions"]
    return {
        "added": [{"stats": k, "lines": db[k]} for k in db if k not in da],
        "removed": [{"stats": k, "lines": da[k]} for k in da if k not in db],
        "changed": [{"stats": k, "old": da[k], "new": db[k]} for k in db if k in da and da[k] != db[k]],
        "no_description_added": sorted(b["no_description"] - a["no_description"]),
        "no_description_removed": sorted(a["no_description"] - b["no_description"]),
        "includes": {"old": a["includes"], "new": b["includes"]} if a["includes"] != b["includes"] else None,
        "other_languages_changed": old_text != new_text,
    }


def csd_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] == b"\xff\xfe":
        return raw[2:].decode("utf-16-le", errors="replace")
    if raw[1:2] == b"\x00":  # UTF-16 with no byte-order mark (the client's rig .amd files)
        return raw.decode("utf-16-le", errors="replace")
    return raw.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- animation timing (RESEARCH105 R105-12)
# A boss skill's GrantedEffects.Animation -> MonsterVarieties.ACTFiles .act (action -> animation) -> the model's rig
# .amd (each animation's length in ms, once / loop) -> MonsterVarieties.AOFiles .ao (each animation's events: hit
# frames and the like, in seconds). Events of these types only dress the animation (sound, light, particles ...): a
# change to them is COUNTED; every other type (StandardEvent = the hit / use frame, Move, StartTargetUpdate, Face, Poise,
# and any type not named here) is LISTED, so a new kind of event is never hidden.
COSMETIC_EVENTS = {
    "SoundEventType", "SoundParamEventType", "ParticleEffectEventType", "TrailsEffectEventType", "EffectPackEventType",
    "HapticEventType", "LightStateEventType", "ScreenShakeEventType", "DecalEventType", "TimelineParameterEventType",
    "MeleeTrailEventType", "VolumetricEffectEventType", "WindEventType", "CharacterAudioEventType",
    "AnimatedObjectEventType", "AttachedAnimatedObjectEventType", "WeaponAnimationEventType",
}
ANIM_EXTS = {".amd", ".ao"}


def parse_amd(text: str) -> dict:
    """{animation name: {"mode": "once" | "loop" | "loopnoint" | ..., "ms": length}} from a rig .amd's animation list
    (any mode word: AUDIT74 A67-110 found 1,117 'loopnoint' animations a once|loop reading dropped)."""
    return {m.group(1): {"mode": m.group(2), "ms": int(m.group(3))}
            for m in re.finditer(r'"([^"]+)"\s*\n\s*([A-Za-z]\w*)\s*\n\s*(\d+)', text)}


def parse_ao(text: str) -> dict:
    """An .ao: {"events": {(component, animation): [{"type", "name", "time", "end_time"}]}, "rig": the .amd path its
    AnimationController names, "rest": the text outside the event arrays (for a line diff), "errors": [...]}."""
    events, errors, rest, last = {}, [], [], 0
    # whole-line // comments are not game data: dropped first, or a commented-out "//animations = '[" block would
    # start a match that swallows the real array after it (grimcorruptedmutewindbanditman's Melee)
    text = re.sub(r"(?m)^[ 	]*//.*$", "", text)
    for m in re.finditer(r"(\w+)\s*=\s*'(\[.*?\])'", text, re.S):
        rest.append(text[last:m.start()])
        last = m.end()
        comp = re.findall(r"^\s*([A-Za-z_]\w*)\s*\n\s*\{", text[:m.start()], re.M)
        component = comp[-1] if comp else "?"
        # whole-line // comments (commented-out events: 8 Mutewind bandit files), then the client's trailing commas
        body = re.sub(r"(?m)^[ \t]*//.*$", "", m.group(2))
        body = re.sub(r",(\s*[}\]])", r"\1", body)
        try:
            anims = json.loads(body)
        except ValueError as e:
            # (AUDIT74 A67-110) never drop it: its raw text joins "rest", so the line diff still shows a change
            errors.append(f"{component}.{m.group(1)}: {str(e)[:80]}")
            rest.append(f"\n{component}.{m.group(1)} (unparsed) = '{m.group(2)}'\n")
            continue
        for a in anims if isinstance(anims, list) else []:
            if not isinstance(a, dict):
                continue
            evs = events.setdefault((component, str(a.get("name"))), [])
            for e in a.get("events") or []:
                if isinstance(e, dict):
                    # "id" names an event (a parent's, for an override); {"id": N, "delete": true} deletes the
                    # inherited event N (AUDIT74 A67-110: 5,327 in 23 files)
                    evs.append({"type": e.get("type") or ("delete" if e.get("delete") else None), "name": e.get("name"),
                                "time": e.get("time"), "end_time": e.get("end_time"), "id": e.get("id"),
                                "delete": bool(e.get("delete"))})
    rest.append(text[last:])
    rig = re.search(r'metadata\s*=\s*"([^"]+\.amd)"', text)
    return {"events": events, "rig": rig.group(1).lower() if rig else None, "rest": "".join(rest), "errors": errors}


def _event_keys(evs: list[dict]) -> dict:
    """An animation's events by key: an event with an id by (type, "id", id) (a delete: ("delete", "id", id)); the rest
    by (type, name, k), the k-th event of the same type and name."""
    seen, out = Counter(), {}
    for e in evs:
        if e.get("id") is not None:
            out[(e["type"] or "?", "id", e["id"])] = e
            continue
        k = (e["type"], e["name"])
        out[(e["type"], e["name"], seen[k])] = e
        seen[k] += 1
    return out


def diff_amd(old: str, new: str) -> dict:
    a, b = parse_amd(old), parse_amd(new)
    return {"added": {k: b[k] for k in b if k not in a}, "removed": {k: a[k] for k in a if k not in b},
            "changed": [{"animation": k, "old": a[k], "new": b[k]} for k in b if k in a and a[k] != b[k]]}


def diff_ao(old: str, new: str) -> dict:
    a, b = parse_ao(old), parse_ao(new)
    out = {"gameplay": [], "cosmetic": Counter(), "animations_added": [], "animations_removed": [],
           "rig": [a["rig"], b["rig"]] if a["rig"] != b["rig"] else None, "errors": a["errors"] + b["errors"]}
    for key in sorted(set(a["events"]) | set(b["events"])):
        if key not in a["events"]:
            out["animations_added"].append("/".join(key))
        elif key not in b["events"]:
            out["animations_removed"].append("/".join(key))
        ea, eb = _event_keys(a["events"].get(key, [])), _event_keys(b["events"].get(key, []))
        for k in sorted(set(ea) | set(eb), key=str):
            x, y = ea.get(k), eb.get(k)
            if x == y:
                continue
            kind = "added" if x is None else "removed" if y is None else "retimed"
            if k[0] in COSMETIC_EVENTS:
                out["cosmetic"][kind] += 1
                continue
            name = f"id {k[2]}" if k[1] == "id" and not (x or y).get("name") else (x or y).get("name")
            if x and y and (x["time"], x["end_time"]) == (y["time"], y["end_time"]):
                kind = "changed"  # same times, another field (its name, a delete flag ...)
            out["gameplay"].append({"component": key[0], "animation": key[1], "type": k[0] or "?", "name": name,
                                    "n": k[2], "kind": kind, "old": [x["time"], x["end_time"]] if x else None,
                                    "new": [y["time"], y["end_time"]] if y else None,
                                    "delete": [bool(x and x.get("delete")), bool(y and y.get("delete"))]})
    out["cosmetic"] = dict(out["cosmetic"])
    other = diff_text_file(a["rest"], b["rest"], cap=20)
    out["other_lines"] = other if other["plus"] or other["minus"] else None
    return out


def anim_users(side: "Side") -> dict[str, list[str]]:
    """Lower-case .ao / .amd path -> the monsters using it (MonsterVarieties Name, else Id): .ao through AOFiles, .amd
    through the rig its .ao's AnimationController names."""
    if "MonsterVarieties" not in side.tables:
        return {}
    users = defaultdict(set)
    for r in side.rows("MonsterVarieties"):
        who = r.get("Name") or r.get("Id") or "?"
        for f in r.get("AOFiles") or []:
            if isinstance(f, str):
                users[f.lower()].add(who)
    for ao, names in list(users.items()):
        p = side.files.get(ao)
        if p is not None:
            rig = parse_ao(csd_text(p))["rig"]
            if rig:
                users[rig].update(names)
    return {k: sorted(v) for k, v in users.items()}


def has_anim_set(side: "Side") -> bool:
    return (side.folder / "export-report-anim-ao.json").exists() and (side.folder / "export-report-anim-amd.json").exists()


# ---------------------------------------------------------------- passive tree graph

def parse_psg(psg: bytes) -> dict:
    """Nodes of a PoE2 passive graph (builder.data.liveness.graph_nodes' layout): {node id: {"group": g, "x", "y",
    "radius", "position", "links": {node id: curvature}}} plus "roots"."""
    for start in range(1, 64):
        roots = struct.unpack_from("<I", psg, start)[0]
        if 0 < roots < 64 and all(struct.unpack_from("<I", psg, start + 8 + 8 * i)[0] == 0 for i in range(roots)):
            break
    else:
        raise ValueError("no root list in the passive graph")
    root_ids = [struct.unpack_from("<I", psg, start + 4 + 8 * i)[0] for i in range(roots)]
    pos = start + 4 + 8 * roots
    groups = struct.unpack_from("<I", psg, pos)[0]
    pos += 4
    nodes = {}
    for g in range(groups):
        x, y = struct.unpack_from("<ff", psg, pos)
        pos += 17
        count = struct.unpack_from("<I", psg, pos)[0]
        pos += 4
        for _ in range(count):
            node, radius, position, links = struct.unpack_from("<IIII", psg, pos)
            pos += 16
            linked = {}
            for _ in range(links):
                other, curve = struct.unpack_from("<Ii", psg, pos)
                linked[other] = curve
                pos += 8
            nodes[node] = {"group": g, "x": round(x, 2), "y": round(y, 2), "radius": radius, "position": position,
                           "links": linked}
    if pos != len(psg):
        raise ValueError(f"passive graph layout changed: read {pos} of {len(psg)} bytes")
    return {"roots": root_ids, "nodes": nodes}


def diff_psg(old: bytes, new: bytes, names: dict[int, str] | None = None) -> dict:
    a, b = parse_psg(old)["nodes"], parse_psg(new)["nodes"]
    names = names or {}
    label = lambda n: f"{n} {names[n]}" if n in names else str(n)
    out = {"added": [label(n) for n in sorted(set(b) - set(a))], "removed": [label(n) for n in sorted(set(a) - set(b))],
           "moved": [], "relinked": []}
    for n in sorted(set(a) & set(b)):
        pa = (a[n]["x"], a[n]["y"], a[n]["radius"], a[n]["position"])
        pb = (b[n]["x"], b[n]["y"], b[n]["radius"], b[n]["position"])
        if pa != pb:
            out["moved"].append({"node": label(n), "old": pa, "new": pb})
        la, lb = set(a[n]["links"]), set(b[n]["links"])
        if la != lb:
            out["relinked"].append({"node": label(n), "links_added": [label(x) for x in sorted(lb - la)],
                                    "links_removed": [label(x) for x in sorted(la - lb)]})
    return out


# ---------------------------------------------------------------- other files and the index

def diff_text_file(old: str, new: str, cap: int = 60) -> dict:
    a, b = old.splitlines(), new.splitlines()
    lines = [l for l in difflib.unified_diff(a, b, lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
    return {"plus": sum(1 for l in lines if l.startswith("+")), "minus": sum(1 for l in lines if l.startswith("-")),
            "lines": lines[:cap], "cut": max(0, len(lines) - cap)}


def read_paths(path: Path) -> dict[str, int]:
    out = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            p, size, *_ = line.rstrip("\n").split("\t")
            out[p] = int(size)
    return out


def diff_paths(old: dict[str, int], new: dict[str, int], depth: int = 3, cap: int = 40) -> dict:
    by = defaultdict(lambda: {"added": 0, "removed": 0, "resized": 0, "examples": []})
    top = lambda p: "/".join(p.split("/")[:depth])
    for p in new.keys() - old.keys():
        d = by[top(p)]
        d["added"] += 1
        if len(d["examples"]) < cap:
            d["examples"].append("+ " + p)
    for p in old.keys() - new.keys():
        d = by[top(p)]
        d["removed"] += 1
        if len(d["examples"]) < cap:
            d["examples"].append("- " + p)
    for p in old.keys() & new.keys():
        if old[p] != new[p]:
            d = by[top(p)]
            d["resized"] += 1
            if len(d["examples"]) < cap:
                d["examples"].append(f"~ {p} {old[p]} -> {new[p]}")
    return dict(sorted(by.items()))


# ---------------------------------------------------------------- our code

def code_words(roots: list[Path]) -> set[str]:
    words = set()
    for root in roots:
        for ext in ("*.py", "*.lua", "*.mjs", "*.js"):
            for p in root.rglob(ext):
                if any(part in ("node_modules", "__pycache__", ".venv") for part in p.parts):
                    continue
                try:
                    words.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", p.read_text(encoding="utf-8", errors="replace")))
                except OSError:
                    pass
    return words


def read_tag(words: set[str], table: str, field: str | None = None) -> str:
    if table not in words:
        return "not read"
    if field is None:
        return "READ"
    return "READ (table + field)" if field in words else "READ (table; field name not in code)"


# ---------------------------------------------------------------- names, notes, re-check lines

def norm_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_']+", text.lower().replace("’", "'"))


class LineIndex:
    """Word n-grams (1-6) of numbered lines -> line numbers, for finding a name on any line fast."""

    def __init__(self, lines: dict[str, str]):
        self.lines = lines
        self.grams = defaultdict(set)
        for ref, text in lines.items():
            w = norm_words(text)
            for n in range(1, 7):
                for i in range(len(w) - n + 1):
                    self.grams[" ".join(w[i:i + n])].add(ref)

    def find(self, name: str) -> set[str]:
        w = norm_words(name)
        if not w or len(w) > 6:
            return set()
        return self.grams.get(" ".join(w), set())


def note_lines(path: Path) -> dict[str, str]:
    """Patch-note lines by number ("1.0.0 line N"), after the archive's header (its "- Text:" line)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next((i + 1 for i, l in enumerate(lines[:30]) if l.startswith("- Text:")), 0)
    tag = path.stem
    return {f"{tag} line {i + 1}": l for i, l in enumerate(lines) if i >= start and l.strip()}


def recheck_lines(folder: Path) -> dict[str, str]:
    out = {}
    for p in sorted(folder.glob("*.md")):
        for i, l in enumerate(p.read_text(encoding="utf-8").splitlines()):
            if "|" in l and not l.startswith(("---", "what |", "what|")):
                out[f"{p.stem}:{i + 1}"] = l
    return out


def strong_name(name: str) -> bool:
    """A name that ties a change to a line on its own: two or more words, an id (an underscore, a digit or a capital
    inside it), or one word of 7+ letters. One short word ("Dash", "Life") only marks a line as a maybe."""
    w = norm_words(name)
    if len(w) >= 2:
        return True
    return bool(re.search(r"[a-z][A-Z]|_|\d", name)) or len(name) >= 7


def split_id(name: str) -> str | None:
    """An id's words ("DTTSabreSpiderLeap" -> "DTT Sabre Spider Leap"), so ids meet the display names notes use."""
    if " " in name or not re.search(r"[a-z][A-Z]", name):
        return None
    return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|_", " ", name)


def usable_name(name: str) -> bool:
    if not isinstance(name, str) or len(name) < 4 or name.startswith(("Metadata/", "Art/", "#")) or "#" in name:
        return False
    return bool(re.search(r"[A-Za-z]", name))


def display_names(pair: Pair, s: int, table: str, idx: int, depth: int = 2) -> list[str]:
    side = pair.side(s)
    rows = side.rows(table)
    if not (0 <= idx < len(rows)):
        return []
    row = rows[idx]
    out = [row[f] for f in NAME_FIELDS if isinstance(row.get(f), str) and row.get(f)]
    if depth > 0:
        for c, t in pair.refs(table).items():
            v = row.get(c)
            name = side.table_name(t)
            if isinstance(v, int) and name and name != table:
                out += display_names(pair, s, name, v, depth - 1)
    return out


def change_names(pair: Pair, table: str, change: dict, kind: str) -> list[str]:
    names = [change["key"]]
    s = 0 if kind == "removed" else 1
    side = pair.side(s)
    labels = pair.row_labels(s, table) if table in side.tables else []
    try:
        idx = labels.index(change["key"])
    except ValueError:
        idx = None
    if idx is not None:
        names += display_names(pair, s, table, idx)
    seen, out = set(), []
    for n in names:
        for part in str(n).split("|"):
            for v in (part, split_id(part)):
                if v and usable_name(v) and v not in seen:
                    seen.add(v)
                    out.append(v)
    return out


# ---------------------------------------------------------------- the whole diff

def run(old_dir: Path, new_dir: Path, code: list[Path] | None = None, notes: list[Path] | None = None,
        recheck: Path | None = None, tables: list[str] | None = None, log=print) -> dict:
    t0 = time.time()
    old, new = Side(old_dir), Side(new_dir)
    pair = Pair(old, new)
    words = code_words(code or [])
    result = {"old": str(old_dir), "new": str(new_dir), "tables": [], "csd": {}, "psg": None, "files": {},
              "paths": None, "blind": {}, "seconds": {}}

    # ---- tables
    names = sorted(set(old.tables) | set(new.tables), key=str.lower)
    if tables:
        names = [n for n in names if n in tables]
    for i, name in enumerate(names):
        d = diff_table(pair, name)
        d["read"] = read_tag(words, name)
        for c in d["changed"]:
            for f in c["fields"]:
                f["read"] = read_tag(words, name, f["field"])
        if d["added"] or d["removed"] or d["changed"] or d["schema"] or d["status"] != "both"                 or d["blind_changed"]["count"]:
            result["tables"].append(d)
        if (i + 1) % 100 == 0:
            log(f"  {i + 1} / {len(names)} tables ({time.time() - t0:.0f} s)")
    result["seconds"]["tables"] = round(time.time() - t0, 1)

    # ---- blind spots: tables one side couldn't export, or only one side exported
    for s, side in ((0, old), (1, new)):
        bad = {k: v.get("error") for k, v in side.report.items() if v.get("error")}
        counts = {k: v.get("countOnly") for k, v in side.report.items() if v.get("countOnly")}
        tails = {k: v.get("warning") for k, v in side.report.items() if v.get("warning")}
        result["blind"]["old" if s == 0 else "new"] = {"not exported": bad, "array columns read as counts only": counts,
                                                       "row bytes the schema doesn't name": tails,
                                                       "tables": len(side.tables), "files": len(side.files)}
    result["blind"]["tables only one side exported"] = {
        "old only": sorted(set(old.tables) - set(new.tables)), "new only": sorted(set(new.tables) - set(old.tables))}

    # ---- stat descriptions
    t1 = time.time()
    csd_old = {k: p for k, p in old.files.items() if k.endswith(".csd")}
    csd_new = {k: p for k, p in new.files.items() if k.endswith(".csd")}
    for k in sorted(csd_old.keys() | csd_new.keys()):
        if k not in csd_old:
            result["csd"][k] = {"status": "file added", **diff_csd("", csd_text(csd_new[k]))}
        elif k not in csd_new:
            result["csd"][k] = {"status": "file removed", **diff_csd(csd_text(csd_old[k]), "")}
        elif csd_old[k].read_bytes() != csd_new[k].read_bytes():
            d = diff_csd(csd_text(csd_old[k]), csd_text(csd_new[k]))
            if any(d[x] for x in ("added", "removed", "changed", "no_description_added", "no_description_removed",
                                  "includes")):
                result["csd"][k] = {"status": "changed", **d}
            else:
                result.setdefault("csd_translation_only", []).append(k)
    result["seconds"]["csd"] = round(time.time() - t1, 1)

    # ---- passive graph
    psg_o = next((p for k, p in old.files.items() if k.endswith("passiveskillgraph.psg") and k.count("/") <= 1), None)
    psg_n = next((p for k, p in new.files.items() if k.endswith("passiveskillgraph.psg") and k.count("/") <= 1), None)
    if psg_o and psg_n:
        node_names = {}
        if "PassiveSkills" in new.tables:
            node_names = {r.get("PassiveSkillGraphId"): r.get("Name") for r in new.rows("PassiveSkills")}
        if "PassiveSkills" in old.tables:
            for r in old.rows("PassiveSkills"):
                node_names.setdefault(r.get("PassiveSkillGraphId"), r.get("Name"))
        try:
            result["psg"] = diff_psg(psg_o.read_bytes(), psg_n.read_bytes(), node_names)
        except ValueError as e:
            result["psg"] = {"error": str(e)}

    # ---- other text files both sides exported
    t2 = time.time()
    for k in sorted((old.files.keys() | new.files.keys())):
        ext = Path(k).suffix.lower()
        if ext not in TEXT_EXTS:
            continue
        if k not in old.files:
            if (old.folder / "index" / "paths.tsv").exists():
                result["files"][k] = {"status": "file added"}
            else:
                result.setdefault("files_only_new_exported", 0)
                result["files_only_new_exported"] += 1
        elif k not in new.files:
            if (new.folder / "index" / "paths.tsv").exists():
                result["files"][k] = {"status": "file removed"}
            else:
                result.setdefault("files_only_old_exported", 0)
                result["files_only_old_exported"] += 1
        elif old.files[k].read_bytes() != new.files[k].read_bytes():
            result["files"][k] = {"status": "changed", **diff_text_file(csd_text(old.files[k]), csd_text(new.files[k]))}
    result["seconds"]["files"] = round(time.time() - t2, 1)

    # ---- animation timing: rig .amd lengths, .ao events (only where both sides exported the animation set)
    t5 = time.time()
    result["anim"] = {}
    if has_anim_set(old) and has_anim_set(new):
        users = anim_users(new)
        for k, v in anim_users(old).items():
            users.setdefault(k, v)
        for k in sorted(old.files.keys() | new.files.keys()):
            ext = Path(k).suffix.lower()
            if ext not in ANIM_EXTS:
                continue
            entry = None
            if k not in old.files:
                entry = {"status": "file added"}
            elif k not in new.files:
                entry = {"status": "file removed"}
            elif old.files[k].read_bytes() != new.files[k].read_bytes():
                ta, tb = csd_text(old.files[k]), csd_text(new.files[k])
                d = diff_amd(ta, tb) if ext == ".amd" else diff_ao(ta, tb)
                if ext == ".amd" and not (d["added"] or d["removed"] or d["changed"]):
                    d["note"] = "bytes differ, animation lengths the same (bone groups / other lines)"
                entry = {"status": "changed", **d}
            if entry is not None:
                entry["users"] = users.get(k, [])[:8]
                result["anim"][k] = entry
    else:
        result["blind"]["animation timing"] = ("not compared: " + ", ".join(
            w for w, sd in (("old", old), ("new", new)) if not has_anim_set(sd))
            + " side has no animation set (gamefiles --full exports it since 10 Dec)")
    result["seconds"]["anim"] = round(time.time() - t5, 1)

    # ---- the file index
    po, pn = old.folder / "index" / "paths.tsv", new.folder / "index" / "paths.tsv"
    if po.exists() and pn.exists():
        t3 = time.time()
        result["paths"] = diff_paths(read_paths(po), read_paths(pn))
        result["seconds"]["paths"] = round(time.time() - t3, 1)

    # ---- notes and re-check lines
    if notes or recheck:
        t4 = time.time()
        lines = {}
        for n in notes or []:
            lines.update(note_lines(n))
        rl = recheck_lines(recheck) if recheck else {}
        result["mentions"] = match_mentions(pair, result, LineIndex(lines), LineIndex(rl), lines, rl)
        result["seconds"]["mentions"] = round(time.time() - t4, 1)
    result["seconds"]["total"] = round(time.time() - t0, 1)
    return result


def match_mentions(pair: Pair, result: dict, notes: LineIndex, recheck: LineIndex, note_text: dict,
                   recheck_text: dict) -> dict:
    """Each change's names -> note lines / re-check lines; then each line's changes, and the changes nobody mentions."""
    weak_hits = {}

    def hits(index: LineIndex, names: list[str]) -> set[str]:
        """Lines a STRONG name is on (weak names' lines go to weak_hits["last"], shown as maybes)."""
        found, weak = set(), set()
        for n in names:
            refs = index.find(n)
            if 0 < len(refs) <= MAX_NOTE_HITS:
                (found if strong_name(n) else weak).update(refs)
        weak_hits["last"] = weak - found
        return found

    note_to, recheck_to = defaultdict(list), defaultdict(list)
    unmentioned = []
    for d in result["tables"]:
        for kind in ("added", "removed", "changed"):
            for c in d[kind]:
                names = change_names(pair, d["table"], c, kind)
                nh = hits(notes, names)
                weak = weak_hits["last"]
                rh = hits(recheck, names)
                weak |= weak_hits["last"]
                c["names"] = names[:6]
                if weak:
                    c["maybe"] = sorted(weak, key=_ref_order)[:6]
                c["notes"] = sorted(nh, key=_ref_order)
                c["recheck"] = sorted(rh, key=_ref_order)
                ref = f"{d['table']} {kind} {c['key']}"
                for r in nh:
                    note_to[r].append(ref)
                for r in rh:
                    recheck_to[r].append(ref)
                if not nh and not rh:
                    unmentioned.append({"domain": d["domain"], "table": d["table"], "kind": kind, "key": c["key"],
                                        "read": d["read"]})
    # stat descriptions: the stat ids are the names (re-check lines often cite stat ids)
    for f, d in result["csd"].items():
        for kind in ("added", "removed", "changed"):
            for c in d.get(kind, []):
                names = [x for x in c["stats"].split() if not x.isdigit()]
                lines = c.get("lines") or c.get("new") or []
                quoted = [m for l in lines for m in re.findall(r'"([^"]{6,})"', l)]
                nh, rh = hits(notes, names), hits(recheck, names)
                c["recheck"] = sorted(rh, key=_ref_order)
                c["notes"] = sorted(nh, key=_ref_order)
                for r in nh:
                    note_to[r].append(f"{f} {kind} {c['stats']}")
                for r in rh:
                    recheck_to[r].append(f"{f} {kind} {c['stats']}")
                if not nh and not rh:
                    unmentioned.append({"domain": "stats", "table": f, "kind": kind, "key": c["stats"],
                                        "read": "stat descriptions", "text": quoted[:1]})
    return {
        "notes": {r: {"text": note_text[r][:200], "changes": sorted(set(v))[:40], "count": len(set(v))}
                  for r, v in sorted(note_to.items(), key=lambda x: _ref_order(x[0]))},
        "notes_without_a_data_change": sorted((r for r in note_text if r not in note_to and _is_change_line(note_text[r])),
                                              key=_ref_order),
        "recheck": {r: {"text": recheck_text[r][:200], "changes": sorted(set(v))[:40], "count": len(set(v))}
                    for r, v in sorted(recheck_to.items(), key=lambda x: _ref_order(x[0]))},
        "recheck_without_a_data_change": sorted((r for r in recheck_text if r not in recheck_to), key=_ref_order),
        "unmentioned": unmentioned,
    }


def _is_change_line(text: str) -> bool:
    return text.lstrip().startswith("- ")


def _ref_order(ref: str):
    m = re.search(r"(\d+)$", ref)
    return (ref.rsplit(" ", 1)[0] if " line " in ref else ref.split(":")[0], int(m.group(1)) if m else 0)


# ---------------------------------------------------------------- markdown

def fmt(v, cap: int = 160) -> str:
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) <= cap else s[:cap] + "..."


def markdown(result: dict, rows_read: int = 60, rows_unread: int = 8) -> str:
    out = [f"# Game-data diff: {Path(result['old']).name} -> {Path(result['new']).name}", ""]
    tables = result["tables"]
    tot = lambda k: sum(len(d[k]) for d in tables)
    compared = [d for d in tables if not d["status"].startswith("only the")]
    out.append(f"Tables with a change: {len(compared)} (plus {len(tables) - len(compared)} only one side exported); rows added {tot('added')}, removed {tot('removed')}, changed "
               f"{tot('changed')}. Stat-description files changed: {len(result['csd'])}. Other text files changed: "
               f"{len(result['files'])}. Run time {result['seconds'].get('total')} s ({result['seconds']}).")
    out.append("")
    out.append("READ = the table's name is a word in our code (builder/, tools/): a name match, not proof of use. "
               "Within a domain, tables our code reads come first. Full detail: gamediff.json. Columns whose element "
               "type the schema doesn't know ('array') are compared by LENGTH only; the file index (paths.tsv) by path "
               "and SIZE only (a same-size edit of a file not exported as text is not seen).")
    m = result.get("mentions")
    if m:
        un = m["unmentioned"]
        out += ["", "## Changes no patch-note line or re-check line mentions (look here first)", "",
                f"{len(un)} changes carry no name found on any note or re-check line (matching is by names: a change "
                "a note describes in other words lands here too). Read-by-our-code first:", ""]
        by = defaultdict(list)
        for u in un:
            by[(u["read"] != "READ", u["domain"], u["table"])].append(u)
        for (unread, dom, table), items in sorted(by.items()):
            kinds = Counter(u["kind"] for u in items)
            keys = ", ".join(fmt(u["key"], 60) for u in items[:8])
            out.append(f"- {'' if unread else '**READ** '}{dom} / {table}: {dict(kinds)}: {keys}"
                       f"{' ...' if len(items) > 8 else ''}")
    out += ["", "## Blind spots", ""]
    for side in ("old", "new"):
        b = result["blind"].get(side, {})
        out.append(f"- {side}: {b.get('tables')} tables, {b.get('files')} files exported; not exported: "
                   f"{fmt(b.get('not exported'), 400)}; array columns read as counts only: "
                   f"{fmt(b.get('array columns read as counts only'), 300)}")
    one = result["blind"]["tables only one side exported"]
    out.append(f"- tables only one side exported (an exporter difference or a real add / remove: the table status "
               f"says which side had it): old only {len(one['old only'])}, new only {len(one['new only'])}")
    by_domain = defaultdict(list)
    for d in tables:
        by_domain[d["domain"]].append(d)
    order = [n for n, _ in DOMAINS] + ["other"]
    for dom in order:
        everything = by_domain.get(dom, [])
        ds = sorted((d for d in everything if not d["status"].startswith("only the")),
                    key=lambda d: (d["read"] != "READ", d["table"].lower()))
        only = sorted((d for d in everything if d["status"].startswith("only the")), key=lambda d: d["table"].lower())
        if not ds and not only:
            continue
        out += ["", f"## {dom}", ""]
        if only:
            out.append(f"- exported by ONE side only, not compared ({len(only)}): "
                       + ", ".join(f"{d['table']}{' (READ)' if d['read'] == 'READ' else ''}" for d in only))
        for d in ds:
            key = d["key"]["kind"] + (":" + "+".join(d["key"]["cols"]) if d.get("key") and d["key"]["cols"] else "") \
                if d.get("key") else "-"
            out.append(f"### {d['table']} ({d['read']}; {d['status']}; rows {d['rows']}; key {key}): "
                       f"+{len(d['added'])} -{len(d['removed'])} ~{len(d['changed'])}")
            for s in d["schema"]:
                out.append(f"- schema: {fmt(s, 300)}")
            bc = d.get("blind_changed") or {}
            if bc.get("count"):
                out.append(f"- {bc['count']} rows differ ONLY in columns pointing into a table one side didn't export "
                           f"({', '.join(bc['fields'])}): raw row numbers, not compared (a full snapshot resolves them)")
            cap = rows_read if d["read"] == "READ" else rows_unread
            shown = 0
            for kind, sign in (("added", "+"), ("removed", "-"), ("changed", "~")):
                for c in d[kind]:
                    if shown >= cap:
                        break
                    shown += 1
                    tag = ""
                    if c.get("notes") or c.get("recheck"):
                        tag = f" [{', '.join((c.get('notes') or [])[:3] + (c.get('recheck') or [])[:3])}]"
                    if c.get("maybe"):
                        tag += f" [maybe: {', '.join(c['maybe'][:3])}]"
                    if kind == "changed":
                        fields = "; ".join(f"{f['field']}{'' if f.get('read', '').startswith('READ (table + field)') else ''}: "
                                           f"{fmt(f['old'], 80)} -> {fmt(f['new'], 80)}" for f in c["fields"][:6])
                        more = f" (+{len(c['fields']) - 6} fields)" if len(c["fields"]) > 6 else ""
                        out.append(f"- ~ {fmt(c['key'], 80)}{tag}: {fields}{more}")
                    else:
                        names = ", ".join(c.get("names", [])[1:4])
                        out.append(f"- {sign} {fmt(c['key'], 80)}{' (' + names + ')' if names else ''}{tag}")
            total = len(d["added"]) + len(d["removed"]) + len(d["changed"])
            if total > shown:
                out.append(f"- ... {total - shown} more in gamediff.json")
    if result.get("csd_translation_only"):
        out += ["", f"Stat-description files whose ENGLISH lines are unchanged but another language's changed: "
                    f"{len(result['csd_translation_only'])} (listed in gamediff.json csd_translation_only)."]
    if result["csd"]:
        out += ["", "## stats: stat descriptions (English lines)", ""]
        for f, d in result["csd"].items():
            out.append(f"### {f} ({d['status']}): +{len(d['added'])} -{len(d['removed'])} ~{len(d['changed'])}")
            for kind, sign in (("added", "+"), ("removed", "-"), ("changed", "~")):
                for c in d[kind][:25]:
                    text = c.get("new") or c.get("lines") or []
                    old = c.get("old")
                    line = f"- {sign} {fmt(c['stats'], 100)}: {fmt(' / '.join(text), 200)}"
                    if old is not None:
                        line += f" (was: {fmt(' / '.join(old), 200)})"
                    out.append(line)
                if len(d[kind]) > 25:
                    out.append(f"- ... {len(d[kind]) - 25} more {kind}")
            for k in ("no_description_added", "no_description_removed"):
                if d.get(k):
                    out.append(f"- {k}: {fmt(d[k], 300)}")
    if result.get("psg"):
        p = result["psg"]
        out += ["", "## passives & ascendancies: the passive tree graph", ""]
        if p.get("error"):
            out.append(f"- not compared: {p['error']}")
        else:
            out.append(f"- nodes added {len(p['added'])}, removed {len(p['removed'])}, moved {len(p['moved'])}, "
                       f"relinked {len(p['relinked'])}")
            for k in ("added", "removed"):
                if p[k]:
                    out.append(f"- {k}: {fmt(p[k], 600)}")
            for k in ("moved", "relinked"):
                for c in p[k][:30]:
                    out.append(f"- {k}: {fmt(c, 200)}")
    if result.get("anim"):
        an = result["anim"]
        timing = {k: d for k, d in an.items() if d["status"] != "changed" or d.get("changed") or d.get("added")
                  or d.get("removed") or d.get("gameplay") or d.get("animations_added") or d.get("animations_removed")
                  or d.get("rig") or d.get("errors")}
        out += ["", "## monsters / bosses: animation timing (.amd lengths, .ao event times)", "",
                f"{len(an)} animation files differ; {len(timing)} with a timing change (an animation's length, a "
                "gameplay event added / removed / retimed, an animation added / removed). Cosmetic events (sound, "
                "particles, light, ...) are counted only. Users = the MonsterVarieties rows using the file.", ""]
        order = sorted(timing.items(), key=lambda kv: (not kv[1].get("users"), kv[0]))
        for k, d in order[:300]:
            who = f" ({', '.join(d['users'][:4])})" if d.get("users") else ""
            if d["status"] != "changed":
                out.append(f"- {k}{who}: {d['status']}")
                continue
            parts = []
            for c in d.get("changed", []):
                parts.append(f"{c['animation']} {c['old']['ms']} -> {c['new']['ms']} ms"
                             + (f" ({c['old']['mode']} -> {c['new']['mode']})" if c['old']['mode'] != c['new']['mode'] else ""))
            if isinstance(d.get("added"), dict) and d["added"]:
                parts.append("animations added: " + ", ".join(f"{a} {v['ms']} ms" for a, v in list(d["added"].items())[:6]))
            if isinstance(d.get("removed"), dict) and d["removed"]:
                parts.append("animations removed: " + ", ".join(list(d["removed"])[:6]))
            for e in d.get("gameplay", [])[:12]:
                if (e.get("delete") or [False, False]) != [False, False] or e["type"] == "delete":
                    parts.append(f"{e['animation']} deletes inherited event {e['name']}: {e['kind']} "
                                 f"(delete {'yes' if e['delete'][0] else 'no'} -> {'yes' if e['delete'][1] else 'no'})")
                    continue
                parts.append(f"{e['animation']} {str(e['type']).replace('EventType', '')} {e['name']}: {e['kind']} "
                             f"{e['old'][0] if e['old'] else '-'} -> {e['new'][0] if e['new'] else '-'} s")
            if d.get("errors"):
                parts.append("NOT PARSED (compared as text lines: "
                             + (f"+{d['other_lines']['plus']} -{d['other_lines']['minus']}" if d.get("other_lines") else
                                "no line change") + "): " + "; ".join(d["errors"][:4]))
            if d.get("animations_added"):
                parts.append("event lists added: " + ", ".join(d["animations_added"][:6]))
            if d.get("animations_removed"):
                parts.append("event lists removed: " + ", ".join(d["animations_removed"][:6]))
            if d.get("rig"):
                parts.append(f"rig {d['rig'][0]} -> {d['rig'][1]}")
            out.append(f"- {k}{who}: " + fmt("; ".join(parts), 900))
        if len(order) > 300:
            out.append(f"- ... {len(order) - 300} more in gamediff.json (anim)")
    if result["files"]:
        out += ["", "## other text files (.ot / .it / ...)", ""]
        for f, d in list(result["files"].items())[:300]:
            out.append(f"- {f}: {d['status']}" + (f" (+{d['plus']} -{d['minus']} lines)" if d.get("plus") is not None else ""))
    if result.get("paths"):
        out += ["", "## the file index (every file in the client)", ""]
        for top, d in result["paths"].items():
            out.append(f"- {top}: +{d['added']} -{d['removed']} ~{d['resized']}")
    if m:
        out += ["", "## Patch-note lines and the data", "",
                f"{len(m['notes'])} note lines name something the data changed; "
                f"{len(m['notes_without_a_data_change'])} change lines name nothing the data changed (a number the "
                "data holds under another name, a server-side change, or a change these tables don't hold).", ""]
        for r, v in m["notes"].items():
            out.append(f"- {r} ({v['count']}): {fmt(v['text'], 120)} -> {fmt(', '.join(v['changes'][:6]), 240)}")
        out += ["", "## Re-check lines and the data", "",
                "TOUCHED = the data changed something the line names: re-read the line against those changes (it may "
                "settle it). The rest: the data names nothing on them (settle by probe / clip / other source).", ""]
        for r, v in m["recheck"].items():
            out.append(f"- TOUCHED {r} ({v['count']}): {fmt(v['text'], 120)} -> {fmt(', '.join(v['changes'][:6]), 240)}")
        out.append(f"- not touched: {len(m['recheck_without_a_data_change'])} lines: "
                   f"{fmt(', '.join(m['recheck_without_a_data_change']), 2000)}")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("old", type=Path)
    ap.add_argument("new", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--code", type=Path, action="append", help="folders whose code is searched for table / field "
                    "names (default: builder, tools)")
    ap.add_argument("--notes", type=Path, action="append", help="patch-note archive files (lines cited by number)")
    ap.add_argument("--recheck", type=Path, help="the folder of re-check lists (scratch/manager/r10/recheck)")
    ap.add_argument("--tables", nargs="*", help="only these tables")
    a = ap.parse_args(argv)
    code = a.code or [ROOT / "builder", ROOT / "tools"]
    result = run(a.old, a.new, code=code, notes=a.notes, recheck=a.recheck, tables=a.tables)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "gamediff.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, default=sorted), encoding="utf-8")
    (a.out / "gamediff.md").write_text(markdown(result), encoding="utf-8")
    print(f"{len(result['tables'])} tables changed, {len(result['csd'])} stat-description files, "
          f"{len(result['files'])} text files; {result['seconds']}; -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
