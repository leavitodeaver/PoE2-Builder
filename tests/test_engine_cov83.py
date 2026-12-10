"""COV83 (10 Dec 2026) through a real PoB engine. Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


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


def test_rhoa_mount_penalty_reaches_the_action_move_read(engine):
    """(COV82/COV83, R104-26) PoB's levelStats give Rhoa Mount's -100 (models.rhoa_penalty), so a Bow main skill's
    action-move penalty read by Volt / Momentum is cancelled mounted; without the gem: 0, unchanged."""
    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    assert models.rhoa_penalty(build) == 0.0
    build.set_group(label="COV83 Rhoa", gems=[{"name": "Rhoa Mount", "level": 20, "quality": 0}])
    penalty = models.rhoa_penalty(build)
    weapon = getattr((getattr(build, "equipped", None) or {}).get("Weapon 1"), "type", None)
    print("PROBE rhoa penalty", penalty, "weapon", weapon, flush=True)
    assert weapon == "Bow" and models.rhoa_rideable(build)  # (Lightning Arrow's skeleton wields a Bow)
    assert penalty == pytest.approx(-100.0)
    got, row = models.rhoa_action_move(-70.0, {"Attack", "Bow", "Projectile"}, penalty)
    assert got == 0.0 and row is not None
