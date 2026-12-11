r"""ENGINE2 (10 Dec 2026): stat -> modifier tables for the item-mod sources beyond affixes, by ENGINE1's own code
(tools/engine2/derive_statmap.py), pointed at another PoB mod file. Each source is one PoB Data/Mod*.lua whose mods are
keyed by the game's mod Id (every Id joins Mods.json: checked per source by `join`):

  exclusive   ModItemExclusive.lua  unique items' mods (Mods domain 1 / 2 / 11, GenerationType 3)  coverage kind exclusive
  jewel       ModJewel.lua          plain jewel affixes (domain 11)                                   coverage kind jewel
  corrupted   ModCorrupted.lua      corruption implicits (GenerationType 5)                           coverage kind corruption

Stages, per source (from the worktree root):
  python -X utf8 tools/engine2/derive_mods.py join <src>      -> tests/fixtures/engine2/<src>/affix_join.json, lines.json
  (probe)  tools/engine2/probe_mods.py records PoB's parse of every source's lines.json once (pob_parse.json)
  python -X utf8 tools/engine2/derive_mods.py derive <src>    -> builder/engine2/tables/statmap_<src>.tsv, _wrong.tsv,
                                                                 .summary.json
  runes       ModRunes.lua          runes, soul cores, idols, abyssal eyes, congealed mist: keyed by ITEM NAME and SLOT,
                                    not mod Id (below)                                                coverage kind rune

PoB reads an item's lines as ENGINE1's affixes (Classes/Item.lua 1239-1251), but a block keeps the lines that parse
(sources.item_block; ENGINE1's fit, clusters and proof otherwise unchanged).

RUNES. PoB's ModRunes.lua is written by its export script (src/Export/Scripts/soulcores.lua) from the game's
SoulCores (one row per socketable base item: BaseItemTypes name) and SoulCoreStats (one row per (soul core, stat
category): Stats / StatsValues, BondedStats / BondedStatsValues, fixed values), each category spread over PoB's slot
keys by the script's classMap (RUNE_CLASS here, copied from it; any other category: its Id lower-cased). So the join
is (BaseItemTypes name, slot) on both sides; a unit is "<name> (<slot>)" (the regular stats and lines) or "<name>
(<slot>) bonded" (the Bonded ones: a separate unit because 13 units hold the same stat in both parts with different
values). PoB reads each rune line ALONE (Item.lua UpdateRunes 2148-2177: parseMod per label line, no joining with
the next), so runes use item_block with join_next False. Bonded lines are parsed the same way and count only while
the item's Bonded modifiers are unlocked (Item.lua 2231-2245): that is the unit's condition, not the stat's.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import derive_statmap as ds  # noqa: E402

from builder.engine2 import sources  # noqa: E402
from builder.engine2 import statmap as sm  # noqa: E402

DATA = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data"
SOURCES = {"exclusive": ("ModItemExclusive.lua", "exclusive", "Exclusive "),
           "jewel": ("ModJewel.lua", "jewel", "Jewel "),
           "corrupted": ("ModCorrupted.lua", "corruption", "Corruption "),
           "runes": ("ModRunes.lua", "rune", "Runes ")}
JOIN_NEXT = {"runes": False}  # Item.lua reads a rune line alone; other item lines try the next line when unsupported
# PoB's Export/Scripts/soulcores.lua classMap: a SoulCoreStatCategories Id -> PoB's ModRunes slot keys
RUNE_CLASS = {"Martial Weapon": ["weapon"], "Caster Weapon": ["caster"], "Martial Or Caster Weapon": ["weapon", "caster"],
              "Armour": ["armour"], "Wand or Staff": ["wand", "staff"],
              "Maces or Talisman": ["one hand mace", "two hand mace", "talisman"],
              "One Hand Mace or Quarterstaff": ["one hand mace", "quarterstaff"], "Shield or Buckler": ["shield", "buckler"],
              "All": ["weapon", "armour", "caster"], "Quarterstaff or Spear": ["quarterstaff", "spear"],
              "Crossbow Bow or Spear": ["crossbow", "bow", "spear"]}
ORIG_MODITEM = ds.moditem
FIX = ROOT / "tests" / "fixtures" / "engine2"
TABLES = ROOT / "builder" / "engine2" / "tables"


def rune_units_pob() -> dict[str, dict]:
    """PoB's ModRunes.lua: "<name> (<slot>)" and "... bonded" -> {type, lines, statOrder} (the moditem() shape)."""
    import re
    out: dict[str, dict] = {}
    name = slot = None
    part = "normal"
    for raw in (DATA / "ModRunes.lua").read_text(encoding="utf-8").splitlines():
        m = re.match(r'^\t\["(.+)"\] = \{$', raw)
        if m:
            name = m.group(1)
            continue
        m = re.match(r'^\t\t\["(.+)"\] = \{$', raw)
        if m:
            slot, part = m.group(1), "normal"
            out[f"{name} ({slot})"] = {"type": None, "lines": [], "statOrder": []}
            continue
        if slot is None:
            continue
        body = raw.strip()
        if body == "bonded = {":
            part = "bonded"
            out[f"{name} ({slot}) bonded"] = {"type": out[f"{name} ({slot})"]["type"], "lines": [], "statOrder": []}
            continue
        if part == "bonded" and body == "},":
            part = "normal"
            continue
        unit = out[f"{name} ({slot})" + (" bonded" if part == "bonded" else "")]
        m = re.match(r'^type = "(\w+)",$', body)
        if m:
            unit["type"] = m.group(1)
        elif body.startswith('"') and body.endswith('",'):
            unit["lines"].append(body[1:-2].replace('\\"', '"'))
        elif body.startswith("statOrder = {"):
            unit["statOrder"] = [int(x) for x in re.findall(r"\d+", body)]
    return {k: v for k, v in out.items() if v["lines"]}  # (a slot whose regular part is empty: Bonded lines only)


