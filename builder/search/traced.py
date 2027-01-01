"""(MISSING11, U182) Numbers that remember which skill's reading they came from.

The question the search's rankings ask of every weapon, modifier and passive is "how much damage does it move?". A skill whose
damage one of our models adds (a swarm's bites, an explosion, a Shade's attack: models.added_input) was sent to the engine as one
fixed number, so a what-if moved the main skill only and never the added part, however large. Here a row bridge.useRates reads
(a skill's DPS, attack rate, cooldown ...) and the build's own output (the main skill's hits, your Life ...) come back as Traced
numbers: they compute like any float, and carry the sum of products they are made of (so do bridge.setRates' readings of a skill's other stat sets). When a model has worked its added damage out of them, models.added_input reads that sum off and sends
it along, and the engine works each what-if's own added damage out of the what-if's own readings of those skills
(engine/bridge.lua, bridge.ownRatio). No model has to say anything, and no skill is named anywhere: any model that reads a row's
damage and multiplies its way to a DPS is covered.

What it can't follow falls back to the fixed number, as before: float(), int(), a rounding to whole numbers, a text and back.
A function that plays something out step by step (a minion's Life walked hit by hit, a fight of Motes) is asked with plain numbers and
followed by its measured slope: number_cache. (TRAIN195: followed through the steps themselves, the sums held to their largest products
told a slope of -10^34 where it is -0.04, and functools.lru_cache kept every step of 4,096 answers alive: gigabytes.)"""

from __future__ import annotations

import functools
import math
import os
from typing import Any

# useRates' row keys that are one output field of the skill, and that field's name in PoB's output (a row's other fields that start
# with a capital are PoB's own names: bridge.useRates copies them as they are)
FIELDS = {"totalDPS": "TotalDPS", "combinedDPS": "CombinedDPS", "totalDot": "TotalDot", "speed": "Speed", "cooldown": "Cooldown",
          "critChance": "CritChance", "hitChanceUse": "HitChance", "duration": "Duration"}
SET_FIELDS = {"flatAverage": "AverageDamage", "critIncDPS": "TotalDPS", "TotalDPSWithoutAdded": "TotalDPS"}  # (bridge.setRates' own keys)
MAIN = (0, "")  # (the build's own output, i.e. the main skill's: every what-if has it, so following it costs nothing)
# (the sum of the added sources themselves; and what bridge.minionSkillHit sums out of the minion's modifiers, no output field of PoB's)
UNFOLLOWED = frozenset({"LedgerAddedDPS", "ImpaleEffectInc", "ImpaleEffectMore"})
MAX_TERMS = 24  # (a sum of more products than this is held to its largest: search effort, LOW)
SMALL = 1e-3  # (a product under this share of the whole stays fixed: search effort, LOW)
STEP = 0.05  # (number_cache's slope: the answer with this one number 5 % lower; lower, so that a chance never passes 1; search effort, LOW)
MOST_POWER = 5.0  # (and no steeper than this: a threshold's jump is no slope; search effort, LOW)
# (U253) A Cooldown held in whole uses (uses / ceil(Cooldown x uses)) follows the uses it eats too: steps(). POE2_WHOLE_STEPS=0: before.
WHOLE_STEPS = os.environ.get("POE2_WHOLE_STEPS", "1") != "0"
# (U256, AUDIT112's A67-677) A reading's power is a slope measured close by, and the engine took it however far a what-if moved the reading: at
# a power of 5, three times the reading gave x243. Past a half and past double, a power over 1 in size goes on in plain proportion from there
# (bridge.ownRatio's `far`), and powers that several numbers add up to are held to MOST_POWER as each one is. POE2_RATIO_HELD=0: before.
FAR = 2.0 if os.environ.get("POE2_RATIO_HELD", "1") != "0" else 0.0
# (U257, AUDIT112's A67-678) One step down only is a poor witness: at a threshold (life_walk_deaths where one hit just kills) it told a jump of
# x0.13 where the what-if's own answer is x1.00, and the walks of Remnants roll dice, so 18 of 210 guesses pointed the wrong way. So the
# number is asked a step up too, and the slope is the smaller of the two, 0 where one of them stands still or points the other way: at least
# as close as a fixed number in all 16 functions the auditor measured. POE2_SLOPE_BOTH_WAYS=0: the step down alone, as before.
BOTH_WAYS = os.environ.get("POE2_SLOPE_BOTH_WAYS", "1") != "0"
LOUD = 4.0  # (a sum whose parts, all taken positive, are over this many times the sum is a small rest of big numbers: search effort, LOW)


