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


def test_a_hand_cast_curse_is_used_once_per_its_duration(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (REWORK1: 0.5's 4 s window; 1.0's 8 s: test_rework1)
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


def test_an_unpressed_side_skill_with_no_rate_source_counts_nothing_and_a_chosen_press_counts(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (REWORK1: 0.5's 4 s window; 1.0's 8 s: test_rework1)
    main = Skill("Spark", 1, spell=True, support_stats=RT)
    nova = Skill("Ice Nova", 2, spell=True)  # Cold, no cooldown / duration
    rows = {2: {"index": 2, "name": "Ice Nova", "speed": 1.5, "_press": None}}
    assert _rt([main, nova], rows, main)[0] == 12.0
    more, _ = _rt([main, nova], rows, main, stats={models.PRESS_CHOICES_KEY: {"Ice Nova": 0.125}})
    assert abs(more - 18.0) < 1e-9  # Cold half the time (4 s x 0.125)
    more, _ = _rt([main, nova], {2: {**rows[2], "_press": 0.5}}, main)  # a pressed Full DPS group, as before
    assert more == 24.0


def test_a_triggered_skill_is_not_used():
    # (MECHD25) "Triggering a Skill does not count as using it" (KeywordPopups Trigger): was 24.0 at its trigger rate
    main = Skill("Spark", 1, spell=True, support_stats=RT)
    nova = Skill("Ice Nova", 2, spell=True, triggered=True)
    rows = {2: {"index": 2, "name": "Ice Nova", "speed": 0.25, "_press": None}}
    assert _rt([main, nova], rows, main)[0] == 12.0
    assert models.tempest_use_rate(nova, [main, nova], {}, main, rows)[0] == 0.0
    flagged = Skill("Ice Nova", 2, spell=True)  # (a group the bridge marks triggered)
    assert models.tempest_use_rate(flagged, [main, flagged], {}, main, {2: {**rows[2], "triggered": True}})[0] == 0.0


def test_skill_rate_reads_an_unpressed_side_group_from_the_builds_presses():
    # (GEM57) every reader of models._skill_rate (Volt, Bhatair's side carriers, Trickster's Shard, Vruun's makers,
    # Uhtred's Rite, Frost Bomb, Rising Tempest): not PoB's Speed for a group the press model didn't press
    main = Skill("Spark", 1, spell=True)
    side = Skill("Lunar Assault", 2, attack=True)
    row = {"index": 2, "name": "Lunar Assault", "speed": 1.5, "_press": None}
    assert models._skill_rate(side, {}, main, {2: row})[0] == 0.0  # no cooldown, duration or chosen press: 0
    assert models._pob_rate(side, {}, main, {2: row})[0] == 1.5  # (the reading before, kept for rows)
    assert models._skill_rate(side, {models.PRESS_CHOICES_KEY: {"Lunar Assault": 0.5}}, main, {2: row})[0] == 0.5
    assert models._skill_rate(side, {}, main, {2: {**row, "cooldown": 4.0}})[0] == 0.25
    assert models._skill_rate(side, {}, main, {2: {**row, "_press": 0.2}})[0] == 1.5 * 0.2  # pressed: as before
    assert models._skill_rate(side, {}, main, {2: {**row, "triggered": True}})[0] == 1.5  # PoB's trigger rate
    assert models._skill_rate(main, {"Speed": 3.0}, main, {})[0] == 3.0


def test_a_full_dps_side_group_without_a_press_share_keeps_pobs_rate():
    # (GEM57, POE2T1265 c4d2a585af) Full DPS counts its damage at PoB's rate, so its uses match
    main = Skill("Comet", 1, spell=True)
    spark = Skill("Spark", 2, spell=True)
    row = {"index": 2, "name": "Fragment Self", "speed": 3.19, "duration": 7.03, "_press": None,
           models.IN_FULL_DPS: True}
    assert models._skill_rate(spark, {}, main, {2: row})[0] == 3.19
    assert abs(models._skill_rate(spark, {}, main, {2: {**row, models.IN_FULL_DPS: False}})[0] - 1 / 7.03) < 1e-9
