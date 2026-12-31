"""(U265) A side skill that pays when YOU cause a state is read from the event its text names."""
from __future__ import annotations

import pytest

from builder.search import complements


def _gem(text):
    return {"name": "x", "description": text, "skillTypes": [], "grantedEffectId": None}


@pytest.mark.parametrize("text, state", [
    ("Gain a Buff that boosts your Shock chance. Shocking an enemy consumes the Buff to attach an Orb of electricity to that enemy.",
     "Shock"),
    ("While active, extracting Impales coats your Melee Weapons in shards.", "Impale"),
    ("Build up Glory by Freezing or Chilling enemies.", "Chill"),
    ("While active, ice latches onto enemies you Ignite, rapidly slowing them.", "Ignite"),
])
def test_an_event_is_a_payoff(monkeypatch, text, state):
    assert complements.payoff_reads(_gem(text)).get(state) == (complements.GENERIC, "its description")
    monkeypatch.setattr(complements, "PAYOFF_EVENTS", False)
    assert state not in complements.payoff_reads(_gem(text))


@pytest.mark.parametrize("text, state", [
    ("Conjure a torrent of Fire from your hand, Igniting enemies in front of you.", "Ignite"),
    ("The arrow explodes in spectral flame. Igniting any enemy with the Explosion also applies Ignite nearby.", "Ignite"),
    ("Perform a noxious stab that Poisons enemies.", "Poison"),
    ("Fire a slow-moving Projectile that is effective at Chilling enemies.", "Chill"),
])
def test_a_maker_is_not(text, state):
    assert state not in complements.payoff_reads(_gem(text))


def test_every_state_named_is_a_state():
    assert set(complements.EVENT_READS) <= set(complements.STATE_NAMES)


def test_the_side_round_ranks_it_for_a_main_that_shocks():
    pool = {"Orb": _gem("Shocking an enemy consumes the Buff to attach an Orb."), "Torrent": _gem("A torrent, Igniting enemies.")}
    assert [r.name for r in complements.payoff_relevance(pool, {"Shock": (complements.EXPLICIT, "its hits")})] == ["Orb"]
