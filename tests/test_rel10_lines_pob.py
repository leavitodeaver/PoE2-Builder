"""(REL10, patch 1.0.1) On real PoB: the reworded / new passive lines are read whole. Entwined Realities at any radius word
(bridge.lua's REL10 hook; "Medium" stays PoB's own reading) and Potent Incantation's Low Mana line (its ledger rewrite)."""

import faulthandler

import pytest

from builder.ledger import item_lines, translate

ENTWINED = ("Non-Keystone Passive Skills in {} Radius of allocated Keystone Passive Skills can be allocated without being "
            "connected to your tree")
LOW_MANA = "25% increased Mana Cost Efficiency of Spells while you are on Low Mana"


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_entwined_realities_any_radius_and_the_low_mana_line(engine):
    stand_in = item_lines(translate(LOW_MANA)[1])
    lines = [ENTWINED.format(w) for w in ("Medium", "Very Large", "Colossal")] + stand_in
    medium, very_large, unknown, mana = engine.call("parseLines", lines=lines)["results"]
    assert [m["name"] for m in medium["parsed"]] == [m["name"] for m in very_large["parsed"]] == ["AllocateFromNodeRadius"]
    assert medium["supported"] and very_large["supported"] and not unknown["supported"]
    [mod] = mana["parsed"]
    assert mana["supported"] and (mod["name"], mod["type"], mod["value"]) == ("ManaCostEfficiency", "INC", 25)
    assert mod["tags"] == ["Condition:LowMana"] and mod["flags"]  # (Spells only)
