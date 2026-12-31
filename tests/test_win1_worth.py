"""(WIN1) What each line of a bought rare is worth to the build, measured at the finish for the price check (Gear.line_worths)."""
from __future__ import annotations

import faulthandler
import random

import pytest

from builder import clock
from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, ItemOption, make_payload
from builder.search.gear import without_line

RING = """Rarity: Rare
Rare Ring
Sapphire Ring
Item Level: 82
Implicits: 1
+25% to Cold Resistance
+90 to maximum Life
30% increased Light Radius
{tags:cold}+35% to Cold Resistance"""


def test_a_line_is_taken_out_word_for_word():
    assert without_line(RING, "+90 to maximum Life") == RING.replace("+90 to maximum Life\n", "")
    assert without_line(RING, "+35% to Cold Resistance") == RING.rsplit("\n", 1)[0]
    assert without_line(RING, "+9 to maximum Life") is None


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_lines_that_matter_are_worth_something_and_the_others_nothing(engine):
    from builder.search.gear import Gear, SlotSpec
    from builder.search.objective import Objective
    from builder.search.state import Build

    ctx = Context(make_payload(BuildRequest(main_skill="Spark", floors={"life": 5000})))
    engine.call("newBuild")
    build = Build(engine, ctx, Objective(ctx))
    gear = Gear(build, SlotSpec("Wand"), None, random.Random(0))
    lines = ("+90 to maximum Life", "30% increased Light Radius", "+35% to Cold Resistance")
    ring = ItemOption(name="Rare Ring", base="Sapphire Ring", type="Ring", sub_type=None, raw=RING, unique=False, price=1.0,
                      confidence="estimate", level=1, affixes=lines)
    gear.put("Ring 1", ring)
    before = build.score
    worth = gear.line_worths(clock.now() + 60)
    assert set(worth["Ring 1"]) == set(lines)
    assert worth["Ring 1"]["+90 to maximum Life"] > 0 and worth["Ring 1"]["30% increased Light Radius"] == 0
    assert build.score == before and gear.line_worths(clock.now() - 1) == {}  # (only looked at; and out of time)
    ring_owned = ItemOption(**{**{f: getattr(ring, f) for f in ("name", "base", "type", "sub_type", "raw", "unique", "price", "level",
                                                                "affixes")}, "confidence": "owned"})
    gear.put("Ring 1", ring_owned)
    assert gear.line_worths(clock.now() + 60) == {}  # (nothing to buy)
