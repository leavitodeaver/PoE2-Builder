"""(MECHD34; the manager 10 Dec 14:29) real PoB: against the Pinnacle preset every build is scored on, an Exposure box
lowers the boss's resistance by HALF the default (20 under 0.5, 30 under 1.0 with POBA2D's setter): KeywordPopups
Exposure "50% less Exposure effect on Unique monsters"; PoB's ExposureEffectOnSelf MORE -50 (ConfigOptions 2062)."""
import pytest

from builder.search import conditions
from tests.test_gem41 import engine  # noqa: F401

AMULET = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                    "100% chance to inflict Lightning Exposure on Hit"])


def test_the_boss_takes_half_the_default_exposure(engine):  # noqa: F811
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark"))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Amulet", raw=AMULET, fields=[])
    build.set_config({"conditionEnemyLightningExposure": False})
    before = build.call("enemyResists")
    build.set_config({"conditionEnemyLightningExposure": True})
    after = build.call("enemyResists")
    drop = before["Lightning"] - after["Lightning"]
    print("PROBE rules", conditions.exposure_default(), "| before", before, "| after", after, "| drop", drop)
    assert drop == pytest.approx(conditions.exposure_default() * conditions.BOSS_EXPOSURE_EFFECT)
