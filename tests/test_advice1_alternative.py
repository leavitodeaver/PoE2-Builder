"""(ADVICE1; THE USER's card 12 Dec 2026: "keep the main skill above half the damage, and provide some alternative advice
when delivering the results if it finds a way to do significantly more damage using a different setup"). Pure tests of
builder/search/advice.py and its hooks: the watch never changes a score; it keeps the best rule-breaking reading; the result
advises only past the margin."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.request.schema import Objective as Goal
from builder.search import advice, involvement
from builder.search.objective import Objective

INV = (involvement.LABEL, 0.8, False)


def rows_for(stats):
    return stats["rows"]


def stand_in(found_by_stats=None):
    """A real Objective's score / deficits with the heavy parts replaced (value, _deficits, involved_rows)."""
    o = object.__new__(Objective)
    o.goal = Goal.BOSS
    o.involvement = {"main": "Spark", "weights": {}, "main_gems": ()}
    o.floor_deltas = []
    o.multipliers = {}
    o.value = lambda s: s["v"]
    o.dps = lambda s: s["v"]
    o._deficits = lambda s: list(s["found"])
    o.involved_rows = rows_for
    o.penalty = lambda s: o._weight(o.deficits(s))
    return o


def reading(v, found, spark=0.1):
    return {"v": v, "found": found,
            "rows": [{"name": "Spark", "dps": v * spark, "weight": 1.0, "why": "the main"},
                     {"name": "Comet", "dps": v * (1 - spark), "weight": 0.0, "why": "deals its damage on its own"}]}


def test_breaks_only_named_main():
    assert advice.breaks_only_named_main([INV])
    assert advice.breaks_only_named_main([INV, ("Survive", 0.3, None)])  # (a soft floor: allowed)
    assert not advice.breaks_only_named_main([INV, ("Fire Resistance", 0.1, False)])  # (another request floor)
    assert not advice.breaks_only_named_main([INV, ("Spirit", 0.1, True)])  # (a game limit)
    assert not advice.breaks_only_named_main([("Fire Resistance", 0.1, False)])
    assert not advice.breaks_only_named_main([])


def test_score_is_unchanged_and_the_best_breaker_kept():
    o = stand_in()
    ok, low, high, other = reading(1000.0, []), reading(1500.0, [INV]), reading(3000.0, [INV]), reading(9000.0, [
        INV, ("Fire Resistance", 0.2, False)])
    scores = [o.score(s) for s in (ok, low, high, other)]
    o2 = stand_in()
    o2.involvement = None  # (no main named: no watch)
    assert scores == [o2.score(s) for s in (ok, low, high, other)]  # (the watch changes no score)
    assert getattr(o2, "alt_recorder", None) is None
    rec = o.alt_recorder
    assert rec.seen == 2 and rec.best["dps"] == 3000.0  # (the 9000 one misses another floor: not a candidate)
    assert rec.best["share"] == pytest.approx(0.1)
    assert [x["name"] for x in rec.best["sources"]] == ["Comet", "Spark"]
    o.score(reading(2000.0, [INV]))  # (lower: not kept)
    assert rec.best["dps"] == 3000.0 and rec.seq == 2


def test_switch_off(monkeypatch):
    monkeypatch.setattr(advice, "ON", False)
    o = stand_in()
    o.score(reading(3000.0, [INV]))
    assert getattr(o, "alt_recorder", None) is None
    assert advice.task_field(o) is None


def test_commit_reads_the_held_setup_once():
    o = stand_in()
    s = reading(3000.0, [INV])
    o.score(s)
    groups = [{"gems": [{"name": "Spark", "support": False}, {"name": "Arcane Tempo", "support": True}]},
              {"gems": [{"name": "Cast on Critical", "support": False}, {"name": "Comet", "support": False}]}]
    calls = []
    build = SimpleNamespace(objective=o, stats=s, equipped={"Weapon 1": SimpleNamespace(name="Storm Spire", base="Staff")},
                            groups=lambda: calls.append(1) or groups)
    advice.on_commit(build)
    advice.on_commit(build)  # (pending cleared: one read)
    assert calls == [1]
    setup = o.alt_recorder.best["setup"]
    assert setup["groups"][1] == {"skill": "Cast on Critical", "also": ["Comet"], "supports": [], "enabled": True}
    assert setup["gear"] == {"Weapon 1": "Storm Spire (Staff)"}
    # a what-if reading (the build holds other stats): no read
    o.score(reading(4000.0, [INV]))
    advice.on_commit(SimpleNamespace(objective=o, stats={}, groups=lambda: calls.append(2) or groups))
    assert calls == [1] and o.alt_recorder.best["setup"] is None


