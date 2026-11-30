"""MECHB82 turn 2: a granted Dark / Abyssal Pact reads the minions' Life, and its casts a Kill count their regeneration
(pure)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models


def test_a_granted_pact_makes_the_minions_life_read():
    def build(texts):
        return SimpleNamespace(call=lambda method, **kw: {"lines": [{"text": t} for t in texts]})
    assert assumptions.granted_pact(build(["Grants Skill: Level 20 Dark Pact"]))
    assert assumptions.granted_pact(build(["Grants Skill: Abyssal Pact"]))
    assert not assumptions.granted_pact(build(["Grants Skill: Level 20 Consecrate", "Dark Pact is mentioned"]))
