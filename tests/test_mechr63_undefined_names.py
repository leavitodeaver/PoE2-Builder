"""MECHR63 row 3: a name a function uses must exist. MECHR61 read `build` in assumptions.siphoning_model, which has no such
name, so every build with Mark of Siphoning in a Mark's group ended in a NameError, and only a real-PoB test (POE2T36950)
saw it. This reads every module's compiled code (Python's own cached copy where it is current): no PoB, nothing is run."""

from __future__ import annotations

import ast
import builtins
import opcode
import re
from collections import Counter
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import CodeType

import pytest

ROOT = Path(__file__).resolve().parents[1] / "builder"
GIVEN = set(dir(builtins)) | {"__file__", "__path__", "__annotations__", "__conditional_annotations__", "__name__"}
LOAD, STORES, MORE = opcode.opmap["LOAD_GLOBAL"], {opcode.opmap["STORE_NAME"], opcode.opmap["STORE_GLOBAL"]}, opcode.opmap["EXTENDED_ARG"]


def undefined(module: CodeType) -> list[tuple[str, int, str]]:
    """(function, its line, the name) for each global name a function reads that the module never binds."""
    known, reads, codes = set(GIVEN), [], [module]
    while codes:
        code = codes.pop()
        codes += [c for c in code.co_consts if isinstance(c, CodeType)]
        names, raw, high = code.co_names, code.co_code, 0
        for op, arg in zip(raw[::2], raw[1::2]):
            arg |= high
            high = arg << 8 if op == MORE else 0
            if op == LOAD:  # (its low bit is a flag, not part of the name's index)
                reads.append((code.co_name, code.co_firstlineno, names[arg >> 1]))
            elif op in STORES:  # (a class body's own names count as known too: a missed find, never a false one)
                known.add(names[arg])
    return sorted({r for r in reads if r[2] not in known})


def test_the_reader_sees_a_missing_name():
    source = "import os\nX = 1\ndef f(a):\n    global Y\n    Y = 2\n    return [os, X, Y, a, len(a), build]\n"
    assert undefined(compile(source, "x.py", "exec")) == [("f", 3, "build")]


def test_every_name_a_function_reads_exists():
    found, read = {}, 0
    for path in sorted(ROOT.rglob("*.py")):
        name = ".".join(("builder", *path.relative_to(ROOT).with_suffix("").parts))
        code = SourceFileLoader(name, str(path)).get_code(name)
        read += 1
        if bad := undefined(code):
            found[name] = bad
    assert not found and read > 100


# (FIX6) U516 named its switch models.BEAR_ROAR, 14,000 lines below the BEAR_ROAR that is the skill's name: the later one wins, and a
# bear's "Ferocious Roar before it" was gone. These older doubles say the same thing twice (read 1 Jan 2027: METEOR_RADIUS 1.6 and
# 1.5 m is a fallback where Path of Building's number isn't read, SWARM_ATTACK_MORE_1_0's second line is its correction).
SAID_TWICE = {
    "boss_hits": {"DAMAGING_AILMENTS"}, "recovery": {"RECENTLY_S"},
    "models": {"BOSS_POWER", "ARCHON_RECOVERY", "CROSS_SLASH", "RAGE_MAXIMUM", "DECOMPOSE", "REPULSION", "REPULSION_BLOCK", "RECENTLY",
               "ARMOUR_RATIO", "RECENTLY_SECONDS", "SWARM_ATTACK_MORE_1_0", "HERALD_OF_BLOOD", "TOXIC_SPREAD", "DECAYING_HEX",
               "AGGRAVATE_OLDER", "AGGRAVATE_EMPOWERED", "METEOR_RADIUS"}}
CONSTANTS = re.compile(r"^([A-Z][A-Z0-9_]+(?:, [A-Z][A-Z0-9_]+)*)(?:: [^=\n]+)? = (.*)$", re.M)


def twice(text: str, known: frozenset | set = frozenset()) -> set[str]:
    """The constants that a module sets more than once at its top level (`known` and one that grows from its own value aside)."""
    sets = Counter(name for names, value in CONSTANTS.findall(text) for name in names.split(", ")
                   if not re.search(rf"\b{name}\b", value))
    found = {name for name, count in sets.items() if count > 1} - known
    if not found:
        return found
    real = Counter(x.id for node in ast.parse(text).body if isinstance(node, (ast.Assign, ast.AnnAssign))  # (not words inside a text)
                   for x in ast.walk(node) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store))
    return {name for name in found if real[name] > 1}


def test_no_constant_is_set_a_second_time():
    assert twice('ROAR = "a"\nAA, ROAR = 1, 2\nBB = 1\nBB = (*BB, 2)\nif BB:\n    AA = 2\nT = """\nAA = 3\n"""\n') == {"ROAR"}
    found = {path.stem: bad for path in sorted(ROOT.rglob("*.py"))
             if (bad := twice(path.read_text(encoding="utf-8"), SAID_TWICE.get(path.stem, set())))}
    assert found == {}
