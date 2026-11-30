"""MECHB82: minions' Life regeneration between Minion Pact's uses (pure)."""
import pytest

from builder.search import models
from builder.search.models import Skill


def test_minion_regen_adds_sacred_flames_line_and_rereads_the_your_life_form():
    # PoB's 10 / s; Sacred Flame's 3% of the minion's 2,000 (PoB never applies it): +60
    regen, how = models.minion_regen(10.0, 2000.0, 5000.0,
                                     ["Allies in your Presence Regenerate 3% of their Maximum Life per second"])
    assert regen == pytest.approx(70.0) and "never applies" in how
    # "2% of your Maximum Life": PoB took 2% of the minion's 2,000 (40, inside its 50); the game 2% of your 5,000 (100)
    regen, _ = models.minion_regen(50.0, 2000.0, 5000.0,
                                   ["Allies in your Presence Regenerate 2% of your Maximum Life per second"])
    assert regen == pytest.approx(110.0)
    # a minion with more Life than you: the correction is negative, never below 0
    regen, _ = models.minion_regen(10.0, 9000.0, 1000.0,
                                   ["Allies in your Presence Regenerate 1% of your Maximum Life per second"])
    assert regen == pytest.approx(0.0)
    assert models.minion_regen(12.5, 2000.0, 5000.0, ["Gain 40% of Damage as Extra Fire Damage"])[0] == 12.5


def test_minion_pact_kills_count_the_regeneration_between_uses():
    reviving = [Skill(name="Skeletal Brute")]
    base = {"Life": 1000.0, "Speed": 2.0, "_minion_lives": {"Skeletal Brute": 3500.0}}
    plain, _ = models.pact_uses_per_kill(reviving, 100.0, base)
    assert plain == 4.0  # (ceil(3500 / 1000), as before)
    # 400 Life a second, 2 uses a second: 200 back between uses, 800 net: 1 + ceil(2500 / 800) = 5
    slower, how = models.pact_uses_per_kill(reviving, 100.0, {**base, "_minion_regens": {"Skeletal Brute": 400.0}})
    assert slower == 5.0 and "without that every 4" in how
    # regenerating the whole removal back: never Killed by it
    never, how = models.pact_uses_per_kill(reviving, 100.0, {**base, "_minion_regens": {"Skeletal Brute": 2000.0}})
    assert never == 0.0 and "none is Killed" in how
    # a minion the first use kills isn't saved by regeneration
    one, _ = models.pact_uses_per_kill(reviving, 100.0, {**base, "_minion_lives": {"Skeletal Brute": 900.0},
                                                         "_minion_regens": {"Skeletal Brute": 5000.0}})
    assert one == 1.0
