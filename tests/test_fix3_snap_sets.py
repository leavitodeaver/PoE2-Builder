"""FIX3, U418 (AUD1, an OVERCOUNT of about x5 to x10): Snap as the main skill needs a Freeze, Shock or Ignite on the boss for each cast and
deals that ailment's blast. Pure: no PoB."""
from __future__ import annotations

import math

import pytest

from builder.search import models, snap_sets
from builder.search.models import Skill

SETS = [{"label": "Cold", "TotalDPS": 1000.0}, {"label": "Lightning", "TotalDPS": 460.0}, {"label": "Fire", "TotalDPS": 400.0}]
SNAP = Skill("Snap", 1, spell=True, stat_set="Cold")
NONE = (0.0, "")


def _model(uses, found, bolted=NONE, **kw):
    mods, notes = snap_sets.model(SNAP, "Cold", SETS, uses, found, bolted, **kw)
    return 1 + mods[0]["value"] / 100 if mods else 1.0, notes


def test_nothing_on_the_boss_means_nothing():
    factor, notes = _model(1.25, {})
    assert factor == pytest.approx(models.AILMENT_FLOOR) and "no Freeze" in notes[0]["basis"] and "Without one: 0" in notes[0]["play"]


def test_shocked_ground_gives_one_lightning_blast_a_second_while_he_stands_in_it():
    found = {"Shock": (0.4, 0.0, 0.4)}
    share = snap_sets.finds(1.25, found)
    assert share["Lightning"] == pytest.approx(0.4 * 1.0 / 1.25) and share["Cold"] == share["Fire"] == 0.0  # (1 s immune, 0.8 s casts)
    assert _model(1.25, found)[0] == pytest.approx(0.32 * 0.46)
    assert snap_sets.finds(0.5, found)["Lightning"] == pytest.approx(0.4)  # (a cast every 2 s: each finds it back)


def test_a_shock_by_hits_comes_back_after_the_immunity_and_the_wait():
    a, cast = 2.0, 0.8
    assert snap_sets.every(cast, a, 0.0) == pytest.approx(1 / (1.0 + 0.5))
    assert snap_sets.every(2.0, a, 0.0) == pytest.approx(1 / (2.0 + math.exp(-2.0) / 2.0))  # (it had a second to come back in)
    assert snap_sets.every(cast, a, 1.0) == pytest.approx(1.0)
    assert snap_sets.finds(1 / cast, {"Shock": (1.0, a, 0.0)})["Lightning"] == pytest.approx(cast / 1.5)


def test_a_unique_bosss_freeze_gives_three_cold_blasts():
    assert snap_sets.finds(1.0, {"Freeze": (0.5, 0.1, 3.0)})["Cold"] == pytest.approx(0.3)
    assert snap_sets.finds(1.0, {"Freeze": (0.2, 0.1, 3.0)})["Cold"] == pytest.approx(0.2)  # (no more than are cast while it lasts)


def test_more_than_you_can_cast_is_shared_out():
    share = snap_sets.finds(1.0, {"Freeze": (0.9, 1.0, 3.0), "Shock": (1.0, 50.0, 1.0), "Ignite": (1.0, 50.0, 1.0)})
    assert sum(share.values()) == pytest.approx(1.0) and share["Lightning"] == pytest.approx(share["Fire"])


def test_what_is_left_goes_on_your_frostbolts():
    share = snap_sets.finds(1.0, {"Shock": (0.4, 0.0, 0.4)}, bolts=0.25)
    assert share["Cold"] == pytest.approx(0.25) and share["Lightning"] == pytest.approx(0.4)
    assert snap_sets.finds(1.0, {}, bolts=5.0)["Cold"] == pytest.approx(1.0)


def test_beside_another_main_skill_only_the_blast_is_told():
    """consume_cap holds its uses to those that find one already."""
    factor, _ = _model(1.25, {"Shock": (0.4, 0.0, 0.4)}, beside=True)
    assert factor == pytest.approx(0.46)
    assert _model(1.25, {}, beside=True) == (1.0, [])


def test_the_switch_the_ban_and_its_own_line(monkeypatch):
    found = {"Shock": (0.4, 0.0, 0.4)}
    assert _model(1.25, found, forbidden={snap_sets.ENTRY}) == (1.0, [])
    mods, _ = snap_sets.model(SNAP, "Cold", SETS, 1.25, found, NONE)
    scaled = [{**s, "TotalDPS": s["TotalDPS"] * (1 + mods[0]["value"] / 100)} for s in SETS]
    again, _ = snap_sets.model(SNAP, "Cold", scaled, 1.25, found, NONE, previous=mods)
    assert again[0]["value"] == pytest.approx(mods[0]["value"])  # (the pass after reads its own line out)
    monkeypatch.setattr(snap_sets, "SNAP_SETS", False)
    assert _model(1.25, found) == (1.0, [])
