"""(MISSING6, U118's leftover) Catalytic Trigger: "10% chance per Ailment on Enemies you kill to gain a Cooldown use of your Traps", for a
Trap main skill on maps and beside a boss's adds."""

from types import SimpleNamespace

import pytest

from builder.request.schema import Objective as Goal
from builder.search import bosses, missing4, missing6, packs

MAIN = SimpleNamespace(name="Gas Trap", group=1)
LINE = ["10% chance per Ailment on Enemies you kill to gain a Cooldown use of your Traps"]
ROW = {"name": "Gas Trap", "speed": 0.25, "castRate": 2.0, "cooldown": 4.0}
SHARES, LIVES = {"Normal": 0.75, "Magic": 0.0, "Rare": 0.25}, {"Normal": 1000.0, "Magic": 2000.0, "Rare": 5000.0}


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setattr(missing6.rules10, "on", lambda value=None: True)
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: build.objective.goal == Goal.MAPPING)
    monkeypatch.setattr(packs, "kill_stats", lambda build: {bosses.KILLS_STAT: 0.8, "_map_fight": 8.0, "_map_travel": 2.0})
    monkeypatch.setattr(missing4, "mark_adds", lambda build, stats: (
        {"map": True, "per_hit": 1000.0, "shares": SHARES, "lives": LIVES} if build.objective.goal == Goal.MAPPING else
        {"per_hit": 1000.0, "waves": [(10.0, 4.0, 1.0, 3000.0, "adds")]}))


def _build(goal=Goal.MAPPING, **chances):
    return SimpleNamespace(objective=SimpleNamespace(goal=goal),
                           call=lambda what, **kw: {f"{a}ChancePerHit": v for a, v in chances.items()})


def test_the_ailments_are_those_of_the_hits_before_the_killing_one():
    # a Normal dies of one hit (none before it), a Rare of five (four before it)
    held, how = missing6.ailments_on_the_slain(_build(Ignite=50.0, Shock=100.0), {})
    assert held == pytest.approx(0.25 * ((1 - 0.5 ** 4) + 1.0)) and "Ignite" in how
    assert missing6.ailments_on_the_slain(_build(), {}) == (0.0, "your main skill inflicts none")


def test_a_map_gives_throws_back_and_the_cooldown_holds_without_it():
    build = _build(Ignite=100.0, Shock=100.0, Poison=100.0)  # (three on each Rare: 0.75 a kill)
    mods, notes = missing6.catalytic_trigger(build, MAIN, LINE, {}, ROW)
    gained = 0.8 * 10 / 8 * 0.1 * 0.75
    assert mods[0]["value"] == pytest.approx(100 * gained / 0.25) and mods[0]["tag"] == missing6.CATALYTIC_ENTRY
    assert "0.250 without the kills" in notes[0]["play"]
    # never past what the throw time allows
    capped, _ = missing6.catalytic_trigger(build, MAIN, LINE, {}, {**ROW, "castRate": 0.26})
    assert capped[0]["value"] == pytest.approx(4.0)
    # what Stealth gave back already counts as throws it has
    after, _ = missing6.catalytic_trigger(build, MAIN, LINE, {}, ROW, more=2.0)
    assert after[0]["value"] == pytest.approx(100 * gained / 0.5)


def test_beside_a_boss_the_adds_count_and_a_lone_boss_gives_nothing(monkeypatch):
    build = _build(Goal.BOSS, Ignite=100.0)
    monkeypatch.setattr(bosses, "kill_stats", lambda name: {bosses.KILLS_STAT: 0.4})
    mods, _ = missing6.catalytic_trigger(build, MAIN, LINE, {}, ROW)
    assert mods[0]["value"] == pytest.approx(100 * 0.4 * 0.1 / 0.25)
    monkeypatch.setattr(bosses, "kill_stats", lambda name: {bosses.KILLS_STAT: 0.0})
    mods, notes = missing6.catalytic_trigger(build, MAIN, LINE, {}, ROW)
    assert mods == [] and notes[0]["value"] == "x1.000 throws"


def test_nothing_without_the_line_the_cooldown_or_when_left_out():
    build = _build(Ignite=100.0)
    assert missing6.catalytic_trigger(build, MAIN, ["10% increased Trap Damage"], {}, ROW) == ([], [])
    assert missing6.catalytic_trigger(build, MAIN, LINE, {}, ROW, forbidden={missing6.CATALYTIC_ENTRY}) == ([], [])
    mods, notes = missing6.catalytic_trigger(build, MAIN, LINE, {}, {**ROW, "cooldown": 0.0})
    assert mods == [] and "doesn't hold" in notes[0]["basis"]
