"""GEMR26 row 5 (GEMR25's Eviscerate design step 3): the starved main's Parry gear trial (Search.parry_gear_finish): a
Parry-granting Shield base put in the off hand, the starved feeder trials run again, kept only if the score rises. Pure:
stand-ins for the build, the gear and the trials."""
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.inner import Search

SHIELD = SimpleNamespace(type="Shield", base="Crest Shield", unique=False)
BUCKLER = SimpleNamespace(type="Shield", base="Desert Buckler", unique=False)
TARGE = SimpleNamespace(type="Shield", base="Rope Targe", unique=False)


class _Build:
    def __init__(self, held, groups):
        self.equipped = {"Weapon 2": held}
        self._groups = groups
        self.score = 1.0
        self.stats = {}
        self.objective = SimpleNamespace(dps=lambda stats: stats.get("dps", 0.0))

    def groups(self):
        return self._groups

    def snapshot(self):
        return {"equipped": dict(self.equipped), "score": self.score, "groups": list(self._groups),
                "stats": dict(self.stats)}

    def restore(self, snap):
        self.equipped, self.score, self._groups = dict(snap["equipped"]), snap["score"], list(snap["groups"])
        self.stats = dict(snap["stats"])


def _search(held=SHIELD, groups=None, gain=1.0, put_score=0.9, fed=True):
    build = _Build(held, groups or [{"index": 1, "gems": [{"name": "Eviscerate"}]}])

    def put(slot, option):
        build.equipped[slot] = option
        build.score = put_score  # (the buckler alone: its defences)
        return build.score

    gear = SimpleNamespace(options=lambda slot: [BUCKLER, TARGE, SimpleNamespace(type="Shield", base="Rope Targe",
                                                                                  unique=True)], put=put)
    ctx = SimpleNamespace(granting_bases=lambda skill, kind: ("Desert Buckler", "Rope Targe"))
    search = SimpleNamespace(gear=gear, build=build, ctx=ctx)

    def trials(self, deadline):  # (the feeder kept: Engage beside the buckler's Parry)
        self.build.score = 1.0 + gain
        self.build.stats = {"dps": 5.0 if fed else 0.0}
        self.build._groups = self.build._groups + [{"index": 3, "label": inner.COMPLEMENT_LABEL,
                                                    "gems": [{"name": "Engage"}]}]
        return gain > 0
    return search, trials


@pytest.fixture
def patched(monkeypatch):
    monkeypatch.setattr(inner.clock, "now", lambda: 0.0)
    monkeypatch.setattr(Search, "starved_reads", lambda self: {"Frenzy Charges": "x"})
    monkeypatch.setattr(Search, "starved_persistent", lambda self, states, deadline: {})
    return monkeypatch


def test_kept_when_the_score_rises(patched):
    search, trials = _search(gain=1.0)
    patched.setattr(Search, "_side_press_trials", trials)
    assert Search.parry_gear_finish(search, 10.0) is True
    assert search.build.equipped["Weapon 2"].base in ("Desert Buckler", "Rope Targe")
    assert search.build.score == pytest.approx(2.0)
    assert {r["base"] for r in search.parry_gear_rows} == {"Desert Buckler", "Rope Targe"}
    assert all("Engage" in r["feeders"] for r in search.parry_gear_rows)


def test_everything_goes_back_when_it_doesnt_win(patched):
    search, trials = _search(gain=-0.5)
    patched.setattr(Search, "_side_press_trials", trials)
    assert Search.parry_gear_finish(search, 10.0) is False
    assert search.build.equipped["Weapon 2"] is SHIELD and search.build.score == pytest.approx(1.0)
    assert len(search.build.groups()) == 1


@pytest.mark.parametrize("held, groups", [
    (None, None),                                                    # (nothing in the off hand)
    (SimpleNamespace(type="Dagger", base="Glass Shank"), None),      # (not a Shield)
    (BUCKLER, None),                                                 # (it already grants Parry)
    (SHIELD, [{"index": 1, "gems": [{"name": "Eviscerate"}]}, {"index": 2, "gems": [{"name": "Parry"}]}]),
])
def test_gates(patched, held, groups):
    search, trials = _search(held=held, groups=groups)
    patched.setattr(Search, "_side_press_trials", trials)
    assert Search.parry_gear_finish(search, 10.0) is False
    assert search.parry_gear_rows == []


def test_switch_off(patched):
    search, trials = _search()
    patched.setattr(inner, "PARRY_GEAR_TRIAL", False)
    assert Search.parry_gear_finish(search, 10.0) is False


def test_a_buckler_that_only_raises_defences_is_not_kept(patched):
    # (POE2T32051: Array Buckler raised the score by its defences, Eviscerate still at 0 DPS: not this trial's to keep)
    search, trials = _search(gain=0.5, put_score=1.2, fed=False)
    patched.setattr(Search, "_side_press_trials", trials)
    assert Search.parry_gear_finish(search, 10.0) is False
    assert search.build.equipped["Weapon 2"] is SHIELD and search.build.score == pytest.approx(1.0)
