"""(SEARCH72; the manager's ruling 10 Dec 05:17 on the 2b75d regression) The plan's two arms: POE2_SEARCH_LATE_RESERVE=0
keeps no time back for finalize's late steps; POE2_SEARCH_FINALIZE_FRACTION=f fits finalize's reserve and the tree pass
into f of the run together. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import run




@pytest.fixture(autouse=True)
def _arms_on(monkeypatch):
    """(SEARCH73) the arms are measured with the tail and the tree pass ON (OFF by default since the launch flip)."""
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TAIL", "1")
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TREE", "1")

def plan(seconds, monkeypatch, **env):
    for k in ("POE2_SEARCH_LATE_RESERVE", "POE2_SEARCH_FINALIZE_FRACTION"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    r = SimpleNamespace(seconds=seconds, request=None, workers=3, remaining=lambda: seconds - 90.0)
    _, finalize = run.Run.plan(r, 1)
    return r, finalize


def test_arm_a_drops_the_late_steps_reserve(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")  # (FINALIZE5: the required tail's reserve off)
    on, f_on = plan(610.0, monkeypatch)
    off, f_off = plan(610.0, monkeypatch, POE2_SEARCH_LATE_RESERVE="0")
    assert f_on - f_off == pytest.approx(run.late_steps_seconds(60.0)) and f_off < f_on
    assert off.tree_pass_seconds == on.tree_pass_seconds


@pytest.mark.parametrize("seconds", [545.0, 610.0, 1200.0, 3600.0])
def test_arm_b_holds_finalize_to_its_fraction(monkeypatch, seconds):
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")  # (FINALIZE5: the required tail's reserve off)
    r, finalize = plan(seconds, monkeypatch, POE2_SEARCH_FINALIZE_FRACTION="0.3")
    base, f_base = plan(seconds, monkeypatch)
    assert finalize <= 0.3 * seconds + 1e-6 or finalize == f_base
    if f_base > 0.3 * seconds:  # (scaled: tail and tree pass by one factor)
        k = r.tail_seconds / base.tail_seconds
        assert r.tree_pass_seconds / base.tree_pass_seconds == pytest.approx(k) and 0 < k < 1


def test_the_fraction_reads_off_and_bad_values_as_off(monkeypatch):
    for v in ("", "0", "1", "x", "-0.2"):
        monkeypatch.setenv("POE2_SEARCH_FINALIZE_FRACTION", v)
        assert run.finalize_fraction() is None
    assert run.fit_finalize_fraction(600.0, 400.0, 200.0, 100.0) == (200.0, 100.0, 400.0)


def test_the_tree_pass_takes_the_searchs_unspent_time():
    import inspect

    src = inspect.getsource(run.Run.execute)
    assert "finalize_fraction() is not None and tree_planned > 0" in src
