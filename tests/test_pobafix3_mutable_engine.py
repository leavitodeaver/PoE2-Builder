"""POBAFIX3 on real PoB (POBA4C ranks 788-791, RESEARCH105 R105-4): bridge.armourDefenseParts reads PoB's ArmourDefense
MAX apart (the largest "Defend with" line, the Mutable Star's part), and models.mutable_star_armour's mod gives
(1 + other) x (1 + star) where PoB kept the larger alone."""
from __future__ import annotations

import pytest

from tests.test_gem41 import engine  # noqa: F401

STAR = "Defend against Hits as though you had 1% more Armour per 1% current Energy Shield"
DEFEND = "Defend with 200% of Armour"


def _amulet(*lines: str) -> str:
    return "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0", *lines])


def test_the_mutable_star_multiplies_defend_with(engine, monkeypatch):
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark"))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_config({"multiplierCurrentEnergyShield": 80})
    build.call("equip", slot="Amulet", raw=_amulet(DEFEND, STAR), fields=[])
    parts = build.call("armourDefenseParts")
    before = models.number(build.call("stats", fields=["ArmourDefense"]).get("ArmourDefense"))
    print("MUTABLE STAR parts", parts, "PoB ArmourDefense", before)
    assert parts["found"] and parts["others"] == pytest.approx(100) and parts["star"] == pytest.approx(80)
    assert before == pytest.approx(1.0)  # PoB: the larger alone (200% of Armour)
    assert models.mutable_star_armour([DEFEND, STAR], parts)[0] == []  # (HOTMECH1: 1.0, PoB's MAX leads)
    monkeypatch.setenv("POE2_RULES", "0.5")  # (the 0.5 rules' multiplied reading, R105-4)
    mods, _ = models.mutable_star_armour([DEFEND, STAR], parts)
    monkeypatch.delenv("POE2_RULES")
    build.call("setAssumptions", mods=mods)
    after = models.number(build.call("stats", fields=["ArmourDefense"]).get("ArmourDefense"))
    print("MUTABLE STAR after", after)
    assert after == pytest.approx(2.0 * 1.8 - 1, rel=1e-3)
    again = build.call("armourDefenseParts")  # (our own mod left out of the parts)
    assert again["others"] == pytest.approx(100) and again["star"] == pytest.approx(80)


def test_equal_resist_parts_reads_your_resistance(engine):
    """(POBAFIX3, ranks 804 / 873) bridge.equalResistParts answers on a live build; under Doryani's flag (when PoB sets
    it: the boss in your Presence) its 'yours' is your own Lightning resistance."""
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark"))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Amulet", raw=_amulet("Enemies in your Presence have Lightning Resistance equal to yours"),
               fields=[])
    parts = build.call("equalResistParts")
    print("EQUAL RESIST parts", parts)
    assert parts["found"]
    if "Lightning" in (parts.get("elements") or {}):
        own = models.number(build.call("stats", fields=["LightningResist"]).get("LightningResist"))
        assert parts["elements"]["Lightning"]["yours"] == pytest.approx(own)
