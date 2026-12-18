"""MECHR18 (17 Dec 2026): the Master at Arms node The Storm Lord (1.0): Lightning doesn't Shock by chance; Electrocuted
targets are Shocked (ledger mechr18-lightning-no-shock-chance + conditions.shock_share / electrocute_shocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder import ledger
from builder.search import conditions, models

TREE = Path(__file__).resolve().parents[1] / "data" / "pob-tree-1_0" / "tree.json"


def test_no_shock_chance_line_becomes_pobs_lightning_cannot_shock():
    entry, lines = ledger.translate("Lightning damage from Hits does not Contribute to Shock Chance", tree=True)
    assert entry.id == "mechr18-lightning-no-shock-chance"
    assert lines == ["mod:LightningCannotShock FLAG 1"]


@pytest.mark.parametrize("text, held", [("Targets you Electrocute are Shocked", True),
                                        ("Enemies you Electrocute are Shocked", True),
                                        ("Targets you Shock are Electrocuted", False)])
def test_electrocute_shocks_line(text, held):
    assert conditions.electrocute_shocks([text]) is held


def test_shocked_while_electrocuted_joins_the_hits_share(monkeypatch):
    monkeypatch.setattr(conditions, "_shock_share_hits", lambda stats: 0.2)
    monkeypatch.setattr(models, "immobilised_share", lambda stats, ailment: (0.5 if ailment == "Electrocute" else 0.0, "x"))
    assert conditions.shock_share({"_texts": []}) == pytest.approx(0.2)
    got = conditions.shock_share({"_texts": ["Targets you Electrocute are Shocked"]})
    assert got == pytest.approx(1 - 0.8 * 0.5)


def test_no_electrocutes_no_shock_from_the_line(monkeypatch):
    monkeypatch.setattr(conditions, "_shock_share_hits", lambda stats: 0.0)
    monkeypatch.setattr(models, "immobilised_share", lambda stats, ailment: (0.0, ""))
    assert conditions.shock_share({"_texts": ["Targets you Electrocute are Shocked"]}) == 0.0


def test_the_1_0_storm_lord_lines_are_read():
    if not TREE.exists():
        pytest.skip("no 1.0 tree data")
    nodes = json.loads(TREE.read_text(encoding="utf-8"))["nodes"]
    lord = [n for n in nodes.values() if isinstance(n, dict) and n.get("name") == "The Storm Lord"]
    assert lord
    lines = [part for n in lord for s in n.get("stats") or [] for part in s.split("\n")]
    assert any((ledger.translate(l, tree=True) or (None,))[0] and ledger.translate(l, tree=True)[0].id
               == "mechr18-lightning-no-shock-chance" for l in lines), lines
    assert conditions.electrocute_shocks(lines), lines