def test_a_press_past_the_fight_is_forgotten():
    o = stand_in()
    o.score(reading(3000.0, [INV]))
    marked = advice.mark(o)
    o.score(reading(8000.0, [INV]))
    assert o.alt_recorder.best["dps"] == 8000.0
    advice.forget_since(o, marked)
    assert o.alt_recorder.best["dps"] == 3000.0 and o.alt_recorder.dropped == 1
    marked = advice.mark(o)
    advice.forget_since(o, marked)  # (nothing new: nothing undone)
    assert o.alt_recorder.best["dps"] == 3000.0 and o.alt_recorder.dropped == 1


def test_pooling_over_tasks():
    a = {"best": {"dps": 100.0}, "seen": 2, "snapshots": 1, "snapshot_seconds": 0.01, "dropped": 0}
    b = {"best": {"dps": 300.0}, "seen": 5, "snapshots": 2, "snapshot_seconds": 0.02, "dropped": 1}
    pooled = advice.better(advice.better(None, a), b)
    assert pooled["best"]["dps"] == 300.0 and pooled["seen"] == 7 and pooled["dropped"] == 1
    assert advice.better(pooled, {"best": None, "seen": 1})["best"]["dps"] == 300.0
    assert advice.watch(pooled)["snapshots"] == 3


def alt_pool(dps, setup=None):
    return {"best": {"dps": dps, "value": dps, "share": 0.08, "setup": setup,
                     "sources": [{"name": "Comet", "dps": dps * 0.92, "share": 0.92, "involved": 0.0, "why": ""},
                                 {"name": "Spark", "dps": dps * 0.08, "share": 0.08, "involved": 1.0, "why": ""}]},
            "seen": 3, "snapshots": 1, "snapshot_seconds": 0.0, "dropped": 0}


FINAL = {"dps": 1000.0, "groups": [{"gems": [{"name": "Spark", "support": False}, {"name": "Arcane Tempo", "support": True}]}],
         "gear": {"Weapon 1": {"name": "Wand", "base": "Wand"}}}


def test_advice_fires_only_past_the_margin():
    assert advice.MARGIN == 0.25
    assert advice.advise("Spark", alt_pool(1240.0), FINAL) is None  # (24%: not significant)
    assert advice.advise(None, alt_pool(5000.0), FINAL) is None  # (no main named)
    assert advice.advise("Spark", None, FINAL) is None
    setup = {"groups": [{"skill": "Spark", "also": [], "supports": ["Controlled Destruction"], "enabled": True},
                        {"skill": "Cast on Critical", "also": ["Comet"], "supports": [], "enabled": True}],
             "gear": {"Weapon 1": "Storm Spire (Staff)"}}
    out = advice.advise("Spark", alt_pool(1250.0, setup), FINAL)
    assert out is not None and out["gain"] == pytest.approx(0.25) and out["confidence"] == "LOW"
    assert out["takes_over"] == ["Comet"] and "8%" in out["breaks"]
    ch = out["changes"]
    assert ch["skills_added"] == [{"skill": "Cast on Critical", "supports": []}]
    assert ch["supports"] == [{"skill": "Spark", "add": ["Controlled Destruction"], "remove": ["Arcane Tempo"]}]
    assert ch["gear"] == [{"slot": "Weapon 1", "alternative": "Storm Spire (Staff)", "delivered": "Wand"}]
    text = out["text"]
    assert "1,250 boss DPS" in text and "25% more" in text and "breaks your named-main rule" in text
    assert "Comet (92%)" in text and "Cast on Critical" in text and "name Comet as the main skill" in text


def test_advice_without_a_read_setup_says_so():
    out = advice.advise("Spark", alt_pool(5000.0), FINAL)
    assert out["changes"]["read"] is False and "weren't recorded" in out["text"]
