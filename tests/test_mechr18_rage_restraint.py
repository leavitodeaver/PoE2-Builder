"""MECHR18 (17 Dec 2026): the Master at Arms node Restraint's "30% less effects of Rage" (an OVERCOUNT while PoB dropped it).

PoB reads "Rage Effect" (ModParser: RageEffect) but not the game's plural "effects of Rage", so the ledger entry
mechr18-rage-effect-less stands in PoB's own wording on the passive tree (ledger.translate(tree=True))."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder import ledger

TREE = Path(__file__).resolve().parents[1] / "data" / "pob-tree-1_0" / "tree.json"


def test_less_effects_of_rage_becomes_pobs_rage_effect_more():
    entry, lines = ledger.translate("30% less effects of Rage", tree=True)
    assert entry.id == "mechr18-rage-effect-less"
    assert lines == ["30% less Rage Effect"]
    assert entry.on_tree


def test_increased_effects_of_rage_keeps_its_own_entry():
    entry, lines = ledger.translate("10% increased effects of Rage", tree=True)
    assert entry.id == "parse1-rage-effect-increased"
    assert lines == ["10% increased Rage Effect"]


def test_the_1_0_restraint_node_line_is_matched():
    if not TREE.exists():
        pytest.skip("no 1.0 tree data")
    nodes = json.loads(TREE.read_text(encoding="utf-8"))["nodes"]
    restraint = [n for n in nodes.values() if isinstance(n, dict) and n.get("name") == "Restraint"]
    assert restraint, "Restraint not on the 1.0 tree"
    lines = [part for n in restraint for s in n.get("stats") or [] for part in s.split("\n")]
    hits = [ledger.translate(line, tree=True) for line in lines]
    assert any(h and h[0].id == "mechr18-rage-effect-less" for h in hits), lines
