"""FINALIZE7 (POE2T20736, the manager 12 Dec 02:01 (2)): a named main the cost cap holds at x0 can't be cast, so nothing
it triggers happens either: run.named_main_unpaid's failing row and first-note WARNING, whatever the involvement share
(Living Lightning, made by Arc's own hits, carried it to 51% there); a named main whose own entry reads 0 for another
reason gets a plain note (run.named_main_own_zero). inner.main_cost_cut reads the cut PoB holds. Pure."""
import inspect
from types import SimpleNamespace

import pytest

from builder.search import inner, involvement
from builder.search import run as run_module
from builder.search.assumptions import MANA_CAP_TAG


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setattr(run_module, "MAIN_UNPAID", True)


def _arc_final(cut):
    # (POE2T20736's numbers: results_t1/BUILDTEST7_bt3-20261212-015951.json)
    return {"dps": 369.3, "main_dps": 0.0, "main_cost_cut": cut,
            "involvement": {"share": 0.5081, "required": 0.5, "main": "Arc", "sources": [
                {"name": "Living Lightning (computed outside PoB)", "dps": 187.6, "share": 0.508, "involved": 1.0,
                 "why": "in Arc's own group (a skill its group triggers or grants)"},
                {"name": "Elemental Storm", "dps": 181.7, "share": 0.4919, "involved": 0.0,
                 "why": "deals its damage on its own"}]}}


def test_main_cost_cut_reads_the_cap_line_pob_holds():
    mods = [{"kind": "Raw", "name": "DPS", "type": "MORE", "value": -100.0, "skill": "Arc", "tag": MANA_CAP_TAG},
            {"kind": "Raw", "name": "DPS", "type": "MORE", "value": -40.0, "skill": "Spark", "tag": MANA_CAP_TAG}]
    search = SimpleNamespace(assumptions=SimpleNamespace(mods=mods))
    assert inner.main_cost_cut(search, "Arc") == 0.0
    assert inner.main_cost_cut(search, "Spark") == pytest.approx(0.6)
    assert inner.main_cost_cut(search, "Comet") is None  # (no cap line: not capped)
    assert inner.main_cost_cut(search, None) is None
    assert inner.main_cost_cut(SimpleNamespace(), "Arc") is None  # (no assumptions)


def test_a_named_main_held_at_x0_fails_whatever_its_involvement_share():
    final = _arc_final(0.0)
    assert involvement.check_row("Arc", final["involvement"])["ok"] is True  # (the share alone passed: 51%)
    row, note = run_module.named_main_unpaid("Arc", final)
    assert row["ok"] is False and row["label"] == run_module.UNPAID_LABEL and row["delivered"] == "x0.000"
    assert note.startswith("WARNING: you asked for Arc as the main skill, but the build can't pay its costs: it is used "
                           "at x0.000 of its pace, so it deals none of the boss DPS above (369) itself; the damage "
                           "counted as its own (Living Lightning (computed outside PoB) 188) needs Arc to be used")
    assert "fails the request" in note


def test_a_paid_or_unnamed_or_switched_off_main_gets_no_row(monkeypatch):
    assert run_module.named_main_unpaid("Arc", _arc_final(0.5)) == (None, None)  # (paid at half its pace: used)
    assert run_module.named_main_unpaid("Arc", _arc_final(None)) == (None, None)  # (no cap line)
    assert run_module.named_main_unpaid(None, _arc_final(0.0)) == (None, None)  # (the search chose the main)
    assert run_module.named_main_unpaid("Arc", _arc_final(run_module.CAST_CUT))[0] is not None  # (at the cut: fails)
    monkeypatch.setattr(run_module, "MAIN_UNPAID", False)
    assert run_module.named_main_unpaid("Arc", _arc_final(0.0)) == (None, None)


def test_a_named_main_at_0_own_dps_with_involved_sources_gets_a_plain_note(monkeypatch):
    # (BUILDTEST9 bt30's shape: a totem's placing skill reads 0, its Slam in its own group deals the damage)
    final = {"dps": 635.0, "main_dps": 0.0, "involvement": {"share": 0.62, "sources": [
        {"name": "Shockwave Slam", "dps": 393.0, "involved": 1.0, "why": "in Shockwave Totem's own group"},
        {"name": "Spark", "dps": 242.0, "involved": 0.0, "why": "deals its damage on its own"}]}}
    note = run_module.named_main_own_zero("Shockwave Totem", final)
    assert note == ("Shockwave Totem's own entry reads 0 DPS: the damage counted as Shockwave Totem's is Shockwave Slam "
                    "393 (in Shockwave Totem's own group).")
    assert not note.startswith("WARNING")
    assert run_module.named_main_own_zero("Shockwave Totem", {**final, "main_dps": 10.0}) is None  # (deals damage)
    assert run_module.named_main_own_zero(None, final) is None
    monkeypatch.setattr(run_module, "MAIN_UNPAID", False)
    assert run_module.named_main_own_zero("Shockwave Totem", final) is None


