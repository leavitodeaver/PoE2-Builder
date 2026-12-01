"""GEM57: Rising Tempest's "used Recently" counts a side skill's uses from the build's own presses (RESEARCH77 R77-1): a
curse made an Aura by Blasphemy and a Persistent skill are used once, when activated; an unpressed side skill at its
cooldown / once per its duration / the search's chosen presses, else 0; not at PoB's Speed (used nonstop)."""
from builder.search import models
from builder.search.models import Skill

RT = {models.RISING_TEMPEST_STAT: 12}


def _rt(skills, rows, main, stats=None, texts=()):
    mods, notes = models.rising_tempest_model(skills, {"Speed": 1.0, **(stats or {})}, main, rows, texts=texts)
    return (mods[0]["value"] if mods else 0.0), notes[0]


def test_a_blasphemy_curse_and_a_persistent_buff_are_not_used_all_fight():
    main = Skill("Spark", 1, spell=True, support_stats=RT)  # Lightning, used nonstop
    ew = Skill("Elemental Weakness", 2, spell=True)
    blasphemy = Skill("Blasphemy", 2)
    conflux = Skill("Elemental Conflux", 3)
    rows = {2: {"index": 2, "name": "Elemental Weakness", "speed": 3.2, "duration": 7.4, "_press": None},
            3: {"index": 3, "name": "Elemental Conflux", "speed": 2.25, "_press": None}}
    more, note = _rt([main, ew, blasphemy, conflux], rows, main)
    assert more == 12.0  # Lightning only (the main's own): the aura and the Persistent buff were used once, at the start
    assert "Elemental Conflux" in note["basis"] and "Elemental Weakness" in note["basis"]
    assert "36%" in note["basis"]  # the row: the reading before (both at PoB's rate: all three types always)


def test_a_hand_cast_curse_is_used_once_per_its_duration():
    main = Skill("Spark", 1, spell=True, support_stats=RT)
    ew = Skill("Elemental Weakness", 2, spell=True)
    rows = {2: {"index": 2, "name": "Elemental Weakness", "speed": 3.2, "duration": 8.0, "_press": None}}
    more, note = _rt([main, ew], rows, main)
    # Lightning 1 (the main); Fire and Cold from EW recast every 8 s: 4 / 8 = half the time each -> 2 types
    assert abs(more - 24.0) < 1e-9
    assert "once per its 8.00 s duration" in note["basis"]
    # "Curses you inflict have infinite Duration": cast once, never again
    more, _ = _rt([main, ew], rows, main, texts=["Curses you inflict have infinite Duration"])
    assert more == 12.0


def test_an_unpressed_side_skill_with_no_rate_source_counts_nothing_and_a_chosen_press_counts():
    main = Skill("Spark", 1, spell=True, support_stats=RT)
    nova = Skill("Ice Nova", 2, spell=True)  # Cold, no cooldown / duration
    rows = {2: {"index": 2, "name": "Ice Nova", "speed": 1.5, "_press": None}}
    assert _rt([main, nova], rows, main)[0] == 12.0
    more, _ = _rt([main, nova], rows, main, stats={models.PRESS_CHOICES_KEY: {"Ice Nova": 0.125}})
    assert abs(more - 18.0) < 1e-9  # Cold half the time (4 s x 0.125)
    more, _ = _rt([main, nova], {2: {**rows[2], "_press": 0.5}}, main)  # a pressed Full DPS group, as before
    assert more == 24.0


def test_a_triggered_skill_keeps_its_trigger_rate():
    main = Skill("Spark", 1, spell=True, support_stats=RT)
    nova = Skill("Ice Nova", 2, spell=True, triggered=True)
    rows = {2: {"index": 2, "name": "Ice Nova", "speed": 0.25, "_press": None}}
    assert _rt([main, nova], rows, main)[0] == 24.0