def on() -> bool:
    """POE2_SEARCH_OWN_WHATIF=0: every added damage fixed in a what-if, as before."""
    return os.environ.get("POE2_SEARCH_OWN_WHATIF", "1") != "0"


# A product is a tuple of ((group, skill id, field, the reading), power), sorted; () is a plain number. `terms` is {product: its value now}; a
# Traced's value is their sum. They are worked out only when somebody asks (models.added_input, for a handful of numbers a resolve): a
# computation just notes what it did, and to what (`how`), since a resolve computes tens of thousands of numbers nobody asks about.
def _times(a: tuple, b: tuple, sign: float = 1.0) -> tuple:
    powers = dict(a)
    for key, power in b:
        powers[key] = powers.get(key, 0.0) + sign * power
    return tuple(sorted((k, p) for k, p in powers.items() if abs(p) > 1e-9))


def _held(terms: dict[tuple, float]) -> dict[tuple, float]:
    kept = {k: v for k, v in terms.items() if v and math.isfinite(v)}
    whole = sum(kept.values())
    if len(kept) > 1 and sum(map(abs, kept.values())) > LOUD * abs(whole):  # (TRAIN195: big parts that all but cancel, step after step)
        return {_slopes(kept, whole): whole} if whole else {}
    if len(kept) > MAX_TERMS:
        order = sorted(kept, key=lambda k: -abs(kept[k]))
        rest = sum(kept.pop(k) for k in order[MAX_TERMS:])
        kept[()] = kept.get((), 0.0) + rest
    return kept


def _slopes(terms: dict[tuple, float], whole: float) -> tuple:
    """The one product that moves like the sum near its value: each reading's power weighed by its products' shares."""
    powers: dict[tuple, float] = {}
    for k, v in terms.items():
        for key, power in k:
            powers[key] = powers.get(key, 0.0) + power * v / whole
    return tuple(sorted((k, min(max(p, -MOST_POWER), MOST_POWER)) for k, p in powers.items() if abs(p) > 1e-9))


def _worked_out(value: float, how: tuple) -> dict[tuple, float]:
    """One step's products, those of what it was made from being known."""
    if how[0] == "through":
        return {_through(value, *how[1], how[2:]): value}
    what, a, b = how
    if what == "read":
        return {(((*a, _short(value)), 1.0),): value}
    if what == "x":  # (by a plain number, or a rounding)
        return {k: v * b for k, v in terms_of(a).items()}
    if what == "^":
        return {tuple((k, p * b) for k, p in _product(a)): value}
    terms: dict[tuple, float] = {}
    if what == "+":
        terms.update(terms_of(a))
        for k, v in terms_of(b).items():
            terms[k] = terms.get(k, 0.0) + v
    elif what == "*":
        for k, x in terms_of(a).items():
            for q, y in terms_of(b).items():
                key = _times(k, q)
                terms[key] = terms.get(key, 0.0) + x * y
    else:  # "/"
        under, by = _product(b), float(b)
        for k, v in terms_of(a).items():
            key = _times(k, under, -1.0)
            terms[key] = terms.get(key, 0.0) + v / by
    return _held(terms)


def terms_of(value: Any) -> dict[tuple, float]:
    if value.__class__ is not Traced:
        return {(): float(value)}
    if value.known is None:
        waiting = [value]
        while waiting:  # (no recursion: a sum over a long list is a long chain)
            at = waiting[-1]
            if at.known is None:
                first = [x for x in at.how[1:] if x.__class__ is Traced and x.known is None]
                if first:
                    waiting += first
                    continue
                at.known, at.how = _worked_out(float(at), at.how), None
            waiting.pop()
    return value.known


def _product(value: Any) -> tuple:
    """The one product a number moves like near its value: itself for a single product, else each reading's power weighed
    by its products' shares (what a sum under a fraction bar is read as: exact for small moves)."""
    terms = terms_of(value)
    if len(terms) == 1:
        return next(iter(terms))
    return _slopes(terms, float(value)) if value else ()


