"""GEMR34 (the manager 19 Dec 06:01; THE USER's named-main rule, memory named-main-involvement): who triggers Foul Eye's
eyes, for the named main's involvement share. The eyes' beams go to the source of the Hit that triggered each eye
(the main's Hits, the Lightless Stalker's, the eyes' own beams), published as build.foul_eye_owners and put under the
added source "Foul Eye Beam" in Objective.added_owners, which involvement.owned_weight reads. Real PoB POE2T34613
(Spark + The Watcher in the Dark): Foul Eye Beam weight 0 -> 0.085 (Spark 8%, Stalker 8%, eyes 84%); the involved share
5.3% -> 13.4%. Pure: GEMR28's stand-ins."""
from __future__ import annotations

import pytest

from builder.search import involvement, r10_gemr1 as g

from test_gemr28_foul_eye import _Assumptions, _Build, _Main  # noqa: F401  (GEMR28's stand-ins)

ROWS = [{"name": "Lightless Stalker", "gemLevel": 16, "minionHitMore": 2.0},
        {"name": "Foul Eye", "gemLevel": 16, "minionHitMore": 2.0}]


@pytest.fixture(autouse=True)
def rules10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def test_the_beams_are_split_by_who_triggered_the_eyes():
    build = _Build(ROWS)
    mods, notes = g.foul_eye_for(_Assumptions(build), _Main(), {"Speed": 2.0, "HitChance": 100})
    owners = getattr(build, g.FOUL_EYE_OWNERS)
    assert set(owners) == {"Spark", g.FOUL_EYE_STALKER, g.FOUL_EYE}
    assert sum(owners.values()) == pytest.approx(mods[0]["value"] / 100, rel=1e-3)
    w, why = involvement.owned_weight("Spark", {}, owners)
    assert 0 < w < 0.5 and "Spark the main skill's own" in why
    assert "by lineage" in notes[0]["rows"][-1]


def test_no_stalker_no_owners_left_from_before():
    build = _Build(ROWS)
    g.foul_eye_for(_Assumptions(build), _Main(), {"Speed": 2.0, "HitChance": 100})
    build.rows = [{"name": "Spark"}]
    g.foul_eye_for(_Assumptions(build), _Main(), {"Speed": 2.0, "HitChance": 100})
    assert getattr(build, g.FOUL_EYE_OWNERS) == {}
