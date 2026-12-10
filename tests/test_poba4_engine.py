"""POBA4 on real PoB (the manager's 10 Dec 00:00 order 3): the conditions round sets PoB's conditionLowLife /
conditionLowMana boxes from poba4's shares of the build (a Spark build spending Mana, a ring with Low Life / Low Mana
lines and "You count as on Low Life while at 35% of maximum Mana or below"), and the box moves PoB's numbers for those
lines. Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

RING = "\n".join(["Rarity: Rare", "Doom Loop", "Iron Ring", "--------",
                  "30% increased Cast Speed when on Low Life",
                  "40% increased Mana Cost Efficiency while on Low Mana",
                  "You count as on Low Life while at 35% of maximum Mana or below"])


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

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


def test_low_life_and_low_mana_boxes_from_the_build(engine):
    from builder.request.schema import BuildRequest
    from builder.search import poba4
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Ring 1", raw=RING, fields=[])
    found = search.conditions.evidence()
    stats = dict(search.conditions._share_stats)
    pools = stats.get(poba4.POOLS_KEY) or {}
    print("POOLS", {k: pools.get(k) for k in poba4.LOW_FIELDS})
    lines = [t for t in stats.get("_texts") or []] or [ln for ln in RING.split("\n")[4:]]
    mana_share, mana_how = poba4.low_mana_share(lines, stats)
    life_share, life_how = poba4.low_life_share(lines, stats)
    print("LOW MANA", found.get("conditionLowMana"), search.conditions.found_uptimes.get("conditionLowMana"), mana_how)
    print("LOW LIFE", found.get("conditionLowLife"), search.conditions.found_uptimes.get("conditionLowLife"), life_how)
    assert pools, "the round read the pools (a Low Life / Low Mana line of yours)"
    # the box follows the share: off below MIN_SHARE, on all fight at 1, part-time (an uptime) between
    for var, share in (("conditionLowMana", mana_share), ("conditionLowLife", life_share)):
        if share < poba4.MIN_SHARE:
            assert not (found.get(var) or (0,))[0]
        else:
            assert found[var][0] is True
            if share < 1.0 - 1e-9:
                assert search.conditions.found_uptimes[var] == pytest.approx(share, abs=1e-6)
    # Low Life from the Mana test (rank 950's reading): at least the Mana side's share
    assert life_share >= mana_share - 1e-9
    # the box moves PoB's number for the line (PoB's own parse of the ring, Condition:LowMana / LowLife)
    build.set_config({"conditionLowMana": False, "conditionLowLife": False})
    off = build.call("stats", fields=["ManaCost", "Speed"])
    build.set_config({"conditionLowMana": True, "conditionLowLife": True})
    on = build.call("stats", fields=["ManaCost", "Speed"])
    print("OFF", off, "ON", on)
    assert on["ManaCost"] < off["ManaCost"] and on["Speed"] > off["Speed"]