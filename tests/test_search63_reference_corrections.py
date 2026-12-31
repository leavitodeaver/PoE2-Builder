"""SEARCH63 (MECHB106's find via the manager, 5 Dec 12:24): every path that loads a build and scores it puts the ledger's
passive corrections on (inner.apply_passive_corrections, the bridge's applyPassiveCorrections), as Search.setup /
setup_seed / load always did for searched builds. gate4.fair_reference, gate4.own_config_dps, inner.fresh_score and
baseline.baseline_task didn't, so every gate REFERENCE read none of them (37c4038d1c's meta-gem triggered skills x0.667).
The bridge puts a correction on once per tree and node|entry, so a repeat call applying 0 shows it was already on."""
from __future__ import annotations

import faulthandler
import importlib.util
import inspect
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _gate4():
    spec = importlib.util.spec_from_file_location("gate4", ROOT / "benchmarks" / "gate4.py")
    gate4 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate4)
    return gate4


def test_apply_passive_corrections_sends_the_ledgers_nodes_and_skips_an_empty_ledger():
    from builder.ledger.items import tattoo_corrections
    from builder.search.inner import apply_passive_corrections

    calls = []
    build = SimpleNamespace(call=lambda method, **kw: calls.append((method, kw)) or {"applied": 3, "failed": []})
    nodes = [{"id": 1, "entry": "e", "lines": ["flag:X"]}]
    assert apply_passive_corrections(build, SimpleNamespace(passive_corrections=nodes)) == {"applied": 3, "failed": []}
    assert calls == [("applyPassiveCorrections", {"nodes": nodes, "runes": tattoo_corrections()})]  # (OLD1, U278 (12))
    assert apply_passive_corrections(build, SimpleNamespace(passive_corrections=[])) is None
    assert len(calls) == 1


def test_the_fresh_and_baseline_scorings_put_the_corrections_on_right_after_loading():
    from builder.search import baseline, inner

    fresh = inspect.getsource(inner.fresh_score)
    assert fresh.index('build.call("loadXml"') < fresh.index("fresh.correct_passives()") < fresh.index("build.refresh()")
    base = inspect.getsource(baseline.baseline_task)
    assert base.index('build.call("newBuild")') < base.index("search.correct_passives()") < base.index('"setClass"')
    assert "apply_passive_corrections(self.build, self.ctx)" in inspect.getsource(inner.Search.correct_passives)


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
    trio = (PobEngine(), PobEngine(), PobEngine())
    yield trio
    for engine in trio:
        engine.close()
    if enabled:
        faulthandler.enable()


def test_a_gate_reference_is_scored_with_the_ledgers_passive_corrections(engines, monkeypatch):
    """Real PoB, 2b75d: on an engine nothing has corrected, the corrections put on now apply (the control); after
    gate4.fair_reference and gate4.own_config_dps, a repeat applies none (they were already on)."""
    from builder.data import GameData
    from builder.pob import codes
    from builder.request.constraints import FACT_FIELDS
    from builder.search.context import Context, make_payload

    gate4 = _gate4()
    control, own_engine, fair_engine = engines
    xml = codes.decode((ROOT / "benchmarks" / "reference" / "2b75d.txt").read_text(encoding="utf-8").strip())
    own_engine.call("loadXml", xml=xml)
    facts = own_engine.call("facts", fields=FACT_FIELDS + ["FullDPS", "SkillDPS"])
    tree = set(GameData().keystones)
    keystones = sorted(p["name"] for p in facts["passives"] if p["type"] == "Keystone" and p["name"] in tree)
    request = gate4.reference_request("2b75d", facts, keystones)
    nodes = Context(make_payload(request)).passive_corrections
    assert nodes

    control.call("loadXml", xml=xml)
    assert control.call("applyPassiveCorrections", nodes=nodes)["applied"] > 0

    assert gate4.own_config_dps(own_engine, request) > 0
    assert own_engine.call("applyPassiveCorrections", nodes=nodes)["applied"] == 0

    monkeypatch.setattr(gate4, "_score_finished", lambda search: None)  # (the finished-state steps: their own tests)
    gate4.fair_reference(fair_engine, xml, request)
    assert fair_engine.call("applyPassiveCorrections", nodes=nodes)["applied"] == 0
