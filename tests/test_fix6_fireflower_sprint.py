"""(U444) Fireflower's burn is a Hit on you: while you Sprint each one sets off Gloomform's explosion."""
import math
from types import SimpleNamespace

import pytest

from builder.search import missing6, models

LINE = "Take 100 Fire Damage when you Ignite an Enemy"
GROUNDS = [("Radiance", 0.8, 50.0, "how", True), ("Flamewalker's trail (Birth of Fury)", 0.3, 20.0, "how", False), ("Burning Ground", 1.0, 9.0, "how", False)]


def test_each_ignite_that_runs_out_burns_you_once():
    feeds = models.fireflower_feeds([LINE], GROUNDS, 5.0)
    assert [round(f[0], 3) for f in feeds] == [0.16, 0.06] and all(math.isinf(f[1]) for f in feeds)  # (the ground you place isn't a Sprint's)
    assert "Radiance" in feeds[0][2] and feeds[1][2].startswith("Fireflower's burn as Flamewalker's trail Ignites")
    assert models.fireflower_feeds([LINE], GROUNDS, 0.0)[0][0] == pytest.approx(0.2)  # (an Ignite's own four seconds)


def test_nothing_without_the_item_or_the_ignite(monkeypatch):
    assert models.fireflower_feeds([], GROUNDS, 5.0) == () == models.fireflower_feeds([LINE], [("Radiance", 0.0, 1.0, "", True)], 5.0)
    monkeypatch.setattr(models, "FIREFLOWER_SPRINT", False)
    assert models.fireflower_feeds([LINE], GROUNDS, 5.0) == ()


def test_the_burns_join_the_minions_deaths():
    dying, burns = ((1.5, math.inf, "the boss's hits on your Minions"),), models.fireflower_feeds([LINE], GROUNDS[:1], 5.0)
    build = SimpleNamespace(sprint_blast=(5000.0, 3.0), self_damage=300.0, minion_died_alone=dying, fireflower_feeds=burns)
    blast, hits = missing6.sprint_blast(build)
    assert blast == 5000.0 and hits == (*dying, *burns)
    rate, how = models.deaths_in_bout(hits, 20.0)
    assert rate == pytest.approx(1.66)
    words = missing6.self_hits(build, how)
    assert "Heartbound Loop" in words and "burns you again" in words
    build.self_damage = 0.0  # (no Heartbound Loop: the burns alone)
    assert missing6.sprint_blast(build)[1] == burns
    assert "Heartbound Loop" not in missing6.self_hits(build, burns[0][2])
    assert "Heartbound Loop" in missing6.self_hits(SimpleNamespace(), "Raging Spirits's temporary minions")
