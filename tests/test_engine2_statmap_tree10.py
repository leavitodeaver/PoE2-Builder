"""ENGINE2B (10 Dec 2026): the 1.0 PREVIEW passive tree table (builder/engine2/tables/statmap_tree10.tsv) reproduces
PoB's own reading (parseMod + PassiveTree:ProcessStats, probe POE2T19553) of every node of GGG's 1.0.0 preview tree
(poe2-skilltree-export 73854d1, TREE10UI's conversion), with no PoB at test time. tools/engine2/derive_tree10.py.

Measured 10 Dec (floors / ceilings: they may only improve): 5,616 node blocks reproduced, 0 mismatches; 811 lines
with no game stat behind them, 709 of them 1.0 wording no description of today's game data renders (new mechanics:
Opening Blows, Readied, Boosted, Surpassing, Decay, Warbands ...): RE-CHECK when the 1.0 game data lands (DIFF1).
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache

from builder.engine2 import sources
from builder.engine2 import statmap as sm

F = sources.FIX / "tree10"


@lru_cache(maxsize=1)
def fixtures():
    join = json.loads((F / "tree_join.json").read_text(encoding="utf-8"))
    rec = json.loads((F / "tree_parse.json").read_text(encoding="utf-8"))
    return join, rec


@lru_cache(maxsize=1)
def rows():
    return sm.read_table(sources.TABLES / "statmap_tree10.tsv")


@lru_cache(maxsize=1)
def proof():
    join, rec = fixtures()
    return sources.prove_tree(join, rec["nodes"], sm.StatMap(rows()))


def test_fixture_pin_and_label():
    join, rec = fixtures()
    pin = json.loads((sm.ROOT / "engine" / "pob-pin.json").read_text(encoding="utf-8"))
    assert rec["pob_pin"]["commit"] == pin["commit"] and not rec["missing"]
    assert join["meta"]["label"].startswith("1.0 PREVIEW") and "tree-1_0-73854d1" in join["meta"]["tree"]


def test_every_row_is_labelled_preview():
    assert rows() and all(r["note"].startswith("1.0 PREVIEW") for r in rows())
    special = sources.read_tsv(sources.TABLES / "statmap_tree10_special.tsv")
    assert special and all(r["label"] == "1.0 PREVIEW" for r in special)


def test_every_text_the_reading_needs_is_recorded():
    """tree_reading (PoB's ProcessStats rule) on every 1.0 node gives what PoB's own ProcessStats gave."""
    join, rec = fixtures()
    bad = []
    for uid, unit in join["units"].items():
        parts = [line["text"] for line in unit["lines"]]
        mine = sources.tree_reading(parts, rec["full"])
        pob = sources.node_groups(rec["nodes"][uid])
        if mine is None or [(g["places"], g["supported"]) for g in mine] != \
                [(g["places"], g["supported"]) for g in pob]:
            bad.append(uid)
    assert bad == []


def test_no_mismatch():
    c = Counter(r["class"] for r in proof())
    assert c["mismatch"] == 0, [r for r in proof() if r["class"] == "mismatch"][:5]
    assert c["reproduced"] >= 5616 and c["nostat"] <= 811


def test_every_node_stat_has_a_row():
    join, _ = fixtures()
    in_table = {s for r in rows() for s in r["stats"].split(" + ")}
    assert {s for u in join["units"].values() for s, _, _ in u["stats"]} - in_table == set()


def test_changed_nodes_carry_no_leftover_05_stat():
    """A 0.5 stat no 1.0 line of a changed / added node shows is not a 1.0 stat of that node."""
    join, _ = fixtures()
    for u in join["units"].values():
        shown = {s for b in u["blocks"] if b["kind"] == "stat" for s in b["key"].split(" + ")}
        if u["change"]["change"] != "same" or u["id"].startswith("variant:"):
            assert {s for s, _, _ in u["stats"]} <= shown, u["id"]


def test_against_05():
    """Blocks both tree tables hold give the same modifiers, but for 2 explained text changes: Spirit Reservation
    Efficiency (1.0 words it positively: PoB parses it) and the Duelist node's "increased Movement Speed Penalty"
    (PoB leaves it unsupported: a 1.0 gap in PoB)."""
    cmp = sources.read_tsv(sources.TABLES / "statmap_tree10_vs_05.tsv")
    c = Counter(r["verdict"] for r in cmp)
    assert c["DIFFERENT"] == 0 and c["same"] >= 940
    assert sorted(r["stats"] for r in cmp if r["verdict"] == "DIFFERENT kind") == [
        "base_spirit_reservation_efficiency_+%", "movement_speed_penalty_+%_while_performing_action"]
