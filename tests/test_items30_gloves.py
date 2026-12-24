"""(ITEMS30) What two Way of the Stonefist gloves cost you: Pledge of Absolution's Energy Shield at every Attack, Dreamer's
Benediction's random Curse on you at every skill use. Both were offered with their gains read and these costs not."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder import ledger
from builder.search import assumptions, flasks, models, recovery, stonefist

SACRIFICE = "Sacrifice 10% of maximum Energy Shield when you Attack"
CURSED = "A random Curse is inflicted on you when you use a Skill, ignoring Curse Limit"
MANTLE = "Inflicts a random Curse on you when your Totems die, ignoring Curse limit"


@pytest.mark.parametrize("unique, line, read", [
    ("Pledge of Absolution", SACRIFICE, recovery.ATTACK_SACRIFICE_ES), ("Dreamer's Benediction", CURSED, recovery.SKILL_CURSE)])
def test_the_gloves_own_text_is_read(unique, line, read):
    assert line in stonefist.unique_texts()[unique]["explicit"] and read.search(line)
    assert any(e.pattern and e.pattern.search(line) for e in ledger.entries() if e.id.startswith("items30-model-"))


def test_each_attack_sacrifices_energy_shield():
    income = recovery.Income()
    recovery.attack_sacrifice_income(income, [SACRIFICE], 2.5, 4000.0, "2.5 Attacks a second")
    assert income.rates["EnergyShieldSacrificed"] == pytest.approx(-1000.0)
    # beside the other sacrifices, not in place of them
    recovery.sacrifice_income(other := recovery.Income(), ["Sacrifice 5% of maximum Energy Shield when you Cast a Spell"], 2.0, 4000.0, "casts")
    recovery.attack_sacrifice_income(other, [SACRIFICE], 1.0, 4000.0, "")
    assert other.rates["EnergyShieldSacrificed"] == pytest.approx(-400.0 - 400.0)
    for texts, attacks in (([SACRIFICE], 0.0), (["Sacrifice 5% of maximum Energy Shield when you Cast a Spell"], 2.0)):
        recovery.attack_sacrifice_income(none := recovery.Income(), texts, attacks, 4000.0, "")
        assert none.rates["EnergyShieldSacrificed"] == 0.0


def test_a_skill_use_curses_you_as_a_totem_death_does():
    up = 1 - math.exp(-0.25 * 6 / 5)
    mods, share, rows = recovery.soul_mantle([CURSED], 0.25, "Ice Strike 0.25/s")
    assert share == pytest.approx(up) and mods == recovery.soul_mantle([MANTLE], 0.25, "")[0]
    assert rows[0]["label"].startswith("Dreamer's Benediction") and "totem" not in rows[0]["label"] + rows[0]["basis"] + rows[0]["play"]
    assert "UNVERIFIED" in rows[0]["basis"]
    # its own lines: more effect of Curses on you, and Damage per Curse on you
    worse = recovery.soul_mantle([CURSED, "80% increased effect of Curses on you", "20% increased Damage per Curse on you"], 5.0, "")[0]
    got = {m["name"]: m["value"] for m in worse}
    assert got["Damage"] == pytest.approx(-36.0, abs=0.2) and got["Multiplier:CurseOnSelf"] == pytest.approx(5.0, abs=0.02)
    assert recovery.soul_mantle([CURSED, "You are Immune to Curses"], 5.0, "")[0] == []
    assert "no skill used" in recovery.soul_mantle([CURSED], 0.0, "none")[2][0]["value"]


def test_the_other_readers_of_curses_on_you_count_them_too():
    assert models.soul_mantle_count([CURSED], 2.0, 0.0) == pytest.approx(models.soul_mantle_count([MANTLE], 2.0, 0.0)) and (
        models.soul_mantle_count([CURSED], 2.0, 0.0) > 4)
    lines, rows = models.soul_mantle_removal([CURSED], 1.0, 0.5, "flask")
    assert lines and rows[0]["label"].startswith("Dreamer's Benediction")
    rate, how = flasks.self_curse_events([], 0.5, False, item=recovery.random_curses([CURSED]))
    assert rate == pytest.approx(0.5 * math.exp(-0.5 * 6 / 5)) and "Dreamer's Benediction" in how and "totem" not in how
    assert recovery.random_curses([MANTLE, CURSED]) == "Soul Mantle and Dreamer's Benediction" and recovery.random_curses(["x"]) == ""


def test_every_skill_you_use_brings_one(monkeypatch):
    """The main skill's uses and the pressed side skills', and nothing without the line."""
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: {"Attack"} if name == "Ice Strike" else {"Spell"})
    monkeypatch.setattr(assumptions.models, "press_choices", lambda build: {})
    monkeypatch.setattr(assumptions.conditions_mod, "skill_use_rate", lambda row, choices: (0.5, "pressed", False))
    groups = {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Ice Strike"}]}, {"index": 2, "gems": [{"name": "Frost Bomb"}]}]}
    build = SimpleNamespace(ctx=SimpleNamespace(gems={}), call=lambda what, **_: groups if what == "groups" else {"rates": [{"index": 2}]})
    main, stats = SimpleNamespace(name="Ice Strike"), {"Speed": 2.0}
    assert assumptions.random_curse_landings(build, [], main, stats, [CURSED])[0] == pytest.approx(2.5)
    assert assumptions.random_curse_landings(build, [], main, stats, ["+10 to Strength"]) == (0, "")
    assert assumptions.skill_uses_typed(build, "Ice Strike", 2.0, "Attack")[0] == pytest.approx(2.0)
    assert assumptions.skill_uses_typed(build, "Ice Strike", 2.0, "Spell")[0] == pytest.approx(0.5)
