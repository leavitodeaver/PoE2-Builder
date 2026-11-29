"""MECHC73: Uhtred's Rite makes a Life flask a damage flask (AUDIT43 A43-1); Melting Maelstrom's pulses reach 3 metres
(A43-10)."""
from builder.search import flasks, models

LIFE = {"kind": "Flask"}
MAELSTROM = ("Every 3 seconds during Effect, deal 100% of Mana spent in those seconds as Chaos Damage to Enemies within "
             "3 metres")


def group(index, gems, enabled=True, full=False):
    return {"index": index, "enabled": enabled, "fullDPS": full,
            "gems": [{"name": n, "support": s, "enabled": True} for n, s in gems]}


def test_uhtreds_rite_on_the_main_skill_makes_a_life_flask_a_damage_flask():
    groups = [group(1, [("Ice Strike", False), ("Uhtred's Rite", True)]),
              group(2, [("Frost Wall", False), ("Uhtred's Rite", True)], enabled=False)]
    texts = flasks.support_flask_texts(groups, 1)
    assert texts == ["Uhtred's Rite: Supported Skills deal 20% more damage during effect of any Life Flask"]
    slots = {"Flask 1": ("Ultimate Life Flask", "Ultimate Life Flask", LIFE),
             "Flask 2": ("Ultimate Mana Flask", "Ultimate Mana Flask", LIFE)}
    out = flasks.damage_flasks(slots, texts, main_types={"Attack", "Melee"})
    assert [row["slot"] for row in out] == ["Flask 1"]  # (Life only: the Mana flask stays free)


def test_uhtreds_rite_elsewhere_counts_only_in_a_full_dps_group():
    side = [group(1, [("Spark", False)]), group(2, [("Frost Wall", False), ("Uhtred's Rite", True)])]
    assert flasks.support_flask_texts(side, 1) == []
    side[1]["fullDPS"] = True
    assert len(flasks.support_flask_texts(side, 1)) == 1
