r"""The stat id -> PoB-form modifier table for item affixes (ENGINE1, 10 Dec 2026; scratch/engine0/PLAN.md section 5).

builder/engine2/tables/statmap_affix.tsv is DERIVED (tools/engine2/derive_statmap.py), never hand-written. Its unit is one game
description block: the stats the game shows as ONE line (statdesc.Description.stats; usually one stat, e.g.
`base_maximum_life`; sometimes several, e.g. `local_minimum_added_physical_damage + local_maximum_added_physical_damage`).
For a block, PoB's parse of the line is a list of modifiers; each row of the table is one of them, in PoB's order.

Columns (tab-separated, one header line; JSON where a cell is structured):
  stats            the block's stat ids joined by " + " (the key; stat ids hold "+" but never a space)
  semantic         Stats.json Semantic of each stat, "," joined (1 % modifier, 3 value, 4 flag, ...)
  is_local         Stats.json IsLocal per stat ("1"/"0", "," joined); is_weapon_local the same for IsWeaponLocal
  mod_no           the modifier's place in PoB's parse of the line (0-based); "" for a row with no modifier
  how              single: one-stat block, fitted and verified on every recorded value
                   multi: a block of several stats, fitted and verified
                   special: PoB's modifiers don't follow the stat values linearly (their shape changes with the
                            value, or a fit fails): the recorded parses are kept in `note`; a named special case
                   unparsed: PoB doesn't parse the line (supported = false), or the stat makes no line at all
                   unrecorded: PoB reads the block as two lines joined (Item.lua 1239-1251) and that reading isn't
                            recorded yet: re-record (tools/engine2/probe_parse.py) and re-derive
  name, type       PoB's modifier name and type (BASE, INC, MORE, FLAG, OVERRIDE, LIST, MAX)
  flags, keyword_flags      PoB's ModFlag / KeywordFlag bit sets (integers) ...
  flag_names, keyword_flag_names   ... and their names from PoB's Data/Global.lua ("|" joined)
  value            JSON: a number, true, a string, a table, or a linear form {"$lin": {stat: coefficient}, "$c": c}
                   meaning c + sum(coefficient x stat value); the same form may sit anywhere inside `value`, `tags`
                   and `fields` (e.g. a tag's div or limit read from a stat)
  tags             JSON list of PoB's tags, every field kept (type, var, div, limit, stat, threshold, actor ...)
  fields           JSON object of the modifier's other fields, or ""
  variant          "" when the form holds at every value; else the 0-based place of the game's text variant in
                   the description block it holds for (PoB parses text, and the game picks the variant by the stat
                   values, e.g. "Dazes on Hit" at exactly 100% against "N% chance to Daze on Hit")
  evidence         the number of distinct stat value sets the form was verified on (2 = any line fits: weak)
  form             "A" normally; when mods disagree on one block's form, each form gets its own letter and the
                   rows' `conflict` = "yes" (never one picked silently); from_mods says which mods give which form
  conflict         "yes" / ""
  from_mods        the Mods.json / ModItem ids the rows were derived from ("," joined); n_mods their count
  templates        the audit templates of those lines (scratch/manager/pobaudit), "|" joined
  verdicts         the audit verdict class per template (RIGHT / WRONG / CONDITION / NOT-POB / OTHER / none), "|"
  desc             the description block's file:line in the snapshot's stat descriptions
  note             anything else (UNVERIFIED claims are marked so)
"""

from __future__ import annotations

import json
import math
import re
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "builder" / "engine2" / "tables" / "statmap_affix.tsv"  # (tracked: /data/ is git-ignored, junctioned)
COLUMNS = ["stats", "semantic", "is_local", "is_weapon_local", "mod_no", "how", "name", "type", "flags",
           "flag_names", "keyword_flags", "keyword_flag_names", "value", "tags", "fields", "form", "variant", "evidence", "conflict",
           "from_mods", "n_mods", "templates", "verdicts", "desc", "note"]
LIN = "$lin"
NUMBER = re.compile(r"[+-]?\(?-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?\)?")  # builder/ledger/coverage.py's NUMBER


def template(text: str) -> str:
    """The coverage report's / audit's number template of a line (builder/ledger/coverage.template)."""
    return NUMBER.sub("#", text).strip()


# ---------------------------------------------------------------------------------------------------------------
# Modifiers as PoB gives them (tools/engine2/probe_parse.py's `full`), canonical and flattened


def canon(mod: dict) -> dict:
    """One modifier in the table's form: name, type, flags, keywordFlags, value, tags, fields."""
    return {"name": mod["name"], "type": mod["type"], "flags": mod.get("flags", 0) or 0,
            "keywordFlags": mod.get("keywordFlags", 0) or 0, "value": mod.get("value"),
            "tags": mod.get("tags") or [], "fields": mod.get("fields") or {}}


