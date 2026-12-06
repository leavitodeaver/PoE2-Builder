"""GEM75: real-PoB checks of the Ice Crystal reach and breaker-rate reading (AUDIT63 A63-16): Assumptions.crystal_breakers
reads each breaker group at its own rate, and crystal_explosion_count cuts the count by it and by the reach."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest


@pytest.fixture(scope="module")
def search():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    payload = make_payload(BuildRequest(main_skill="Firestorm", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Firestorm"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    yield search
    if enabled:
        faulthandler.enable()


def test_crystal_breakers_are_read_at_their_rates(search):
    from builder.search.assumptions import crystal_explosion_count

    build = search.build
    bolt = build.call("setGroup", gems=[{"name": "Glacial Bolt", "level": 19}])
    try:
        index = bolt["group"]["index"]
        spot = next(n for n, x in enumerate(next(g for g in build.groups() if g["index"] == index)["skills"], 1)
                    if x["name"] == "Glacial Bolt")
        palm = build.call("setGroup", gems=[{"name": "Gelid Palm"}])
        try:
            found = search.assumptions.crystal_breakers(index, "Glacial Bolt")
            print(found)
            assert any(name == "Gelid Palm" and segs == 4.0 and not whole for name, segs, _, whole in found)
            unrated, _ = crystal_explosion_count(build, "Glacial Bolt", index, spot)
            rated, how = crystal_explosion_count(build, "Glacial Bolt", index, spot, found)
            print(unrated, rated, how)
            assert 0 < rated <= unrated + 1e-9 and "Gelid Palm" in how and "uses/s" in how
        finally:
            build.call("removeGroup", index=palm["group"]["index"])
    finally:
        build.call("removeGroup", index=bolt["group"]["index"])