_NEW, _ADD, _MUL, _DIV, _RDIV = float.__new__, float.__add__, float.__mul__, float.__truediv__, float.__rtruediv__
MAX_DEEP = 200  # (steps noted before the products are worked out after all: a number carried from resolve to resolve would hold them all)


class Traced(float):
    """A float with the sum of products of skill readings it was worked out from."""

    __slots__ = ("how", "known", "deep")

    @property
    def terms(self) -> dict[tuple, float]:
        return terms_of(self)

    def __reduce__(self):
        return (_again, (float(self), dict(terms_of(self))))

    def __copy__(self) -> "Traced":
        return self

    def __deepcopy__(self, memo: dict) -> "Traced":
        return self

    def __add__(self, other):
        value = _ADD(self, other)
        if value is NotImplemented:
            return value
        return _made(value, "+", self, other) if other else self

    __radd__ = __add__

    def __neg__(self):
        return _made(-float(self), "x", self, -1.0)

    def __pos__(self):
        return self

    def __abs__(self):
        return self if self >= 0 else -self

    def __sub__(self, other):
        return NotImplemented if not isinstance(other, (int, float)) else self + (-other)

    def __rsub__(self, other):
        return NotImplemented if not isinstance(other, (int, float)) else (-self) + other

    def __mul__(self, other):
        value = _MUL(self, other)
        if value is NotImplemented or not value:
            return value
        return _made(value, "*", self, other) if other.__class__ is Traced else _made(value, "x", self, float(other))

    __rmul__ = __mul__

    def __truediv__(self, other):
        value = _DIV(self, other)
        if value is NotImplemented or not value:
            return value
        return _made(value, "/", self, other) if other.__class__ is Traced else _made(value, "x", self, 1.0 / float(other))

    def __rtruediv__(self, other):
        value = _RDIV(self, other)
        if value is NotImplemented or not value:
            return value
        return _made(value, "/", float(other), self)

    def __pow__(self, other, mod=None):
        value = float.__pow__(self, other)
        if value is NotImplemented or value.__class__ is complex or not value or other.__class__ is Traced:
            return value
        return _made(value, "^", self, float(other))

    def __round__(self, digits=None):
        value = float.__round__(self) if digits is None else float.__round__(self, digits)
        return value if digits is None or not self or not value else _made(value, "x", self, value / float(self))


def _made(value: float, what: str, a: Any, b: Any) -> float:
    if not math.isfinite(value):
        return value
    out = _NEW(Traced, value)
    out.how, out.known = (what, a, b), None
    deep = a.deep if a.__class__ is Traced else 0
    if b.__class__ is Traced and b.deep > deep:
        deep = b.deep
    if deep >= MAX_DEEP:
        terms_of(out)
        deep = -1
    out.deep = deep + 1
    return out


def _again(value: float, terms: dict) -> Traced:
    out = _NEW(Traced, value)
    out.how, out.known, out.deep = None, terms, 0
    return out


def _asked_with(value: Any) -> list[Traced]:
    """The traced numbers in a function's arguments (a tuple's too)."""
    if value.__class__ is Traced:
        return [value]
    return [x for y in value for x in _asked_with(y)] if isinstance(value, tuple) else []


def sources(value: Any) -> tuple:
    """(U398) What the traced numbers in `value` (tuples, lists and dictionaries of them too) were made from, for a kept answer's key; ()
    without any."""
    if value.__class__ is Traced:
        return (tuple(sorted(terms_of(value), key=repr)),)
    items = value.values() if isinstance(value, dict) else value if isinstance(value, (tuple, list)) else ()
    return tuple(x for y in items for x in sources(y))


def _bare(value: Any, moved: Any = None, by: float = 1.0) -> Any:
    """The arguments with plain numbers, the one that is `moved` times `by`."""
    if value.__class__ is Traced:
        return float(value) * by if value is moved else float(value)
    if isinstance(value, tuple):
        items = [_bare(x, moved, by) for x in value]
        return value.__class__(*items) if hasattr(value, "_fields") else tuple(items)
    return value


