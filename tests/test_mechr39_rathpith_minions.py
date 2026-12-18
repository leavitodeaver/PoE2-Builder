"""MECHR39 (ITEMS28's UNDER): Rathpith Globe's 1.0 Minion outcome, read at whole hundreds of YOUR maximum Life."""
import inspect

import pytest

from builder.search import assumptions, mechr1

LINES = ["Lose 4% of maximum Life per second", "Minions have 2% increased Critical Hit Chance per 100 of your maximum Life",
         "Minions deal 7% increased Damage per 100 of your maximum Life"]


def test_lines_at_whole_hundreds_of_your_life():
    mods, notes = mechr1.per_life_minion_mods(LINES, 2399.0)
    assert [(m["line"], m["scale"]) for m in mods] == [("Minions have 1% increased Critical Hit Chance", 46),
                                                       ("Minions deal 1% increased Damage", 161)]
    assert "23 hundreds" in notes[0]["value"]


def test_no_line_or_no_life():
    assert mechr1.per_life_minion_mods(["Minions deal 7% increased Damage"], 3000.0) == ([], [])
    mods, notes = mechr1.per_life_minion_mods(LINES, 99.0)
    assert mods == [] and notes  # (0 hundreds: said, nothing added)


def test_wired_beside_the_readied_lines():
    src = inspect.getsource(assumptions)
    assert "mechr1.per_life_minion_mods(line_texts" in src
