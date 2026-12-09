"""COV77 (9 Dec 2026): Undying Hate's Tribute notables through real PoB. Their lines parse with their 'if you have at
least N Tribute' (coverage.TRIBUTE_POB_READS) or bare only (coverage.TRIBUTE_BRIDGE_READS, which the bridge's
overrideNode gives the same StatThreshold tag): probe POE2T16311 read both sets. Boots one engine."""
from __future__ import annotations

import faulthandler
import json
from pathlib import Path

import pytest

from builder.data import GameData
from builder.ledger import coverage

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "benchmarks" / "reference"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _lines():
    rows = json.loads((ROOT / "builder" / "data" / "timeless.json").read_text(encoding="utf-8"))["historic_overrides"]
    return [line for row in rows for line in row.get("lines") or []]


def test_the_pinned_tribute_parse_sets_match_pobs_parser(engine):
    whole, bare_only = set(), set()
    for line in _lines():
        bare = coverage.TRIBUTE_SUFFIX.sub("", line)
        with_c, without = engine.call("parseLines", lines=[line, bare])["results"]
        if with_c["supported"]:
            whole.add(line)
            assert all("StatThreshold" in m["tags"] for m in with_c["parsed"]), with_c
        elif without["supported"] and bare != line:
            bare_only.add(bare)
    assert whole == coverage.TRIBUTE_POB_READS
    assert bare_only == coverage.TRIBUTE_BRIDGE_READS


def test_the_bridge_reads_a_bare_only_tribute_override_with_its_threshold(engine):
    from builder.pob import codes
    from builder.search.jewels import SEED_RANGE
    from builder.search.radius import compact

    engine.call("loadXml", xml=codes.decode((REFERENCE / "2b75b.txt").read_text(encoding="utf-8").strip()))
    sockets = [n["id"] for n in engine.call("allocatedNodes")["nodes"] if n["type"] == "Socket"]
    raw = next(u["raw"] for u in GameData().uniques if u["name"] == "Undying Hate")
    text = SEED_RANGE.sub(lambda m: f"100{m.group(3)}", compact(raw, (1,)))
    text += ("\nOne Conquered Notable Passive Skill becomes Enduring Threats"
             "\nOne Conquered Notable Passive Skill becomes Calloused Marrow"
             "\nOne Conquered Notable Passive Skill becomes Ancient Reserve"
             "\nOne Conquered Notable Passive Skill becomes Diabolical Opportunity")
    engine.call("equip", slot=f"Jewel {sockets[0]}", raw=text)
    info = engine.call("setTimeless")
    print(info.get("overrides"), info.get("skipped"))
    skipped = " | ".join(info.get("skipped") or [])
    assert info["overrides"], info
    label = info["overrides"][0]["label"]
    assert "Ancient Reserve" in label and "Diabolical Opportunity" in label and "Enduring Threats" in label, label
    assert "Enduring Threats" not in skipped  # (read bare, with PoB's Tribute threshold tag)
    assert "Ancient Reserve" not in skipped and "Diabolical Opportunity" not in skipped  # (the bridge's mapped mods)
    assert "Calloused Marrow" in skipped  # (neither form parses: still listed, never guessed)
