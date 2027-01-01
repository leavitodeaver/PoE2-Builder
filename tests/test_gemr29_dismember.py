"""GEMR29 (MECHR26 row 86): Dismember I / II's Flesh Chunks. PoB scores them at the chunk skill's cast rate with no kill
(real PoB POE2T32067: 29.8 DPS beside Boneshatter's 24.9, an OVERCOUNT of Full DPS on a lone boss); the model owns the
number (PoB's entry cut by assumptions) and adds only Dismember II's Wind Blade chunks on the boss. A stand-in build."""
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


def test_dismember_i_on_a_lone_boss_adds_nothing_and_owns_the_entry():
    dps, notes, held = r10_gemr1.dismember(_Build("Dismember I"), {})
    assert dps == 0.0 and held == ["Dismember I"] and notes and "Full DPS" in notes[0]["basis"]


def test_dismember_ii_chunks_from_wind_blade_activations():
    hit = 29.787 / 0.962
    reach = r10_gemr1.dismember_reach(1.0, 1.5)
    assert 0 < reach <= 1  # (TRAIN193: 1.0.1 throws a chunk 2.5 m at most, 3.5 before: a 1 m boss and a 1.5 m blast reach them all)
    assert 0 < r10_gemr1.dismember_reach(0.5, 1.0) < 1
    dps, notes, held = r10_gemr1.dismember(_Build("Dismember II", acts=2.0), {})
    assert dps == pytest.approx(2.0 * 0.10 * hit * (1 - (1 - reach) ** 4))  # (U607: one Hit a throw, before 4 x reach)
    # no activations: 0, no flat rate
    assert r10_gemr1.dismember(_Build("Dismember II"), {})[0] == 0.0


def test_kills_reach_the_row_only(monkeypatch):
    monkeypatch.setattr(r10_gemr1, "dismember_kill_share", lambda name, reach, near=None: (0.0, "no placements"))
    dps, notes, _ = r10_gemr1.dismember(_Build("Dismember I", kills=0.5), {})
    assert dps == 0.0 and "kills/s" in notes[0]["basis"] and "+0.0 DPS" not in notes[0]["basis"].split("Row:")[1]
