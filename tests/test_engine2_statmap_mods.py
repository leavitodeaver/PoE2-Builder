"""ENGINE2 (10 Dec 2026): the stat -> modifier tables for unique-item mods (ModItemExclusive), plain jewel mods (ModJewel)
corruption implicits (ModCorrupted) and runes / soul cores / idols (ModRunes, keyed by item name + slot) reproduce PoB's recorded parse of every line, with no PoB at test time.
ENGINE1's join / fit / proof (statmap.prove), pointed at each PoB mod file (tools/engine2/derive_mods.py), with the
ITEM reading (sources.item_block: Item.lua keeps the lines of a block that parse, a line with text left over adds
nothing, an empty list is read; numbers PoB keeps as text are {"$str": x}); PoB's parse recorded once (probe
POE2T19551; runes POE2T19552; tests/fixtures/engine2/<src>/pob_parse.json).

Every PoB-handled line of the coverage report is accounted for (test_every_pob_line_is_accounted_for). What is not
reproduced, by kind, counted here so it can only shrink:
  * set-aside: PoB's text no game description renders from the mod's stats today (derive_mods.set_aside): 74;
  * special: Mage's Legacy (PoB names the modifier by the roll: LegacyOf<N>) x4; the value-gated Light Radius line;
  * unparsed though the report says PoB: "+N to Level of all 0 Skills" x2 and "(1-33)" (the mod file shows the
    stat's raw skill / keystone index; PoB's Uniques lists name them), and the Thorns corruption upgrade (parseMod
    leaves " equal to N% of Item  on Equipped Body Armour" over: Item.lua adds nothing, an undercount);
  * radius-jewel lines ("... in Radius also grant ..."): A3's transforms, 180, not joined here.
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache

import pytest

from builder.engine2 import sources
from builder.engine2 import statmap as sm

SOURCES = ("exclusive", "jewel", "corrupted", "runes")
JOIN_NEXT = {"runes": False}  # Item.lua reads a socketed rune / soul core / idol line alone
# (minimum reproduced line-ends, maximum RIGHT-template lines not reproduced) per source, measured 10 Dec
EXPECT = {"exclusive": (9074, 5), "jewel": (710, 0), "corrupted": (244, 0), "runes": (2084, 0)}
# PoB-handled lines per class, measured 10 Dec (reproduced is a floor, the rest ceilings)
COVERAGE = {"exclusive": {"reproduced": 4414, "set-aside": 74, "special": 5, "unparsed": 4},
            "jewel": {"reproduced": 179}, "corrupted": {"reproduced": 122},
            "runes": {"reproduced": 1034, "set-aside": 1}}


@lru_cache(maxsize=None)
def load(src: str):
    join = json.loads((sources.FIX / src / "affix_join.json").read_text(encoding="utf-8"))
    parse = json.loads((sources.FIX / src / "pob_parse.json").read_text(encoding="utf-8"))
    rows = sm.read_table(sources.TABLES / f"statmap_{src}.tsv")
    return join, parse, rows, sources.prove_items(join, parse, sm.StatMap(rows), JOIN_NEXT.get(src, True))


def classes(src: str) -> dict[tuple[str, str], str]:
    return sources.line_classes(load(src)[3])


@pytest.mark.parametrize("src", SOURCES)
def test_pin_and_nothing_missing(src):
    _, parse, _, _ = load(src)
    pin = json.loads((sm.ROOT / "engine" / "pob-pin.json").read_text(encoding="utf-8"))
    assert parse["pob_pin"]["commit"] == pin["commit"] and not parse["missing"]


@pytest.mark.parametrize("src", SOURCES)
def test_no_mismatch(src):
    counts = Counter(r["class"] for r in load(src)[3])
    assert counts["mismatch"] == 0, [r for r in load(src)[3] if r["class"] == "mismatch"][:5]
    assert counts["reproduced"] >= EXPECT[src][0]


@pytest.mark.parametrize("src", SOURCES)
def test_every_stat_has_a_row(src):
    join, _, rows, _ = load(src)
    in_table = {s for row in rows for s in row["stats"].split(" + ")}
    stats = {s for mod in join["mods"].values() if mod["in_game"] for s, _, _ in mod["stats"]}
    assert stats - in_table == set()


@pytest.mark.parametrize("src", SOURCES)
def test_right_templates(src):
    """RIGHT-template lines are reproduced, but for the known gaps above (never a mismatch)."""
    rows = load(src)[2]
    right = {t for row in rows for t, v in zip(row["templates"].split("|"), row["verdicts"].split("|")) if v == "RIGHT"}
    bad = {c for (m, t), c in classes(src).items() if sm.template(t) in right and c != "reproduced"}
    n = sum(1 for (m, t), c in classes(src).items() if sm.template(t) in right and c != "reproduced")
    assert bad <= {"unparsed", "special"} and n <= EXPECT[src][1]


@pytest.mark.parametrize("src", SOURCES)
def test_every_pob_line_is_accounted_for(src):
    """Every line the coverage report counts on PoB has a class; nothing is `none` but the jewels' radius lines."""
    join, _, _, proof = load(src)
    cov = sources.coverage_classes(join, proof)
    counts = Counter(cov.values())
    loose = [k for k, c in cov.items() if c == "none" and not (src == "jewel" and " in Radius " in k[1])]
    assert not loose, loose[:5]
    assert counts["reproduced"] >= COVERAGE[src]["reproduced"]
    for cls, n in counts.items():
        if cls not in ("reproduced", "none"):
            assert n <= COVERAGE[src].get(cls, 0), (cls, n)
    assert not any(c.startswith("wrapped:") or c == "partial-dropped" or "mismatch" in c for c in cov.values())


