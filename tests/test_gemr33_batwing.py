"""GEMR33 (MECHPLAN1 row 2, from_stealth_batswarm_duration_+%_final; an UNDERCOUNT): Batwing Brume's storm hits the boss
every 0.33 s for its life, at most 2 storms; PoB scores one hit a use. Its 50% more Duration from Stealth lengthens the
storms for the share of uses made from Stealth (the build's own Stealth entries; none: x1)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import models, r10_gemr1


def test_factor_storms_capped_at_the_limit():
    # POE2T33122's pace: a use every 5.775 s, 12 s storms: 2.08 -> 2 storms up, every 0.33 s, the boss always in
    uses = 1 / 5.775
    factor, storms, life = r10_gemr1.batwing_factor(uses, 12.0, 1.0)
    assert storms == 2.0 and life == 12.0
    # (A67-452) one storm hits the boss at a time (the lower reading); the row: both up hit it (~x35)
    assert factor == pytest.approx(1 / 0.33 / uses)
    assert r10_gemr1.batwing_factor(uses, 12.0, 1.0, on_boss=2.0)[0] == pytest.approx(2 / 0.33 / uses)
    # under one storm up, it is the storms up that count
    assert r10_gemr1.batwing_factor(0.05, 12.0, 1.0)[0] == pytest.approx(0.6 / 0.33 / 0.05)
    # a slower pace (one use every 10 s): 1.2 storms; from Stealth every time: 18 s storms -> the limit 2
    f_plain, s_plain, _ = r10_gemr1.batwing_factor(0.1, 12.0, 1.0, on_boss=2.0)
    f_stealth, s_stealth, life_s = r10_gemr1.batwing_factor(0.1, 12.0, 1.0, stealth_share=1.0, on_boss=2.0)
    assert s_plain == pytest.approx(1.2) and s_stealth == 1.8 and life_s == 18.0
    assert f_stealth / f_plain == pytest.approx(1.5)
    # half the uses from Stealth: x1.25 the life
    assert r10_gemr1.batwing_factor(0.1, 12.0, 1.0, stealth_share=0.5)[2] == pytest.approx(15.0)
    # the boss in the storm half the time: half the hits
    assert r10_gemr1.batwing_factor(uses, 12.0, 0.5)[0] == pytest.approx(factor / 2)
    assert r10_gemr1.batwing_factor(0.0, 12.0, 1.0) == (1.0, 0.0, 0.0)


def test_batwing_for_on_a_stand_in_build(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(models, "storm_stay", lambda boss, radius, duration: (0.8, 0.8, "test stay"))
    monkeypatch.setattr(r10_gemr1, "stealth_entries_all", lambda build, stats: (0.0, []))
    read = {"Speed": 0.2, "AverageDamage": 100.0, "Duration": 12.0, "AreaOfEffectRadius": 22}
    build = SimpleNamespace(call=lambda *a, **k: read, ctx=SimpleNamespace(request=None), boss_held=None)
    a = SimpleNamespace(build=build)
    main = SimpleNamespace(name="Batwing Brume", group=1)
    mods, notes = r10_gemr1.batwing_for(a, main, {})
    want = 1.0 * 0.8 / 0.33 / 0.2  # (0.2 x 12 = 2.4 -> 2 storms up, one hitting the boss: A67-452)
    assert mods[0]["value"] == pytest.approx(100 * (want - 1), rel=1e-4)  # (raw_mod rounds)
    assert notes[0]["entry"] == r10_gemr1.BATWING_ENTRY and "x1)" in notes[0]["basis"]
    # banned, another main, or no damage: nothing
    assert r10_gemr1.batwing_for(a, main, {}, forbidden={r10_gemr1.BATWING_ENTRY}) == ([], [])
    assert r10_gemr1.batwing_for(a, SimpleNamespace(name="Shroud", group=1), {}) == ([], [])
    # with Stealth entries (one every 10 s at 0.2 uses/s: half the uses from Stealth): longer storms, same cap here
    monkeypatch.setattr(r10_gemr1, "stealth_entries_all", lambda build, stats: (0.1, ["Shroud 0.100/s"]))
    _, notes = r10_gemr1.batwing_for(a, main, {})
    assert "50% of its uses from Stealth" in notes[0]["basis"]


def test_the_stats_it_reads_are_the_1_0_skills():
    from builder.pob import data10

    text = data10.pob_data_file("Skills/other.lua").read_text(encoding="utf-8")
    body = text[text.index('skills["BatwingBrumePlayer"]'):]
    body = body[:body.index("\nskills[")]
    for stat, value in (("batwing_brume_batstorm_hit_interval_ms", 330), ("batstorm_maximum_number_of_storms_allowed", 2),
                        ("base_skill_effect_duration", 12000), ("from_stealth_batswarm_duration_+%_final", 50)):
        assert f'{{ "{stat}", {value} }}' in body