def is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def flatten(obj, path=()):
    """path tuple -> leaf for every leaf of a JSON-like object (dict keys sorted, list places kept)."""
    if isinstance(obj, dict):
        if not obj:
            yield path, "{}"
        for k in sorted(obj):
            yield from flatten(obj[k], path + (k,))
    elif isinstance(obj, list):
        if not obj:
            yield path, "[]"
        for i, x in enumerate(obj):
            yield from flatten(x, path + (i,))
    else:
        yield path, obj


VARYING = ("value", "tags", "fields")
IDENTIFIERS = {"flags", "keywordFlags", "skillType", "type"}  # numbers that name something: part of the shape


def varies(path: tuple, leaf) -> bool:
    return bool(path) and path[0] in VARYING and is_num(leaf) and path[-1] not in IDENTIFIERS


def shape(mod: dict) -> tuple:
    """What must be equal between two parses for them to be one form: every non-number leaf, the paths of the number
    leaves, and the name, type and flag sets."""
    out = []
    for path, leaf in flatten(mod):
        if varies(path, leaf):
            out.append((path, "#"))
        else:
            out.append((path, json.dumps(leaf)))
    return tuple(out)


def numbers(mod: dict) -> dict:
    return {path: float(leaf) for path, leaf in flatten(mod) if varies(path, leaf)}


# ---------------------------------------------------------------------------------------------------------------
# Fitting: each number leaf = c + sum(k_s x stat value), from the recorded points, verified on all of them


def snap(x: float) -> float | int:
    """x to the nearest simple fraction when within 1e-9 (1/60, 0.001 ...), as an int when whole."""
    if abs(x) < 1e-12:
        return 0
    f = Fraction(x).limit_denominator(100000)
    if math.isclose(float(f), x, rel_tol=1e-9, abs_tol=1e-12):
        x = float(f)
    return int(x) if float(x).is_integer() else x


