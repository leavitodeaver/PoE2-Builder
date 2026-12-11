"""TREAD3 (part C of the 1.0 tree lines PoB can't read): the ledger's translations of the 1_0 tree's lines (pure).
Real PoB with tree 1_0: scratch/tread_c/work/probe_c.py (every replacement parses; the modifiers appear on the nodes)."""

import pytest

from builder import ledger

CASES = [
    ("Add 8% of maximum Energy Shield to your Stun Threshold", "tread3-es-to-stun-threshold",
     ["Gain 8% of maximum Energy Shield as additional Stun Threshold"]),
    ("Add 12% of maximum Energy Shield to your Ailment Threshold", "tread3-es-to-ailment-threshold",
     ["Gain 12% of maximum Energy Shield as additional Ailment Threshold"]),
    ("Add 50% of maximum Energy Shield to your Freeze Threshold", "tread3-es-to-freeze-threshold",
     ["Gain 50% of maximum Energy Shield as additional Freeze Threshold"]),
    ("Opening Blows have 30% increased Critical Damage Bonus", "tread3-opening-blows-crit-damage",
     ["30% increased Critical Damage Bonus against Enemies on Full Life"]),
    ("40% increased Melee Damage with Hits on targets within 2 metres", "tread3-melee-damage-close-range",
     ["40% increased Melee Damage with Hits at Close Range"]),
    ("3% increased Attack Speed per Enemy within 2 metres", "tread3-attack-speed-per-enemy-close",
     ["3% increased Attack Speed per Enemy in Close Range"]),
    ("20% Surpassing chance for Mace Slam Skills you use yourself to cause an Aftershock",
     "tread3-aftershock-mace-surpassing", ["Slam Skills have 20% more DPS while wielding a Mace"]),
    ("5% Surpassing chance for Slam Skills to cause an Aftershock", "tread3-aftershock-any-surpassing",
     ["Slam Skills have 5% more DPS"]),
    ("Hazards have 15% Surpassing Chance to Rearm", "tread3-hazard-rearm-surpassing",
     ["Hazards have 15% chance to Rearm after they are triggered"]),
    ("Enemies Pinned by you cannot deal Critical Hits", "tread3-pinned-cannot-crit",
     ["Pinned Enemies cannot deal Critical Hits"]),
    ("10% increased Reservation Efficiency of non-Minion Skills", "tread3-non-minion-reservation",
     ["Non-Minion Skills have 10% increased Reservation Efficiency"]),
    ("50% reduced duration of Chill inflicted on you while you have a Totem", "tread3-totem-chill-duration",
     ["50% reduced Chill Duration on you while you have a Totem"]),
    ("+1% to Maximum Elemental Resistances while you have a Totem", "tread3-totem-max-elemental-res",
     ["+1% to all Maximum Elemental Resistances while you have a Totem"]),
    ("Gain 25% of Cold Damage as Extra Fire Damage against Frozen targets", "tread3-cold-as-fire-vs-frozen",
     ["Gain 25% of Cold Damage as Extra Fire Damage against Frozen Enemies"]),
    ("Storm and Plant Spells:", "tread3-storm-plant-header", []),
    ("• deal 50% more damage", "tread3-storm-plant-damage",
     ["Storm and Plant Spells: deal 50% more damage cost 0% less have 0% less duration"]),
    ("• cost 50% less", "tread3-storm-plant-cost",
     ["Storm and Plant Spells: deal 0% more damage cost 50% less have 0% less duration"]),
    ("• have 75% less duration", "tread3-storm-plant-duration",
     ["Storm and Plant Spells: deal 0% more damage cost 0% less have 75% less duration"]),
    ("• Red: Ignite", "tread3-support-colour-immunity-red",
     ["Immunity to Ignite if a majority of your socketed support gems are Red"]),
    ("• Green: Shock", "tread3-support-colour-immunity-green",
     ["Immunity to Shock if a majority of your socketed support gems are Green"]),
    ("• Blue: Chill", "tread3-support-colour-immunity-blue",
     ["Immunity to Chill if a majority of your socketed support gems are Blue"]),
    ("Sword Skills have 3% increased Area of Effect per Enemy killed Recently, up to a maximum of 30%",
     "tread3-sword-aoe-per-kill", ["3% increased Area of Effect with Swords per Enemy killed Recently, up to 30%"]),
]


@pytest.mark.parametrize("line,entry_id,expected", CASES)
def test_tread3_translation(line, entry_id, expected):
    found = ledger.translate(line)
    assert found is not None, line
    entry, lines = found
    assert entry.id == entry_id
    assert lines == expected


def test_tread3_ids_unique_and_tagged():
    """Every TREAD3 entry is unique and labels its 1.0 preview source."""
    mine = [e for e in ledger.entries() if e.id.startswith("tread3-")]
    assert len({e.id for e in mine}) == len(mine)
    assert all("1.0 PREVIEW (GGG 73854d1)" in e.notes for e in mine)
