"""ENGINE1 (10 Dec 2026): the stat -> modifier table for item affixes reproduces PoB's own parse of every affix line,
with no PoB at test time (scratch/engine0/PLAN.md section 5).

Reads builder/engine2/tables/statmap_affix.tsv (derived by tools/engine2/derive_statmap.py) and two fixtures:
  tests/fixtures/engine2/affix_join.json  Mods.json affixes x PoB's ModItem.lua x the game's stat descriptions
  tests/fixtures/engine2/pob_parse.json   PoB's modLib.parseMod of every line, recorded once (probe POE2T19400)
The table is applied to the stat values each line shows (read back through the game's own description of the line)
and compared, modifier by modifier and tag by tag, with PoB's recorded parse.
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

import pytest

from builder.engine2 import statmap as sm

ROOT = Path(__file__).resolve().parents[1]
CLASSES = {"reproduced", "unparsed", "special", "unrecorded", "mismatch"}


@lru_cache(maxsize=1)
def fixtures():
    join, parse = sm.load_fixtures()
    return join, parse


@lru_cache(maxsize=1)
def table():
    return sm.StatMap()


@lru_cache(maxsize=1)
def proof():
    join, parse = fixtures()
    return sm.prove(join, parse, table())


def line_classes() -> dict[tuple[str, str], str]:
    """(mod id, ModItem line) -> its class over both roll ends (reproduced only if both are)."""
    seen: dict[tuple[str, str], set] = {}
    for r in proof():
        for text in r["texts"]:
            seen.setdefault((r["mod"], text), set()).add(r["class"])
    return {k: ("reproduced" if v == {"reproduced"} else "/".join(sorted(v))) for k, v in seen.items()}


def test_fixture_pin_is_the_engine_pin():
    _, parse = fixtures()
    pin = json.loads((ROOT / "engine" / "pob-pin.json").read_text(encoding="utf-8"))
    assert parse["pob_pin"]["commit"] == pin["commit"], (
        "PoB's pin moved: re-record tests/fixtures/engine2/pob_parse.json (tools/engine2/probe_parse.py) and re-derive")
    assert not parse["missing"]


def test_unrecorded_lines_are_only_joined_pairs():
    """lines.json holds every line the table needs PoB's reading of; the ones not yet recorded are only the joined
    pairs PoB's Item.lua reads (1239-1251), added after the recording (POE2T19400). Re-recording clears this."""
    join, parse = fixtures()
    lines = set(json.loads((ROOT / "tests" / "fixtures" / "engine2" / "lines.json").read_text(encoding="utf-8")))
    joined = set()
    for mod in join["mods"].values():
        for m, places in sm.line_units(mod):
            for end in ("lo", "hi"):
                joined.update(sm.joined_texts([mod["lines"][j][end] for j in places]))
    waiting = lines - set(parse["full"])
    assert waiting <= joined
    assert waiting == set()  # (re-recorded on POE2T19401: none waits)


def test_table_cells_parse():
    rows = sm.read_table()
    assert rows and list(rows[0]) == sm.COLUMNS
    for row in rows:
        assert row["how"] in {"single", "multi", "special", "unparsed", "unrecorded"}, row
        if row["mod_no"] != "":
            json.loads(row["value"]), json.loads(row["tags"]), json.loads(row["fields"] or "{}")
            int(row["flags"]), int(row["keyword_flags"])


def test_every_affix_stat_has_a_row():
    """Never drop a stat: each stat of each affix (Domain 1, GenerationType 1 / 2) sits in some block of the table,
    an unknown one as `unparsed`."""
    join, _ = fixtures()
    in_table = {s for row in sm.read_table() for s in row["stats"].split(" + ")}
    stats = {s for mod in join["mods"].values() if mod["in_game"] for s, _, _ in mod["stats"]}
    assert len(stats) > 400
    assert stats - in_table == set()


def test_every_line_end_is_classified_and_none_mismatches():
    counts = Counter(r["class"] for r in proof())
    assert set(counts) <= CLASSES
    assert counts["mismatch"] == 0, [r for r in proof() if r["class"] == "mismatch"][:5]
    assert counts["reproduced"] >= 5500


def test_right_templates_are_reproduced():
    """EQUAL to PoB's parse on every affix line whose audit template is RIGHT (the verdicts the table records)."""
    right = {t for row in sm.read_table() for t, v in zip(row["templates"].split("|"), row["verdicts"].split("|"))
             if v == "RIGHT"}
    assert len(right) > 300
    bad = [(m, t) for (m, t), c in line_classes().items() if sm.template(t) in right and c != "reproduced"]
    assert bad == []


