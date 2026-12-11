"""ENGINE2 (10 Dec 2026): the stat -> modifier tables for unique-item mods (ModItemExclusive), plain jewel mods (ModJewel)
and corruption implicits (ModCorrupted) reproduce PoB's recorded parse of every line, with no PoB at test time.
ENGINE1's join / fit / proof (statmap.prove), pointed at each PoB mod file (tools/engine2/derive_mods.py); PoB's
parse recorded once (probe POE2T19551, tests/fixtures/engine2/<src>/pob_parse.json).

Known gaps, counted here so they can only shrink (the report's next steps):
  * `$str` numbers (PercentStat's percent "5"): ENGINE1's fit can't read them, so those blocks are `special`
    (the tree table handles them: sources.strnums; port it here next);
  * partial multi-line blocks (Item.lua keeps the lines that parse; ENGINE1's cluster is all-or-nothing): such a
    unique's parsed line reads `unparsed` here;
  * radius-jewel lines ("Notable Passive Skills in Radius also grant ..."): A3's transforms, not joined here.
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache

import pytest

from builder.engine2 import sources
from builder.engine2 import statmap as sm

SOURCES = ("exclusive", "jewel", "corrupted")
# (minimum reproduced line-ends, maximum RIGHT-template lines not reproduced) per source, measured 10 Dec
EXPECT = {"exclusive": (8800, 25), "jewel": (694, 6), "corrupted": (244, 0)}


@lru_cache(maxsize=None)
def load(src: str):
    join = json.loads((sources.FIX / src / "affix_join.json").read_text(encoding="utf-8"))
    parse = json.loads((sources.FIX / src / "pob_parse.json").read_text(encoding="utf-8"))
    rows = sm.read_table(sources.TABLES / f"statmap_{src}.tsv")
    return join, parse, rows, sm.prove(join, parse, sm.StatMap(rows))


def classes(src: str) -> dict[tuple[str, str], str]:
    seen: dict[tuple[str, str], set] = {}
    for r in load(src)[3]:
        for t in r["texts"]:
            seen.setdefault((r["mod"], t), set()).add(r["class"])
    return {k: ("reproduced" if v == {"reproduced"} else "/".join(sorted(v))) for k, v in seen.items()}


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
