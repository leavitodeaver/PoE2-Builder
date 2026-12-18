"""MECHR20 on real PoB: 1.0's radius prefix JewelRadiusLargeSize ("Upgrades Radius to Large" + "25% reduced Effect of
Small Passive Skills in Radius", every Time-Lost jewel; also Ancient Potent Liquid Melancholy's outcome). PoB read only
"increased" (ModParser 7154): the reduced line half-parsed and was dropped (MECHR19's sweep, an OVERCOUNT). The bridge
parses it as the same handler negated, and its node wrapper applies the SUM of the node's small-passive effect values
(CalcSetup kept only the last one and scaled only above 0)."""
from __future__ import annotations

from tests.test_radius_jewels import engine, load_reference  # noqa: F401 (the module fixture)

REDUCED = "25% reduced Effect of Small Passive Skills in Radius"
HEAD = ["Rarity: Rare", "Probe Jewel", "Time-Lost Ruby", "Item Level: 80", "Implicits: 0", "Upgrades Radius to Large",
        "Small Passive Skills in Radius also grant +40 to maximum Life"]


def test_reduced_line_parses_to_a_jewel_func(engine):  # noqa: F811
    res = engine.call("parseLines", lines=[REDUCED])["results"][0]
    assert res["supported"]
    (mod,) = res["parsed"]
    assert mod["name"] == "JewelFunc"


def test_reduced_effect_takes_off_what_the_increased_mirror_adds(engine):  # noqa: F811
    sockets = load_reference(engine)
    assert 61419 in sockets  # (2b75b's socket with Life-scaled Small Passives in its radius: POE2T31431 1762 / 1825)
    slot = "Jewel 61419"

    def life(*extra: str) -> float:
        engine.call("equip", slot=slot, raw="\n".join(HEAD + list(extra)), fields=[])
        return engine.call("stats", fields=["Life"])["Life"]

    try:
        plain = life()
        reduced = life(REDUCED)
        mirror = life("25% increased Effect of Small Passive Skills in Radius")
        net_minus_5 = life(REDUCED, "20% increased Effect of Small Passive Skills in Radius")
        net_plus_5 = life(REDUCED, "30% increased Effect of Small Passive Skills in Radius")
    finally:
        engine.call("equip", slot=slot, raw=None, fields=[])
    gain = mirror - plain
    assert gain > 0  # (the small passives in radius give Life: the test means something)
    assert reduced < plain
    assert abs((plain - reduced) - gain) <= max(2.0, 0.05 * gain)  # (linear, PoB's rounding)
    assert reduced < net_minus_5 < plain  # (+20 - 25 = -5: summed, not the last line alone)
    assert plain < net_plus_5 < mirror  # (-25 + 30 = +5: PoB's last-line rule would read +30, above the mirror)