def solve(rows: list[list[float]], rhs: list[float]) -> list[float] | None:
    """Least squares by the normal equations (tiny systems); None if singular."""
    n = len(rows[0])
    a = [[sum(r[i] * r[j] for r in rows) for j in range(n)] for i in range(n)]
    b = [sum(r[i] * y for r, y in zip(rows, rhs)) for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-12:
            return None
        a[col], a[piv] = a[piv], a[col]
        b[col], b[piv] = b[piv], b[col]
        for r in range(n):
            if r != col and a[r][col]:
                f = a[r][col] / a[col][col]
                a[r] = [x - f * y for x, y in zip(a[r], a[col])]
                b[r] -= f * b[col]
    return [b[i] / a[i][i] for i in range(n)]


def fit_leaf(points: list[tuple[dict, float]], stats: list[str]):
    """The SPARSEST linear form fitting every point: a constant, else c + k x one stat, else two stats, ... (so two
    stats that move together, like a minimum and maximum, never share one modifier by a cancelling mix). Returns a
    number, {"$lin": {stat: k}, "$c": c}, or None when no form fits."""
    from itertools import combinations
    moving = [s for s in stats if len({round(p[0].get(s, 0.0), 9) for p in points}) > 1]
    ys = [y for _, y in points]
    if all(math.isclose(y, ys[0], rel_tol=1e-9, abs_tol=1e-9) for y in ys):
        return snap(ys[0])
    for size in range(1, len(moving) + 1):
        for use in combinations(moving, size):
            rows = [[p[0].get(s, 0.0) for s in use] + [1.0] for p in points]
            sol = solve(rows, ys)
            if sol is None:
                continue
            ks, c = [snap(k) for k in sol[:-1]], snap(sol[-1])
            if all(math.isclose(c + sum(k * vals.get(s, 0.0) for k, s in zip(ks, use)), y, rel_tol=1e-7,
                                abs_tol=1e-7) for vals, y in points):
                lin = {s: k for s, k in zip(use, ks) if k != 0}
                return {LIN: lin, "$c": c} if lin else c
    return None


def set_path(obj, path, value):
    for key in path[:-1]:
        obj = obj[key]
    obj[path[-1]] = value


def fit_block(points: list[tuple[dict, list[dict]]], stats: list[str]):
    """points: (stat values read from the line, PoB's canonical modifiers). Returns (forms, None) with one linear
    form per modifier, or (None, why) when PoB's modifiers don't follow the values."""
    shapes = {tuple(shape(m) for m in mods) for _, mods in points}
    if len(shapes) != 1:
        return None, f"PoB's parse changes shape with the value ({len(shapes)} shapes)"
    first = points[0][1]
    one = {tuple(sorted(v.items())) for v, _ in points}
    lone = [s for s in stats if len(one) == 1 and points[0][0].get(s, 0.0) != 0.0]
    forms = []
    for i, mod in enumerate(first):
        form = json.loads(json.dumps(mod))
        for path in numbers(mod):
            leaf = fit_leaf([(vals, numbers(mods[i])[path]) for vals, mods in points], stats)
            if leaf is None:
                return None, f"modifier {i} {mod['name']}: {'.'.join(map(str, path))} isn't linear in the stat values"
            if is_num(leaf) and leaf != 0 and len(lone) == 1 and path[0] == "value" and path[-1] == "value":
                # one value seen: a modifier value read through 0 (k = value / stat), labelled in the table
                leaf = {LIN: {lone[0]: snap(leaf / points[0][0][lone[0]])}, "$c": 0,
                        "$assumed": "one stat value seen: read as proportional (through 0)"}
            set_path(form, path, leaf)
        forms.append(form)
    return forms, None


def evaluate(obj, values: dict[str, float]):
    """A form with its linear leaves worked out for `values` (stat id -> value; missing stats are 0)."""
    if isinstance(obj, dict):
        if LIN in obj:
            return obj["$c"] + sum(k * values.get(s, 0.0) for s, k in obj[LIN].items())
        return {k: evaluate(v, values) for k, v in obj.items()}
    if isinstance(obj, list):
        return [evaluate(x, values) for x in obj]
    return obj


def same(a, b) -> bool:
    """Two canonical modifiers (or lists of them) equal, numbers to 1e-9 relative."""
    if is_num(a) and is_num(b):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


# ---------------------------------------------------------------------------------------------------------------
# The table on disk


def flag_names(src: Path | None = None) -> tuple[dict[int, str], dict[int, str]]:
    """PoB's ModFlag and KeywordFlag bits by value (Data/Global.lua)."""
    src = src or ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "Global.lua"
    text = src.read_text(encoding="utf-8")
    out = []
    for table in ("ModFlag", "KeywordFlag"):
        bits = {}
        for m in re.finditer(rf"^{table}\.(\w+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)", text, re.M):
            bits[int(m.group(2), 0)] = m.group(1)
        out.append(bits)
    return out[0], out[1]


def name_bits(value: int, bits: dict[int, str]) -> str:
    return "|".join(name for bit, name in sorted(bits.items()) if bit and value & bit == bit and bin(bit).count("1") == 1)


def read_table(path: Path = TABLE) -> list[dict]:
    """Plain TSV: the first line names the columns; no quoting; a cell never holds a tab or a line break."""
    lines = path.read_text(encoding="utf-8").splitlines()  # (LF or CRLF: git may check the file out either way)
    head = lines[0].split("\t")
    return [dict(zip(head, line.split("\t"))) for line in lines[1:] if line]


def cell(value) -> str:
    text = str(value)
    if "\t" in text or "\n" in text or "\r" in text:
        raise ValueError(f"a table cell can't hold a tab or a line break: {text[:80]!r}")
    return text


def write_table(rows: list[dict], path: Path = TABLE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = ["\t".join(COLUMNS)] + ["\t".join(cell(row.get(k, "")) for k in COLUMNS) for row in rows]
    path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


class StatMap:
    """The table, keyed by block (`stats`), for applying."""

    def __init__(self, rows: list[dict] | None = None):
        rows = read_table() if rows is None else rows
        self.blocks: dict[str, dict[str, list[dict]]] = {}
        self.how: dict[tuple[str, str], str] = {}
        self.mod_form: dict[tuple[str, str], str] = {}
        self.variant_form: dict[tuple[str, str], str] = {}
        for row in rows:
            key = row["stats"]
            if row.get("variant"):
                self.variant_form[(key, row["variant"])] = row["form"]
            self.how.setdefault((key, row["form"]), row["how"])
            forms = self.blocks.setdefault(key, {})
            forms.setdefault(row["form"], [])
            if row["mod_no"] != "":
                forms[row["form"]].append(row)
            for mod_id in row["from_mods"].split(","):
                if mod_id:
                    self.mod_form[(key, mod_id)] = row["form"]

    def modifiers(self, stats: str, values: dict[str, float], mod_id: str | None = None,
                  variant: int | None = None) -> list[dict] | None:
        """PoB-form modifiers the block `stats` makes for `values`; None if the table can't say (special, unparsed,
        unknown block). A block split by text variant needs `variant` (the game's description picks it from the
        values); where forms conflict, the form of `mod_id` is used, or None without one."""
        forms = self.blocks.get(stats)
        if forms is None:
            return None
        if variant is not None and (stats, str(variant)) in self.variant_form:
            form = self.variant_form[(stats, str(variant))]
        else:
            form = next(iter(forms)) if len(forms) == 1 else self.mod_form.get((stats, mod_id or ""))
        if form is None or self.how[(stats, form)] in ("special", "unparsed", "unrecorded"):
            return None
        out = []
        for row in sorted(forms[form], key=lambda r: int(r["mod_no"])):
            out.append(evaluate({"name": row["name"], "type": row["type"], "flags": int(row["flags"]),
                                 "keywordFlags": int(row["keyword_flags"]), "value": json.loads(row["value"]),
                                 "tags": json.loads(row["tags"]), "fields": json.loads(row["fields"] or "{}")}, values))
        return out


# ---------------------------------------------------------------------------------------------------------------
# The proof: the table applied to each affix line's stat values against PoB's recorded parse of that line

FIX = ROOT / "tests" / "fixtures" / "engine2"


def load_fixtures() -> tuple[dict, dict]:
    join = json.loads((FIX / "affix_join.json").read_text(encoding="utf-8"))
    parse = json.loads((FIX / "pob_parse.json").read_text(encoding="utf-8"))
    return join, parse


def line_units(mod: dict) -> list[tuple[dict, list[int]]]:
    """(the matched description at the top roll, [ModItem line places]) per block of a mod's lines."""
    out, taken = [], set()
    for i, line in enumerate(mod["lines"]):
        if i in taken or not line["hi_match"]:
            continue
        m = line["hi_match"][0]
        places = m.get("joined") or [i]
        taken.update(places)
        out.append((m, places))
    return out


def pob_reading(parts: list[str], parse: dict) -> list[dict] | None:
    """PoB's parses of one block's lines as an item reads them (Classes/Item.lua 1239-1251, ParseRaw): a line
    parseMod leaves unsupported is tried joined with the next line by a space, and the joined parse is taken when it
    parses. None when a reading that needs is not recorded (re-record with tools/engine2/probe_parse.py)."""
    out, i = [], 0
    while i < len(parts):
        if parts[i] not in parse:
            return None
        first = parse[parts[i]]
        if first["supported"] or i + 1 >= len(parts):
            out.append(first)
            i += 1
            continue
        joined = parts[i] + " " + parts[i + 1]
        if joined not in parse:
            return None
        out.append(parse[joined])
        i += 2 if parse[joined]["supported"] else 1
    return out


def joined_texts(parts: list[str]) -> list[str]:
    """The joined lines pob_reading may need for a block of several lines."""
    return [parts[i] + " " + parts[i + 1] for i in range(len(parts) - 1)]


def _affix_reading(rolled: list[str], full: dict):
    """ENGINE1's block reading: (supported = every line parses, PoB's modifiers, places PoB drops) or None."""
    parses = pob_reading(rolled, full)
    if parses is None:
        return None
    return all(p["supported"] for p in parses), [canon(x) for p in parses for x in p["mods"]], []


def prove(join: dict, parse: dict, table: StatMap, reading=None) -> list[dict]:
    """One record per ModItem line block and roll end (lo / hi): the class of the table's answer against PoB's.
    reproduced: equal; unparsed: PoB leaves the line unsupported and the table says unparsed; special: the table
    holds the block as a special case; unrecorded: PoB's reading of the line (a joined pair, Item.lua) isn't in the
    fixture yet; mismatch: anything else (a failure). `reading(rolled lines, full)` -> (supported, canonical PoB
    modifiers, dropped line places) or None; ENGINE1's all-or-nothing reading by default (ENGINE2's item reading,
    which keeps the lines that parse of a partial block: builder/engine2/sources.item_block)."""
    reading = reading or _affix_reading
    full = parse["full"]
    out = []
    for mod_id, mod in sorted(join["mods"].items()):
        if not (mod["in_game"] and mod["in_pob"]):
            continue
        for m, places in line_units(mod):
            key = " + ".join(m["stats"])
            texts = [mod["lines"][j]["text"] for j in places]
            for end in ("lo", "hi"):
                mm = mod["lines"][places[0]][end + "_match"][0]
                rolled = [mod["lines"][j][end] for j in places]
                read = reading(rolled, full)
                if read is None:
                    out.append({"mod": mod_id, "block": key, "texts": texts, "end": end, "values": mm["values"],
                                "supported": None, "how": None, "class": "unrecorded",
                                "templates": [template(t) for t in texts], "dropped": []})
                    continue
                supported, pob, dropped = read
                form = table.variant_form.get((key, str(mm["variant"]))) or table.mod_form.get((key, mod_id))
                how = table.how.get((key, form)) if form else None
                got = table.modifiers(key, mm["values"], mod_id, mm["variant"])
                if supported and got is not None and same(got, pob):
                    cls = "reproduced"
                elif not supported and how == "unparsed":
                    cls = "unparsed"
                elif how == "special":
                    cls = "special"
                else:
                    cls = "mismatch"
                out.append({"mod": mod_id, "block": key, "texts": texts, "end": end, "values": mm["values"],
                            "supported": supported, "how": how, "class": cls,
                            "templates": [template(t) for t in texts], "dropped": [texts[p] for p in dropped]})
    return out
