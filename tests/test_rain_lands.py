"""(U424) Rain of Arrows: its arrows land over a circle, so few of them hit one boss."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import bosses, models, rain_lands
from builder.search.models import Skill

BOSS = (0.3, "a boss")


def test_hits_by_the_bosss_size():
    share = models.firestorm_landing(0.7, 3.6, 0.3)
    assert share == pytest.approx((1.0 / 3.6) ** 2)
    assert rain_lands.hits(0.08, 0.12, share) == pytest.approx(12.5 * share / (1 + share))  # (the arrow after a hit can't hit)
    sizes = [rain_lands.hits(0.08, 0.12, models.firestorm_landing(0.7, 3.6, r)) for r in (0.3, 1.0, 2.0, 5.0)]
    assert sizes == sorted(sizes) and sizes[-1] == pytest.approx(6.25)  # (all on it: every second arrow, 0.16 s apart)


def test_the_aimed_arrows_are_some_of_the_arrows():
    without, aimed = rain_lands.hits(0.08, 0.12, 0.0), rain_lands.hits(0.08, 0.12, 0.0, 1.2)
    assert without == 0.0 and aimed == pytest.approx((1 / 1.2) / (1 + 0.08 / 1.2))
    assert rain_lands.hits(0.08, 0.12, 1.0, 1.2) == pytest.approx(rain_lands.hits(0.08, 0.12, 1.0))  # (never more than all)


def test_the_cut_is_of_the_hits_not_of_the_hits_size():
    (mod,), (note,) = rain_lands.model(0.08, 0.12, 3.6, 0.7, BOSS, 1.2)
    f = rain_lands.hits(0.08, 0.12, models.firestorm_landing(0.7, 3.6, 0.3), 1.2) * 0.12
    assert (mod["name"], mod["type"]) == ("DPS", "MORE") and mod["value"] == pytest.approx(100 * (f - 1), abs=1e-3)
    assert mod[models.HIT_CUT_PER_USE] == pytest.approx(f)
    assert note["value"] == f"x{f:.3f}" and note["entry"] == rain_lands.ENTRY
    for row in ("every arrow on the boss (PoB's) x1", "no aimed arrow", "Frenzy Charge"):
        assert row in note["basis"]


def _lines(stats, main="Rain of Arrows", skills=(), forbidden=(), **level):
    skill = Skill("Rain of Arrows", 1, attack=True, level_stats=level)
    lead = skill if main == "Rain of Arrows" else Skill(main, 2, attack=True)
    return rain_lands.lines(SimpleNamespace(build=SimpleNamespace(boss_held=None)), lead, [skill, lead, *skills], stats, set(forbidden))


STATS = {"AreaOfEffectRadius": 36, "AreaOfEffectRadiusSecondary": 7, "Speed": 0.75, "ProjectileCount": 38, "ProjectileSpeedMod": 1.0}


def test_the_builds_own_area_and_projectile_speed_count(monkeypatch):
    monkeypatch.setattr(bosses, "stay_share", lambda *a, **k: (1.0, ""))
    base = _lines(STATS)[0][0]["value"]
    assert _lines({**STATS, "ProjectileSpeedMod": 1.4})[0][0]["value"] > base  # (more arrows a second)
    assert _lines({**STATS, "AreaOfEffectRadius": 50, "AreaOfEffectRadiusSecondary": 9.7})[0][0]["value"] < base  # (spread wider)
    assert _lines({**STATS, "AreaOfEffectRadiusSecondary": 14})[0][0]["value"] > base


def test_the_boss_walks_out_of_the_circle(monkeypatch):
    asked = []
    monkeypatch.setattr(bosses, "stay_share", lambda stats, radius, seconds, **k: asked.append((radius, seconds)) or (0.5, "half"))
    whole = _lines({**STATS, "Speed": 0.0})[0][0]["value"]
    half = _lines(STATS)[0][0]["value"]
    assert (100 + half) == pytest.approx((100 + whole) / 2, abs=2e-3)
    assert asked == [(pytest.approx(3.6), pytest.approx(1 / 0.75))]  # (until the next attack, or the last arrow)


def test_a_side_rain_gets_the_base_radii(monkeypatch):
    mods, notes = _lines({"AreaOfEffectRadius": 90, "Speed": 3.0}, main="Lightning Arrow")
    assert mods[0]["value"] == pytest.approx(rain_lands.model(0.08, 0.12, 3.6, 0.7, bosses.hit_radius({}), rain_lands.AIMED)[0][0]["value"])
    assert "base radii" in notes[0]["confidence"]


def test_the_switch_and_a_ban(monkeypatch):
    assert _lines(STATS, forbidden=[rain_lands.ENTRY]) == ([], [])
    monkeypatch.setattr(rain_lands, "RAIN_LANDS", False)
    assert _lines(STATS) == ([], [])


def test_no_rain_no_line():
    lead = Skill("Lightning Arrow", 2, attack=True)
    assert rain_lands.lines(SimpleNamespace(build=None), lead, [lead], STATS, set()) == ([], [])


def test_the_models_hand_on_the_parsed_skills():
    """(OLD1, 31 Dec) `lines` reads Skill objects (`s.name`): with the bridge's rows every build without a main Rain of Arrows broke."""
    import inspect
    import re
    from builder.search.assumptions import Assumptions
    calls = re.findall(r"rain_lands\.lines\(self, (\w+), (\w+),", inspect.getsource(Assumptions.models))
    assert calls == [("main", "found")]
