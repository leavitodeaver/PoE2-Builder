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


def test_iron_grip_and_iron_will_parse_as_the_game_says_once_corrected(engine):
    """(COV83; POBA4 ranks 550 / 851) PoB's own parse of the two keywords is swapped (Iron Grip: Spell, flags 2; Iron
    Will: Attack | Projectile, flags 1025); the ledger's two replacement lines each parse to the game's meaning."""
    from builder.ledger import wrong

    raw = {r["line"]: r for r in engine.call("parseLines", lines=["Iron Grip", "Iron Will"])["results"]}
    damage = lambda r: next(m for m in r["parsed"] if m["name"] == "Damage")  # noqa: E731
    assert damage(raw["Iron Grip"])["flags"] == 2 and damage(raw["Iron Will"])["flags"] == 1025  # (PoB's swap)
    for line, flags in (("Iron Grip", 1025), ("Iron Will", 2)):
        parts = wrong(line)[1].split("\n")
        got = engine.call("parseLines", lines=parts)["results"]
        print("PROBE", line, [(r["line"], r["supported"], r["parsed"]) for r in got], flush=True)
        assert all(r["supported"] for r in got)
        names = [m["name"] for r in got for m in r["parsed"]]
        assert "NoStrBonusToLife" in names
        dmg = next(m for r in got for m in r["parsed"] if m["name"] == "Damage")
        assert dmg["flags"] == flags and dmg["value"] == 1 and any("PerStat" in t for t in dmg["tags"])
