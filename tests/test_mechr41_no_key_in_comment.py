"""MECHR41 (A67-459, TRAIN186A's fix request): MECHR34's comment swallowed MECHR20's '"_satiated_max": getattr(...)'
key on conditions.py's long stats line, so onslaught_uptime read 0 on every real pass while the hand-passed test was
green. Guard for the class: no COMMENT in the search modules may hold a live-looking dict entry '"_key": getattr(self.'
or '"_key": getattr(build' (a key written after a comment on the same line)."""
import io
import re
import tokenize
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "builder" / "search"
ENTRY = re.compile(r'"_[a-z0-9_]+"\s*:\s*getattr\((?:self\.build|build|self)\b')


@pytest.mark.parametrize("name", ["conditions.py", "assumptions.py", "models.py", "mechr1.py"])
def test_no_dict_entry_hidden_in_a_comment(name):
    src = (ROOT / name).read_text(encoding="utf-8")
    hidden = [(tok.start[0], tok.string[:160]) for tok in tokenize.generate_tokens(io.StringIO(src).readline)
              if tok.type == tokenize.COMMENT and ENTRY.search(tok.string)]
    assert hidden == []


def test_satiated_max_reaches_the_stats():
    src = (ROOT / "conditions.py").read_text(encoding="utf-8")
    live = [tok for tok in tokenize.generate_tokens(io.StringIO(src).readline)
            if tok.type == tokenize.STRING and tok.string == '"_satiated_max"']
    assert live, "the _satiated_max key must be code, not comment text"
