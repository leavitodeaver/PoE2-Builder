r"""Readings and proofs shared by the non-affix stat tables (ENGINE2, 10 Dec 2026; scratch/engine0/PLAN.md A1 part 2).

ENGINE1's table (statmap_affix.tsv) is one game description block -> PoB-form modifiers, derived from (stat values,
PoB's recorded parse of the same line) pairs. ENGINE2 extends the same method to the other sources:

  statmap_tree.tsv     passive tree + ascendancy nodes (PassiveSkills stats; PoB's TreeData/0_5/tree.json lines)
  statmap_<src>.tsv    uniques, runes / soul cores / idols, jewels (Mods stats; PoB's Data/Mod*.lua / Uniques lines)

Every table has statmap.COLUMNS (one reader, one StatMap); `from_mods` names the source units (a node, a mod Id).

The one thing that differs by source is HOW PoB READS A UNIT'S LINES:
  * an item (Classes/Item.lua 1239-1251): a line parseMod leaves unsupported is tried joined with the NEXT line only
    (statmap.pob_reading);
  * a passive node (Classes/PassiveTree.lua 467-529, ProcessStats): a line parseMod leaves unsupported is tried
    joined with the next 1, 2, ... lines up to the node's last, the first combination that parses wins, and the
    lines it took are skipped (tree_reading below).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from builder.engine2 import statmap as sm

ROOT = Path(__file__).resolve().parents[2]
TABLES = ROOT / "builder" / "engine2" / "tables"
FIX = ROOT / "tests" / "fixtures" / "engine2"


def tree_reading(parts: list[str], parse: dict) -> list[dict] | None:
    """PoB's reading of a node's lines (PassiveTree.lua ProcessStats 479-529), from recorded parseMod answers:
    [{places: [line places], supported, mods}] in order. None when a text it needs isn't recorded."""
    out, i, n = [], 0, len(parts)
    while i < n:
        if parts[i] not in parse:
            return None
        first = parse[parts[i]]
        if read(first):
            out.append({"places": [i], "supported": True, "mods": [unsourced(m) for m in first["mods"]]})
            i += 1
            continue
        took = None
        for end in range(i + 1, n):
            comb = " ".join(parts[i:end + 1])
            if comb not in parse:
                return None
            if read(parse[comb]):
                took = (end, parse[comb])
                break
        if took:
            out.append({"places": list(range(i, took[0] + 1)), "supported": True,
                        "mods": [unsourced(m) for m in took[1]["mods"]]})
            i = took[0] + 1
        else:
            out.append({"places": [i], "supported": False, "mods": []})
            i += 1
    return out


def block_reading(groups: list[dict]) -> dict:
    """PoB's modifiers for one description block from its line groups, as ProcessStats builds a node's list
    (PassiveTree.lua 531-540): every supported group's modifiers, in order; an unsupported line adds nothing and the
    rest still count. `supported` = some line parses; `dropped` = the lines PoB leaves out (a partial block, e.g.
    the Darkness notable's "Damage taken is Reserved from Darkness ..." beside its parsed "You have no Spirit")."""
    ok = [g for g in groups if g["supported"]]
    return {"supported": bool(ok), "mods": [m for g in ok for m in g["mods"]],
            "dropped": [p for g in groups if not g["supported"] for p in g["places"]]}


def read(rec: dict) -> bool:
    """ProcessStats' test (`if not list or extra then` combine): parseMod gave a list and nothing left over. A
    list that is empty still counts (it adds no modifier); recordings without `has_list` fall back to supported."""
    return bool(rec.get("has_list", rec["supported"])) and not rec.get("extra")


def tree_joins(parts: list[str]) -> list[str]:
    """Every combined text tree_reading may ask for: each run of 2+ consecutive lines joined by a space."""
    return [" ".join(parts[i:j]) for i in range(len(parts)) for j in range(i + 2, len(parts) + 1)]


def node_groups(recorded: list[dict]) -> list[dict]:
    """PoB's own reading of a node (the probe's ProcessStats record: per line {supported, combined, mods}) as
    tree_reading's groups: a combined line belongs to the group before it."""
    out = []
    for i, r in enumerate(recorded):
        if r.get("combined"):
            out[-1]["places"].append(i)
            continue
        out.append({"places": [i], "supported": bool(r["supported"]),
                    "mods": [unsourced(m) for m in r["mods"]] if r["supported"] else []})
    return out


def unsourced(mod: dict) -> dict:
    """A tree modifier without its `source` field: ProcessStats sets every node modifier's source to "Tree:<id>"
    (modLib.setSource, PassiveTree.lua 536), over any source the parser gave (e.g. ModParser's "Armour and Energy
    Shield Mastery"), so on a node it says where the modifier came from, never what the line says. Taken out of both
    PoB's node reading and the line parses the tree table is fitted on."""
    fields = {k: v for k, v in (mod.get("fields") or {}).items() if k != "source"}
    out = {k: _untree(v) for k, v in mod.items() if k != "fields"}
    if fields:
        out["fields"] = fields
    return out


