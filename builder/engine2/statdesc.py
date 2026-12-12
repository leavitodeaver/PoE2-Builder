"""The game's English stat descriptions (ENGINE1, 10 Dec 2026).

A .csd file (files/data/statdescriptions/) holds blocks like

    description
    	2 local_minimum_added_physical_damage local_maximum_added_physical_damage
    	1
    		# # "Adds {0} to {1} [Physical|Physical] Damage"
    	lang "German"
    	...

The first variant list of a block is English (every other one follows a `lang` line). Each variant has one condition
per stat (`#` any, `N` exact, `N|M` a range, `!N` not N), the text, and handlers that change a stat's value for display
(`negate 1`, `per_minute_to_per_second 1`, ...; the number is the stat's 1-based place in the block).

match(line, stats) finds the variant that renders `line` and returns the stat values behind its numbers (the handlers
inverted); render(values) gives the lines a set of stat values shows as. Only the handlers in HANDLERS are known: a
variant using another one is still matched by its text, but its values are marked unknown (Match.unknown).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

MARKUP = re.compile(r"\[([^\]|]*)(?:\|([^\]]*))?\]")
PLACEHOLDER = re.compile(r"\{(\d*)(?::([+-]?)d?)?\}")
NUM = r"[+-]?\d+(?:\.\d+)?"


def _div(n: float):
    return (lambda v: v / n), (lambda t: t * n)


# name -> (forward stat value -> shown value, inverse). A trailing _<N>dp (decimal places) is stripped before lookup.
HANDLERS = {
    "negate": ((lambda v: -v), (lambda t: -t)),
    "double": ((lambda v: 2 * v), (lambda t: t / 2)),
    "negate_and_double": ((lambda v: -2 * v), (lambda t: -t / 2)),
    "per_minute_to_per_second": _div(60),
    "milliseconds_to_seconds": _div(1000),
    "deciseconds_to_seconds": _div(10),
    "divide_by_two": _div(2),
    "divide_by_three": _div(3),
    "divide_by_four": _div(4),
    "divide_by_five": _div(5),
    "divide_by_ten": _div(10),
    "divide_by_fifteen": _div(15),
    "divide_by_twenty": _div(20),
    "divide_by_fifty": _div(50),
    "divide_by_one_hundred": _div(100),
    "divide_by_one_thousand": _div(1000),
    "divide_by_one_hundred_and_negate": ((lambda v: -v / 100), (lambda t: -t * 100)),
    "divide_by_twenty_then_double": ((lambda v: v / 10), (lambda t: t * 10)),
    "milliseconds_to_seconds_halved": _div(2000),
    "multiply_by_ten": ((lambda v: 10 * v), (lambda t: t / 10)),
    "one_hundred_divide_by_value": ((lambda v: 100 / v if v else 0.0), (lambda t: 100 / t if t else 0.0)),
    "times_twenty": ((lambda v: 20 * v), (lambda t: t / 20)),
    "times_one_point_five": ((lambda v: 1.5 * v), (lambda t: t / 1.5)),
    "multiply_by_four": ((lambda v: 4 * v), (lambda t: t / 4)),
    "add_one": ((lambda v: v + 1), (lambda t: t - 1)),
    "subtract_one": ((lambda v: v - 1), (lambda t: t + 1)),
    "plus_two_hundred": ((lambda v: v + 200), (lambda t: t - 200)),
}
DP = re.compile(r"_(\d+)dp(?:_if_required)?$|_$")
NO_ARG = {"canonical_line", "table_only", "markup"}
ONE_WORD_ARG = {"reminderstring", "canonical_stat"}


def handler_name(raw: str) -> str:
    return DP.sub("", raw)


@dataclass
class Variant:
    conds: list[tuple[float | None, float | None, bool]]  # per stat: (lo, hi, negated); (None, None, False) = any
    text: str  # English, markup stripped
    handlers: list[tuple[str, int]]  # (name as written, 0-based stat place)
    flags: list[str] = field(default_factory=list)

    def accepts(self, values: list[float]) -> bool:
        for (lo, hi, neg), v in zip(self.conds, values):
            inside = (lo is None or v >= lo) and (hi is None or v <= hi)
            if lo is None and hi is None:
                continue
            if inside == neg:
                return False
        return True


@dataclass
class Description:
    stats: tuple[str, ...]
    variants: list[Variant]
    file: str
    line_no: int


def _cond(tok: str) -> tuple[float | None, float | None, bool]:
    neg = tok.startswith("!")
    tok = tok.lstrip("!")
    if tok == "#":
        return (None, None, neg)
    if "|" in tok:
        a, b = tok.split("|", 1)
        return (None if a == "#" else float(a), None if b == "#" else float(b), neg)
    return (float(tok), float(tok), neg)


def strip_markup(text: str) -> str:
    return MARKUP.sub(lambda m: m.group(2) if m.group(2) is not None else m.group(1), text)


TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|(\S+)')


def _variant(line: str, nstats: int) -> Variant:
    toks = [(m.group(1), m.group(2)) for m in TOKEN.finditer(line)]
    conds, i = [], 0
    while len(conds) < nstats and i < len(toks):
        conds.append(_cond(toks[i][1]))
        i += 1
    flags = []
    while i < len(toks) and toks[i][0] is None:  # e.g. table_only before the text
        flags.append(toks[i][1])
        i += 1
    text = strip_markup(toks[i][0] or "") if i < len(toks) else ""
    i += 1
    handlers = []
    while i < len(toks):
        word = toks[i][1] or ""
        nxt = toks[i + 1][1] if i + 1 < len(toks) else None
        if word in ONE_WORD_ARG:
            flags.append(word)
            i += 2
        elif nxt is not None and nxt.isdigit() and word not in NO_ARG:
            handlers.append((word, int(nxt) - 1))
            i += 2
        else:
            flags.append(word)
            i += 1
    return Variant(conds, text.replace("\\n", "\n"), handlers, flags)


def parse_csd(path: Path) -> list[Description]:
    """The English variants of every description block in one .csd file."""
    out: list[Description] = []
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    i, n = 0, len(lines)
    while i < n:
        if lines[i].strip() != "description" and not lines[i].startswith("description "):
            i += 1
            continue
        start = i
        head = lines[i + 1].split()
        k = int(head[0])
        stats = tuple(head[1:1 + k])
        count = int(lines[i + 2].strip())
        variants = [_variant(lines[i + 3 + j].strip(), k) for j in range(count)]
        out.append(Description(stats, variants, path.name, start + 1))
        i += 3 + count
    return out


@lru_cache(maxsize=4)
def load(stat_dir: str, files: tuple[str, ...] = ("stat_descriptions.csd",)) -> dict[str, list[Description]]:
    """stat id -> the description blocks naming it (first file first)."""
    index: dict[str, list[Description]] = {}
    for name in files:
        for desc in parse_csd(Path(stat_dir) / name):
            for stat in desc.stats:
                index.setdefault(stat, []).append(desc)
    return index


def _forward(variant: Variant, place: int, v: float) -> float:
    for name, at in variant.handlers:
        if at == place and handler_name(name) in HANDLERS:
            v = HANDLERS[handler_name(name)][0](v)
    return v


def _inverse(variant: Variant, place: int, t: float) -> float:
    for name, at in reversed(variant.handlers):
        if at == place and handler_name(name) in HANDLERS:
            t = HANDLERS[handler_name(name)][1](t)
    return t


def _decimals(variant: Variant, place: int) -> int | None:
    for name, at in variant.handlers:
        m = re.search(r"_(\d+)dp(?:_if_required)?$", name)
        if at == place and m:
            return int(m.group(1))
    return None


def unknown_handlers(variant: Variant) -> list[str]:
    return [name for name, _ in variant.handlers if handler_name(name) not in HANDLERS]


def fmt(v: float, sign: str = "", dp: int | None = None) -> str:
    if dp is not None:
        v = round(v, dp)
    if abs(v - round(v)) < 1e-9:
        s = str(int(round(v)))
    else:
        s = f"{v:.2f}".rstrip("0").rstrip(".")
    if sign == "+" and v >= 0:
        s = "+" + s
    return s


def _places(text: str) -> list[tuple[int, str]]:
    """(0-based stat place, sign) of each placeholder, in text order; `{}` takes the next place."""
    out, nxt = [], 0
    for m in PLACEHOLDER.finditer(text):
        place = int(m.group(1)) if m.group(1) else nxt
        nxt = place + 1
        out.append((place, m.group(2) or ""))
    return out


@lru_cache(maxsize=None)
def _pattern(text: str) -> re.Pattern:
    parts, last = [], 0
    for m in PLACEHOLDER.finditer(text):
        parts.append(re.escape(text[last:m.start()]))
        parts.append(f"({NUM})")
        last = m.end()
    parts.append(re.escape(text[last:]))
    return re.compile("^" + "".join(parts) + "$")


@dataclass
class Match:
    desc: Description
    variant: Variant
    values: dict[str, float]  # stat id -> value read from the line: its number, or the variant's exact condition
    shown: dict[str, float]  # stat id -> the number as shown
    unknown: list[str]  # handlers we can't invert
    pinned: list[str] = field(default_factory=list)  # stats with no number whose value the variant's condition fixes

    @property
    def variant_no(self) -> int:
        return next(i for i, v in enumerate(self.desc.variants) if v is self.variant)


def match(line: str, stats: list[str], index: dict[str, list[Description]],
          fallback: dict[str, float] | None = None) -> list[Match]:
    """Every (description, variant) among those naming one of `stats` that renders `line`, with the stat values read
    back. A stat the line shows no number for is read from the variant's condition when that fixes one value (e.g.
    "an additional Arrow": exactly 1); otherwise it takes `fallback`'s value (else 0) for checking the conditions and
    is left out of `values`."""
    seen, out = set(), []
    for stat in stats:
        for desc in index.get(stat, []):
            if id(desc) in seen:
                continue
            seen.add(id(desc))
            for variant in desc.variants:
                m = _pattern(variant.text).match(line)
                if not m:
                    continue
                places = _places(variant.text)
                values, shown, ok = {}, {}, True
                for (place, _sign), num in zip(places, m.groups()):
                    if place >= len(desc.stats):
                        ok = False
                        break
                    t = float(num)
                    sid = desc.stats[place]
                    if sid in shown and abs(shown[sid] - t) > 1e-9:
                        ok = False
                        break
                    shown[sid] = t
                    values[sid] = _inverse(variant, place, t)
                if not ok:
                    continue
                pinned = []
                for place, sid in enumerate(desc.stats):
                    lo, hi, neg = variant.conds[place] if place < len(variant.conds) else (None, None, False)
                    if sid not in values and lo is not None and lo == hi and not neg:
                        values[sid] = lo
                        pinned.append(sid)
                full = [values.get(s, (fallback or {}).get(s, 0.0)) for s in desc.stats]
                if not variant.accepts(full):
                    continue
                out.append(Match(desc, variant, values, shown, unknown_handlers(variant), pinned))
    return out


def render_desc(desc: Description, values: dict[str, float]) -> str | None:
    """The line one description block shows for `values` (missing stats are 0); None if no variant accepts them."""
    return render_variant(desc, values)[0]


def render_variant(desc: Description, values: dict[str, float]) -> tuple[str | None, int | None]:
    """(the line, the 0-based place of the variant that rendered it) for `values`; (None, None) if none does."""
    full = [values.get(s, 0.0) for s in desc.stats]
    if all(v == 0 for v in full):
        return None, None
    for number, variant in enumerate(desc.variants):
        if not variant.accepts(full):
            continue
        if unknown_handlers(variant):
            return None, None
        text = variant.text
        out, last = [], 0
        for (place, sign), m in zip(_places(text), PLACEHOLDER.finditer(text)):
            out.append(text[last:m.start()])
            v = _forward(variant, place, full[place])
            out.append(fmt(v, sign, _decimals(variant, place)))
            last = m.end()
        out.append(text[last:])
        return "".join(out), number
    return None, None


def isclose(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
