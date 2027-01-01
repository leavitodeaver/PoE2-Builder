"""FIX5, U447: Nightfall's throw comes again at once where its slam destroyed an Ice Crystal."""
from types import SimpleNamespace

import pytest

from builder.search import follow_ups, models
from builder.search.models import Skill

THROW = {"index": 2, "gems": [], "skills": [{"name": "Soaring Midnight"}, {"name": "Embrace The Fall"}]}
WALL = {"index": 3, "gems": [{"name": "Frost Wall"}], "skills": [{"name": "Frost Wall"}]}
FOUND = [Skill("Boneshatter", 1), Skill("Soaring Midnight", 2, cooldown=4.0)]


def _assumptions(walls: float | None, cooldown=4.5, mods=(), groups=None):
    """A stand-in: a throw of 0.5 s (1.0's cooldown 4 s + its use), a slam of 1 s, Frost Walls at `walls` a second."""
    rates = {(2, 1): {"name": "Soaring Midnight", "cooldown": cooldown, "cooldownAdded10": 0.5, "cooldownRecoveryMod": 1.0,
                      "castRate": 2.0, "speed": 1 / cooldown},
             (2, 2): {"name": "Embrace The Fall", "speed": 1.0}}
    groups = groups or [{"index": 1, "main": True, "gems": [], "skills": [{"name": "Boneshatter"}]}, THROW] + ([WALL] if walls is not None else [])

    def call(what, **kw):
        assert what == "useRates", what
        return {"rates": [dict(rates[(i, a)], index=i) for i, a in zip(kw["indices"], kw["actives"])]}

    def side(main_index, pick, fired):
        return [({"index": 3, "name": "Frost Wall"}, walls, "its cooldown") for g in groups if g["index"] == 3 and pick(g)]
    return SimpleNamespace(build=SimpleNamespace(groups=lambda: groups, call=call, objective=SimpleNamespace(busy=lambda: 0.0)),
                           mods=list(mods), _side_rows=side)


def _skipped(me, forbidden=frozenset()):
    return follow_ups.throw_skipped(me, FOUND, FOUND[0], 1, {"CritChance": 0.0}, set(forbidden))


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setattr(follow_ups, "NIGHTFALL_SKIP", True)


def test_the_share_of_slams_that_find_a_crystal():
    assert follow_ups.found_share(0.0, 1.5, 4.5) == 0.0
    assert follow_ups.found_share(1.0, 1.5, 4.5) == 1.0  # (more groups than slams)
    f = follow_ups.found_share(0.2, 1.5, 4.5)
    assert f == pytest.approx(0.2 * (f * 1.5 + (1 - f) * 4.5))  # (a group a slam that finds one)


def test_with_a_wall_each_slam_the_throw_comes_at_once():
    mods, notes = _skipped(_assumptions(1.0))
    assert mods[0]["name"] == "CooldownRecovery" and mods[0]["type"] == "MORE" and mods[0]["group"] == 2
    assert 0.5 + 4.0 / (1 + mods[0]["value"] / 100) == pytest.approx(1.5, abs=1e-3)  # (the throw's 0.5 s and the slam's 1 s)
    assert "every 1.50 s (without crystals 4.50 s)" in notes[0]["value"] and "100% of the slams" in notes[0]["basis"]


def test_a_wall_each_five_seconds_skips_some():
    mods, notes = _skipped(_assumptions(0.2))
    f = follow_ups.found_share(0.2, 1.5, 4.5)
    assert 0.5 + 4.0 / (1 + mods[0]["value"] / 100) == pytest.approx(f * 1.5 + (1 - f) * 4.5, abs=1e-3)


def test_no_crystals_no_change_but_a_note():
    mods, notes = _skipped(_assumptions(None))
    assert mods == [] and "nothing in the build makes Ice Crystals" in notes[0]["basis"]


def test_the_next_round_gives_the_same_line():
    first = _skipped(_assumptions(1.0))[0]
    again = _skipped(_assumptions(1.0, cooldown=1.5, mods=first))[0]
    assert again[0]["value"] == pytest.approx(first[0]["value"], rel=1e-3)


def test_the_switch_and_a_build_without_the_shield(monkeypatch):
    assert _skipped(_assumptions(1.0), {follow_ups.NIGHTFALL_ENTRY}) == ([], [])
    assert follow_ups.throw_skipped(_assumptions(1.0), FOUND[:1], FOUND[0], 1, {}, set()) == ([], [])
    monkeypatch.setattr(follow_ups, "NIGHTFALL_SKIP", False)
    assert _skipped(_assumptions(1.0)) == ([], [])


def test_midnight_zenith_feeds_it():
    me = _assumptions(None, groups=[{"index": 1, "main": True, "gems": [], "skills": [{"name": "Boneshatter"}]}, THROW])
    plain = me.build.call

    def call(what, **kw):
        return {"skills": [{"name": "Midnight Zenith", "levelStats": {}}]} if what == "activeSkills" else plain(what, **kw)
    me.build.call = call
    found = [*FOUND, Skill("Midnight Zenith", 4)]
    stats = {"Speed": 1.0, "HitChance": 100.0, "CritChance": 100.0}
    groups, how = follow_ups.crystal_groups(me, found, found[0], 1, stats)
    assert groups == pytest.approx(models.hits_per_second(stats) * 0.4) and "Midnight Zenith" in how
