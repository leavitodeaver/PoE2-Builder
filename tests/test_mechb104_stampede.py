"""MECHB104: Stampede's run-up time (models.STAMPEDE_RUNUP, stampede_runup; TIME8's check on 5f4e2f03ca). Pinned to
PoB's use time (STAMPEDE_USE_TIME off); MECHB115's game use time: tests/test_mechb115.py."""
import pytest

from builder.search import models


@pytest.fixture(autouse=True)
def _pob_use_time(monkeypatch):
    monkeypatch.setattr(models, "STAMPEDE_USE_TIME", False)

SETS = [{"label": "Slam", "TotalDPS": 100.0, "Speed": 2.0, "AreaOfEffectRadius": 32},
        {"label": "Footsteps", "TotalDPS": 400.0, "Speed": 2.0, "AreaOfEffectRadius": 12},
        {"label": "Explosion", "TotalDPS": 200.0, "Speed": 2.0, "AreaOfEffectRadius": 12,
         "AreaOfEffectRadiusSecondary": 32}]
DPS = {s["label"]: s["TotalDPS"] for s in SETS}


def _time(mods):
    return sum(m["value"] for m in mods if m["name"] == "TotalAttackTime")


def _more(mods):
    return 1 + sum(m["value"] for m in mods if m["name"] == "DPS") / 100


def test_runup_charged_when_it_pays(monkeypatch):
    monkeypatch.setattr(models, "STAMPEDE_RUNUP", True)
    mods, notes = models.multi_set_model("Stampede", "Slam", SETS, 1.0, False)
    run = 1.2
    added = run / 7.0 + run / 3.7
    counts = 1 + 2 * run / models.STAMPEDE_STEP
    assert _time(mods) == pytest.approx(added, rel=1e-3)
    more = (100 + run / models.STAMPEDE_STEP * 600) / 100
    assert _more(mods) == pytest.approx(more, rel=1e-3) and counts > 1
    tag = next(m for m in mods if m["name"] == "TotalAttackTime")
    assert tag.get("tag") == models.STAMPEDE_RUNUP_TAG
    assert "run-up" in notes[0]["label"] and "walking back" in notes[0]["basis"]
    # damage per second of time: more x use / (use + added) beats the Slam alone (x1) here
    assert more * 0.5 / (0.5 + added) > 1.0


def test_slam_alone_when_the_run_costs_more(monkeypatch):
    monkeypatch.setattr(models, "STAMPEDE_RUNUP", True)
    slow = [dict(s, Speed=8.0) for s in SETS]  # a fast use: the run's fixed seconds cost more than its footsteps pay
    mods, notes = models.multi_set_model("Stampede", "Slam", slow, 1.0, False)
    assert _time(mods) == 0 and mods == [] and "Slam alone" in notes[0]["label"]


def test_free_runup_and_switch_off_keep_the_old_reading(monkeypatch):
    monkeypatch.setattr(models, "STAMPEDE_RUNUP", True)
    old = models.stampede_model("Slam", SETS, DPS)
    assert models.multi_set_model("Stampede", "Slam", SETS, 1.0, True) == old and _time(old[0]) == 0
    monkeypatch.setattr(models, "STAMPEDE_RUNUP", False)
    assert models.multi_set_model("Stampede", "Slam", SETS, 1.0, False) == old


def test_movement_speed_shortens_the_run(monkeypatch):
    monkeypatch.setattr(models, "STAMPEDE_RUNUP", True)
    base = _time(models.multi_set_model("Stampede", "Slam", SETS, 1.0, False)[0])
    fast = _time(models.multi_set_model("Stampede", "Slam", SETS, 1.5, False)[0])
    assert fast == pytest.approx(base / 1.5, rel=1e-3)
