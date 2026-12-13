"""ITEMS15 (the manager 13 Dec 16:55): Sable Edge's Feasting Blade, played ON or OFF by the objective
(Assumptions.feasting_blade; r10_models10.FEASTING_BLADE's note). The bridge side (LifeLeechRate x the window share,
LedgerLifeLeechRateRaw kept) was probed on real PoB: POE2T26023-26025."""
import math
from types import SimpleNamespace

import pytest

from builder.search import models, r10_models10 as r
from builder.search.assumptions import Assumptions

LINE = "Grants Skill: Level 19 Feasting Blade"


def test_tithe_and_share_from_the_builds_own_leech():
    assert [r.tithe_needed(n) for n in (1, 19, 20, 40)] == [9900, 8100, 8000, 6000]  # (the 1.0 data's levels)
    assert r.feasting_level(["x", LINE, "{variant:1}Grants Skill: Level 3 Feasting Blade"]) == 19
    assert r.feasting_level(["Grants Skill: Level 19 Feasting Blades"]) is None
    h, how = r.blood_harvest_share(810, 19)  # (10 s to fill, 10 s in Harvest)
    assert h == pytest.approx(0.5) and "8,100" in how
    assert r.blood_harvest_share(0, 19)[0] == 0  # (no Leech: no Tithe, no flat rate)
    mods = r.vampiric_boost_mods("Main", 0.5)  # (PoB reads the window's Leech with these at 1.0)
    assert [(m["name"], m["type"], m["value"], m["skill"]) for m in mods] == [
        ("PhysicalDamage", "MORE", 15, "Main"), ("PhysicalDamageLifeLeech", "BASE", 15, "Main")]


class _Build:
    """PoB's stand-in: Leech `leech` Life/s, +10 Life/s per point of PhysicalDamageLifeLeech BASE; DPS 1000 x(1 + Physical
    MORE); the bridge's window: LifeLeechRate x LedgerLifeLeechWindowShare / 100 under the flag. The objective's choice: DPS,
    less a floor when the averaged Leech falls under `need` Life/s."""

    def __init__(self, leech=810.0, need=0.0, strike=True):
        self.leech, self.need = leech, need
        self.blood_harvest = 0.0
        tags = ["attack", "melee", "strike"] if strike else ["attack", "melee"]
        self.ctx = SimpleNamespace(gems={"Main": {"skillTypes": ["Attack", "Melee"], "tags": tags}})

        def key(stats):
            short = max(self.need - stats["LifeLeechRate"], 0.0)
            return True, 0.0, math.log1p(stats["FullDPS"]) - (3.0 + short if short > 0 else 0.0)
        self.objective = SimpleNamespace(fields=["FullDPS"], dps=lambda stats: stats["FullDPS"], choice_key=key)

    def call(self, method, mods=(), fields=()):
        flag = any(m.get("name") == "LedgerLifeLeechWindow" for m in mods)
        share = sum(m["value"] for m in mods if m.get("name") == "LedgerLifeLeechWindowShare") / 100
        more = sum(m["value"] for m in mods if m.get("name") == "PhysicalDamage")
        rate = self.leech + 10 * sum(m["value"] for m in mods if m.get("name") == "PhysicalDamageLifeLeech")
        return {"stats": {"FullDPS": 1000.0 * (1 + more / 100), "LifeLeechRate": rate * (share if flag else 1)}}


def _run(build, previous=None, forbidden=frozenset()):
    me = SimpleNamespace(build=build, mods=previous or [])
    main = models.Skill("Main", group=1)
    return Assumptions.feasting_blade(me, [main], main, ["x", LINE], set(forbidden))


def test_a_strike_with_no_survival_need_plays_it_on(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    build = _Build()
    mods, notes = _run(build)
    h = 0.5
    more = next(m for m in mods if m["name"] == "PhysicalDamage")
    assert more["value"] == pytest.approx(30 * h) and more["skill"] == "Main"
    window = 810 + 300  # (PoB's window reading, the stand-in's)
    assert not any(m["name"] == "PhysicalDamageLifeLeech" for m in mods)  # (the window's Leech rides the share)
    share = next(m for m in mods if m["name"] == "LedgerLifeLeechWindowShare")["value"] / 100
    assert share * 810 == pytest.approx(h * window, rel=1e-3)  # (Leech only in Harvest, at the window's rate)
    assert any(m["name"] == "LedgerLifeLeechWindow" for m in mods)
    assert notes[0]["value"].startswith("ON") and "without it (OFF)" in notes[0]["play"]
    assert build.blood_harvest == pytest.approx(h)  # (main_boosted_share counts it)


def test_a_build_that_needs_its_leech_plays_it_off(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    build = _Build(need=700.0)  # (ON averages 0.5 x 1,110 = 555 Life/s: short of the 700 it needs)
    mods, notes = _run(build)
    assert mods == [] and notes[0]["value"].startswith("OFF") and build.blood_harvest == 0
    assert "Leave Feasting Blade switched off" in notes[0]["play"]


def test_not_a_strike_or_no_leech_or_forbidden_is_off(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    build = _Build(strike=False)  # (no gain, Leech lost outside the window: OFF scores the same or higher)
    mods, notes = _run(build)
    assert mods == [] and "isn't a Strike" in notes[0]["basis"]
    build = _Build(leech=0.0)
    mods, notes = _run(build)
    assert mods == [] and "never in Blood Harvest" in notes[0]["basis"]
    assert _run(_Build(), forbidden={r.FEASTING_ENTRY}) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert _run(_Build()) == ([], [])


def test_last_passs_own_mods_are_left_out_of_the_trial(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    build = _Build()
    old = [models.raw_mod("PhysicalDamage", "MORE", 99, skill="Main", tag=r.FEASTING_ENTRY), models.raw_mod("Speed", "MORE", 5)]
    seen = []
    real = build.call

    def spy(method, mods=(), fields=()):
        if method == "setAssumptions" and fields:
            seen.append([m.get("value") for m in mods if m.get("tag") == r.FEASTING_ENTRY and m["name"] == "PhysicalDamage"])
        return real(method, mods, fields)
    build.call = spy
    mods, _ = _run(build, previous=old)
    assert all(99 not in v for v in seen)
    share = next(m for m in mods if m["name"] == "LedgerLifeLeechWindowShare")["value"] / 100
    assert share * 810 == pytest.approx(0.5 * 1110, rel=1e-3)


def test_main_boosted_share_counts_blood_harvest(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    b, how = r.boosted_share([], "Main", ["Attack"], 1.0, strike=True, supports=[(0.4, "Vampiric in Blood Harvest")])
    assert b == pytest.approx(0.4) and "Blood Harvest" in how
