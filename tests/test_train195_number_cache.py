"""(TRAIN195) A function that plays something out keeps its answers by plain numbers, and a traced number is followed through it by its
measured slope (builder/search/traced.py, number_cache). Before: functools.lru_cache kept every step of 4,096 answers alive (a test process
passed its 4 GB on minions' deaths alone), and the slope that came out of the steps was -10^34 where it is -0.04."""

import gc
import math
import re
from pathlib import Path
from typing import NamedTuple

import pytest

from builder.search import assumptions, models, recovery, traced
from builder.search.traced import Traced, number_cache, terms_of

ROOT = Path(__file__).resolve().parents[1]


def _read(value, name):
    return traced._read(float(value), 1, name, "TotalDPS")


def _slope(value, name):
    """d ln value / d ln the reading `name`, as the engine's what-ifs move it."""
    if value.__class__ is not Traced:
        return 0.0
    return sum(part * power for product, part in terms_of(value).items() for key, power in product if key[1] == name) / float(value)


class Gains(NamedTuple):
    each: float
    on: bool


def test_it_is_asked_and_kept_with_plain_numbers():
    seen = []

    @number_cache(maxsize=8)
    def played(a: float, rows: tuple, gains: Gains, steps: int = 3) -> float:
        seen.append((a, rows, gains, steps))
        return a * rows[0][1] * gains.each * steps
    plain = played(2.0, ((0.5, 4.0),), Gains(1.5, True), steps=2)
    assert plain == 24.0 and plain.__class__ is float and len(seen) == 1
    a, size, each = _read(2.0, "a"), _read(4.0, "size"), _read(1.5, "each")
    out = played(a, ((0.5, size),), Gains(each, True), steps=2)
    assert out == plain and out.__class__ is Traced and len(seen) == 1  # (the same question: kept, not played again)
    assert played.cache_info().hits == 1
    assert _slope(out, "a") == pytest.approx(1.0) and _slope(out, "size") == pytest.approx(1.0) and _slope(out, "each") == pytest.approx(1.0)
    assert len(seen) == 4  # (played again, 5 % lower, for each number, when somebody asked how it moves)
    for got in seen:
        numbers = [got[0], *got[1][0], got[2].each]
        assert all(x.__class__ is float for x in numbers) and got[2].__class__ is Gains and got[2].on is True
    played.cache_clear()
    assert played.cache_info().currsize == 0 and played.__wrapped__(1.0, ((0, 1.0),), Gains(1.0, True)) == 3.0


def test_nothing_is_played_again_until_somebody_asks():
    played = []

    @number_cache(maxsize=8)
    def pair(a: float) -> tuple[float, int]:
        played.append(a)
        return a * a, 7
    square, count = pair(_read(3.0, "a"))
    assert (square, count) == (9.0, 7) and count.__class__ is int and played == [3.0]
    assert _slope(2 * square, "a") == pytest.approx(2.0) and len(played) == 2


def test_an_answer_that_stops_or_turns_is_held_fixed_and_a_jump_is_no_slope():
    @number_cache(maxsize=8)
    def over(a: float) -> float:
        return 1.0 if a >= 3.0 else 0.0

    @number_cache(maxsize=8)
    def leap(a: float) -> float:
        return 100.0 if a >= 3.0 else 1.0
    assert terms_of(over(_read(3.0, "a"))) == {(): 1.0}
    assert _slope(leap(_read(3.0, "a")), "a") == traced.MOST_POWER
    assert over(_read(2.0, "a")) == 0.0


SIMULATIONS = [
    (models.life_walk_deaths, (0.8, 0.2, ((0.25, 0.4), (0.1, 1.3)), 0.02), (0, 1, 3)),
    (models._stored_trigger_rate, (1.6, 0.45, 2), (0, 1)),
    (models._stored_trigger_rate, (6.4, 0.45, 2), (0, 1)),
    (models.combo_at_random_timing, (2.31, 5.0, 3.2, 12.0), (0, 1, 2)),
    (assumptions.mote_fight_average, (0.31, 0.42, 8, 180.0, 0), (0, 1)),
    (models.volcano_side_hits, (5.0, 1.4, 1.0, 5.0, 0.5, 4.0), (0, 1)),
    (recovery._ghost_cover, (2.2, 0.8, 4.0), (0, 1)),
]


