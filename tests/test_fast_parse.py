"""builder/fast_parse.py: a large source file parsed in pieces gives the code that Python's own way gives."""
import importlib.util
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

from builder import fast_parse

TEXT = '''"""The module's own words.

def not_a_function: only a line of a string
@nor_this
"""
from __future__ import annotations

import functools

NOTE = """
class NorThis:
""" + "é" * 3


def plain(a: int, *, b: "str" = f"{NOTE!r:>10}{1 + 1}") -> int:
    if __debug__:
        return a
    return len(b)


@functools.lru_cache(
    maxsize=None)
@functools.wraps(plain)
def wrapped(x):
    """
def inside: a string again
"""
    return lambda y: f"{x} {y:{x}} {{}}"


async def later():
    yield 1


class Thing:
    """Its words."""
    held: int = 3

    def __init__(self): super().__init__()


if NOTE:
    TABLE = {"a": (1, 2.5, -0.0), "b": [frozenset({1, 2}), ...]}
else:
    TABLE = None
'''


@pytest.mark.parametrize("piece", [1, 40, 300, 10_000])
@pytest.mark.parametrize("ends", ["\n", "\r\n"])
@pytest.mark.parametrize("optimize", [0, 2])
def test_the_code_is_the_same_wherever_it_is_cut(monkeypatch, piece, ends, optimize):
    monkeypatch.setattr(fast_parse, "LARGE", 1)
    monkeypatch.setattr(fast_parse, "PIECE", piece)
    data = TEXT.replace("\n", ends).encode("utf-8")
    ours = fast_parse.Loader("m", "m.py").source_to_code(data, "m.py", _optimize=optimize)
    assert ours == SourceFileLoader("m", "m.py").source_to_code(data, "m.py", _optimize=optimize)
    assert (len(fast_parse.pieces(TEXT)) > 3) == (piece < 300)


def test_a_real_file_of_this_package_too():
    path = Path(fast_parse.__file__).with_name("search") / "recovery.py"
    data = path.read_bytes()
    assert len(data) > fast_parse.LARGE
    assert fast_parse.Loader("r", str(path)).source_to_code(data, str(path)) == compile(data, str(path), "exec", dont_inherit=True)


def test_the_largest_file_goes_in_many_pieces():
    text = (Path(fast_parse.__file__).with_name("search") / "models.py").read_text(encoding="utf-8")
    trees = fast_parse.pieces(text)
    assert len(trees) > 50 and sum(len(tree.body) for tree in trees) > 5000


def test_an_error_is_told_as_python_tells_it(monkeypatch):
    monkeypatch.setattr(fast_parse, "LARGE", 1)
    monkeypatch.setattr(fast_parse, "PIECE", 1)
    data = (TEXT + "\n\ndef broken(:\n    pass\n").encode("utf-8")
    with pytest.raises(SyntaxError) as told:
        fast_parse.Loader("m", "m.py").source_to_code(data, "m.py")
    assert (told.value.filename, told.value.lineno) == ("m.py", TEXT.count("\n") + 3)


def test_the_package_reads_its_modules_with_it():
    for name in ("builder.search.models", "builder.search.quick_turn"):
        assert type(importlib.util.find_spec(name).loader) is fast_parse.Loader
    assert fast_parse.Finder.find_spec("builder.pob.pool") is None and fast_parse.Finder.find_spec("json") is None
    first = subprocess.run([sys.executable, "-c", "import sys, builder.search; print(sys.meta_path[0].__name__)"], capture_output=True,
                           text=True, cwd=Path(fast_parse.__file__).parents[1])
    assert first.stdout.strip() == "Finder", first.stderr
