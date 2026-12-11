"""ENGINE2 (10 Dec 2026): the stat -> modifier table for passive tree and ascendancy nodes reproduces PoB's own reading
of every node, with no PoB at test time (scratch/engine0/PLAN.md A1; ENGINE1's method, tests/test_engine2_statmap.py).

Reads builder/engine2/tables/statmap_tree.tsv (derived by tools/engine2/derive_tree.py) and two fixtures:
  tests/fixtures/engine2/tree_join.json   PoB's tree.json nodes x the game's PassiveSkills x the passive descriptions
  tests/fixtures/engine2/tree_parse.json  PoB's parseMod of every text and PassiveTree:ProcessStats of every node,
                                          recorded once (probe POE2T19550)
Each node's description blocks get the table's modifiers for the stat values the node's lines show (read back
through the game's own description) and are compared, modifier by modifier and tag by tag, with the modifiers PoB's
ProcessStats gave that node.
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

import pytest

from builder.engine2 import sources
from builder.engine2 import statmap as sm

ROOT = Path(__file__).resolve().parents[1]
TABLE = sources.TABLES / "statmap_tree.tsv"
CLASSES = {"reproduced", "unparsed", "special", "nostat", "crossjoin", "mismatch"}
TREE_KINDS = {"notable", "small", "keystone", "ascendancy", "jewel socket"}


@lru_cache(maxsize=1)
def fixtures():
    return sources.load_tree_fixtures()


@lru_cache(maxsize=1)
def rows():
    return sm.read_table(TABLE)


@lru_cache(maxsize=1)
def proof():
    join, _, nodes = fixtures()
    return sources.prove_tree(join, nodes, sm.StatMap(rows()))


def unit_line_classes() -> dict[tuple[str, str], str]:
    """(unit, line) -> its class (reproduced only if every record holding the line is)."""
    seen: dict[tuple[str, str], set] = {}
    for r in proof():
        for t in r["texts"]:
            seen.setdefault((r["unit"], t), set()).add(r["class"])
    return {k: ("reproduced" if v == {"reproduced"} else "/".join(sorted(v))) for k, v in seen.items()}


def test_fixture_pin_and_tree():
    join, parse, nodes = fixtures()
    rec = json.loads((sources.FIX / "tree_parse.json").read_text(encoding="utf-8"))
    pin = json.loads((ROOT / "engine" / "pob-pin.json").read_text(encoding="utf-8"))
    assert rec["pob_pin"]["commit"] == pin["commit"], "PoB's pin moved: re-record (tools/engine2/probe_tree.py)"
    assert rec["treeVersion"] == "0_5" and join["meta"]["tree"].endswith("0_5/tree.json")
    assert rec["patched"] is False  # ProcessStats was PoB's own (bridge.applyPassiveCorrections not active)
    assert not rec["missing"]
    assert set(nodes) == {u for u, x in join["units"].items() if x["in_pob"]}


def test_every_text_the_reading_needs_is_recorded():
    """tree_reading (PoB's ProcessStats rule, from recorded parses) needs every line and every join of later lines:
    all are in the fixture, and on every node it gives the reading PoB's own ProcessStats gave."""
    join, parse, nodes = fixtures()
    bad = []
    for uid, unit in join["units"].items():
        if not unit["in_pob"]:
            continue
        parts = [line["text"] for line in unit["lines"]]
        mine = sources.tree_reading(parts, parse)
        assert mine is not None, uid
        pob = sources.node_groups(nodes[uid])
        if [(g["places"], g["supported"]) for g in mine] != [(g["places"], g["supported"]) for g in pob] or \
                not sm.same([[sm.canon(m) for m in g["mods"]] for g in mine], [[sm.canon(m) for m in g["mods"]]
                                                                             for g in pob]):
            bad.append(uid)
    assert bad == []


def test_table_cells_parse():
    rs = rows()
    assert rs and list(rs[0]) == sm.COLUMNS
    for row in rs:
        assert row["how"] in {"single", "multi", "special", "unparsed", "empty"}, row
        if row["mod_no"] != "":
            json.loads(row["value"]), json.loads(row["tags"]), json.loads(row["fields"] or "{}")
            int(row["flags"]), int(row["keyword_flags"])


def test_every_node_stat_has_a_row():
    """Never drop a stat: each stat of each joined node sits in some block of the table (unknown: `unparsed`)."""
    join, _, _ = fixtures()
    in_table = {s for row in rows() for s in row["stats"].split(" + ")}
    stats = {s for u in join["units"].values() for s, _, _ in u["stats"]}
    assert len(stats) > 1000
    assert stats - in_table == set()


def test_every_block_is_classified_and_none_mismatches():
    counts = Counter(r["class"] for r in proof())
    assert set(counts) <= CLASSES
    assert counts["mismatch"] == 0, [r for r in proof() if r["class"] == "mismatch"][:5]
    assert counts["reproduced"] >= 5400


# RIGHT-template lines PoB itself leaves unparsed ON THESE NODES (the table says unparsed, mirroring PoB): the
# audited RIGHT reading is of the template's other lines. "Sinister Jewel Socket" is PoB's socket (structural, no
# modifier); "-20% increased Spirit Reservation Efficiency": PoB's parse of the negative form leaves " increased "
# over (extra) and ProcessStats drops it; the ledger corrects it (passives-spirit-reservation-negative).
RIGHT_BUT_UNPARSED_HERE = {("node:DeliriumAnoint_ZarokhsGift_", "Sinister Jewel Socket"),
                           ("node:oracle_self_sacrificing5_", "-20% increased Spirit Reservation Efficiency")}


def test_right_templates_are_reproduced():
    """EQUAL to PoB on every node line whose audit template is RIGHT, except the two lines PoB's own node reading
    leaves unsupported (then the table says unparsed, as PoB)."""
    right = {t for row in rows() for t, v in zip(row["templates"].split("|"), row["verdicts"].split("|"))
             if v == "RIGHT"}
    assert len(right) > 400
    bad = {(u, t): c for (u, t), c in unit_line_classes().items() if sm.template(t) in right and c != "reproduced"}
    assert set(bad) == RIGHT_BUT_UNPARSED_HERE and set(bad.values()) == {"unparsed"}


def test_pob_handled_tree_lines_are_reproduced():
    """Every tree line the coverage report counts on PoB (status pob; node kinds notable / small / keystone /
    ascendancy / jewel socket, joined by node name) is reproduced from stat ids on every node carrying it; the one
    exception is the structural "Sinister Jewel Socket" (PoB's parse: unsupported; the socket is the tree's)."""
    join, _, _ = fixtures()
    classes = unit_line_classes()
    total, done, other = 0, 0, []
    for uid, unit in join["units"].items():
        for rec in unit["coverage"]:
            if rec["status"] != "pob":
                continue
            total += 1
            if classes.get((uid, rec["line"])) == "reproduced":
                done += 1
            else:
                other.append((uid, rec["line"], classes.get((uid, rec["line"]))))
    assert total > 100
    assert other == [("node:DeliriumAnoint_ZarokhsGift_", "Sinister Jewel Socket", "unparsed")]
    assert done == total - 1


def test_unjoined_coverage_records_are_jewel_made():
    """The coverage report's tree records on PoB (status pob) that no node or option carries: only the lines Undying
    Hate's tribute notables make (a unique jewel's transform, A3's radius / transform part: left for later). (The
    other unjoined records, none on PoB, are timeless / legion "Add ..." nodes and the like: unreachable / model.)"""
    join, _, _ = fixtures()
    left = [r for r in join["meta"]["coverage_unjoined"] if "pob" in r["status"]]
    assert len(left) == 20
    assert left and all("tribute notable" in r["source"] for r in left), [r for r in left
                                                                       if "tribute notable" not in r["source"]]


def test_partial_blocks_carry_what_pob_parses():
    """A description shown over several lines of which PoB parses only some: the table holds the parsed lines'
    modifiers (ProcessStats adds them), noted PARTIAL with the dropped lines. Darkness: Spirit OVERRIDE 0 +
    PlayerHasDarkness + Darkness BASE 100; "Damage taken is Reserved from Darkness ..." dropped."""
    got = sm.StatMap(rows()).modifiers("base_darkness", {"base_darkness": 100})
    assert [(m["name"], m["type"], m["value"]) for m in got] == [("Spirit", "OVERRIDE", 0),
                                                                 ("PlayerHasDarkness", "FLAG", True),
                                                                 ("Darkness", "BASE", 100)]
    notes = {r["stats"]: r["note"] for r in rows() if r["note"].startswith("PARTIAL")}
    assert "Damage taken is Reserved from Darkness" in notes["base_darkness"]


def test_special_lines_are_listed():
    """Lines with no game stat behind them (PassiveSkills.GrantedSkill / SkillPointsGranted fields, or text no game
    description renders) are listed with PoB's parse; the table holds no row for them."""
    special = sources.read_tsv(sources.TABLES / "statmap_tree_special.tsv")
    nostat = {(r["unit"], t) for r in proof() if r["class"] == "nostat" for t in r["texts"][:1]}
    assert {(r["unit"], r["line"]) for r in special} == nostat
    assert Counter(r["kind"] for r in special)["unmatched"] <= 3


def test_wrong_templates_are_listed():
    """Every tree template the audit didn't mark RIGHT is in statmap_tree_wrong.tsv (the table mirrors PoB on them;
    the ledger corrects it)."""
    listed = {r["template"] for r in sources.read_tsv(sources.TABLES / "statmap_tree_wrong.tsv")}
    in_table = {t for row in rows() for t, v in zip(row["templates"].split("|"), row["verdicts"].split("|"))
                if v in ("WRONG", "CONDITION", "OTHER")}
    assert in_table <= listed


def test_source_differences_are_explained():
    """A block both this table and the affix table fit maps the same, or differs only by the text PoB reads (a
    different text variant, or the passive file's own wording): never by source with the same text."""
    pairs = sources.read_tsv(sources.TABLES / "statmap_tree_vs_affix.tsv")
    assert len({p["stats"] for p in pairs}) > 150
    assert {p["verdict"] for p in pairs} <= {"same", "differs:variant", "differs:description"}


@pytest.mark.parametrize("stats,values,expect", [
    ("spell_damage_+%", {"spell_damage_+%": 12}, [("Damage", "INC", 12)]),
    ("base_maximum_life", {"base_maximum_life": 20}, [("Life", "BASE", 20)]),
])
def test_apply_examples(stats, values, expect):
    got = sm.StatMap(rows()).modifiers(stats, values)
    assert got is not None
    assert [(m["name"], m["type"], m["value"]) for m in got] == expect


def test_numbers_pob_keeps_as_text():
    """PoB keeps some captured numbers as text (PercentStat's percent): the table's {"$str": form} gives them back."""
    got = sm.StatMap(rows()).modifiers("ailment_threshold_+_from_%_maximum_energy_shield",
                                       {"ailment_threshold_+_from_%_maximum_energy_shield": 8})
    assert sources.unstr(got)[0]["tags"][0]["percent"] == "8"
