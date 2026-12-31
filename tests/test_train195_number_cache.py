"""(TRAIN195) A function that plays something out keeps its answers by plain numbers, and a traced number is followed through it by its
measured slope (builder/search/traced.py, number_cache). Before: functools.lru_cache kept every step of 4,096 answers alive (a test process
passed its 4 GB on minions' deaths alone), and the slope that came out of the steps was -10^34 where it is -0.04."""

import contextlib
import ctypes
import gc
import importlib
import math
import re
import threading
import time
from pathlib import Path
from typing import NamedTuple

import pytest

from builder.search import assumptions, boss_hits, conditions, missing8, models, recovery, traced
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
    assert len(seen) == 7  # (played again, 5 % lower and 5 % higher (U257), for each number, when somebody asked how it moves)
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
    assert _slope(2 * square, "a") == pytest.approx(2.0) and len(played) == 3  # (a step down and a step up: U257)


def test_an_answer_that_stops_or_turns_is_held_fixed_and_a_jump_is_no_slope():
    @number_cache(maxsize=8)
    def over(a: float) -> float:
        return 1.0 if a >= 3.0 else 0.0

    @number_cache(maxsize=8)
    def leap(a: float) -> float:
        return 100.0 if a >= 3.0 else 1.0
    assert terms_of(over(_read(3.0, "a"))) == {(): 1.0}
    assert terms_of(leap(_read(3.0, "a"))) == {(): 100.0}  # (U257: it jumps a step down and stands still a step up: held fixed)

    @number_cache(maxsize=8)
    def steep(a: float) -> float:
        return a ** 9
    assert _slope(steep(_read(3.0, "a")), "a") == traced.MOST_POWER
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
        ways = []
        for way in (0.95, 1.05):  # (U257: the smaller of the two, 0 where they disagree)
            after = function.__wrapped__(*[x * way if i == j else x for j, x in enumerate(args)])
            ways.append(min(max(math.log(after / base) / math.log(way), -traced.MOST_POWER), traced.MOST_POWER))
        true = min(ways, key=abs) if ways[0] * ways[1] > 0 else 0.0
        assert _slope(out, f"n{i}") == pytest.approx(true, abs=1e-6)


def test_at_a_threshold_the_two_steps_disagree_and_the_number_is_held(monkeypatch):
    """(U257) An answer that turns at the build's own number (it rises both ways) has no slope there; the step down alone, which told one,
    is a switch."""
    @number_cache(maxsize=8)
    def valley(a: float) -> float:
        return 1.0 + (a - 3.0) ** 2
    assert terms_of(valley(_read(3.0, "a"))) == {(): 1.0}
    monkeypatch.setattr(traced, "BOTH_WAYS", False)
    assert abs(_slope(valley(_read(3.0, "a")), "a")) > 0.1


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


class Endless(Exception):
    pass


@contextlib.contextmanager
def _comes_back(seconds: float = 20.0):
    """Raises Endless in this thread once the process has worked `seconds` of its own processor time (not the clock's: the PC may be full)."""
    mine, over, start = threading.get_ident(), threading.Event(), time.process_time()

    def watch():
        while not over.wait(0.1):
            if time.process_time() - start > seconds:
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(mine), ctypes.py_object(Endless))
                return
    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    try:
        yield
    finally:
        over.set()
        thread.join()


