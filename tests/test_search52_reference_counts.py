"""SEARCH52 (the manager 30 Nov 21:32, SEARCHD6's hand-back: an OVERCOUNT in references): gate4.fair_reference (and
NINJA1's calibration, which calls it) holds a pasted gem count to what the skill can keep alive, as the paste path does
(Search.fit_gem_counts, SEARCHD6). Real PoB, on SEARCHD6's fixture: NINJA1's 43e23bcc35 saved Fragments of the Past at
count 10 (its volcano scored ten times: 380,808 vs 65,755 with the cap). The finished-state scoring is stubbed out (its
own tests); the cap runs for real."""
from __future__ import annotations

import faulthandler
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CODES = Path(__file__).parent / "fixtures" / "codes"


@pytest.fixture(scope="module")
def engines():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    pair = (PobEngine(), PobEngine())
    yield pair
    for engine in pair:
        engine.close()
    if enabled:
        faulthandler.enable()


def test_a_references_saved_gem_count_is_held_to_its_live_cap(engines, monkeypatch):
    from builder.data import GameData
    from builder.pob import codes
    from builder.request.constraints import FACT_FIELDS

    spec = importlib.util.spec_from_file_location("gate4", ROOT / "benchmarks" / "gate4.py")
    gate4 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate4)
    engine, fair_engine = engines
    xml = codes.decode((CODES / "ninja_43e23bcc35_fragments_count10.txt").read_text().strip())
    engine.call("loadXml", xml=xml)
    facts = engine.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
    tree = set(GameData().keystones)
    keystones = sorted(p["name"] for p in facts["passives"] if p["type"] == "Keystone" and p["name"] in tree)
    request = gate4.reference_request("43e23bcc35", facts, keystones)
    monkeypatch.setattr(gate4, "_score_finished", lambda search: None)  # (the finished-state steps: their own tests)
    fair = gate4.fair_reference(fair_engine, xml, request)
    said = [n for n in fair["gem_counts"] if n.startswith("Fragments of the Past's saved count 10 held to ")]
    assert said and " held to 2 " in said[0]  # (Overabundance II in its group: 1 volcano + 1, SEARCHD6's reading)
    rows = {r["name"]: r for r in fair_engine.call("gemCounts")["rows"]}
    assert rows["Fragments of the Past"]["count"] == 2
