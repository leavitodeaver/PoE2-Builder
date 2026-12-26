"""MECHR43 (the manager 19 Dec 08:18; an UNDERCOUNT): rolling on purpose for a roll line is a CHOICE the search takes only
when it pays. Real PoB POE2T34647 (Boneshatter, mapping): "50% increased Evasion Rating if you've Dodge Rolled Recently"
cut the objective 34.87 -> 21.42 through the rolls' time off the main skill. assumptions.ROLL_PACE_NONE: only the fight's
own rolls, no line makes the build roll-reliant, no time charged; offered beside the faster paces, not with Cast on Dodge."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, bosses, boss_hits, conditions, models

from tests.test_map4_roll_rate import fake_build

LINE = "50% increased Evasion Rating if you've Dodge Rolled Recently"


def test_no_rolls_on_purpose_reads_only_the_fights_rolls(monkeypatch):
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: 4.0)
    fight = boss_hits.ON_YOU_DODGE / 4.0
    build = fake_build({"_boss": bosses.DEFAULT}, lines=[LINE], pace=assumptions.ROLL_PACE_NONE)
    assert assumptions.no_rolls_chosen(build) and assumptions.roll_pace(build) == math.inf
    assert not assumptions.roll_reliant(build, [LINE]) and assumptions.roll_reliant(build, [LINE], chosen=False)
    got = assumptions.roll_rate(build, [LINE])
    assert got["rolls"] == pytest.approx(fight) and not got["reliant"] and "no rolls on purpose" in got["how"]
    assert getattr(build, assumptions.ROLL_PACE_OFFERED)  # (still offered, so the search keeps comparing it)
    assert assumptions.roll_pace_charge(build, SimpleNamespace(name="Boneshatter"), [LINE]) == ([], [])
    # (the default pace: rolls every 2 s, charged)
    default = fake_build({"_boss": bosses.DEFAULT}, lines=[LINE])
    assert assumptions.roll_rate(default, [LINE])["rolls"] == pytest.approx(1 / models.DODGE_EVERY)
    assert assumptions.roll_pace_charge(default, SimpleNamespace(name="Boneshatter"), [LINE])[0]


def test_cast_on_dodge_keeps_rolling():
    build = fake_build({"_boss": bosses.DEFAULT}, gems=["Cast on Dodge"], pace=assumptions.ROLL_PACE_NONE)
    assert assumptions.roll_reliant(build, [])


def test_the_dodge_rolled_recently_box_follows_the_choice(monkeypatch):
    monkeypatch.setattr(models, "roll_cadence", lambda stats, reliant: (models.DODGE_EVERY if reliant else 8.0, "test"))
    on = conditions.dodge_rolled_recently([LINE], {})
    off = conditions.dodge_rolled_recently([LINE], {"_roll_none": True})
    assert on[2] == pytest.approx(1.0) and off[2] == pytest.approx(conditions.RECENTLY / 8.0)
    assert conditions.not_dodge_rolled_recently([LINE], frozenset(), {"_roll_none": True})[0] == pytest.approx(
        1 - conditions.RECENTLY / 8.0)


def test_the_search_keeps_no_rolls_only_when_strictly_better(monkeypatch):
    from builder.search import inner

    def run(target):
        objective = SimpleNamespace(dps=lambda stats: build.score)
        build = SimpleNamespace(objective=objective, score=0.0, stats={})
        setattr(build, assumptions.ROLL_PACE_OFFERED, True)
        search = inner.Search.__new__(inner.Search)
        search.build, search.play_notes = build, {}

        def settle():
            build.score = target[getattr(objective, assumptions.ROLL_PACE, None)]
            return True
        monkeypatch.setattr(search, "settle", settle, raising=False)
        monkeypatch.setattr(assumptions, "roll_paces", lambda b: (1.0,))
        search.choose_roll_pace()
        return getattr(objective, assumptions.ROLL_PACE), search.play_notes[assumptions.ROLL_PACE]

    pace, note = run({None: 21.42, 1.0: 15.0, assumptions.ROLL_PACE_NONE: 34.87})
    assert pace == assumptions.ROLL_PACE_NONE and note["label"].startswith("Don't dodge roll on purpose")
    assert "Without it" in note["basis"] and "34.87" not in note["label"]
    pace, _ = run({None: 20.0, 1.0: 15.0, assumptions.ROLL_PACE_NONE: 20.0})  # (a tie keeps THE USER's default)
    assert pace is None