def test_the_wiring():
    src = inspect.getsource(run_module.Run)
    # (MAINRULE1: the named main the setup's main group holds, setup_main, one of several named mains)
    row, fail = src.index("named_main_unpaid(setup, final)"), src.index("failing = [c for c in checks")
    assert row < fail  # (the row is in the checks before the failing list: a reason, not feasible)
    assert "named_zero = named_unpaid or named_zero" in src  # (its WARNING goes first, in named_zero's place)
    assert src.index("named_zero = named_unpaid or named_zero") < src.index("self.notes.insert(0, named_zero or named_short)")
    assert '"main_cost_cut": main_cost_cut(search, facts.get("mainSkill"))' in inspect.getsource(inner)


# (FINALIZE7; POE2T20737) the coverage audit's index: a cut index is never recorded as a build, and the ~0 s readings
# recorded before this fix are read past, so the look-ahead cuts the audit again

def test_a_cut_audit_index_is_no_reading_and_old_zero_readings_are_read_past(monkeypatch, tmp_path):
    import json

    from builder.search import tail_costs

    record = tmp_path / "costs.json"
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(record))
    monkeypatch.delenv("POE2_SEARCH_REQUIRED_TAIL", raising=False)
    record.write_text(json.dumps({"1": {"audit index": [0.0]}}))  # (POE2T20733 / 20736's cut indexes, as recorded)
    assert tail_costs.costs(1)["audit index"] == tail_costs.DEFAULTS["audit index"]  # (not 0: the default, LOW)
    record.write_text(json.dumps({"1": {"audit index": [0.0, 46.6, 0.0]}}))
    assert tail_costs.costs(1)["audit index"] == 46.6  # (the slowest real build)
    src = inspect.getsource(inner.finalize_task)
    assert 'trace.append(["blind spots" + (" (index built)" if index_built else ""), round(build.score, 4)])' in src
    assert src.index("index_built = False") < src.index("index_built = not index_ready")  # (set only where it's built)
    row = [["recovery / checks' stats", 1.0, 10.0, 10.0, 0], ["not-modeled list: cut by the run's time limit", 1.0, 10.0,
                                                               10.0, 0], ["blind spots", 1.0, 10.1, 10.1, 0]]
    assert "audit index" not in inner.tail_costs(row, 1)  # (a cut: no reading)


def test_the_per_item_explanations_are_read_and_cut_by_their_measured_cost(monkeypatch, tmp_path):
    # (FINALIZE7; POE2T20738: "why items" 8.1 s from 5.4 s before the hard end, 3.9 s past it)
    import json

    from builder.search import tail_costs

    monkeypatch.setattr(tail_costs, "P90", False)  # (FINALIZE11: the slowest-reading rule, POE2_SEARCH_RESERVE_P90=0)
    rows = [["notes / 1.0 item rows", 1.0, 207.9, 207.9, 0], ["why items", 1.0, 216.0, 216.0, 0]]
    assert inner.tail_costs(rows, 1)["why items"] == pytest.approx(8.1)
    record = tmp_path / "costs.json"
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(record))
    monkeypatch.delenv("POE2_SEARCH_REQUIRED_TAIL", raising=False)
    assert tail_costs.costs(1)["why items"] == tail_costs.DEFAULTS["why items"]  # (no reading: the default, LOW)
    tail_costs.record(1, {"why items": 8.1})
    tail_costs.record(1, {"why items": 5.0})
    assert json.loads(record.read_text())["1"]["why items"] == [8.1, 5.0]
    assert tail_costs.costs(1)["why items"] == 8.1  # (the slowest recent)
    src = inspect.getsource(inner.finalize_task)
    assert "if hard.past(why_ahead):" in src
    assert '"why items": c["why items"]' in inspect.getsource(run_module.finalize_costs_args)


