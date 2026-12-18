"""(MECHR31, the per-hand class; real PoB) an Attack's per-hand-only fields reach the top-level stats() and its useRates
row (bridge pickStats' HAND_MEAN_FIELDS, useRates' AverageHit), equal to the main hand's own for a one-weapon Attack."""
import pytest


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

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


FIELDS = ["AverageHit", "PhysicalHitAverage", "PoisonChanceOnHit", "IgniteChanceOnHit"]


def test_attack_hand_fields_at_the_top(engine, monkeypatch):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_HAND_FIELDS", raising=False)
    payload = make_payload(BuildRequest(main_skill="Leap Slam"))
    skeleton = enumerate_skeletons(Context(payload), ["Leap Slam"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Ring 2", raw="Rarity: Rare\nTest Ring\nGold Ring\nItem Level: 80\n"
               "Adds 20 to 40 Fire damage to Attacks\n25% chance to Poison on Hit\n")
    build.refresh()
    flat = build.call("outputAll")
    assert flat.get("AverageHit") is None and flat.get("MainHand.AverageHit")  # (PoB: per hand only)
    got = build.call("stats", fields=FIELDS)
    for field in FIELDS:
        assert got.get(field) == pytest.approx(flat.get("MainHand." + field)), field
    assert got["PoisonChanceOnHit"] > 0
    main = next(g for g in build.groups() if g.get("main"))
    row = build.call("useRates", indices=[main["index"]])["rates"][0]
    assert row["AverageHit"] == pytest.approx(flat["MainHand.AverageHit"])
