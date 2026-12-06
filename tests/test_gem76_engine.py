"""GEM76: real-PoB checks of Gas Grenade's cloud fuse (the one rule): PoB's useRates gives the grenade's detonationTime
the model reads, and the cloud's share and Poisons fall by Assumptions.cloud_born's share."""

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
    payload = make_payload(BuildRequest(main_skill="Gas Grenade", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Gas Grenade"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    yield search
    if enabled:
        faulthandler.enable()


def test_gas_grenade_fuse_is_read_and_cuts_the_cloud(search):
    from builder.search import models
    from builder.search.assumptions import number

    build = search.build
    group = next(g for g in build.groups() if any(x.get("name") == "Gas Grenade" for x in g.get("gems") or []))
    rate = (build.call("useRates", indices=[group["index"]])["rates"] or [{}])[0]
    print(rate)
    fuse = number(rate.get("detonationTime"))
    assert fuse == pytest.approx(models.GAS_GRENADE_FUSE, rel=0.35)  # (the build's fuse lines may move it a little)
    born, how = search.assumptions.cloud_born(group["index"], "Gas Grenade", fuse)
    print(born, how)
    assert 0 < born < 1 and "born" in how
    kw = dict(cloud=(6, 6.0), every_use=("Impact",), burning=True, skill="Gas Grenade", base_seconds=6.0)
    share0, how0, poisons0 = search.assumptions.gas_arrow_share(group["index"], "Explosion", **kw)
    share1, how1, poisons1 = search.assumptions.gas_arrow_share(group["index"], "Explosion", fuse=fuse, **kw)
    print(share0, poisons0, share1, poisons1, how1)
    assert poisons1 == pytest.approx(poisons0 * born, rel=1e-6) and share1 == pytest.approx(share0 * born, rel=1e-6)