def _through(value: float, kept: Any, asked: tuple, place: int | None, numbers: tuple) -> tuple:
    """The product a simulation's answer moves like: for each number it was asked with, how far the answer moves with that one STEP lower and
    STEP higher, the smaller of the two (BOTH_WAYS).
    (AUDIT112, A67-676) That may be under the least its callers ever ask: a kept function must come back there too. One that raises an error
    there is held fixed; one that never ends would hang the search (tests/test_train195_number_cache.py asks every one of them)."""
    powers: dict[tuple, float] = {}

    def slope_at(number: Any, way: float) -> float:
        """The answer's power in `number`, measured at `way` times it; 0 where it raises, stops or turns there: held fixed."""
        args, named = _bare(asked, number, way)
        try:
            after = kept(*args, **dict(named))
        except (ArithmeticError, ValueError, IndexError):
            return 0.0
        after = after if place is None else after[place]
        return min(max(math.log(after / value) / math.log(way), -MOST_POWER), MOST_POWER) if after * value > 0 else 0.0

    for number in numbers:
        slope = slope_at(number, 1 - STEP)
        if slope and BOTH_WAYS:
            up = slope_at(number, 1 + STEP)
            slope = 0.0 if up * slope <= 0 else min(slope, up, key=abs)
        if slope:
            for key, power in _product(number):
                powers[key] = powers.get(key, 0.0) + power * slope
    return tuple(sorted((k, p) for k, p in powers.items() if abs(p) > 1e-9))


def number_cache(maxsize: int) -> Any:
    """functools.lru_cache for a function of numbers that plays something out (TRAIN195: the note at the top). It works and is kept with plain
    numbers, so it costs what it did before numbers were traced, and nothing keeps their steps alive; asked with traced ones, its answer
    (or each of its answers) carries the slope _through measures, once somebody wants to know. An answer in a deeper tuple stays plain."""
    def wrap(function: Any) -> Any:
        kept = functools.lru_cache(maxsize=maxsize)(function)

        @functools.wraps(function)
        def ask(*args, **kwargs):
            asked = (args, tuple(kwargs.items()))
            numbers = tuple({id(x): x for x in _asked_with(asked)}.values())
            if not numbers:
                return kept(*args, **kwargs)
            plain, named = _bare(asked)
            answer = kept(*plain, **dict(named))
            deep = max(x.deep for x in numbers) + 1

            def carried(value: Any, place: int | None) -> Any:
                if value.__class__ is not float or not value or not math.isfinite(value):
                    return value
                out = _NEW(Traced, value)
                out.how, out.known, out.deep = ("through", (kept, asked, place), *numbers), None, deep
                if deep > MAX_DEEP:
                    terms_of(out)
                    out.deep = 0
                return out
            if answer.__class__ is tuple:
                return tuple(carried(x, i) for i, x in enumerate(answer))
            return carried(answer, None)
        ask.cache_info, ask.cache_clear = kept.cache_info, kept.cache_clear
        return ask
    return wrap


def like(value: float, source: Any) -> float:
    """`value` (a rounding of `source`, or `source` made a plain float) with `source`'s products."""
    if source.__class__ is not Traced or not source or not value:
        return value
    return _made(float(value), "x", source, float(value) / float(source))


def steps(value: float) -> float:
    """(U253) `value` rounded up to whole steps, at least 1 (the uses a Cooldown eats; exact multiples stay), which a what-if follows as
    `value` itself: a rate held to one in so many uses doesn't rise with the uses, and does with a shorter Cooldown. One step is the least
    there is: that stays fixed."""
    whole = max(1, math.ceil(value - 1e-9))
    return like(whole, value) if WHOLE_STEPS and whole > 1 else whole


def rows(answer: Any, kwargs: dict) -> Any:
    """bridge.useRates' answer with its readings traced (in place). Not for a call that asks under other conditions than the
    build's own (a config, another ailment threshold): a what-if doesn't calculate those. Another stat set's row moves as the skill's
    counted set (see sets)."""
    if not on() or not isinstance(answer, dict) or any(kwargs.get(k) for k in ("config", "ailmentThreshold")):
        return answer
    for row in answer.get("rates") or ():
        skill, index = row.get("skillId"), row.get("index")
        if not skill or not index:
            continue
        for key, value in row.items():
            field = FIELDS.get(key) or (key if key[:1].isupper() else None)
            if field:
                row[key] = _read(value, int(index), str(skill), field)
    return answer


