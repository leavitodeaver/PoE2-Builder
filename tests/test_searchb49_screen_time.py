"""SEARCHB49 (POE2T37298 / 37375, THE USER's Ice Shot request): the screen's time goes to setups that can lead somewhere. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner, screen_order

GEMS = {"Fireball": {"skillTypes": ["Spell", "Damage"]}, "Mana Remnants": {"skillTypes": ["Buff", "Persistent"]},
        "Raise Zombie": {"skillTypes": ["CreatesMinion"]}, "Discipline": {"skillTypes": ["Buff", "Aura"], "description": "grants Energy Shield"},
        # (as the game data has them: no damage type, yet they ranked 1,146 / 788 / 664 in that run)
        "Black Powder Blitz": {"skillTypes": ["Buff", "Triggers"]}, "Kelari's Judgement": {"skillTypes": ["CommandsMinions"]},
        "Ice-Tipped Arrows": {"skillTypes": ["Buff"], "description": "Empowers your Bow Attacks to cause Fissures that explode."}}


def feed(monkeypatch, main, dps, states, on=True):
    """Whether the screen tries a feeder for `main` reading `dps` and starved of `states`."""
    monkeypatch.setattr(inner, "SCREEN_FEED_NEEDED", on)
    monkeypatch.setattr(inner, "main_dps", lambda stats: dps)
    monkeypatch.setattr(inner.Search, "starved_reads", lambda self: {s: "why" for s in states})
    tried = []
    search = SimpleNamespace(build=SimpleNamespace(stats={}, groups=list), ctx=SimpleNamespace(any_gems=GEMS), skeleton=SimpleNamespace(main_skill=main),
                             starved_finish=lambda deadline: tried.append(main))
    inner.screen_feeder(search)
    return bool(tried)


@pytest.mark.parametrize("main, dps, states, tried", [
    ("Fireball", 9.8, ["Infusion"], False),  # (a bonus: it deals its damage without one)
    ("Fireball", 0.0, ["Infusion"], True),
    ("Fireball", 9.8, ["Infusion", "Power Charges"], True),
    ("Raise Zombie", 1.3, ["Corpse"], True),
    ("Raise Zombie", 0.0, ["Corpse"], True),
    ("Mana Remnants", 0.0, ["Remnant"], False),  # (no damage of its own: the feeder's would be all)
    ("Mana Remnants", 5.0, ["Remnant"], True),
    ("Ice-Tipped Arrows", 0.0, ["Frenzy Charges"], True),  # (its own text speaks of damage)
    ("Unknown", 0.0, ["Remnant"], True),
    ("Fireball", 0.0, [], False),
])
def test_the_feeder_trial_goes_where_it_can_help(monkeypatch, main, dps, states, tried):
    assert feed(monkeypatch, main, dps, states) is tried
    if states:
        assert feed(monkeypatch, main, dps, states, on=False) is True  # (off: every starved setup, as before)


def test_buffs_are_screened_last_and_none_is_dropped(monkeypatch):
    drawn = ["Mana Remnants", "Fireball", "Discipline", "Unknown", "Black Powder Blitz", "Raise Zombie", "Ice-Tipped Arrows", "Kelari's Judgement", "Fireball"]
    assert screen_order.damage_first(drawn, str, GEMS) == ["Fireball", "Unknown", "Black Powder Blitz", "Raise Zombie", "Ice-Tipped Arrows",
                                                           "Kelari's Judgement", "Fireball", "Mana Remnants", "Discipline"]
    monkeypatch.setattr(screen_order, "DAMAGE_FIRST", False)
    assert screen_order.damage_first(drawn, str, GEMS) == drawn


def test_the_screen_uses_it_after_the_required_skills():
    import inspect

    from builder.search import run

    text = inspect.getsource(run)
    assert "screen_order.damage_first(" in text and text.index("screen_order.order(screen") < text.index("screen_order.damage_first(")
