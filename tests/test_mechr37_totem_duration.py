"""MECHR37 row 1 (RESEARCH127 E3: every 1.0 player totem has an 8-12 s Totem Duration): a totem's own granted skill
(Shockwave Totem's Shockwave Slam, a Ballista's projectile, an Effigy's) carries no base_totem_duration, so PoB's
TotemDuration for its useRates row read 0 and the totem was taken as never re-placed. The bridge now gives that row its
summoner's Totem Duration (totemDurationFrom); inner.row_named finds such a row under the summoner's name."""
import pytest

from builder.search import conditions as c
from builder.search import inner

# (real PoB POE2T32802: Shockwave Totem L20 Q20, 12 s + 0.2 s a quality point; the Slam row now carries it)
SLAM = {"index": 1, "name": "Shockwave Slam", "speed": 0.432, "totemLife": 2490, "totemDuration": 16.005,
        "totemDurationFrom": "Shockwave Totem", "totemPlacementTime": 0.6928}


def test_slam_row_placed_once_per_its_summoners_duration():
    each, why, low = c.totem_placement_rate(SLAM)
    assert each == pytest.approx(1 / 16.005) and "Totem Duration" in why and not low


def test_slam_row_named_by_its_summoner():
    assert inner.row_named(SLAM, "Shockwave Totem") and inner.row_named(SLAM, "Shockwave Slam")
    assert not inner.row_named({**SLAM, "totemPlacementTime": 0}, "Shockwave Totem")  # (not a placed totem row)
    assert inner.row_named({"name": "Spark: Projectile"}, "Spark") and not inner.row_named({"name": "Sparkle"}, "Spark")


def test_slam_row_kept_up_side_totem():
    uses, how, seconds = inner.upkeep_use(SLAM)
    assert uses == pytest.approx(1 / 16.005) and seconds == pytest.approx(0.6928) and "16.00 s" in how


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


def test_real_shockwave_slam_row_has_its_totem_duration(engine):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Shockwave Totem"))
    skeleton = enumerate_skeletons(Context(payload), ["Shockwave Totem"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = next(g for g in build.groups() if g.get("main"))
    row = build.call("useRates", indices=[main["index"]])["rates"][0]
    assert row["totemLife"] > 0 and row["totemDurationFrom"] == "Shockwave Totem"
    assert row["totemDuration"] >= 12.0  # (the summoner's base 12 s, more with quality / Totem Duration mods)
    assert c.totem_placement_rate(row)[0] == pytest.approx(1 / row["totemDuration"])
