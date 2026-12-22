"""MECHB82 turn 2: a granted Dark / Abyssal Pact reads the minions' Life, and its casts a Kill count their regeneration
(pure)."""
import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models


def test_a_granted_pact_makes_the_minions_life_read():
    def build(texts):
        return SimpleNamespace(call=lambda method, **kw: {"lines": [{"text": t} for t in texts]})
    assert assumptions.granted_pact(build(["Grants Skill: Level 20 Dark Pact"]))
    assert assumptions.granted_pact(build(["Grants Skill: Abyssal Pact"]))
    assert not assumptions.granted_pact(build(["Grants Skill: Level 20 Consecrate", "Dark Pact is mentioned"]))


def test_pact_casts_a_kill_count_the_regeneration_between_casts():
    # 13% of 10,000 a cast: 8 casts with none (ceil(1 / 0.13))
    assert models.pact_casts_per_kill(0.13, 10_000.0, 0.0, 1.0) == 8.0
    # 300 Life a second at 1 cast a second: 1,000 net after the first, 1 + ceil(8,700 / 1,000) = 10
    assert models.pact_casts_per_kill(0.13, 10_000.0, 300.0, 1.0) == 10.0
    assert models.pact_casts_per_kill(0.13, 10_000.0, 2_000.0, 1.0) == math.inf
    assert models.pact_casts_per_kill(1.5, 100.0, 1e9, 1.0) == 1.0


def test_dark_pact_presses_read_the_regeneration():
    # one Brute (10,000 Life), revive 7.5 s: plain 8 casts a Kill, 8 casts every 4.9 + 7.5 s (MECHR60), under the 1.43 cast cap
    plain = models.pact_press_model("Dark Pact", 20, [("Skeletal Brute", 10_000.0, 1.0, 7.5, 0.0)], 100.0)
    regen = models.pact_press_model("Dark Pact", 20, [("Skeletal Brute", 10_000.0, 1.0, 7.5, 0.0, 300.0)], 100.0)
    assert plain[2][0]["uses"] == pytest.approx(8 / 12.4)
    assert regen[2][0]["uses"] > plain[2][0]["uses"]  # (more casts a Kill: more casts before the revival waits)
    assert "regenerated between casts" in regen[2][0]["basis"]
    # paying each cast back: never killed, so the cast time caps the presses
    never = models.pact_press_model("Dark Pact", 20, [("Skeletal Brute", 10_000.0, 1.0, 7.5, 0.0, 5_000.0)], 100.0)
    assert never[2][0]["uses"] == pytest.approx(1 / models.PACT_CAST) and "never killed" in never[2][0]["basis"]