def rune_units_game(stats: list[dict]) -> dict[str, dict]:
    """The game's side, as PoB's export script builds ModRunes (SoulCores x SoulCoreStats x RUNE_CLASS):
    unit -> {gen, stats: [[id, v, v], ...]} (fixed values; rows of one (name, slot) merged in table order)."""
    def table(n):
        return json.loads((ds.TABLES / f"{n}.json").read_text(encoding="utf-8"))
    bases, cores, cats, types = table("BaseItemTypes"), table("SoulCores"), table("SoulCoreStatCategories"), \
        table("SoulCoreTypes")
    out: dict[str, dict] = {}
    for row in table("SoulCoreStats"):
        core = cores[row["SoulCore"]]
        name = bases[core["BaseItemType"]]["Name"].replace("\u00f6", "o").strip()
        if "DNT" in name:
            continue  # (the export script skips them)
        cat = cats[row["StatCategory"]]["Id"]
        kind = types[core["Type"]]["Id"]
        for slot in RUNE_CLASS.get(cat, [cat.lower()]):
            for suffix, ids, vals in (("", "Stats", "StatsValues"), (" bonded", "BondedStats", "BondedStatsValues")):
                pairs = [[stats[s]["Id"], v, v] for s, v in zip(row[ids] or [], row[vals] or [])]
                if pairs:
                    unit = out.setdefault(f"{name} ({slot}){suffix}", {"gen": kind + suffix, "stats": []})
                    unit["stats"] += pairs
    return out


