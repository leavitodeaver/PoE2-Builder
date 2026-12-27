"""GEM28: Empowered Sparks I and II through a real engine. (E0: 1.0.0 lines 1236 / 1237 renamed them Charged Sparks and
Polar Sparks, and the live 1.0.1 data holds both with skills of their own, both named "Spark": Polar Sparks is a Cold Spark
of its own damage and Critical Hit chance, with Charged Sparks' projectile count. 0.5's II, which the bridge added because PoB had
none, was I's Spark with two more projectiles.) Boots one real PoB engine for the module and needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def setup():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    engine = PobEngine()
    payload = make_payload(BuildRequest(main_skill="Spark"))
    ctx = Context(payload)
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    yield ctx, search.build
    if enabled:
        faulthandler.enable()


def spark_row(build, support: str) -> dict:
    """The triggered Spark's first stat set (setRates) in a side group of Siphoning Strike + `support`."""
    index = build.set_group(gems=[{"name": "Siphoning Strike", "level": 20, "quality": 0}, {"name": support}])["index"]
    try:
        group = next(g for g in build.groups() if g["index"] == index)
        names = [s["name"] for s in group.get("skills") or []]
        assert "Spark" in names, names
        position = names.index("Spark") + 1
        return (build.call("setRates", index=index, active=position)["sets"] or [{}])[0]
    finally:
        build.remove_group(index)


def test_polar_sparks_is_offered_with_a_spark_of_its_own(setup):
    ctx, build = setup
    gem = ctx.gems.get("Polar Sparks")
    assert gem is not None and gem["support"] and gem["tier"] == 4 and not gem.get("fromItem")
    assert "Empowered Sparks II" not in ctx.gems  # (the renamed gem isn't offered a second time)
    one, two = spark_row(build, "Charged Sparks"), spark_row(build, "Polar Sparks")
    print("PROBE sparks", {k: (one.get(k), two.get(k)) for k in ("ProjectileCount", "AverageDamage", "CritChance")})
    assert one.get("ProjectileCount") and two.get("ProjectileCount") == pytest.approx(one["ProjectileCount"])
    # (the two hits' own bases: 8-144 Lightning at 9% crit, 61-91 Cold at 12%)
    assert one.get("AverageDamage", 0) > 0 and two.get("AverageDamage", 0) > 0
    assert two.get("AverageDamage") != pytest.approx(one.get("AverageDamage"))
