"""R10 GEMR1: Quench (1.0) — the Frenzy consumers it adds, its Cold gain share, its Chilled Ground (pure)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import conditions, r10_gemr1


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


TYPES = {"Earthrend": {"Attack", "Melee", "Hit", "CreatesBuriedBlades"},
         "Boneshatter": {"Attack", "Melee", "Hit"},
         "Twister": {"Attack", "Hit", "SkillConsumesFrenzyChargesOnUse", "CreatesBuriedBlades"}}


def _group(*names, enabled=True):
    return {"enabled": enabled, "gems": [{"name": n} for n in names]}


def test_quench_skills_makers_eruption_and_exclusions():
    got = r10_gemr1.quench_skills([_group("Earthrend", "Quench"), _group("Boneshatter", "Quench"),
                                   _group("Twister", "Quench")], TYPES)
    assert got == {"Earthrend": 1.0}  # (Boneshatter makes no Blades alone; a Frenzy consumer is excluded)
    got = r10_gemr1.quench_skills([_group("Boneshatter", "Quench", "Blade Eruption")], TYPES)
    assert got == {"Boneshatter": pytest.approx(0.05)}
    assert r10_gemr1.quench_skills([_group("Earthrend", "Quench", enabled=False)], TYPES) == {}
    assert r10_gemr1.quench_skills([_group("Earthrend")], TYPES) == {}


def test_quench_skills_off_under_05(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert r10_gemr1.quench_skills([_group("Earthrend", "Quench")], TYPES) == {}


def test_mean_radius():
    # 1.4 m x (1 + 0.5 t) to 4.2 m at 4 s, then 4.2 m: (4 x 2.8 + 2 x 4.2) / 6
    assert r10_gemr1.quench_mean_radius(6.0) == pytest.approx((4 * 2.8 + 2 * 4.2) / 6)
    assert r10_gemr1.quench_mean_radius(2.0) == pytest.approx(1.4 * 1.5)


def test_quench_10_share():
    main = SimpleNamespace(name="Earthrend")
    mods, notes = r10_gemr1.quench_10(main, 0.5, 2.0, "x", 20.0)
    assert len(mods) == 1 and mods[0]["value"] == pytest.approx(5.0)  # 25% of uses x 20%
    mods, notes = r10_gemr1.quench_10(main, 0.0, 2.0, "", 20.0)
    assert mods == [] and notes and "+0%" in notes[0]["value"]
    mods, _ = r10_gemr1.quench_10(main, 3.0, 2.0, "", 20.0)  # (capped at every use)
    assert mods[0]["value"] == pytest.approx(20.0)
    assert r10_gemr1.quench_10(main, 1, 1, "", 20, forbidden={r10_gemr1.QUENCH_ENTRY}) == ([], [])


def test_ground_rate():
    rate, how = r10_gemr1.quench_ground_rate({"Earthrend": (0.4, "a"), "Boneshatter": (2.0, "b")},
                                             {"Earthrend": 1.0, "Boneshatter": 0.05})
    assert rate == pytest.approx(0.4 + 0.1) and "Earthrend" in how


def test_chilled_ground_reads_quench(monkeypatch):
    monkeypatch.setattr(conditions, "ground_stay", lambda stats, r, s, p, still=0.0: (1.0, 1.0, ""))
    share, how = conditions.chilled_ground({}, [], set(), None, (), (0.1, "Earthrend"))
    assert share == pytest.approx(0.6) and "Quench" in how  # 0.1 grounds/s x 6 s
    assert conditions.chilled_ground({}, [], set(), None, (), (0.0, "none")) == (0.0, "")