@pytest.mark.parametrize("function, args, numbers", SIMULATIONS, ids=[f"{s[0].__name__}-{s[1][0]:g}" for s in SIMULATIONS])
def test_a_simulation_moves_as_it_does_when_it_is_played_again(function, args, numbers):
    out = function(*(_read(x, f"n{i}") if i in numbers else x for i, x in enumerate(args)))
    base = function.__wrapped__(*args)
    assert float(out) == base
    for i in numbers:
        lower = [x * 0.95 if i == j else x for j, x in enumerate(args)]
        true = math.log(function.__wrapped__(*lower) / base) / math.log(0.95)
        assert _slope(out, f"n{i}") == pytest.approx(min(max(true, -traced.MOST_POWER), traced.MOST_POWER), abs=1e-6)


@pytest.mark.parametrize("stored", [1, 2])
def test_a_trigger_its_cooldown_holds_back_does_not_grow_with_your_attack_speed(stored):
    """What a build plan is ranked by: such a trigger fires about as often as its Cooldown lets it, so more attacks add next to nothing and a
    shorter Cooldown adds nearly all of its own; one the Cooldown never holds back grows with the attacks."""
    def fired(uses, cooldown):
        return models.cooldown_trigger_rate(uses, 0.6, cooldown, stored)
    rate = fired(_read(3.0, "speed"), _read(4.0, "cooldown"))
    assert float(rate) == fired(3.0, 4.0)
    assert abs(_slope(rate, "speed")) < 0.1 and _slope(rate, "cooldown") == pytest.approx(-0.95, abs=0.05)
    assert abs(math.log(fired(6.0, 4.0) / fired(3.0, 4.0)) / math.log(2)) < 0.1
    free = fired(_read(3.0, "speed"), 0.01)
    assert _slope(free, "speed") == pytest.approx(1.0, abs=0.02)


def test_what_it_was_asked_with_is_not_kept_alive():
    def alive():
        gc.collect()
        return sum(1 for x in gc.get_objects() if x.__class__ is Traced)
    before = alive()
    for i in range(150):
        life = _read(1000.0 + i, "life")
        for _ in range(100):  # (a number with a long past, as a resolve makes it)
            life = life * 1.001 + 0.5
        assert models.life_walk_deaths(round(life / (life + 400), 9), 0.2, ((0.25, 0.4),), 0.02) > 0
    del life
    assert alive() - before < 50


def test_big_parts_that_all_but_cancel_are_one_product_with_its_slope():
    a, b = _read(100.0, "a"), _read(99.0, "b")
    small = a - b
    assert small == 1.0 and len(terms_of(small)) == 1
    assert _slope(small, "a") == traced.MOST_POWER and _slope(small, "b") == -traced.MOST_POWER  # (100 and -99: no what-if may use those)
    apart = _read(3.0, "a") - _read(1.0, "b")
    assert len(terms_of(apart)) == 2 and _slope(apart, "a") == pytest.approx(1.5) and _slope(apart, "b") == pytest.approx(-0.5)


def test_steps_followed_one_by_one_give_no_wild_slope():
    out = models.life_walk_deaths.__wrapped__(_read(0.8, "life"), 0.2, ((0.25, 0.4), (0.1, 1.3)), _read(0.02, "heal"))
    assert out.__class__ is Traced and all(abs(_slope(out, name)) < 1.0 for name in ("life", "heal"))


def test_no_function_of_numbers_is_kept_by_the_bare_cache():
    """A function with a float among its arguments is kept by number_cache: functools.lru_cache would keep the traced ones alive."""
    bare = []
    for path in sorted((ROOT / "builder").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"@(?:functools\.)?(?:lru_cache|cache)\b[^\n]*\n\s*def (\w+)\(([^)]*(?:\([^)]*\)[^)]*)*)\)", text):
            if re.search(r":\s*(?:float|tuple\[float|tuple\[tuple\[float)", m.group(2)):
                bare.append(f"{path.name}: {m.group(1)}")
    assert not bare, bare