def sets(answer: Any, kwargs: dict) -> Any:
    """bridge.setRates' answer with its readings traced (in place): each stat set's reading moves as the same reading of the skill it
    belongs to, whichever of its sets the build counts. Exact for the counted set; for another one an estimate that orders a ranking (LOW:
    the sets share the weapon, the gem's level and most modifiers), and a resolve reads every set for real."""
    if not on() or not isinstance(answer, dict) or not answer.get("skill") or not kwargs.get("index"):
        return answer
    for entry in answer.get("sets") or ():
        for key, value in entry.items():
            field = SET_FIELDS.get(key) or (key if key[:1].isupper() else None)
            if field:
                entry[key] = _read(value, int(kwargs["index"]), str(answer["skill"]), field)
        for kind, value in (entry.get("gainAs") or {}).items():  # (AUDIT112, A67-653: the set's AverageDamage once more, with a gain)
            entry["gainAs"][kind] = _read(value, int(kwargs["index"]), str(answer["skill"]), "AverageDamage")
    return answer


def minion(answer: Any, kwargs: dict) -> Any:
    """bridge.minionSkillHit's answer (a minion's other skill: a djinn's Command, a wolf's hunt) with its readings traced (in place), to
    "summon id@minion skill id#stat set": the engine calculates that skill again in a what-if where enough of the build's damage stands on it.
    Its baseDPS is the summon's own reading. Not for one scored as an Attack its data doesn't call one (args.attack)."""
    if not on() or not isinstance(answer, dict) or not answer.get("summon") or not kwargs.get("index") or kwargs.get("attack"):
        return answer
    index, summon = int(kwargs["index"]), str(answer["summon"])
    skill = f"{summon}@{kwargs.get('skill')}#{int(answer.get('statSet') or kwargs.get('statSet') or 1)}"
    for key, value in answer.items():
        if key == "baseDPS":
            answer[key] = _read(value, index, summon, "Minion.TotalDPS")
        elif key[:1].isupper():
            answer[key] = _read(value, index, skill, key)
    return answer


def _read(value: Any, index: int, skill: str, field: str) -> Any:
    if value.__class__ not in (float, int) or not value or not math.isfinite(value) or field in UNFOLLOWED:
        return value
    out = _NEW(Traced, value)
    out.how, out.known, out.deep = ("read", (index, skill, field), None), None, 0
    return out


def output(stats: dict) -> dict:
    """The build's own output fields (bridge.stats' answer), each traced to itself, in a new dict."""
    if not on() or not isinstance(stats, dict):
        return stats
    return {k: _read(v, *MAIN, k) for k, v in stats.items()}


def plain(stats: dict) -> dict:
    """`stats` with plain numbers: for the scoring, which asks a what-if's plain numbers the same questions, and faster."""
    return {k: float(v) if v.__class__ is Traced else v for k, v in stats.items()}


def followed(value: Any) -> dict | None:
    """What the engine needs to work `value` (an added DPS) out again: {"at": [[group, skill id, field, the reading], ...], "terms":
    [[share of `value`, [[which reading (from 1), power], ...]], ...]}; what the shares leave of 1 follows nothing. (The reading:
    so a resolve that moved a skill sends its line again, even at the same DPS.) Group 0 is the build's own output. None when nothing
    is followed."""
    if not on() or not isinstance(value, Traced) or value <= 0:
        return None
    whole = float(value)
    held: list[tuple[tuple, float]] = []
    for product, part in terms_of(value).items():
        if product and abs(part) >= SMALL * whole:
            held.append((product, part / whole))
    if not held:
        return None
    held.sort(key=lambda x: (-abs(x[1]), x[0]))
    names = sorted({key for product, _ in held for key, _ in product})
    where = {key: i for i, key in enumerate(names)}
    most = MOST_POWER if FAR else math.inf
    return {"at": [list(key) for key in names], **({"far": FAR} if FAR and any(abs(p) > 1 + 1e-6 for x, _ in held for _, p in x) else {}),
            "terms": [[_short(share), [[where[key] + 1, _short(min(max(power, -most), most))] for key, power in product]]
                      for product, share in held]}


def groups(mods: Any) -> frozenset[int]:
    """The skill groups whose readings one of these added sources follows: a what-if on their gems reads that damage."""
    return frozenset(int(at[0]) for m in mods or () if m.get("kind") == "Derived"
                     for at in ((m.get("args") or {}).get("own") or {}).get("at") or () if at[0])


def _short(value: float) -> float:
    return float(f"{value:.5g}")