HITS = ((0.02, 0.02), (0.001, 1.0))  # (a minion's: a rare small hit, a rarer deadly one)
FIRE = (0.5, 4.0, ((1.5, 0.5),), 0.2, 1.0)
SHADE = (0.1, 1.0, 1.0, 0.1, 1.0, 1, True)
GAINS = missing8.TouchGains(0.1, 0.05, 0.1, 5.0, True, True)
SHARES = (("Normal", 0.7), ("Magic", 0.25), ("Rare", 0.05))
# {module.function: about the least its callers ask it, and a usual case (each a tuple of arguments)}: the slope asks 5 % under each number
LEAST = {
    "builder.preview.new_nodes._explode_at": [(1.0,)],
    "builder.search.assumptions.mote_fight_average": [(0.001, 0.001, 1, 1.0, 0), (5.0, 9.0, 8, 0.05, 8)],
    "builder.search.assumptions.infusion_found": [(0.001, 0.001), (5.0, 0.05, 0.9, 3, 20.0), (2.0, 1.5, 0.0, 3)],
    "builder.search.assumptions.infusion_found_two": [(0.001, 0.001, 0.001, 1.0, 0.002), (0.3, 0.2, 0.2, 4.0, 1.44, 0.1, 3, 3, 20.0, 20.0)],
    "builder.search.boss_hits.poisson_held": [(0.001, 1), (900.0, 50), (12.0, 10)],
    "builder.search.conditions.poisson_at_least": [(0.001, 1), (900.0, 50), (40.0, 50)],
    "builder.search.conditions._held_chain": [(0.001, 0.001, 0.05, 1, 0.1), (5.0, 1.0, 1.0, 4, 20.0)],
    "builder.search.conditions.affinity_steady": [(0.001, 10), (0.05, 10)],
    "builder.search.missing3.ambush_space": [
        (0.0001, 0.001, 0.001, 1.0, 1.0, 0.0001, 0.0001, 0.001), (4.0, 10.0, 5.0, 30.0, 30.0, 1.0)],
    "builder.search.missing6._layouts": [(0.01,)],
    "builder.search.missing6._cones": [(0.01,)],
    "builder.search.missing6.burn_reach": [(0.01, 0.01), (3.0, 1.0)],
    "builder.search.missing6._pack_seconds": [(1.0, 3.0, 0.001, 1.0, 0.001, (), ()), (1.0, 3.0, 0.4, 1.0, 1.0, (), (), (), FIRE)],
    "builder.search.missing6._shade_packs": [
        (1.0, 3.0, 0.4, 1.0, 1.0, (), 1.0, (), 1), (1.0, 3.0, 0.4, 1.0, 1.0, (0.01, 1.0, 0.01, 0.01, 0.01), 0.01, (SHADE,), 1)],
    "builder.search.missing6._pool": [
        (0.01, 0.01, 0.01, ((0.0001, 0.0001),), 1, False), (4.0, 12.0, 1.0, ((1.0, 1.0), (1.5, 0.5)), 5, True)],
    "builder.search.missing6._swarm_packs": [
        (1.0, 3.0, 0.01, 0.01, 0.001, 0.1, 0.001, 0.1, 1.0), (1.0, 3.0, 6.0, 0.2, 0.3, 2.0, 0.2, 1.5, 4.0)],
    "builder.search.missing6._wave_packs": [
        (1.0, 3.0, 0.001, 1.0, 0.001, 1, 0.1, 1, 0.001, 0.1, False), (1.0, 3.0, 0.4, 1.0, 1.0, 2, 1.0, 3, 0.2, 2.0, True)],
    "builder.search.missing6.cursed_life": [(0.01, 0.01, 1.0, 1.0), (1.5, 2.0, 99.0, 1.0)],
    "builder.search.missing8._area": [(SHARES, 1.0, 20.0)],
    # (one target: A67-676's class, the slope's question at 0.95 targets never ended)
    "builder.search.missing8._plain_uses": [(SHARES, 1.0, 0.01, 1.0, False, 40.0), (SHARES, 6.0, 8.0, 1.0, True, 300.0)],
    "builder.search.missing8._touch_ratio": [
        (SHARES, 1.0, 1.0, 0.1, 0.5, 1.0, 0.1, GAINS, 40.0), (SHARES, 6.0, 1.0, 0.1, 0.5, 1.0, 0.1, GAINS, 300.0)],
    "builder.search.models._steady_point": [(1, 0.001), (3, 20.0)],
    "builder.search.models.combo_at_random_timing": [(0.001, 0.001, 0.001, 1.0), (2.0, 5.0, 3.0, 10.0)],
    # (above the clone's 4 s: A67-676, the slope's question at 0.95 times these never ended)
    "builder.search.models.deception_chain": [(4.0000001,), (4.1,), (4.126,), (4.2,), (5.0,)],
    "builder.search.models.volcano_boss_reach": [(1.0, 0.01, 0.01, 0.01, 0.0001, 0.1), (3.0, 4.0, 2.0, 2.5, 0.5, 4.0)],
    "builder.search.models.volcano_near_share": [(0.01, 0.01, 0.01, 0.0001, 0.1), (4.0, 2.0, 2.5, 0.5, 4.0)],
    "builder.search.models._mirror_geometry": [(0.05, 0.05, 0.5, 1, 0.1), (1.0, 3.0, 6.0, 7, 5.0)],
    "builder.search.models._stored_trigger_rate": [(1e-9, 0.001, 2), (1.0, 1.0, 2), (3.0, 0.4, 3)],
    "builder.search.models.star_path_hits": [(1.0, 0.1, 0.1, 0.1, 0.01, 0.01, 0.0001, 0.1), (5.0, 1.0, 3.0, 1.5, 0.5, 0.2, 0.5, 4.0)],
    "builder.search.models.volcano_side_hits": [(1.0, 0.1, 0.1, 0.01, 0.0001, 0.1), (5.0, 3.0, 2.0, 5.0, 0.5, 4.0, "distance")],
    "builder.search.models.life_walk_deaths": [(0.001, 0.999, HITS, 0.001), (1.0, 0.0, HITS, 0.02, (0.5, 0.05))],
    "builder.search.recovery._ghost_cover": [(0.001, 0.0001, 0.01, 300), (2.0, 1.0, 4.0, 300, True)],
    "builder.search.remnant_walk._incidental": [
        (0.01, 0.1, 0.05, 0.05, 0.1, 0.2, 1.0, True, 0.0, 60.0), (0.5, 4.0, 0.75, 1.5, 6.0, 1.0, 8.0, False, 5.0, 60.0)],
    "builder.search.remnant_walk._route": [(0.05, 0.5, 0.2, 1.0, 1.0, True, 60.0), (1.5, 5.0, 1.0, 8.0, 4.0, False, 60.0)],
}


