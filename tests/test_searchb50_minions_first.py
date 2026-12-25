"""SEARCHB50 row 14 (FRESH1's D88): one more of a minion the build has stands against the best other persistent skill by what each point
of Spirit brings; it used to come after every other one, when no Spirit was left (POE2T36890). Pure: test_searchb46's stand-in."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import minion_counts
from tests.test_searchb46_minion_counts import MINION, Build, gems_of

NO_SNAP = staticmethod(lambda build: None).__func__


def arsonists(spirit=110.0, worth=1.0):
    return Build(spirit, {"name": "Skeletal Arsonist", "each": 39.0, "worth": worth, "free": 0})


def offered(build, floor=0.0):
    return minion_counts.offer(gems_of(build), floor, NO_SNAP)


def test_one_more_is_offered_by_its_worth_and_the_build_is_left_as_it_was():
    build = arsonists()
    offer = offered(build)
    assert build.gems[1]["count"] == 1 and build.left() == 71.0
    assert offer["each"] == 39.0 and offer["most"] == 2 and offer["worth"] == pytest.approx(1 / 39)


def test_as_many_as_the_spirit_holds_go_in_when_the_other_skill_brings_less():
    build = arsonists(200.0)
    assert minion_counts.take(gems_of(build), offered(build), 0.23 / 48, 0.0, NO_SNAP)
    assert build.gems[1]["count"] == 5 and build.left() == 5.0


def test_only_one_more_goes_in_where_the_others_would_bring_less_than_the_rival():
    class Fading(Build):  # (each further minion brings less)
        def bonus(self):
            return -0.2 * (self.standing(self.gems[1]) - 1) ** 2

    build = Fading(200.0, {"name": "Skeletal Arsonist", "each": 39.0})
    assert minion_counts.take(gems_of(build), offered(build), 0.7 / 39, 0.0, NO_SNAP)
    assert build.gems[1]["count"] == 2


def test_nothing_is_offered_without_spirit_without_a_gain_or_with_the_switch_off(monkeypatch):
    assert offered(arsonists(60.0)) is None and offered(arsonists(110.0), floor=40.0) is None
    assert offered(arsonists(worth=0.0)) is None
    monkeypatch.setattr(minion_counts, "FIRST", False)
    assert offered(arsonists()) is None


def test_the_skill_screen_reads_a_minion_skill_at_the_number_its_spirit_holds(monkeypatch):
    from builder.search import gems as gems_module

    monkeypatch.setattr(gems_module, "takeback_snapshot", NO_SNAP)
    build = arsonists(120.0)
    search = SimpleNamespace(gems=gems_of(build), ctx=SimpleNamespace(skill_types=lambda name: MINION if "Arsonist" in name else {"Spell"}))
    assert not minion_counts.screened(search, "Spark") and build.gems[1]["count"] == 1
    assert minion_counts.screened(search, "Skeletal Arsonist") and build.gems[1]["count"] == 3
