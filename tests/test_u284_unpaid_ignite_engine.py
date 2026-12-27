"""MISSING13, U284 on real Path of Building (E7's find, V1-UNPAID-IGNITE): a Boneshatter whose Mana pays for part of its uses. Its
Ignite was as large as the one of the same build with every use paid; now it is renewed by the paid uses."""
from __future__ import annotations

import pytest

from builder.search import assumptions as a
from builder.search import models

RING = """Rarity: Rare
U284 Test
Gold Ring
Adds 60 to 100 Fire damage to Attacks
600% increased Flammability Magnitude
{cost}
"""


@pytest.fixture(scope="module")
def engine():
    pytest.importorskip("builder.pob.engine")
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    yield PobEngine()


def settled(engine, cost: str) -> tuple[float, float, float]:
    """(the share of its uses the build pays, Ignite DPS, uses a second) of a Boneshatter build with RING."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.build.call("addItem", raw=RING.format(cost=cost))
    search.settle_still()
    search.settle_still()
    got = search.build.call("stats", fields=["IgniteDPS", "Speed", "TotalDPS"])
    marks = [m for m in search.assumptions.mods if m.get("tag") == f"{models.STRONG_ENTRY}:Ignite"]
    share = a.charged_use_cut(search.build)
    print(f"U284 {cost!r}: paid {share:.3f}, Ignite {got['IgniteDPS']:.3f}, Speed {got['Speed']:.3f}, hits "
          f"{got['TotalDPS']:.1f}, strongest-Ignite line {[round(m['value'], 2) for m in marks]}")
    return share, models.number(got["IgniteDPS"]), models.number(got["Speed"])


def test_an_ignite_is_renewed_by_the_uses_that_are_paid(engine, monkeypatch):
    free, ignite_free, speed = settled(engine, "100% reduced Mana Cost of Skills")
    assert free == 1.0 and ignite_free > 0 and speed > 0
    dear = "100% increased Mana Cost of Skills"
    share, ignite, _ = settled(engine, dear)
    assert 0.02 < share < 0.7  # (Mana pays part of the uses)
    monkeypatch.setattr(a, "AILMENT_PAID_USES", False)
    share_old, ignite_old, _ = settled(engine, dear)
    assert share_old == pytest.approx(share, rel=0.02)
    # Fewer uses renew it at most by their share (less: rarer hits also leave less Flammability standing); before, 1 / the share
    # too much (POE2T39424 at ten times the cost: 1.208 with every use paid, 0.020 with 5.7% of them, 0.352 before)
    assert 0 < ignite <= 1.05 * ignite_free * share
    assert ignite_old == pytest.approx(ignite / share, rel=0.15)
