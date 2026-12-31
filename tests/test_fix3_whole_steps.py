"""(FIX3) U253: a rate held to whole uses of a Cooldown follows, in a what-if, the uses the Cooldown eats. U256: how far a what-if follows a
steep slope. Pure: Path of Building isn't asked (bridge.ownMoved's own numbers: tests/test_fix3_pob.py)."""
import math

import pytest

from builder.search import conditions, missing9, models, r10_gemr1, traced


def power(value, field="Speed"):
    """How a what-if moves `value` with the main skill's `field` (the power of its reading, the shares taken together)."""
    own = traced.followed(value)
    if own is None:
        return 0.0
    return sum(share * p for share, product in own["terms"] for at, p in product if own["at"][at - 1][2] == field)


def main_speed(value):
    return traced.output({"Speed": value})["Speed"]


# each a rate a second (or a share of the fight) that a Cooldown, an immunity or a limit holds: more uses don't bring more of it, on average
HELD = {
    "a consumer's casts that find the debuff": lambda u: u * conditions.consume_ready(u)[0],
    "Earthquake's patch under the boss": lambda u: conditions.quake_patch_share(u, 4.0),
    "Reprieve": lambda u: -missing9.reprieve([("Spark", u, "")], 2.0)[0][0]["value"],
    "Glory from a sure hit": lambda u: models.glory_gains(u, u),
    "hits under a limit per target": lambda u: models.limited_landings(u, 1.0, 1.7),
    "Arcane Wave": lambda u: r10_gemr1.arcane_wave_rate(u)[0],
}


@pytest.mark.parametrize("what", list(HELD))
def test_a_held_rate_does_not_rise_with_the_uses(what, monkeypatch):
    rate = HELD[what]
    uses = 7.3 if what != "Reprieve" else 0.73
    asked = rate(main_speed(uses))
    assert float(asked) == pytest.approx(rate(uses))  # (the number itself: as it was)
    # over all the paces around it the real one stays level, up to the rounding
    assert rate(uses * 6) == pytest.approx(rate(uses), rel=0.2)
    assert power(asked) == pytest.approx(0.0, abs=1e-3), traced.followed(asked)
    monkeypatch.setattr(traced, "WHOLE_STEPS", False)
    assert power(rate(main_speed(uses))) == pytest.approx(1.0, abs=1e-3)  # (before: 10% more uses read as 10% more of it)


def test_a_quicker_revive_brings_the_archon_back_no_sooner():
    period = main_speed(12.0)  # (6 s of it and 20 s of recovery: every third revive)
    share = models.archon_on_revive_share(6.0, period, 10.0)
    assert float(share) == pytest.approx(6.0 / 30.0)
    assert power(share) == pytest.approx(1.0, abs=1e-3)  # (as revives / whole revives: level over the fight, a bigger share of a shorter life)


def test_energy_past_the_maximum_follows_the_energy_not_the_hits():
    crits, fed = main_speed(5.0), traced.output({"CritChance": 1.4})["CritChance"]
    rounds = models.energy_lost(fed, crits)
    assert float(rounds) == pytest.approx(5.0 / math.ceil(5.0 / 1.4))
    assert power(rounds) == pytest.approx(0.0, abs=1e-3) and power(rounds, "CritChance") == pytest.approx(1.0, abs=1e-3)


def test_one_step_stays_fixed_and_exact_multiples_stay():
    assert traced.steps(0.2) == 1 and traced.steps(main_speed(0.7)) == 1 and traced.steps(3.0) == 3 and traced.steps(3.0 + 1e-12) == 3
    assert power(1 / traced.steps(main_speed(0.7))) == 0.0
    # a use slower than the Cooldown: every one counts, and more uses are more of it
    assert power(main_speed(0.5) * conditions.consume_ready(main_speed(0.5))[0]) == pytest.approx(1.0)


def test_a_steep_slope_goes_no_further_than_double():
    speed = main_speed(2.0)
    own = traced.followed(speed ** 3)
    assert own["far"] == 2.0 and own["terms"] == [[1.0, [[1, 3.0]]]]
    assert "far" not in traced.followed(speed * 7)  # (in proportion: nothing to hold)
    steep = traced.followed((speed ** 4) * (speed ** 4))  # (powers of several numbers add up past what one may have)
    assert steep["terms"][0][1][0][1] == traced.MOST_POWER


def test_switched_off_a_steep_slope_goes_on(monkeypatch):
    monkeypatch.setattr(traced, "FAR", 0.0)
    own = traced.followed((main_speed(2.0) ** 4) ** 2)
    assert "far" not in own and own["terms"][0][1][0][1] == 8.0
