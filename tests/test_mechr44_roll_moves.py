"""MECHR44 (the manager 19 Dec, MECHR43's leftover: do the Guard-on-roll readers follow the roll choice?). They do
(defence_rolls -> fight_moves with Assumptions' charged rolling; real PoB POE2T34736, Spark: 19 rolls a minute with no
rolls on purpose, the fight's moves), but at a pace they counted too FEW: roll_pace_charge charges only the rolls PAST the
fight's own, and fight_moves took max(the fight's moves, that share / the roll time): 19 a minute at the 2 s pace, not 30;
41 at a 1 s pace, not 60. Citaqualotl's Life sacrifice (a cost per roll) was short by as much (an OVERCOUNT of sustain)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, bosses, boss_hits, models

BOSS = next(n for n in bosses.REAL if n in bosses.USE_EVERY)
RED, EVERY, ROLL = 0.05, 4.0, 0.75
FIGHT = RED + 1.0 / EVERY * boss_hits.ON_YOU_DODGE  # (red_use_share 0 below)


def fake(monkeypatch, pace=None):
    monkeypatch.setattr(boss_hits, "boss_name", lambda stats: BOSS)
    monkeypatch.setattr(boss_hits, "red_flash_rate", lambda seen, *a, **k: (RED, "test"))
    monkeypatch.setattr(boss_hits, "red_use_share", lambda name: 0.0)
    monkeypatch.setitem(bosses.USE_EVERY, BOSS, EVERY)
    monkeypatch.setattr(models, "dodge_roll", lambda texts, stats: {"seconds": ROLL, "metres": 4.5})
    objective = SimpleNamespace()
    if pace is not None:
        setattr(objective, assumptions.ROLL_PACE, pace)

    def call(method, **kw):
        if method == "stats":
            return {"enemySkillTime": 0, "MovementSpeedMod": 1}
        if method == "sourceLines":
            return {"lines": []}
        raise AssertionError(method)

    return SimpleNamespace(call=call, ctx=None, objective=objective)


def test_no_pace_note_keeps_the_fights_moves(monkeypatch):
    build = fake(monkeypatch)
    assert assumptions.fight_moves(build)[0] == pytest.approx(FIGHT)
    # (other models' charged rolling, Cast on Dodge's: the more of the two, as before)
    assert assumptions.fight_moves(build, 0.6)[0] == pytest.approx(max(FIGHT, 0.6 / ROLL))


@pytest.mark.parametrize("pace", [None, 1.0])
def test_a_pace_rolls_once_a_pace_the_fights_own_among_them(monkeypatch, pace):
    build = fake(monkeypatch, pace)
    every = pace or models.DODGE_EVERY
    extra = (1 / every - FIGHT) * ROLL  # (roll_pace_charge's share: only the rolls past the fight's own)
    got = assumptions.fight_moves(build, 0.0, extra)
    assert got[0] == pytest.approx(1 / every)  # (before: max(FIGHT, extra / ROLL) = FIGHT at 2 s, too few)
    assert got[0] > max(FIGHT, extra / ROLL)
    assert "your rolls on purpose every" in got[3]
    assert assumptions.defence_rolls(build, 0.0, extra)[0] == pytest.approx(1 / every)


def test_no_rolls_on_purpose_reads_the_fight_only(monkeypatch):
    build = fake(monkeypatch, assumptions.ROLL_PACE_NONE)
    assert assumptions.fight_moves(build, 0.0, 0.0)[0] == pytest.approx(FIGHT)


def test_the_pace_note_is_kept_apart_from_other_rolling():
    notes = [{"label": "Time spent dodge rolling (Spark)", "value": "13.7% less Attack and Cast Speed",
              assumptions.ROLLS_PAST_FIGHT: True},
             {"label": "Time spent dodge rolling (Cast on Dodge)", "value": "5.0% less Attack and Cast Speed"}]
    holder = SimpleNamespace(rolling_now=0.05, rolling_extra=0.137)
    assert assumptions.roll_shares(holder) == (0.05, 0.137)
    assert assumptions.charged_rolling(notes) == pytest.approx(0.187)  # (the time charged: unchanged, both)


def test_roll_pace_charge_marks_its_note(monkeypatch):
    monkeypatch.setattr(assumptions, "roll_feeds_headline", lambda *a, **k: True)
    monkeypatch.setattr(assumptions, "roll_pace", lambda build: 2.0)
    monkeypatch.setattr(assumptions, "fight_rolls", lambda build: (0.3, 3.0, "test"))
    monkeypatch.setattr(assumptions, "map_walk", lambda build: None)
    monkeypatch.setattr(assumptions, "roll_seconds", lambda build: ROLL)
    mods, notes = assumptions.roll_pace_charge(SimpleNamespace(), SimpleNamespace(name="Spark"), [])
    assert mods and notes[0].get(assumptions.ROLLS_PAST_FIGHT) is True
