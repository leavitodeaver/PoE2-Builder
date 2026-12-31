"""U435: a main skill that waits for its Cooldown, or acts without you, isn't cut by the time your other buttons take; a lesson's throw takes a
throw's time, not the main's Cooldown."""
from types import SimpleNamespace

import pytest

from builder.preview import master_at_arms
from builder.search import assumptions, models

CRY = {"index": 1, "name": "Seismic Cry", "speed": 0.125, "cooldown": 8.0, "castRate": 1 / 0.8, "totalDPS": 700.0, "combinedDPS": 700.0}
SPARK = {"index": 1, "name": "Spark", "speed": 2.0, "castRate": 2.0, "totalDPS": 700.0, "combinedDPS": 700.0}
TOTEM = {"index": 1, "name": "Shockwave Slam", "speed": 0.7, "totalDPS": 700.0, "combinedDPS": 700.0}
FREE = "Shockwave Slam is used by a totem that acts on its own"


def flat(name, share, what="Command presses"):
    return {**models.raw_mod("DPS", "MORE", -100 * share, name), models.PLAYER_TIME_KEY: what}


def slower(name, share, what="Marks"):
    return {**models.line(models.TIME_LINE, -100 * share, skill=name), models.PLAYER_TIME_KEY: what}


def ledger(row, mods, free="", objective=0.0):
    asks = models.TimeAsks(models.time_cuts(mods, row["name"]), objective, free=free,
                           **dict(zip(("flat", "speed"), models.time_factors(mods, row["name"]))))
    return models.player_time_ledger([row], row, [], {}, [], asks)


def test_a_main_on_its_cooldown_gets_the_whole_of_its_uses_back():
    scales, notes = ledger(CRY, [flat("Seismic Cry", 0.3)])
    assert 0.7 * scales["Seismic Cry"] == pytest.approx(1.0) and scales[models.MAIN_SHARE] == 1.0
    assert scales[models.MAIN_TIME] == pytest.approx(1 / 0.7) and "x0.700 they leave of its damage is given back" in notes[-1]["basis"]
    # "less Attack and Cast Speed" never cut it: its Cooldown sets the pace
    scales, _ = ledger(CRY, [slower("Seismic Cry", 0.3)])
    assert scales["Seismic Cry"] == pytest.approx(1.0) and models.MAIN_GIVEN not in scales
    # an ordinary main loses its time, as before
    scales, _ = ledger(SPARK, [flat("Spark", 0.3), flat("Spark", 0.2, "Parry")])
    assert 0.7 * 0.8 * scales["Spark"] == pytest.approx(0.5) and models.MAIN_GIVEN not in scales


def test_what_its_uses_dont_get_stays_off():
    """Its uses need 10% of the fight; the presses' lines leave it 5%."""
    scales, _ = ledger(CRY, [flat("Seismic Cry", 0.95)])
    assert 0.05 * scales["Seismic Cry"] == pytest.approx(0.5) and scales[models.MAIN_SHARE] == pytest.approx(0.5)


def test_a_totem_main_attacks_on_whatever_you_press():
    scales, _ = ledger(TOTEM, [flat("Shockwave Slam", 0.3)], FREE, objective=0.1)
    assert 0.7 * (scales["Shockwave Slam"] - 0.1) == pytest.approx(1.0)  # (the 0.1 answers Objective.dps' own cut)
    # PoB slows the Totem itself under "less Attack and Cast Speed" (U434's measure), so that is given back too
    scales, _ = ledger(TOTEM, [slower("Shockwave Slam", 0.3)], FREE)
    assert 0.7 * scales["Shockwave Slam"] == pytest.approx(1.0)
    # a triggered main's pace is its trigger's: nothing to give back for a speed line
    scales, _ = ledger({**TOTEM, "triggered": True}, [slower("Shockwave Slam", 0.3)], "Comet is triggered (by data), not cast")
    assert scales["Shockwave Slam"] == pytest.approx(1.0)


def test_only_the_hits_are_given_back_outside_full_dps():
    scales, _ = ledger({**CRY, "totalDPS": 400.0, "combinedDPS": 800.0}, [flat("Seismic Cry", 0.5)])
    assert scales[models.MAIN_TIME] == pytest.approx(1 + 0.5) and scales["Seismic Cry"] == pytest.approx(2.0)


def test_the_readers_of_its_uses_dont_take_the_give_back_for_uses():
    scales, _ = ledger(CRY, [flat("Seismic Cry", 0.95)])
    build = SimpleNamespace(objective=SimpleNamespace(press_scales=scales, busy=lambda: 0.0))
    assert assumptions.main_press_scale(build, "Seismic Cry") == pytest.approx(0.5)


def test_the_switch(monkeypatch):
    monkeypatch.setattr(models, "LEDGER_HELD_PACE", False)
    scales, _ = ledger(CRY, [flat("Seismic Cry", 0.3)])
    assert scales["Seismic Cry"] == pytest.approx(1.0)
    scales, _ = ledger(TOTEM, [flat("Shockwave Slam", 0.3)], FREE)
    assert scales["Shockwave Slam"] == pytest.approx(1.0)