def test_text_numbers_and_partial_blocks():
    """Numbers PoB keeps as text are fitted as {"$str": x} (no block special for them any more), and a block whose
    lines PoB reads only in part keeps the lines that parse ("Rampage" kept, "Melee Hits count as Rampage Kills" dropped)."""
    for src in ("exclusive", "jewel"):
        rows = load(src)[2]
        assert any("$str" in r["value"] + r["tags"] + r["fields"] for r in rows if r["how"] in ("single", "multi"))
        assert not [r for r in rows if r["how"] == "special" and "VALUE-GATED" not in r["note"]
                    and "shape" not in r["note"]]
    rows = [r for r in load("exclusive")[2] if r["stats"] == "melee_hits_grant_rampage_stacks"]
    assert rows and rows[0]["how"] == "single" and rows[0]["note"].startswith("PARTIAL")
    cls = classes("exclusive")
    assert cls[("SimulatedRampageUnique__1", "Rampage")] == "reproduced"
    assert cls[("SimulatedRampageUnique__1", "Melee Hits count as Rampage Kills")] == "partial-dropped"


@pytest.mark.parametrize("src", SOURCES)
def test_wrong_templates_are_listed(src):
    rows = load(src)[2]
    listed = {r["template"] for r in sources.read_tsv(sources.TABLES / f"statmap_{src}_wrong.tsv")}
    in_table = {t for row in rows for t, v in zip(row["templates"].split("|"), row["verdicts"].split("|"))
                if v in ("WRONG", "CONDITION", "OTHER")}
    assert in_table <= listed


def test_corruption_implicits_fully_reproduced():
    """Every corruption line the coverage report counts on PoB (122) is reproduced."""
    join, _, _, _ = load("corrupted")
    cls = classes("corrupted")
    recs = [(m, r["line"]) for m, mod in join["mods"].items() for r in mod["coverage"] if r["status"] == "pob"]
    assert len(recs) == 122 and all(cls.get(k) == "reproduced" for k in recs)


def test_value_gated_unique_line_is_special():
    """PoB parses "Light Radius also apply to Area of Effect at N% of their value" only at 50 (ModParser's fixed
    number), not at the mod's 25: the block is special, never a flag PoB doesn't give at 25."""
    rows = [r for r in load("exclusive")[2] if r["stats"] == "light_radius_additive_modifiers_apply_to_area_%_value"]
    assert rows and all(r["how"] == "special" and "VALUE-GATED" in r["note"] for r in rows)


def test_rune_join_is_exact():
    """Every ModRunes unit ("<name> (<slot>)", "... bonded") is a game unit built as PoB's export script builds it
    (SoulCores x SoulCoreStats x classMap); the 3 game-only units are stats PoB's export wrote no line for."""
    join = load("runes")[0]
    assert all(m["in_game"] for m in join["mods"].values() if m["in_pob"])
    assert sorted(k for k, m in join["mods"].items() if not m["in_pob"]) == [
        "Idol of Silk (buckler)", "Rune of Confrontation (quarterstaff) bonded", "Rune of Confrontation (spear) bonded"]
    assert sum(1 for k in join["mods"] if k.endswith(" bonded")) > 400


def test_reduced_remnant_effect_is_a_conflict():
    """PoB parses "Remnants you create have N% increased effect" but not "... reduced effect" (Rune of Reach in a
    staff / wand, -25%): the table keeps both forms, conflict marked (a PoB overcount: the penalty is dropped)."""
    rows = [r for r in load("runes")[2] if r["stats"] == "remnant_effect_+%"]
    assert {r["how"] for r in rows} == {"single", "unparsed"} and all(r["conflict"] == "yes" for r in rows)
