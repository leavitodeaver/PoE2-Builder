"""U509: Batwing Brume twice in one build: the copies share the limit of 2 storms and the one storm that hits the boss at a time, and the
scale of their shared name is weighed, not multiplied."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import conditions, models, r10_gemr1

MAIN_DPS, SIDE_DPS, NONSTOP, PRESSED, LIFE, STAY = 172.6, 184.0, 0.15, 0.07, 12.7, 0.55
BATWING = r10_gemr1.BATWING


def test_further_copies_share_the_limit_and_the_boss():
    assert r10_gemr1.batwing_added(0.0, 2.0) == 1.0  # (one storm hits him at a time)
    assert r10_gemr1.batwing_added(0.4, 0.3) == pytest.approx(0.3)
    assert r10_gemr1.batwing_added(0.4, 0.9) == pytest.approx(0.6)
    assert r10_gemr1.batwing_added(1.9, 0.9) == 0
    assert r10_gemr1.batwing_added(1.5, 0.9, on_boss=2.0) == pytest.approx(0.5)
    assert r10_gemr1.batwing_scale([(300.0, 1.0), (100.0, 0.0)]) == pytest.approx(0.75)
    assert r10_gemr1.batwing_scale([(0.0, 1.0), (0.0, 3.0)]) == pytest.approx(2.0)


@pytest.fixture(autouse=True)
def rated(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(models, "storm_stay", lambda boss, radius, duration: (STAY, STAY, "test stay"))
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    monkeypatch.setattr(r10_gemr1, "stealth_entries_all", lambda build, stats: (0.0, []))
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (PRESSED, "its cooldown", False))


def twice(main_storms, main_name=BATWING, sides=1):
    """`main_name` in group 1, Batwing Brume in `sides` more groups."""
    groups = [{"index": i + 1, "enabled": True, "fullDPS": True, "skills": [{"name": n}]} for i, n in enumerate([main_name] + [BATWING] * sides)]
    answers = {"useRates": {"rates": [{"name": BATWING, "speed": NONSTOP, "duration": LIFE, "TotalDPS": SIDE_DPS}]},
               "setRates": {"sets": [{"AreaOfEffectRadius": 22}]}, "stats": {"TotalDPS": MAIN_DPS}}
    return SimpleNamespace(call=lambda what, **_: answers[what], groups=lambda: groups, main_group=lambda: groups[0],
                           batwing_main=(10.97, main_storms), ctx=SimpleNamespace(request=None), boss_held=None,
                           objective=SimpleNamespace(full=True, entry_scales={}, press_scales={"_main_share": 1.0}))


def counted(build):
    """What the score makes of both entries: x the name's scale and models.press_model's one press scale for the name."""
    press = (MAIN_DPS + SIDE_DPS * PRESSED / NONSTOP) / (MAIN_DPS + SIDE_DPS)
    return (MAIN_DPS + SIDE_DPS) * build.objective.entry_scales[BATWING] * press


def test_a_second_copy_beside_the_main_one_is_not_multiplied_twice(monkeypatch):
    main, build = SimpleNamespace(name=BATWING), twice(1.92)
    note, = r10_gemr1.batwing_side(build, main, {})
    assert counted(build) == pytest.approx(MAIN_DPS)  # (the main's storms always cover the boss: the second adds 0)
    assert note["value"] == "x0.00 on its entry" and "1.92 storms of your other" in note["basis"]
    monkeypatch.setattr(r10_gemr1, "BATWING_COPIES", False)
    build = twice(1.92)
    r10_gemr1.batwing_side(build, main, {})
    assert build.objective.entry_scales[BATWING] == pytest.approx(LIFE * STAY / 0.33)  # (as before: 21 times, on both)


def test_a_second_copy_fills_what_the_main_one_leaves_open():
    build = twice(0.6)
    r10_gemr1.batwing_side(build, SimpleNamespace(name=BATWING), {})
    a_hit = SIDE_DPS / NONSTOP / 10.97  # (its entry holds the main's DPS MORE too: the mod goes by the name)
    assert counted(build) == pytest.approx(MAIN_DPS + a_hit * 0.4 * STAY / 0.33)


def test_two_side_copies_are_weighed_not_multiplied():
    build = twice(1.92, main_name="Earthrend", sides=2)
    notes = r10_gemr1.batwing_side(build, SimpleNamespace(name="Earthrend"), {})
    first = PRESSED * LIFE
    assert len(notes) == 2
    assert build.objective.entry_scales[BATWING] == pytest.approx((first + (1 - first)) / 2 * STAY / 0.33 / PRESSED)
