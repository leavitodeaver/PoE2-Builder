"""RECHECK1 on real PoB: every line of the 1.0 export rows items10 now offers (builder/data/mods_rows_10.json) parses in
PoB 0.5's ModParser at its top roll, as the stat it names (a line PoB drops would score 0: an undercount). Needs a real
engine (probe server / queue)."""
import faulthandler
import re

import pytest

from builder.data import GameData
from builder.search import items10


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _top(line: str) -> str:
    return re.sub(r"\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)", lambda m: m.group(2), line)


def test_every_offered_export_line_parses(engine):
    lines = sorted({_top(r[k]) for r in items10.export_rows_10() if any(r.get("weightVal") or ())
                    for k in r if k.isdigit()})
    assert len(lines) > 40
    res = engine.call("parseLines", lines=lines)["results"]
    bad = [r["line"] for r in res if not r["supported"]]
    assert not bad, bad
    by = {r["line"]: r["parsed"] for r in res}
    assert by["99% more Spell Damage"][0]["name"] == "Damage" and by["99% more Spell Damage"][0]["type"] == "MORE"
    assert by["Flasks gain 0.62 charges per Second"][0]["name"] == "FlaskChargesGenerated"
    assert by["66% increased Critical Hit Chance"][0]["name"] == "CritChance"
    assert by["+250 to maximum Life"][0]["name"] == "Life"