def test_the_fresh_reapply_is_recorded_when_it_runs_and_cut_by_its_measured_cost(monkeypatch, tmp_path):
    # (FINALIZE7; POE2T20739: the fresh score 32.8 s from 10.4 s before the hard end, 22 s past it)
    from builder.search import tail_costs

    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "costs.json"))
    monkeypatch.delenv("POE2_SEARCH_REQUIRED_TAIL", raising=False)
    assert tail_costs.costs(1)["reapply fresh"] == tail_costs.DEFAULTS["reapply fresh"]
    tail_costs.record(1, {"reapply fresh": 32.8})
    assert tail_costs.costs(1)["reapply fresh"] == 32.8
    src = inspect.getsource(inner.finalize_task)
    assert "late = fresh is not None and hard.past(fresh_ahead)" in src
    assert src.index("fresh_started = clock.now()") < src.index('result["tail_costs"]["reapply fresh"]')
    assert '"reapply fresh": c["reapply fresh"]' in inspect.getsource(run_module.finalize_costs_args)


# (FINALIZE7; the manager 12 Dec 02:48 (2)) the guide guard: a move within 0.5% gets the put-back alone, no second guide

class _GuideBuild:
    def __init__(self, score, dps):
        self.score, self.stats, self.restores, self.unfinished = score, {"dps": dps}, 0, []
        self.objective = SimpleNamespace(dps=lambda stats: stats["dps"])

    def snapshot(self):
        return {"score": self.score, "dps": self.stats["dps"]}

    def restore(self, snap):
        self.restores += 1
        self.score, self.stats = snap["score"], {"dps": snap["dps"]}


def _guide(monkeypatch, build, moved_score, moved_dps):
    calls = []

    def rows(search, fresh_base=None):
        calls.append(fresh_base)
        if len(calls) == 1:
            build.score, build.stats = moved_score, {"dps": moved_dps}
        return [{"var": f"row{len(calls)}"}], []

    monkeypatch.setattr(inner, "_guide_rows", rows)
    trace = []
    play, _ = inner.guide_on_delivered(SimpleNamespace(build=build), trace)
    return calls, trace, play


def test_a_tiny_guide_move_is_put_back_without_a_second_guide(monkeypatch):
    monkeypatch.setattr(inner, "GUIDE_RERUN_ALWAYS", False)
    build = _GuideBuild(5.9536, 384.129)  # (POE2T20740: 5.9536 -> 5.9536)
    calls, trace, play = _guide(monkeypatch, build, 5.95365, 384.13)
    assert calls == [None] and build.restores == 1 and build.score == 5.9536  # (put back, one guide)
    assert play == [{"var": "row1"}] and "no second guide" in trace[0][0] and "within 0.5%" in trace[0][0]
    build = _GuideBuild(-20.448, 662.9)  # (POE2T20733's move: far past 0.5%: the second guide, as FINALIZE6)
    calls, trace, _ = _guide(monkeypatch, build, -58.595, 83.2)
    assert calls == [None, False] and build.score == -20.448
    build = _GuideBuild(5.9536, 384.129)  # (a small score move but a DPS move past 0.5%: the second guide)
    calls, _, _ = _guide(monkeypatch, build, 5.9537, 390.0)
    assert calls == [None, False]
    monkeypatch.setattr(inner, "GUIDE_RERUN_ALWAYS", True)  # (the switch: as FINALIZE6)
    build = _GuideBuild(5.9536, 384.129)
    calls, _, _ = _guide(monkeypatch, build, 5.95365, 384.13)
    assert calls == [None, False]


def test_the_plain_re_settle_is_a_required_reserved_step(monkeypatch, tmp_path):
    # (FINALIZE7; the manager 12 Dec 02:48 (3): the plain re-settle comparison REQUIRED, the fresh load optional)
    from builder.search import tail_costs

    assert "re-settle" in tail_costs.STEPS and "re-settle" in tail_costs.ONE_FORM
    assert inner.TAIL_ORDER[-1] == "re-settle"  # (after the export: every earlier look-ahead owes it)
    monkeypatch.setattr(inner, "TAIL_LOOKAHEAD", True)
    assert inner.owed({"export": 7.0, "re-settle": 2.0}, "export") == 2.0
    settles = []
    build = SimpleNamespace(objective=SimpleNamespace(dps=lambda stats: 100.0), stats={})
    search = SimpleNamespace(build=build, settle=lambda: settles.append(1))
    drift = inner.reapply_drift(search, None)
    assert len(settles) == inner.REAPPLY_ROUNDS and drift["fresh"] is None and "settle_seconds" in drift
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "costs.json"))
    monkeypatch.delenv("POE2_SEARCH_REQUIRED_TAIL", raising=False)
    tail_costs.record(1, {"re-settle": 1.2})
    assert tail_costs.costs(1)["re-settle"] == 1.2
    src = inspect.getsource(inner.finalize_task)
    assert 'result["tail_costs"]["re-settle"] = settled' in src
    assert "fresh_ahead += owed(light, \"export\")" in src  # (the fresh cut leaves the re-settle room; FINALIZE8)
