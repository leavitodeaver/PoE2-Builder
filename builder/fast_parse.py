"""Python's own parser takes far more than twice as long for a file twice the size: builder/search/models.py (5.8 MB) took 87 s in
one piece and 2 s in 91 pieces (Python 3.14, 30 Dec 2026), and compiling it all then 1 s. Every process that found no compiled file
paid for it: the page's first start after an update, each new copy of the code, and 128 of the 600 s of a search whose five
engines all did it at once (POE2T39951, 39960). So a large source file of builder.search is parsed in pieces, each cut where a
new top-level statement begins, and compiled as one: the same code, the same line numbers. Whatever goes wrong here, Python's
own way follows."""
from __future__ import annotations

import ast
import re
import sys
from importlib.machinery import ModuleSpec, PathFinder, SourceFileLoader
from importlib.util import decode_source
from typing import Any

PACKAGE = "builder.search."
LARGE = 300_000  # characters from which a file is parsed in pieces (0.9 MB in one piece: 0.5 s)
PIECE = 60_000  # characters of a piece at least
START = re.compile(r"^(?:def|class|async def|@)", re.MULTILINE)


def pieces(text: str) -> list[ast.Module]:
    """The text's syntax trees, piece by piece, each with the whole file's line numbers. A cut may fall into a long string that holds
    such a line, or between a decorator and its function: that piece doesn't parse, and takes the next one in."""
    cuts = [0, *(m.start() for m in START.finditer(text) if m.start()), len(text)]
    out, line, at = [], 0, 0
    while at < len(cuts) - 1:
        to = at + 1
        while to < len(cuts) - 1 and cuts[to] - cuts[at] < PIECE:
            to += 1
        while True:
            try:
                tree = ast.parse(text[cuts[at]:cuts[to]])
                break
            except SyntaxError:
                if to == len(cuts) - 1:
                    raise
                to += 1
        out.append(ast.increment_lineno(tree, line) if line else tree)
        line += text.count("\n", cuts[at], cuts[to])
        at = to
    return out


def parse(text: str) -> ast.Module:
    """ast.parse(text), quickly for a large text."""
    if len(text) < LARGE:
        return ast.parse(text)
    return ast.Module(body=[node for tree in pieces(text) for node in tree.body], type_ignores=[])


class Loader(SourceFileLoader):
    def source_to_code(self, data: Any, path: Any, *, _optimize: int = -1) -> Any:
        try:
            text = decode_source(data)
            if len(text) >= LARGE:
                return compile(parse(text), path, "exec", dont_inherit=True, optimize=_optimize)
        except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
            pass  # (Python's own way, with its own error)
        return super().source_to_code(data, path, _optimize=_optimize)


class Finder:
    """The modules of PACKAGE as Python finds them, read by Loader."""

    @staticmethod
    def find_spec(name: str, path: Any = None, target: Any = None) -> ModuleSpec | None:
        if not name.startswith(PACKAGE):
            return None
        spec = PathFinder.find_spec(name, path, target)
        if spec is not None and type(spec.loader) is SourceFileLoader:
            spec.loader = Loader(spec.loader.name, spec.loader.path)
        return spec


def install() -> None:
    if Finder not in sys.meta_path:
        sys.meta_path.insert(0, Finder)
