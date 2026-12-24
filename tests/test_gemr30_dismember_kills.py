"""GEMR30 (AUDIT105 A67-436): Dismember's kill-made Flesh Chunks are scored from where the preset's adds die
(bosses.adds_near) and where the chunk lands (0.1-3.5 m around the dead add), not 0 on an unverified reading."""
from __future__ import annotations

import pytest

from builder.search import r10_gemr1


class _Build:
    def __init__(self, gem: str, acts: float = 0.0, kills: float = 0.0):
        self.wind_blades_activated = acts
        self.kills = (kills, 0.0, "the preset's adds" if kills else "")
        self._gem = gem

    def main_group(self):
        return {"index": 1, "enabled": True, "gems": [{"name": "Boneshatter"}, {"name": self._gem}],
                "skills": [{"name": "Eviscerate", "id": "EvisceratePlayer"},  # (GEMR31: a main that Dismembers)
                           {"name": "Flesh Chunks", "id": r10_gemr1.DISMEMBER_ID}]}

    def call(self, what, **kw):
        assert what == "useRates" and kw["actives"] == [2]
        return {"rates": [{"name": "Flesh Chunks", "speed": 0.962, "TotalDPS": 29.787, "areaRadius": 15}]}


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.setattr(r10_gemr1.rules10, "on", lambda: True)
    from builder.search import bosses
    monkeypatch.setattr(bosses, "hit_radius", lambda stats, *a, **k: (1.0, "a 1 m boss"))


def test_land_hits_geometry():
    # an add dying at the boss's centre with a reach past the whole disc: every chunk lands within reach
    assert r10_gemr1.dismember_land_hits(0.0, 4.0) == pytest.approx(1.0)
    # at the centre, a 2.5 m reach: the 0.1-2.5 m ring of the 0.1-3.5 m disc
    assert r10_gemr1.dismember_land_hits(0.0, 2.5) == pytest.approx((2.5 ** 2 - 0.1 ** 2) / (r10_gemr1.dismember_land_max() ** 2 - 0.1 ** 2))
    # too far: none; farther is never more
    assert r10_gemr1.dismember_land_hits(6.1, 2.5) == 0.0
    vals = [r10_gemr1.dismember_land_hits(d / 4, 2.5) for d in range(0, 25)]
    assert all(a >= b - 1e-12 for a, b in zip(vals, vals[1:]))


def test_kill_share_from_adds_near():
    # half the kills die within 1 m, the rest within 5 m
    def near(name, m):
        cum = 0.5 if m >= 1.0 else 0.0
        cum = 1.0 if m >= 5.0 else cum
        return cum, cum, "test placements"
    share, how = r10_gemr1.dismember_kill_share("X", 2.5, near=near)
    want = 0.5 * r10_gemr1.dismember_land_hits(1.0, 2.5) + 0.5 * r10_gemr1.dismember_land_hits(5.0, 2.5)
    assert share == pytest.approx(want) and 0 < share < 1 and "test placements" in how
    # no placement data: 0
    assert r10_gemr1.dismember_kill_share("X", 2.5, near=lambda n, m: (0.0, 0.0, "none"))[0] == 0.0


def test_kills_enter_the_headline(monkeypatch):
    monkeypatch.setattr(r10_gemr1, "dismember_kill_share", lambda name, reach, near=None: (0.4, "stub"))
    hit = 29.787 / 0.962
    dps, notes, _ = r10_gemr1.dismember(_Build("Dismember I", kills=0.5), {})
    assert dps == pytest.approx(0.5 * 0.4 * hit)
    assert "Killing Blows Dismember" in notes[0]["basis"] and "Row: every kill" in notes[0]["basis"]  # (GEMR31: was "Some Hits")
    # no kills: 0 (a lone boss)
    assert r10_gemr1.dismember(_Build("Dismember I"), {})[0] == 0.0