def _followed(value):
    if isinstance(value, tuple):
        items = tuple(map(_followed, value))
        return value.__class__(*items) if hasattr(value, "_fields") else items
    return _read(value, "x") if value.__class__ is float else value


@pytest.mark.parametrize("name, args", [(name, args) for name, asked in LEAST.items() for args in asked],
                         ids=[f"{name.rsplit('.', 1)[1]}-{i}" for name, asked in LEAST.items() for i in range(len(asked))])
def test_every_kept_function_comes_back_under_the_least_its_callers_ask(name, args):
    """(AUDIT112, A67-676) The slope asks 5 % under each number, past the guard a caller put in front: Kelari's Deception's chain never ended
    there (a use every 4.00 to 4.13 s), nor did a pack on which you hit less than one monster. Either would hang a search for good."""
    module, function = name.rsplit(".", 1)
    kept = getattr(importlib.import_module(module), function)
    kept.cache_clear()
    with _comes_back():
        out = kept(*map(_followed, args))
        for value in out if out.__class__ is tuple else (out,):
            if value.__class__ is Traced:
                assert all(math.isfinite(v) for v in terms_of(value).values()) and abs(_slope(value, "x")) < 1e3
    kept.cache_clear()


def test_the_least_is_listed_for_every_kept_function():
    kept = set()
    for path in sorted((ROOT / "builder").rglob("*.py")):
        module = ".".join(path.relative_to(ROOT).with_suffix("").parts)
        kept |= {f"{module}.{m}" for m in re.findall(r"@number_cache\([^\n]*\n\s*def (\w+)\(", path.read_text(encoding="utf-8"))}
    assert kept == set(LEAST)


def test_a_chain_that_never_breaks_is_what_the_longest_ones_tend_to():
    whole = (1 + models.DECEPTION_CAP, 1.0, 1 + models.DECEPTION_CAP)
    with _comes_back():
        assert models.deception_chain(3.0) == models.deception_chain(3.92) == whole
        assert models.deception_chain(3.9200001) == pytest.approx(whole, rel=0.003)  # (cut off after 2,000 uses in one chain)
        near = models.deception_chain(3.93)
    assert near == pytest.approx(whole, rel=0.01) and models.deception_chain(4.1) < near
    out = models.deception_factor(_read(4.1, "cooldown"))[0]
    with _comes_back():
        assert _slope(out, "cooldown") == pytest.approx(math.log(4.0 / float(out)) / math.log(0.95))


def test_a_function_that_raises_under_its_least_is_held_fixed():
    @number_cache(maxsize=8)
    def rooted(a: float, b: float) -> float:
        return b * (1 + math.sqrt(a - 4.0))
    out = rooted(_read(4.0, "a"), _read(2.0, "b"))
    assert out == 2.0 and _slope(out, "a") == 0.0 and _slope(out, "b") == pytest.approx(1.0)


@pytest.mark.parametrize("function, args", [(conditions.poisson_at_least, (8.0, 10)), (boss_hits.poisson_held, (5.0, 8)), (boss_hits.poisson_held, (12.0, 10)),
                                            (assumptions.infusion_found, (1.0, 1.0, 0.0, 3, math.inf))])
def test_a_share_by_chance_rises_with_its_mean(function, args):
    """E6C, 30 Dec 2026: math.exp of a traced number is a plain one, so the played-out sums fell in the what-ifs as their mean rose."""
    mean, *rest = args
    by_hand = math.log(function(mean * 1.01, *rest) / function(mean / 1.01, *rest)) / math.log(1.01 ** 2)
    assert by_hand > 0 and _slope(function(_read(mean, "x"), *rest), "x") == pytest.approx(by_hand, rel=0.2)


def test_a_kept_answer_belongs_to_the_readings_it_was_asked_with(monkeypatch):
    """U398: boss_kills kept its answers by the numbers alone, so the same number of another skill got the first one's what-ifs."""
    asked = []
    monkeypatch.setattr(models, "minion_boss_kills", lambda life, place, regen=0.0: (asked.append(life), (life * place["melee"] + regen, ""))[1])
    monkeypatch.setattr(assumptions, "_BOSS_KILLS", {})
    first, again = (assumptions.boss_kills(_read(4.0, "a"), {"melee": 2.0}, regen=1.0)[0] for _ in range(2))
    other = assumptions.boss_kills(_read(4.0, "b"), {"melee": 2.0}, regen=1.0)[0]
    assert len(asked) == 2 and first == again == other == 9.0
    assert _slope(again, "a") > 0 and _slope(other, "a") == 0.0 and _slope(other, "b") > 0
    assert _slope(assumptions.boss_kills(4.0, {"melee": _read(2.0, "c")}, regen=1.0)[0], "c") > 0  # (inside a dictionary, too)
    assumptions.boss_kills(4.0, {"melee": 2.0}, regen=1.0), assumptions.boss_kills(4.0, {"melee": 2.0}, regen=1.0)
    assert len(asked) == 4  # (plain numbers: asked once)