def _untree(obj):
    """setSource also marks a LIST modifier's inner modifier (value.mod.source = "Tree:0"): taken out the same way."""
    if isinstance(obj, dict):
        return {k: _untree(v) for k, v in obj.items()
                if not (k == "source" and isinstance(v, str) and v.startswith("Tree:"))}
    if isinstance(obj, list):
        return [_untree(x) for x in obj]
    return obj


NUMSTR = re.compile(r"^-?\d+(?:\.\d+)?$")
STR = "$str"


def strnums(obj, top: bool = True):
    """PoB sometimes keeps a number captured from the line as TEXT (e.g. PercentStat's percent = "8", "Orb Skills
    have +1 to Limit" -> value "1"). In the table such a leaf is {"$str": <number or linear form>}: the number,
    written back as text by unstr(). Applied to a modifier's value / tags / fields."""
    if top and isinstance(obj, dict) and "name" in obj:
        return {k: (strnums(v, False) if k in ("value", "tags", "fields") else v) for k, v in obj.items()}
    if isinstance(obj, dict):
        return {k: strnums(v, False) for k, v in obj.items()}
    if isinstance(obj, list):
        return [strnums(x, False) for x in obj]
    if isinstance(obj, str) and NUMSTR.match(obj):
        return {STR: float(obj)}
    return obj


def unstr(obj):
    """The modifiers as PoB writes them: each {"$str": x} back to its text."""
    if isinstance(obj, dict):
        if set(obj) == {STR} and not isinstance(obj[STR], dict):
            x = obj[STR]
            return str(int(x)) if float(x).is_integer() else repr(float(x))
        return {k: unstr(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [unstr(x) for x in obj]
    return obj


def read_tsv(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    head = lines[0].split("\t")
    return [dict(zip(head, line.split("\t"))) for line in lines[1:] if line]


def write_tsv(path: Path, columns: list[str], rows: list[dict]) -> None:
    out = ["\t".join(columns)] + ["\t".join(sm.cell(r.get(k, "")) for k in columns) for r in rows]
    path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------------------------------------------
# The tree proof: per node, the table's modifiers for each description block against PoB's own ProcessStats reading


def prove_tree(join: dict, nodes: dict, table: sm.StatMap) -> list[dict]:
    """One record per (node, description block or line group): its class.
    reproduced  the table's modifiers equal PoB's for the block's lines (every tag field, numbers to 1e-9)
    unparsed    PoB leaves the block's lines unsupported and the table says unparsed
    special     the table holds the block as a special case (PoB's modifiers aren't linear in the stats)
    nostat      PoB's line has no game stat behind it (a granted skill, skill points: PassiveSkills fields) or no
                game description renders it; listed in statmap_tree_special.tsv with PoB's parse
    crossjoin   PoB joined a line of this block with a line of another block (ProcessStats' combining)
    mismatch    anything else (a failure)"""
    out = []
    for uid, unit in sorted(join["units"].items()):
        if not unit["in_pob"]:
            continue
        rec = nodes.get(uid)
        if rec is None:
            out.append({"unit": uid, "block": "", "texts": [], "class": "mismatch", "why": "node not recorded"})
            continue
        groups = node_groups(rec)
        owner: dict[int, int] = {}
        for g_no, g in enumerate(groups):
            for p in g["places"]:
                owner[p] = g_no
        for blk in unit["blocks"]:
            places = blk["places"]
            texts = [unit["lines"][p]["text"] for p in places]
            base = {"unit": uid, "block": blk["key"], "texts": texts, "values": blk.get("values", {}),
                    "templates": [sm.template(t) for t in texts], "kind": blk["kind"]}
            gs = sorted({owner[p] for p in places})
            if any(not set(groups[g]["places"]) <= set(places) for g in gs):
                out.append({**base, "class": "crossjoin"})
                continue
            reading = block_reading([groups[g] for g in gs])
            supported = reading["supported"]
            pob = [strnums(sm.canon(x)) for x in reading["mods"]]
            base["dropped"] = [unit["lines"][p]["text"] for p in reading["dropped"]]
            if blk["kind"] != "stat":
                out.append({**base, "class": "nostat", "supported": supported})
                continue
            key = blk["key"]
            form = table.variant_form.get((key, str(blk["variant"]))) or table.mod_form.get((key, uid))
            how = table.how.get((key, form)) if form else None
            got = table.modifiers(key, blk["values"], uid, blk["variant"])
            if supported and got is not None and sm.same(got, pob):
                cls = "reproduced"
            elif not supported and how == "unparsed":
                cls = "unparsed"
            elif how == "special":
                cls = "special"
            else:
                cls = "mismatch"
            out.append({**base, "class": cls, "supported": supported, "how": how})
    return out


def load_tree_fixtures() -> tuple[dict, dict, dict]:
    join = json.loads((FIX / "tree_join.json").read_text(encoding="utf-8"))
    rec = json.loads((FIX / "tree_parse.json").read_text(encoding="utf-8"))
    return join, rec["full"], rec["nodes"]
