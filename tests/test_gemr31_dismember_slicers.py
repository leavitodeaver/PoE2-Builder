"""GEMR31 (RESEARCH125 B6(d); an OVERCOUNT before): only killing blows of skills carrying killing_blows_will_slice_enemies
Dismember, so Dismember's kill chunks count only when the main skill is one of them; any other main's kills are a row."""
from __future__ import annotations

import pytest

from builder.search import r10_gemr1


class _Build:
    def __init__(self, main_id: str, kills: float = 0.5, extra=()):
        self.wind_blades_activated = 0.0
        self.kills = (kills, 0.0, "the preset's adds")
        self._main = main_id
        self._extra = list(extra)

    def main_group(self):
        return {"index": 1, "enabled": True, "mainActiveSkill": 1,
                "gems": [{"name": "X"}, {"name": "Dismember I"}],
                "skills": [{"name": "X", "id": self._main}, {"name": "Flesh Chunks", "id": r10_gemr1.DISMEMBER_ID}]
                + [{"name": e, "id": e} for e in self._extra]}

    def call(self, what, **kw):
        assert what == "useRates" and kw["actives"] == [2]
        return {"rates": [{"name": "Flesh Chunks", "speed": 0.962, "TotalDPS": 29.787, "areaRadius": 15}]}


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.setattr(r10_gemr1.rules10, "on", lambda: True)
    from builder.search import bosses
    monkeypatch.setattr(bosses, "hit_radius", lambda stats, *a, **k: (1.0, "a 1 m boss"))
    monkeypatch.setattr(r10_gemr1, "dismember_kill_share", lambda name, reach, near=None: (0.4, "stub"))


HIT = 29.787 / 0.962


def test_slicing_main_counts_its_kills():
    for main in ("EvisceratePlayer", "RendingDashPlayer", "SiegeOfSandsPlayer", "TearThroughRealityPlayer"):
        dps, notes, _ = r10_gemr1.dismember(_Build(main), {})
        assert dps == pytest.approx(0.5 * 0.4 * HIT), main
        assert "Killing Blows Dismember" in notes[0]["basis"]


def test_other_main_kills_are_a_row_not_the_headline():
    dps, notes, _ = r10_gemr1.dismember(_Build("BoneshatterPlayer"), {})
    assert dps == 0.0
    basis = notes[0]["basis"]
    assert "doesn't Dismember" in basis and f"+{0.5 * 0.4 * HIT:,.1f} DPS" in basis and "OVERCOUNT" in basis
    # a Wind Blade attack in the group: its kills are named, not counted
    basis = r10_gemr1.dismember(_Build("BoneshatterPlayer", extra=["WindBladeAttackPlayer"]), {})[1][0]["basis"]
    assert "Wind Blade kills do Dismember" in basis and "UNDERCOUNT" in basis


def test_slicer_list_is_the_game_data():
    # the player sets carrying the stat in game 27464856 (GrantedEffectStatSets)
    assert r10_gemr1.DISMEMBER_SLICERS == {
        "WindBladeAttackPlayer", "RendingDashPlayer", "UniqueRendingDashPlayer", "EvisceratePlayer",
        "SiegeOfSandsPlayer", "CloneSiegeOfSandsDashPlayer", "SiegeOfTimePlayer", "CloneSiegeOfTimeDashPlayer",
        "TearThroughRealityPlayer", "TearThroughRealityFakeIgnitePlayer"}


def test_sharpened_blades_counts_only_a_slicing_main():
    from types import SimpleNamespace

    from builder.search import r10_gem13
    main = SimpleNamespace(name="Cleave", group=1)
    mods, notes = r10_gem13.sharpened_10(main, 0.05, "adds", (10.0, 8000.0, 3.0), slices=False)
    assert mods == [] and notes[0]["value"] == "+0% as Physical"
    assert "doesn't Dismember" in notes[0]["basis"] and "+4%" in notes[0]["basis"] and "OVERCOUNT" in notes[0]["basis"]
    mods, _ = r10_gem13.sharpened_10(main, 0.05, "adds", (10.0, 8000.0, 3.0), slices=True)
    assert all(m["value"] == pytest.approx(4.0) for m in mods) and len(mods) == 1  # (GEMR37: one any-of mod, A67-331 (a))
    assert mods[0]["anyCondition"] == ["UsingSword", "UsingAxe", "UsingDagger"] and "condition" not in mods[0]


def test_sharpened_for_reads_the_main_id(monkeypatch):
    from types import SimpleNamespace

    from builder.search import r10_gem13
    monkeypatch.setattr(r10_gem13.rules10, "on", lambda: True)
    monkeypatch.setattr(r10_gem13, "_support_values", lambda *a: {r10_gem13.SHARPENED_STATS[0]: 10.0})
    seen = {}
    monkeypatch.setattr(r10_gem13, "sharpened_10", lambda *a, slices=True, **k: seen.setdefault("s", slices) and ([], []) or ([], []))
    build = SimpleNamespace(kills=(0.05, 0.05, "adds"))
    for sid, want in (("EvisceratePlayer", True), ("CleavePlayer", False)):
        seen.clear()
        main = SimpleNamespace(name="M", group=1)
        group = {"gems": [{"name": r10_gem13.SHARPENED}], "skills": [{"name": "M", "id": sid}]}
        r10_gem13.sharpened_for(SimpleNamespace(build=build), main, group)
        assert seen["s"] is want