def point(src: str) -> None:
    """Aim ENGINE1's derive_statmap at one source (its module globals)."""
    file, kind, prefix = SOURCES[src]
    ds.MODITEM = DATA / file
    ds.moditem = rune_units_pob if src == "runes" else ORIG_MODITEM
    ds.FIX = FIX / src
    if src == "runes":
        units = rune_units_pob()

        def rune_coverage():
            out: dict[str, list[dict]] = {}
            for rec in json.loads(ds.COVERAGE.read_text(encoding="utf-8"))["records"]:
                if rec.get("source_kind") != kind or not rec["source"].startswith(prefix):
                    continue
                unit = rec["source"][len(prefix):]
                if rec["line"] not in units.get(unit, {}).get("lines", []) and \
                        rec["line"] in units.get(unit + " bonded", {}).get("lines", []):
                    unit += " bonded"
                out.setdefault(unit, []).append({"line": rec["line"], "status": rec["status"],
                                                 "template": rec["template"], "entry": rec.get("entry")})
            return out

        ds.affixes, ds.coverage_lines = rune_units_game, rune_coverage
        return
    ids = set(ds.moditem())

    def affixes(stats):
        out = {}
        for row in json.loads((ds.TABLES / "Mods.json").read_text(encoding="utf-8")):
            if row["Id"] not in ids:
                continue
            st = []
            for k in range(1, 9):
                ref = row.get(f"Stat{k}")
                if ref is None:
                    continue
                lo, hi = row.get(f"Stat{k}Value") or [0, 0]
                st.append([stats[ref]["Id"], lo, hi])
            out[row["Id"]] = {"gen": f"domain {row['Domain']} gen {row['GenerationType']}", "stats": st}
        return out

    def coverage_lines():
        out: dict[str, list[dict]] = {}
        for rec in json.loads(ds.COVERAGE.read_text(encoding="utf-8"))["records"]:
            if rec.get("source_kind") != kind or not rec["source"].startswith(prefix):
                continue
            mod_id = rec["source"][len(prefix):].split(" (")[0]
            out.setdefault(mod_id, []).append({"line": rec["line"], "status": rec["status"],
                                               "template": rec["template"], "entry": rec.get("entry")})
        return out

    ds.affixes = affixes
    ds.coverage_lines = coverage_lines


def set_aside(src: str) -> None:
    """After ds.join: a PoB line that no description variant renders from the mod's stats at BOTH roll ends (unique
    text PoB's export changed, a stat the line doesn't show; ENGINE1's affix lines all matched) moves from `lines` to
    the mod's `nomatch`, so ENGINE1's derive and proof (which take every line's match) run unchanged. The test lists
    them; the joined-pair places are renumbered."""
    path = FIX / src / "affix_join.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    moved = 0
    for mod in doc["mods"].values():
        lines = mod["lines"]
        bad = {i for i, line in enumerate(lines) if not (line["lo_match"] and line["hi_match"])}
        for i, line in enumerate(lines):  # a joined pair goes together
            for end in ("lo", "hi"):
                for m in line[end + "_match"]:
                    if set(m.get("joined", [])) & bad:
                        bad.add(i)
        if not bad:
            continue
        new_at = {}
        for i in range(len(lines)):
            if i not in bad:
                new_at[i] = len(new_at)
        for i, line in enumerate(lines):
            for end in ("lo", "hi"):
                for m in line[end + "_match"]:
                    if "joined" in m:
                        m["joined"] = [new_at[j] for j in m["joined"] if j in new_at]
        mod["nomatch"] = [lines[i]["text"] for i in sorted(bad)]
        mod["lines"] = [lines[i] for i in range(len(lines)) if i not in bad]
        moved += len(bad)
    path.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    print("lines set aside (no description renders them):", moved)


PARTIAL: dict[str, set] = {}  # (filled while deriving) block -> lines PoB drops from it
_current = [""]
_join_next = [True]


def item_reading(parts: list[str], parse: dict) -> list[dict] | None:
    """ds.sm_reading's replacement: the block as ONE parse for ENGINE1's cluster, read as PoB's item holds it
    (sources.item_block: the lines that parse count, a line PoB leaves unsupported adds nothing; numbers PoB keeps as
    text as {"$str": x}). The lines a partial block drops are remembered for the row's note."""
    read = sources.item_block(parts, parse, _join_next[0])
    if read is None:
        return None
    supported, mods, dropped = read
    if supported and dropped:
        PARTIAL.setdefault(_current[0], set()).update(parts[p] for p in dropped)
    return [{"supported": supported, "mods": mods}]


