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
    """PoB's stand-in: Leech `leech` Life/s, +10 Life/s per point of PhysicalDamageLifeLeech BASE, x(1 + Physical MORE)
    (the Leech is of the hits); DPS 1000 x(1 + Physical MORE); the bridge's window: LifeLeechRate x
    LedgerLifeLeechWindowShare / 100 under the flag, LedgerLifeLeechRateRaw the rate before it. The enemy level `level`
    (1: no Leech resistance). The objective's choice: DPS, less a floor when the averaged Leech falls under `need`."""

    def __init__(self, leech=810.0, need=0.0, strike=True, level=1):
        self.leech, self.need, self.level = leech, need, level
        self.blood_harvest = 0.0
        tags = ["attack", "melee", "strike"] if strike else ["attack", "melee"]
        self.ctx = SimpleNamespace(gems={"Main": {"skillTypes": ["Attack", "Melee"], "tags": tags}})

        def key(stats):
            short = max(self.need - stats["LifeLeechRate"], 0.0)
            return True, 0.0, math.log1p(stats["FullDPS"]) - (3.0 + short if short > 0 else 0.0)
        self.objective = SimpleNamespace(fields=["FullDPS"], dps=lambda stats: stats["FullDPS"], choice_key=key)

    def call(self, method, mods=(), fields=()):
        if method == "stats":
            return {"LedgerEnemyLevel": self.level}
        flag = any(m.get("name") == "LedgerLifeLeechWindow" for m in mods)
        share = sum(m["value"] for m in mods if m.get("name") == "LedgerLifeLeechWindowShare") / 100
        more = sum(m["value"] for m in mods if m.get("name") == "PhysicalDamage")
        raw = (self.leech + 10 * sum(m["value"] for m in mods if m.get("name") == "PhysicalDamageLifeLeech")) * (
            1 + more / 100)
        stats = {"FullDPS": 1000.0 * (1 + more / 100), "LifeLeechRate": raw * (share if flag else 1),
                 "LedgerLifeLeechRateRaw": raw}
        if flag:
            stats["LedgerLifeLeechWindow"] = share
        return {"stats": stats}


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
    window = (810 + 300) * 1.3  # (PoB's window reading, the stand-in's: the Vampiric Boost at full)
    assert not any(m["name"] == "PhysicalDamageLifeLeech" for m in mods)  # (the window's Leech rides the share)
    share = next(m for m in mods if m["name"] == "LedgerLifeLeechWindowShare")["value"] / 100
    # (AUDIT94 A67-304: the share is of the ON pass's own rate, which holds its 30h% more already: the boost once)
    assert share * 810 * (1 + 0.3 * h) == pytest.approx(h * window, rel=1e-3)
    assert any(m["name"] == "LedgerLifeLeechWindow" for m in mods)
    assert notes[0]["value"].startswith("ON") and "without it (OFF)" in notes[0]["play"]
    assert build.blood_harvest == pytest.approx(h)  # (main_boosted_share counts it)


def test_the_bosss_leech_resistance_cuts_the_tithe(monkeypatch):
    """AUDIT94 HOLD A67-302 (the manager's ruling 13 Dec 17:46): Tithe fills from the Leech the tool keeps against the
    boss (its resistance at PoB's enemy level), not PoB's raw rate."""
    from builder.search import recovery

    monkeypatch.setenv("POE2_RULES", "1.0")
    build = _Build(level=82)
    resist = recovery.leech_resistance(82)
    assert resist == pytest.approx(0.9316)
    mods, notes = _run(build)
    want = r.blood_harvest_share(810 * (1 - resist), 19)[0]
    assert want < 0.1  # (on PoB's raw 810/s it would be 0.5)
    assert build.blood_harvest == pytest.approx(want, rel=1e-6)
    more = next(m for m in mods if m["name"] == "PhysicalDamage")
    assert more["value"] == pytest.approx(30 * want, rel=1e-3)
    basis = notes[0]["basis"]
    assert "boss's Leech resistance (93.16%)" in basis and "before the one-instance rule" in basis


def test_leech_rows_read_the_raw_rate_under_the_window():
    """AUDIT94 FINDING A67-303: with the window on, PoB's LifeLeechRate alone is scaled; the stacked-sum check, the
    one-instance / R78 readings and the per-hit cap lift read the raw rate, and what they keep is scaled by the share."""
    from builder.search import recovery

    base = {"Life": 2000.0, "LifeLeechInstances": 6.0, "LifeLeechInstanceRate": 40.0, "LifeLeechInstantRate": 0.0,
            "MaxLifeLeechRate": 400.0, "LifeRecoveryRateMod": 1.0, "LifeLeechDuration": 2.0,
            "MaxLifeLeechInstance": 200.0, "AverageHit": 1500.0, "CritChance": 0.0, "CritMultiplier": 1.0,
            "LifeLeechRate": 240.0, "LedgerLifeLeechRateRaw": 240.0}
    resist = recovery.leech_resistance(82)
    full = recovery.leech_rows(base, resist)["Life"]
    kept_full = 240.0 - full[0]
    windowed = dict(base, LifeLeechRate=60.0, LedgerLifeLeechWindow=0.25)
    got = recovery.leech_rows(windowed, resist)["Life"]
    assert 60.0 - got[0] == pytest.approx(0.25 * kept_full, rel=1e-9)
    assert got[3] is not None and got[3]["strongest"] == pytest.approx(0.25 * full[3]["strongest"], rel=1e-9)
    assert "only in Blood Harvest" in got[2] and "isn't its stacked sum" not in got[2]
    assert recovery.leech_lift_mods(windowed) == recovery.leech_lift_mods(base) != []  # (the lift kept: no flip)
    assert recovery.leech_kept(windowed, resist) == pytest.approx(tuple(0.25 * x for x in recovery.leech_kept(base, resist)))
    # (no window: the raw field alone changes nothing)
    assert recovery.leech_rows(dict(base, LedgerLifeLeechWindow=0), resist) == recovery.leech_rows(base, resist)


def test_a_build_that_needs_its_leech_plays_it_off(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    build = _Build(need=800.0)  # (ON averages 0.5 x 1,443 = 722 Life/s: short of the 800 it needs)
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
    assert share * 810 * 1.15 == pytest.approx(0.5 * 1110 * 1.3, rel=1e-3)


def test_main_boosted_share_counts_blood_harvest(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    b, how = r.boosted_share([], "Main", ["Attack"], 1.0, strike=True, supports=[(0.4, "Vampiric in Blood Harvest")])
    assert b == pytest.approx(0.4) and "Blood Harvest" in how
