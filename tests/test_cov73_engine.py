"""COV73: real-PoB check of the item-form Full Life reader's hook (assumptions.full_life_cannot_evade)."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest

LINE = "Enemies which are on Full Life cannot Evade your Hits"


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


def test_the_item_form_reads_pobs_main_skill_hit_chance_and_the_full_life_share(engine):
    from builder.search import assumptions
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    main = build.main_group()
    row = next(r for r in build.call("useRates", indices=[main["index"]])["rates"] if r.get("index") == main["index"])
    chance = row.get("HitChance") or 100.0  # (useRates copies PoB's HitChance per group: GEM71's correction)
    print("hit chance", chance, "stats:", build.call("stats", fields=["HitChance"]).get("HitChance"))
    assert 0 < chance <= 100
    build.enemy_full_life_up = (0.25, "test: shield 25%")
    mods, notes = assumptions.full_life_cannot_evade(build, "Boneshatter", [LINE])
    want = 100.0 * 0.25 * (100.0 / chance - 1.0)
    got = [m["value"] for m in mods if m.get("group") == main["index"]]
    got = got[0] if got else 0.0  # (one MORE a skill: the main group's first active skill is enough)
    assert got == pytest.approx(want, abs=1e-4)  # (raw_mod keeps 4 decimals: 7.4675 for 7.46753, POE2T12813)
    assert notes and notes[0]["entry"] == "items-full-life-enemies-cannot-evade"
    assert assumptions.full_life_cannot_evade(build, "Boneshatter", ["other line"]) == ([], [])