def main_time_only(row, mods, free):
    hook = assumptions.Assumptions.__new__(assumptions.Assumptions)
    hook.mods, hook.press_adds, hook.press_fed_adds = mods, lambda: {}, lambda: {}
    hook.main_free = lambda index, name: free
    hook.minion_main_row = lambda rates, main: False
    replies = {"groups": {"groups": [{"index": 1, "gems": [{"name": row["name"], "enabled": True}]}]}, "useRates": {"rates": [row]}}
    hook.build = SimpleNamespace(call=lambda name, **kw: replies[name], objective=SimpleNamespace(busy=lambda: 0.0, press_scales={}),
                                 ctx=SimpleNamespace(skill_types={}))
    return hook.main_time_only(1, None)


def test_one_line_alone_reaches_the_ledger_only_where_it_gives_something_back(monkeypatch):
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: ())
    scales, _ = main_time_only(CRY, [flat("Seismic Cry", 0.3)], "")
    assert 0.7 * scales["Seismic Cry"] == pytest.approx(1.0)
    assert main_time_only(SPARK, [flat("Spark", 0.3)], "") == ({}, [])
    assert main_time_only(CRY, [slower("Seismic Cry", 0.3)], "") == ({}, [])
    scales, _ = main_time_only(TOTEM, [slower("Shockwave Slam", 0.3)], FREE)
    assert 0.7 * scales["Shockwave Slam"] == pytest.approx(1.0)


def test_a_lessons_throw_takes_a_throws_time(monkeypatch):
    main = models.Skill("Forge Slam", 1, attack=True)

    def seconds(row, uses):
        return master_at_arms.throw_seconds(SimpleNamespace(call=lambda name, **kw: {"rates": [row]}), main, uses)

    assert seconds({"index": 1, "speed": 1 / 6, "cooldown": 6.0, "castRate": 1.0}, 1 / 6) == pytest.approx(1.0)  # (not 6 s)
    assert seconds({"index": 1, "speed": 1.25, "castRate": 1.25}, 1.25) == pytest.approx(0.8)
    monkeypatch.setattr(models, "LEDGER_HELD_PACE", False)
    assert seconds({"index": 1, "speed": 1 / 6, "cooldown": 6.0, "castRate": 1.0}, 1 / 6) == pytest.approx(6.0)


def ward_asked(monkeypatch, scales, mods, busy=0.0):
    """The uses a second of a main skill that Runic Ward is asked for (tests/test_model23_ward_main_rate.py's stand-in), PoB's Speed 2."""
    from tests import test_model23_ward_main_rate as model23

    monkeypatch.setattr(model23.FakeBuild, "__init__", lambda self, **kw: SimpleNamespace.__init__(self, **{
        **kw, "objective": SimpleNamespace(press_scales=scales, busy=lambda: busy)}))
    return model23._rate(monkeypatch, mods)[0]


def test_runic_ward_is_asked_for_the_uses_the_main_makes(monkeypatch):
    """U436: a main with 70% of the time asked for all of PoB's Speed, so its Ward's share and its time's were both cut off it."""
    main = "Whirling Slash"
    assert ward_asked(monkeypatch, {}, []) == pytest.approx(2.0)
    assert ward_asked(monkeypatch, {main: 0.7}, []) == pytest.approx(1.4)
    assert ward_asked(monkeypatch, {main: 0.7}, [], busy=0.1) == pytest.approx(1.26)
    # a line of your time that cuts its number, not its Speed: 30% for Command presses
    assert ward_asked(monkeypatch, {}, [flat(main, 0.3)]) == pytest.approx(1.4)
    # ... that it lost nothing by (U435): its uses are as they were
    assert ward_asked(monkeypatch, {main: 1 / 0.7, models.MAIN_GIVEN: 1 / 0.7 - 1}, [flat(main, 0.3)]) == pytest.approx(2.0)
    # no time at all: the whole Speed as before, so the Ward isn't read as enough
    assert ward_asked(monkeypatch, {main: 0.0}, []) == pytest.approx(2.0)
    monkeypatch.setattr(assumptions, "WARD_MAIN_TIME", False)
    assert ward_asked(monkeypatch, {main: 0.7}, [flat(main, 0.3)]) == pytest.approx(2.0)


def test_inevitable_agony_tracks_the_hits_that_the_main_skill_got_back():
    """The debuff takes a quarter of the main skill's hits: of the number after the give-back, not of the one PoB's lines had cut."""
    from types import SimpleNamespace

    from builder.search import assumptions

    def added(**scales):
        row = {"index": 2, "name": models.INEVITABLE_AGONY, "duration": 4.0, "castTime": 0.7}
        calls = {"activeSkills": {"skills": []}, "useRates": {"rates": [row]}, "stats": {"TotalDPS": 1000.0, "Speed": 0.2, "HitChance": 100.0, "CombinedDPS": 1000.0}}
        build = SimpleNamespace(objective=SimpleNamespace(press_scales={models.MAIN_SHARE: 0.8, **scales}), stats={}, ctx=None,
                                groups=lambda: [{"index": 2, "enabled": True, "skills": [{"name": models.INEVITABLE_AGONY}], "gems": []}],
                                call=lambda action, **kwargs: calls.get(action) or {})
        return assumptions.inevitable_agony(build, models.Skill(name="Seismic Cry", group=1))[0]

    plain, back = added(), added(**{models.MAIN_GIVEN: 0.4})
    assert plain > 0 and back - plain == pytest.approx(0.25 * 1000 * 0.4, rel=1e-6)
