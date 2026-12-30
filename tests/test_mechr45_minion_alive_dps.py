"""MECHR45 row 2 (an UNDERCOUNT; real PoB POE2T34873 before, POE2T34874 after): a Reviving minion's alive share is its
minions' DPS MORE (PoB's uses multiplier), not "Minions deal N% less Damage", which shrank each hit before the boss's
Armour (models.MINION_ALIVE_DPS's note)."""
from __future__ import annotations

import importlib

import pytest

from builder.search import models


def _alive():
    skeletons = models.Skill("Summon Skeletal Warriors", group=3, summon={"limit": 6, "persistent": True})
    main = models.Skill("Spark", group=1, spell=True)
    stats = {models.MINION_BOSS_KILLS_STAT: {skeletons.name: (0.05, "x", {})}}
    return models.minion_alive_model([skeletons, main], main, stats)


def test_the_alive_share_is_a_minion_dps_more_not_a_smaller_hit():
    mods, notes = _alive()
    assert len(mods) == 1
    mod = mods[0]
    assert (mod["kind"], mod["name"], mod["type"], mod.get("minion"), mod.get("tag")) == (
        "Raw", "DPS", "MORE", True, models.MINION_ALIVE_TAG)
    assert "line" not in mod  # (no "Minions deal ... Damage" line: that one changes the hit the Armour sees)
    share = models.minion_alive_share(mod)
    assert 0 < share < 1 and notes[0]["value"] == f"{share:.0%} of the fight"


def test_the_share_reads_back_from_either_form():
    assert models.minion_alive_share(models.minion_alive_mod(0.4, "X")) == pytest.approx(0.4)
    old = models.line("Minions deal 1% more Damage", -60.0, skill="X")
    assert models.minion_alive_share(old) == pytest.approx(0.4)
    assert models.minion_alive_share(models.raw_mod("DPS", "MORE", -60.0, skill="X")) is None  # (untagged: not ours)


def test_the_switch_puts_the_old_line_back(monkeypatch):
    monkeypatch.setenv("POE2_MINION_ALIVE_DPS", "0")
    kept = dict(vars(models))
    try:
        importlib.reload(models)
        mods, _ = _alive()
        assert mods[0]["line"] == "Minions deal 1% more Damage" and mods[0]["scale"] < 0
    finally:
        # (the module's own functions again, not new ones by a second reload: other modules hold the first ones, and a later test
        # in the same process compares them)
        vars(models).update(kept)
    assert models.MINION_ALIVE_DPS is True
