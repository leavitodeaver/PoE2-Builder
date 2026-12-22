"""(UI10; FRESH_AUDIT A9) What the search doesn't try yet, or tries only in part, in plain words for the Build page.

Each of these is built and switched off, because a search feature is on by default only once its gate runs show it gives
better builds in the same time (the managers' rule: alloys.enabled, influence.py, the SWITCH_* notes in gear.py). The page
said nothing about them, so a build without a Perfect Essence looked as if one had been weighed and passed over.

One row per switch: the variable the search reads and what is left out while it's off. A row drops out by itself when the
server runs with its switch on. Turning a switch's DEFAULT on in the code must take its row out here: tests/test_ui10_server.py
reads the defaults from the source and fails until it does. Not listed: the switches that only change how the search spends
its time, and the narrower trials (a gap for a reader who wants every one: FRESH_AUDIT's switches.py lists them all).
"""

from __future__ import annotations

import os

ROWS: tuple[tuple[str, str], ...] = (
    ("POE2_SEARCH_ESSENCES", "Perfect Essences on rares"),
    ("POE2_SEARCH_DESECRATED", "Desecrated (Abyssal lord) modifiers on rare gear"),
    ("POE2_SEARCH_DESECRATED_BREACH", "Breach Desecrated modifiers on amulets, rings and belts"),
    ("POE2_SEARCH_DESECRATED_JEWEL", "Desecrated modifiers on rare jewels"),
    ("POE2_SEARCH_ALLOYS", "Alloys on rares"),
    ("POE2_SEARCH_INFLUENCE", "Influence runes (\"Can roll ... modifiers\") and the modifiers they open"),
    ("POE2_SEARCH_ALDUR", "The Aldur runes that turn a weapon's elemental damage into one element"),
    ("POE2_SEARCH_MASTERWORK", "Masterwork Runes (one tier up for a socketed rune)"),
    ("POE2_SEARCH_SERLE", "Serle's Triumph with a fourth suffix"),
    ("POE2_SEARCH_ASTRID", "Astrid's Creativity with a second crafted modifier"),
    ("POE2_SEARCH_AUGMENT_EFFECT", "Essence of Horror on gloves and boots (stronger socketed augments)"),
    ("POE2_SEARCH_CORRUPT_ENCHANT", "Vaal Orb enchants on rares"),
    ("POE2_SEARCH_FLUX", "Void Flux (elemental resistances turned into chaos resistance)"),
    ("POE2_SEARCH_PERFECT_FLUX", "Perfect Flux (an item's granted skill raised to level 20)"),
    ("POE2_SEARCH_JEWEL_CATALYST", "Catalyst quality on jewels"),
    ("POE2_SEARCH_PLAIN_DIAMOND", "Rare Diamond jewels"),
    ("POE2_SEARCH_TIMELOST_DIAMOND", "Rare Time-Lost Diamond jewels"),
    ("POE2_SEARCH_TIMELESS", "Timeless jewels (Heroic Tragedy, Undying Hate)"),
    ("POE2_SEARCH_ADORNED", "The Adorned with corrupted magic jewels around it"),
    ("POE2_SEARCH_GIANTS_BLOOD", "Two-handed weapon pairs through Giant's Blood, unless you require them"),
    ("POE2_SEARCH_MINION_MACES", "Maces as the main hand of a minion build, unless you ask for one"),
    ("POE2_SEARCH_LOWLIFE_BUNDLE", "Changing several parts at once to reach Low Life"),
    ("POE2_SEARCH_COMPLEMENTS", "Extra skills picked for how well they set up the main damage skill"),
)
OFF = ("", "0", "off", "false")


def rows() -> list[dict]:
    """The rows whose switch is off in this server: [{"switch", "text"}]."""
    return [{"switch": switch, "text": text} for switch, text in ROWS
            if os.environ.get(switch, "").strip().lower() in OFF]
