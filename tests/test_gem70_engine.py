"""GEM70: real-PoB checks of GEM70's readers (gems-gem70.yaml): the support stats they read by id reach the bridge."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest


@pytest.fixture(scope="module")
def build():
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
    payload = make_payload(BuildRequest(main_skill="Frost Wall", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Frost Wall"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    yield search.build
    if enabled:
        faulthandler.enable()


def test_lamb_supported_reads_sacrificial_lamb_two_by_its_stats(build):
    from builder.search.assumptions import lamb_supported

    added = build.call("setGroup", gems=[{"name": "Skeletal Warrior"}, {"name": "Sacrificial Lamb II"}]  # (the gem; its skill is "Skeletal Warrior Minion": GEM72))
    other = build.call("setGroup", gems=[{"name": "Skeletal Sniper"}, {"name": "Sacrificial Lamb I"}])
    try:
        found = lamb_supported(build)
        print(found)
        assert found.get("Skeletal Warrior Minion") is True
        assert found.get("Skeletal Sniper Minion") is False
    finally:
        for got in (other, added):
            build.call("removeGroup", index=got["group"]["index"])


def test_crystal_impale_sources_reads_crystalline_shards_and_the_explosion_hit(build):
    from builder.search.assumptions import crystal_impale_sources
    from builder.search import models

    group = build.call("setGroup", gems=[{"name": "Frost Wall"}, {"name": "Crystalline Shards"}], main=True,
                       fullDPS=True)
    got = crystal_impale_sources(build)
    print(got)
    assert len(got) == 1
    name, uses, row = got[0]
    assert "Frost Wall" in name and uses > 0 and row["AverageHit"] > 0 and row["LedgerImpaleChance"] == 100.0
    assert models.impale_parts(row)["magnitude"] > 0
    build.call("setGroup", index=group["group"]["index"], gems=[{"name": "Frost Wall"}], main=True)
    assert crystal_impale_sources(build) == []