def test_pob_handled_lines_are_reproduced():
    """>= 95% of the affix lines the coverage report counts on PoB (status pob) are reproduced from stat ids
    (all of them today). A coverage line that is two ModItem lines joined by a space counts as both."""
    join, _ = fixtures()
    classes = line_classes()
    total = done = 0
    for mod_id, mod in join["mods"].items():
        texts = [line["text"] for line in mod["lines"]]
        for rec in mod["coverage"]:
            if rec["status"] != "pob":
                continue
            total += 1
            parts = [rec["line"]] if (mod_id, rec["line"]) in classes else next(
                (texts[i:i + n] for n in (2, 3) for i in range(len(texts)) if " ".join(texts[i:i + n]) == rec["line"]),
                [])
            if parts and all(classes.get((mod_id, p)) == "reproduced" for p in parts):
                done += 1
    assert total > 2700
    assert done / total >= 0.95
    # the rest: lines PoB reads joined with the next (Item.lua 1239-1251), not recorded yet
    assert {lc for (m, t), lc in classes.items() if lc != "reproduced"} <= {"unparsed", "unrecorded", "special"}
    assert done == total  # (2,758 / 2,758 after POE2T19401)


def test_full_parse_is_parselines_parse():
    """The table's reading of PoB (every tag field) and bridge.parseLines' are the same parse of each line."""
    _, parse = fixtures()
    for line, full in parse["full"].items():
        plain = parse["parseLines"][line]
        assert full["supported"] == plain["supported"], line
        assert len(full["mods"]) == len(plain["parsed"]), line
        for a, b in zip(full["mods"], plain["parsed"]):
            assert (a["name"], a["type"], a.get("flags", 0), a.get("keywordFlags", 0)) == (
                b["name"], b["type"], b.get("flags", 0), b.get("keywordFlags", 0)), line
            tags = [str(t.get("type")) + (f":{t['var']}" if "var" in t else "")
                    + (f":{t['skillType']}" if "skillType" in t else "") for t in a["tags"]]
            assert tags == b["tags"], line
            if not isinstance(a["value"], dict):
                assert a["value"] == b["value"], line


def test_read_back_values():
    """The stat values read back from each PoB line through the game's description are the mod's own range ends
    (within the line's display rounding), so the proof feeds the table the affix's stat values."""
    join, _ = fixtures()
    off = set()
    for mod_id, mod in join["mods"].items():
        if not (mod["in_game"] and mod["in_pob"]):
            continue
        rng = {s: (min(lo, hi), max(lo, hi)) for s, lo, hi in mod["stats"]}
        for line in mod["lines"]:
            for end in ("lo", "hi"):
                for s, v in line[end + "_match"][0]["values"].items():
                    if s not in rng:
                        continue
                    lo, hi = rng[s]
                    near = min(abs(v - lo), abs(v - hi))
                    if near > max(1.0, 0.01 * max(abs(lo), abs(hi))):
                        off.add(mod_id)
    assert off == set()


def test_wrong_templates_are_listed():
    """Every affix template the audit didn't mark RIGHT is in statmap_affix_wrong.tsv with its fix, routing or ledger
    entry (the table mirrors PoB there; the ledger corrects it)."""
    path = ROOT / "builder" / "engine2" / "tables" / "statmap_affix_wrong.tsv"
    lines = path.read_text(encoding="utf-8").splitlines()
    head = lines[0].split("\t")
    rows = [dict(zip(head, line.split("\t"))) for line in lines[1:] if line]
    listed = {r["template"] for r in rows}
    in_table = {t for row in sm.read_table() for t, v in zip(row["templates"].split("|"), row["verdicts"].split("|"))
                if v in ("WRONG", "CONDITION", "OTHER")}
    assert in_table <= listed
    open_rows = [r["template"] for r in rows if not (r["fix_or_routed"] or r["ledger_entries"])]
    # (the report names these; each is an audit item with no fix or route recorded yet)
    assert len(open_rows) <= 4, open_rows


def test_game_only_affixes_are_classified():
    """Affixes in today's game data that PoB's ModItem.lua lacks: each of their stats has a row (read from the
    game's own text through PoB's parser where PoB parses it, else `unparsed`)."""
    join, _ = fixtures()
    rows = sm.read_table()
    by_mod = {}
    for row in rows:
        for m in row["from_mods"].split(","):
            by_mod.setdefault(m, set()).add(row["how"])
    only = [m for m, mod in join["mods"].items() if mod["in_game"] and not mod["in_pob"]]
    assert len(only) == 36
    noted = " ".join(row["note"] for row in rows)
    assert [m for m in only if not by_mod.get(m) and m not in noted] == []


@pytest.mark.parametrize("stats,values,expect", [
    ("base_maximum_life", {"base_maximum_life": 120}, [("Life", "BASE", 120)]),
    ("local_minimum_added_physical_damage + local_maximum_added_physical_damage",
     {"local_minimum_added_physical_damage": 7, "local_maximum_added_physical_damage": 13},
     [("PhysicalMin", "BASE", 7), ("PhysicalMax", "BASE", 13)]),
])
def test_apply_examples(stats, values, expect):
    got = table().modifiers(stats, values)
    assert got is not None
    assert [(m["name"], m["type"], m["value"]) for m in got] == expect
