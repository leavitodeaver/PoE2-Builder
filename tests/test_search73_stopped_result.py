"""(SEARCH73; UIBREAK2's F26) Stop pressed before the search has any build (e.g. during the skill screen, whose empty
shortlist read as "no allowed skill deals damage") gives a "stopped" result whose feasibility isn't judged."""
from pathlib import Path
from types import SimpleNamespace

from builder.search import run as run_mod
from builder.search.run import STOPPED_REASON, Run


def stub(cancelled: bool) -> Run:
    r = Run.__new__(Run)
    r.should_cancel = lambda: cancelled
    r.request = SimpleNamespace(model_dump=lambda mode=None: {"class_name": "Witch"})
    r.notes, r.price_table, r.evals_done, r.workers, r.probes, r.cpu_clock = [], None, 0, 1, {}, False
    r.elapsed = lambda: 20.0
    r.started = run_mod.clock.now()
    return r


def test_a_stop_before_any_build_is_not_infeasible():
    result = stub(True).result_infeasible(["no allowed skill deals damage in PoB with the allowed weapons"])
    assert result["status"] == "stopped" and result["feasible"] is None
    assert result["reasons"] == [STOPPED_REASON] and STOPPED_REASON.startswith("Stopped before any build was found")
    assert result["stop_context"] == ["no allowed skill deals damage in PoB with the allowed weapons"]


def test_without_a_stop_the_infeasible_result_is_unchanged():
    result = stub(False).result_infeasible(["no allowed skill deals damage in PoB with the allowed weapons"])
    assert result["status"] == "infeasible" and result["feasible"] is False
    assert result["reasons"] == ["no allowed skill deals damage in PoB with the allowed weapons"]


def test_the_result_page_heads_a_stopped_run_as_stopped():
    js = (Path(run_mod.__file__).resolve().parents[1] / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'result.status === "stopped" ? "Stopped before any build was found."' in js
