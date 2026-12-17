"""FIXUP6 (16 Dec 2026; GEMR11's POE2T31088): PoB scores Bloodstalker's Death's Dagger at its own attack rate (~790 of
813 Full DPS on a Viper Strike build), though the card triggers it only by killing the Prey. It is kept only at the
build's Prey-kill rate (min(Bloodstalker uses, enemies killed)): 0 on a lone boss, an entry_cut for the rest."""
from __future__ import annotations

import pytest

from builder.preview import assassin
from builder.search import assumptions


class FakeBuild:
    def __init__(self, kills: float, dagger_dps: float = 790.0, speed: float = 1.2, full: bool = True):
        self.kills = (kills, kills, "test")
        self.dagger_dps, self.speed, self.full = dagger_dps, speed, full

    def groups(self):
        return [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": "Viper Strike"}]},
                {"index": 3, "enabled": True, "fullDPS": self.full,
                 "skills": [{"name": "Bloodstalker"}, {"name": assassin.DEATHS_DAGGER}]}]

    def call(self, what, **kw):
        if what == "useRates":
            assert kw["indices"] == [3] and kw["actives"] == [2]
            return {"rates": [{"name": assassin.DEATHS_DAGGER, "TotalDPS": self.dagger_dps, "speed": self.speed}]}
        if what == "stats":
            return {"SkillDPS": [{"name": "Viper Strike", "dps": 23.0},
                                 {"name": assassin.DEATHS_DAGGER, "dps": self.dagger_dps, "count": 1}]}
        raise AssertionError(what)


@pytest.fixture
def bloodstalker(monkeypatch):
    monkeypatch.setattr(assumptions, "_child_left", lambda build, group: 1.0)
    monkeypatch.setattr(assassin, "bloodstalker_use", lambda build: (1 / 9.0, 0.6, "its 9 s cooldown"))


def test_rate_is_zero_on_a_lone_boss():
    assert assassin.deaths_dagger_rate(0.11, 0.0)[0] == 0.0
    assert assassin.deaths_dagger_rate(0.0, 5.0)[0] == 0.0


def test_rate_is_one_dagger_a_prey_kill():
    assert assassin.deaths_dagger_rate(0.11, 5.0)[0] == pytest.approx(0.11)  # (map packs: one Prey a use)
    assert assassin.deaths_dagger_rate(0.11, 0.05)[0] == pytest.approx(0.05)  # (few adds die)


def test_lone_boss_cuts_the_whole_entry(bloodstalker):
    notes = assassin.deaths_dagger_entry(FakeBuild(kills=0.0))
    assert len(notes) == 1
    assert notes[0]["entry_cut"] == {assassin.DEATHS_DAGGER: pytest.approx(790.0)}
    assert notes[0]["value"] == "+0.0 DPS"
    assert "play" not in notes[0]


def test_mapping_keeps_the_prey_kill_share(bloodstalker):
    notes = assassin.deaths_dagger_entry(FakeBuild(kills=4.0, speed=1.2))
    keep = (1 / 9.0) / 1.2
    assert notes[0]["entry_cut"][assassin.DEATHS_DAGGER] == pytest.approx(790.0 * (1 - keep))
    assert "without it 0" in notes[0]["play"]


def test_no_full_dps_group_no_note(bloodstalker):
    assert assassin.deaths_dagger_entry(FakeBuild(kills=0.0, full=False)) == []
    assert assassin.deaths_dagger_entry(FakeBuild(kills=0.0, dagger_dps=0.0)) == []
