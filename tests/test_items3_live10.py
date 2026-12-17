"""ITEMS3 (the manager 11 Dec 17:53): the 1.0 uniques refreshed from THE USER's uniques page data
(scratch/manager/research/uniques-1-0.json, RESEARCH109 / 110, game build 27312575): CONFIRMED lines (live trade listings,
1.0 cards) replace the provisional poe2db / patch-note texts; GUESSED and "earlier version" lines never enter; the bases
0.5 lacks are the real 1.0 bases (data/pob-data-1_0/game-27327997, PBEXPORT's export). Pure: game data only, no PoB."""
import os
import re

import pytest

from builder.data import GameData, tool_uniques


def _uniques(rules: str, with_preview: bool = False) -> dict[str, dict]:
    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = rules
    try:
        data = GameData()
        if with_preview:
            from builder import preview

            data = preview.add_uniques(data)
        return {u["name"]: u for u in data.uniques}
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


@pytest.fixture(scope="module")
def ten():
    return _uniques("1.0")


@pytest.fixture(scope="module")
def five():
    return _uniques("0.5")


def _lines(unique: dict) -> list[str]:
    return [re.sub(r"\{[^}]*\}", "", line).strip() for line in unique["raw"].splitlines()]


LIVE = {  # a line each from the live listings that DIFFERS from the card / provisional text it replaces
    "Redbeak": "You count as on Low Life if you reached Low Life in the past 20 seconds",
    "Elysium": "Adds (26-32) to (40-48) Physical Damage",
    "The Leviathan": "+(35-50)% to Fire and Cold Resistances",
    "Kaom's Roots": "Gain 1 Crushing Pressure every 0.25 seconds while stationary, up to a maximum of 15",
    # (ITEMS23, 17 Dec: the live items, 3,700 on 13 Dec and 10,000+ on 17 Dec, have this where the 11 Dec card had
    # "+(1-2) to Shade Limit"; UniqueAmbushingDamage1)
    "Nightwalker": "(20-30)% increased Damage with Ambushing Skills",
    "Ako's Answer": "Skills which create Bells have +2 to Limit",
    "Fidelio": "Surprise enemies in your Presence when you break Stealth",
}
GONE = {"Redbeak": "Gain 3 Life per enemy killed", "Elysium": "Hits Break 102 Armour", "Kaom's Roots": "+302 to maximum Life"}
NEW_TOOL = {"Bluetongue": "Insufficient Mana doesn't prevent your Sword Skills",
            "Seske's Spoon": "100% increased Critical Hit chance with Ambushing Skills",
            "Grasp of Undeath": "+2 to Level of all Spell Skills",
            "Dreamer's Benediction": "(40-60)% increased Mana Cost Efficiency of Curses",
            "Torchoak Step": "(20-30)% increased Totem Placement speed"}


def test_live_texts_replace_the_provisional_ones(ten):
    for name, line in LIVE.items():
        assert line in _lines(ten[name]), name
    for name, line in GONE.items():
        assert line not in _lines(ten[name]), name


def test_new_confirmed_uniques_only_under_1_0(ten, five):
    for name, line in NEW_TOOL.items():
        assert line in _lines(ten[name]) and name not in five, name


def test_granted_levels_keep_the_users_roll_rule(ten):
    # (THE USER, 8 Dec: item-granted skill levels roll up to 20; the card's / listing's level is not written)
    for name in ("Elysium", "Kaom's Roots", "Grasp of Undeath"):  # (Benevolence: UNIQ10's preview entry, Level (1-20) too) (ITEMS4, TRAIN178 merge: Benevolence is UNIQ10's builder/preview/uniques.json entry on this base, one entry per unique (the manager 18:31); ITEMS2's identical tool_uniques copy was dropped, and UNIQ10's ledger entry uniq10-chaos-incarnate models Chaos Incarnate)
        grants = [t for t in _lines(ten[name]) if t.startswith("Grants Skill:")]
        assert grants and all("Level (1-20)" in t for t in grants), name


def test_only_confirmed_lines_enter():
    # "earlier version" / patch-note-only rows (Horns of Brynden) aren't staged: renames are REL1's (Vow of Naoma: staged by
    # ITEMS16 once 4 live listings confirmed its 1.0 text, RESEARCH113 batch 35; test_items16_vow_of_naoma)
    names = {r["name"] for r in tool_uniques()}
    assert not {"Horns of Brynden", "Silver Wolves Heirloom", "Requiem"} & names


def test_the_reworked_ones_follow_the_1_0_card(ten, five):
    pan = _lines(ten["The Pandemonius"])
    assert "Damage Penetrates 75% Cold Resistance" not in pan  # (ITEMS14: the live 1.0 item, RESEARCH112)
    assert "Hits treat Frozen Enemy Monster Elemental Resistance values as inverted" in pan
    # (ITEMS23, 17 Dec: every live item, 330 on 13 Dec and 4,396 on 17 Dec, rolls (80-100)%; the 1.0 card's (140-200)%
    # is on none)
    assert "(80-100)% increased Armour" in _lines(ten["Blood Price"])
    assert "Lose 10% of your maximum Mana when you Block" in _lines(ten["Stone of Lazhwar"])
    assert "(80-120)% increased Armour" in _lines(five["Blood Price"])  # (0.5 unchanged)


def test_frozen_invert_reads_both_wordings():
    from builder.search import conditions

    for line in ("Hits treat Frozen Enemy Monster Elemental Resistance values as inverted",
                 "Hits against Frozen Enemies treat Monster Elemental Resistances values as inverted"):
        assert conditions.FROZEN_INVERT.match(line), line
    assert not conditions.FROZEN_INVERT.match("Hits treat Enemy Monster Elemental Resistance values as inverted")


def test_preview_uniques_on_real_1_0_bases():
    from builder import preview

    ten = _uniques("1.0", with_preview=True)
    for name, line in {"Greentusk": "Parried lasts for an additional +(1-2) seconds",
                       "Shiversting": "Adds (15-20) to (30-40) Cold Damage",
                       "Ervig's Cane": "(49-61)% more Spell Physical Damage",
                       "Edge of Confluence": "Hits from your Sand Disks inflict 1 Wind Blade",
                       "The Watcher in the Dark": "Minions deal (80-120)% increased Damage",
                       "Hiltless": "Attacks that consume Blood-Soaked deal 3 to 6 Added Physical Damage per 10 Blood Loss on you"}.items():
        assert line in _lines(ten[name]), name
    bases = {b["name"]: b for b in preview.base_rows()}
    # (the export's numbers: Bases/sword.lua, staff.lua, dagger.lua of game build 27327997)
    assert bases["Sanctuary Sword"]["weapon"] == {"PhysicalMin": 10, "PhysicalMax": 17, "CritChanceBase": 5, "AttackRateBase": 1.45}
    assert bases["Bastard Sword"]["weapon"]["AttackRateBase"] == 1.25
    assert bases["Druidic Staff"]["req"]["level"] == 11
    assert bases["Winged Dagger"]["weapon"]["PhysicalMax"] == 69
