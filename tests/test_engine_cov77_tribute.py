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
    # (TRAIN186 train fix, mech-r1 MECHR24 30bd72414: under the 1.0 rules Calloused Marrow is the 1.0 tables' "5% increased
    # maximum Life if you have at least 100 Tribute", which PoB parses; 0.5's Volatility line parses in neither form)
    from builder import rules10

    if rules10.on():
        assert "Calloused Marrow" not in skipped and "Calloused Marrow" in label, (label, skipped)
    else:
        assert "Calloused Marrow" in skipped  # (neither form parses: still listed, never guessed)


def test_source_lines_hand_an_expected_jewels_override_lines_apart_with_their_share(engine, monkeypatch):
    """(COV77) bridge.sourceLines' `overrides`: the jewel's Historic override lines on an expected-mode conquered notable,
    each at A/N (the allocated conquered notables over all in the radius), never in `lines`."""
    # (E0: the live 1.0.1 data draws 1.0's radius, 30% smaller, whatever POE2_RULES says: this build has no allocated notable
    # in it, so one is allocated here. Was: 0.5's radius, which held one.)
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder.pob import codes
    from builder.search.jewels import SEED_RANGE
    from builder.search.radius import compact

    engine.call("loadXml", xml=codes.decode((REFERENCE / "2b75b.txt").read_text(encoding="utf-8").strip()))
    sockets = [n["id"] for n in engine.call("allocatedNodes")["nodes"] if n["type"] == "Socket"]
    raw = next(u["raw"] for u in GameData().uniques if u["name"] == "Undying Hate")
    text = SEED_RANGE.sub(lambda m: f"100{m.group(3)}", compact(raw, (1,)))
    text += ("\nOne Conquered Notable Passive Skill becomes Toll of Agony"
             "\nOne Conquered Notable Passive Skill becomes Twice Bled")
    engine.call("equip", slot=f"Jewel {sockets[0]}", raw=text)
    info = engine.call("setTimeless")
    if not any(n["mode"] == "expected" and n["allocated"] for n in info["nodes"]):
        near = [n["id"] for n in info["nodes"] if n["mode"] == "expected"]
        assert near, info
        engine.call("allocate", add=near[:1])
        info = engine.call("setTimeless")
    label = info["overrides"][0]["label"]
    count = int(label.split("of the ")[1].split()[0])
    allocated = [n for n in info["nodes"] if n["mode"] == "expected" and n["allocated"]]
    source = engine.call("sourceLines")
    over = {o["text"]: o["share"] for o in source.get("overrides") or []}
    print(label, len(allocated), over)
    toll = "25% chance for Thorns to Retaliate against Non-Melee Hits if you have at least 200 Tribute"
    bled = "20% of Physical Damage prevented Recouped as Life if you have at least 100 Tribute"
    assert toll in over and bled in over
    assert over[toll] == pytest.approx(min(1.0, len(allocated) / count)) and 0 < over[toll] <= 1
    texts = {line["text"] for line in source["lines"]}
    assert toll not in texts and bled not in texts


def test_the_jewels_conquered_passives_also_grant_lines_reach_pob(engine):
    """(COV77; COV76's V7 via the manager 01:55) "Conquered Attribute Passive Skills also grant +N to Tribute"
    (HistoricAbyssJewelAttributesGrantExtraTribute): PoB's own radius-jewel function reads it (ModParser 7188,
    "conquered (%w+) Passive Skills also grant (.*)$", the nodes in the radius by type: Attribute = isAttribute,
    Small = the other Normal ones), so the build's Tribute rises by N for each allocated conquered attribute passive."""
    from builder.pob import codes
    from builder.search.jewels import SEED_RANGE
    from builder.search.radius import compact

    def socket(extra: str) -> float:
        engine.call("loadXml", xml=codes.decode((REFERENCE / "2b75b.txt").read_text(encoding="utf-8").strip()))
        sockets = [n["id"] for n in engine.call("allocatedNodes")["nodes"] if n["type"] == "Socket"]
        raw = next(u["raw"] for u in GameData().uniques if u["name"] == "Undying Hate")
        text = SEED_RANGE.sub(lambda m: f"100{m.group(3)}", compact(raw, (1,))) + extra
        engine.call("equip", slot=f"Jewel {sockets[0]}", raw=text)
        return engine.call("stats", fields=["Tribute"])["Tribute"]

    plain = socket("")
    more = socket("\nConquered Attribute Passive Skills also grant +5 to Tribute")
    print("PROBE tribute", plain, more)
    assert plain > 0 and more > plain and (more - plain) % 5 == 0