def derive(src: str) -> None:
    """ds.derive, with its fixed output paths (statmap_affix*) sent to a scratch root and moved to statmap_<src>*,
    and the item reading above in place of ENGINE1's all-or-nothing one."""
    point(src)
    PARTIAL.clear()
    _join_next[0] = JOIN_NEXT.get(src, True)
    real_root, real_write, real_reading, real_points = ds.ROOT, sm.write_table, ds.sm_reading, ds.unit_points
    tmp = Path(tempfile.mkdtemp(prefix="engine2_"))

    def unit_points(mod, desc, *args, **kw):
        _current[0] = " + ".join(desc.stats)
        return real_points(mod, desc, *args, **kw)

    try:
        (tmp / "builder" / "engine2" / "tables").mkdir(parents=True)
        ds.ROOT = tmp
        sm.write_table = lambda rows, path=None: real_write(rows, TABLES / f"statmap_{src}.tsv")
        ds.sm_reading, ds.unit_points = item_reading, unit_points
        ds.derive()
        out = tmp / "builder" / "engine2" / "tables"
        summary = json.loads((out / "statmap_affix.summary.json").read_text(encoding="utf-8"))
        summary["partial_blocks"] = sorted(PARTIAL)
        (TABLES / f"statmap_{src}.summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
        shutil.move(str(out / "statmap_affix_wrong.tsv"), TABLES / f"statmap_{src}_wrong.tsv")
    finally:
        ds.ROOT, sm.write_table, ds.sm_reading, ds.unit_points = real_root, real_write, real_reading, real_points
        shutil.rmtree(tmp, ignore_errors=True)
    partial_notes(src)
    value_gated(src)


def partial_notes(src: str) -> None:
    """The tree's PARTIAL note on every fitted row of a block PoB reads only in part."""
    path = TABLES / f"statmap_{src}.tsv"
    rows = sm.read_table(path)
    for row in rows:
        if row["stats"] in PARTIAL and row["how"] in ("single", "multi"):
            row["note"] = ("PARTIAL: PoB parses only some of this description's lines and drops the others (Item.lua "
                           "adds a line's modifiers only without text left over): dropped " +
                           "; ".join(sorted(PARTIAL[row["stats"]])[:3]) + ("; " + row["note"] if row["note"] else ""))
    sm.write_table(rows, path)
    print("partial blocks:", len(PARTIAL))


def value_gated(src: str) -> None:
    """A block PoB parses at some of a mod's own rolls and not at others (ModParser matches a fixed number in the
    text, e.g. "Light Radius also apply to Area of Effect at 50% of their value" parses, "at 25%" doesn't): ENGINE1's
    fit keeps the supported rolls' form, which then claims a modifier where PoB gives none. Such a block (found by
    the proof) becomes ONE `special` row naming the rolls PoB reads: never a form PoB doesn't follow."""
    path = TABLES / f"statmap_{src}.tsv"
    rows = sm.read_table(path)
    join = json.loads((FIX / src / "affix_join.json").read_text(encoding="utf-8"))
    parse = json.loads((FIX / src / "pob_parse.json").read_text(encoding="utf-8"))
    bad: dict[tuple[str, str], list[str]] = {}
    table = sm.StatMap(rows)
    for r in sources.prove_items(join, parse, table, JOIN_NEXT.get(src, True)):
        if r["class"] == "mismatch" and r["supported"] is False:
            form = table.mod_form.get((r["block"], r["mod"]))
            bad.setdefault((r["block"], form), []).append(" / ".join(r["texts"]) + f" ({r['end']})")
    if not bad:
        return
    out, done = [], set()
    for row in rows:
        key = (row["stats"], row["form"])
        if key not in bad:
            out.append(row)
            continue
        if key in done:
            continue
        done.add(key)
        out.append({**row, "how": "special", "mod_no": "", "name": "", "type": "", "flags": "", "flag_names": "",
                    "keyword_flags": "", "keyword_flag_names": "", "value": "", "tags": "", "fields": "",
                    "note": "VALUE-GATED: PoB parses this line only at some rolls (ModParser matches a fixed number); "
                            "unsupported at: " + "; ".join(sorted(set(bad[key]))[:3]) + "; " + row["note"]})
    sm.write_table(out, path)
    print("value-gated blocks made special:", sorted(bad))


if __name__ == "__main__":
    stage, srcs = sys.argv[1], sys.argv[2:] or list(SOURCES)
    for s in srcs:
        print("==", s, flush=True)
        if stage == "join":
            point(s)
            ds.join()
            set_aside(s)
        elif stage == "derive":
            derive(s)
        else:
            raise SystemExit(f"unknown stage {stage!r}")
