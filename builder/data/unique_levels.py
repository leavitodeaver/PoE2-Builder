"""(FIX5, U706; RCK1's find of 31 Dec 2026, an OVERCOUNT for a character below about level 66) A unique's own level requirement.

The search let a unique in by its base's level alone, and 69 of our 512 uniques need more than their base: Xoph's Blood 52 on a level 8
amulet, Choir of the Storm 55 on 8, The Gnashing Sash 60 on 14. The request check read "LevelReq: N" but not "Requires Level N", the form
39 of the 69 have. So: one reader for both forms, used by the search (Context.item_options) and by the request check (legal.unique_info).

Second source: the live cards (poe.ninja, 31 Dec 2026) print the same level as the higher of our text's and our base's for 415 of the 461
uniques they show. CARD holds the other 46, each at the lowest level its card prints ("Level: (15-30)": 15). 51 uniques have no level on a
card: their text counts. POE2_UNIQUE_LEVELS=0: the base's level alone, as before."""
from __future__ import annotations

import os
import re

ON = os.environ.get("POE2_UNIQUE_LEVELS", "1") != "0"
LINE = re.compile(r"^(?:LevelReq:|Requires Level) (\d+)", re.M)
CARD = {
    "Alpha's Howl": 61, "Apron of Emiran": 15, "Arvil's Wheel": 30, "Blackbraid": 15, "Bramblejack": 15, "Bristleboar": 30,
    "Brynhand's Mark": 30, "Calgyra's Arc": 54, "Coat of Red": 30, "Crown of Thorns": 15, "Deathrattle": 30, "Dionadair": 30,
    "Dunkelhalt": 15, "Earthbound": 30, "Enfolding Dawn": 15, "Facebreaker": 30, "Foxshade": 15, "Ghostwrithe": 15, "Hateforge": 60,
    "Hinekora's Sight": 24, "Hoghunt": 30, "Horns of Brynden": 15, "Hrimnor's Hymn": 30, "Innsmouth": 15, "Legionstride": 15,
    "Luminous Pace": 30, "Meginord's Girdle": 40, "Mist Whisper": 30, "Molten Tenet": 24, "Northpaw": 15, "Painter's Servant": 15,
    "Pillar of the Caged God": 30, "Plaguefinger": 15, "Sanguine Diviner": 30, "Skin of the Loyal": 30, "Taryn's Shiver": 30,
    "The Biting Gale": 33, "The Blood Thorn": 30, "The Wanderer": 15, "The Wicked Quill": 15, "Thunderstep": 28, "Vow of Naoma": 28,
    "Widowhail": 30, "Wings of Caelyn": 15, "Winter's Bite": 15, "Zerphi's Serape": 61,
}


def text_level(raw: str | None) -> int:
    """The lowest level a unique's text asks for (one line a base variant), 0 when none."""
    return min((int(x) for x in LINE.findall(raw or "")), default=0)


def unique_level(name: str, raw: str | None, base_level: int = 0) -> int:
    """The level a character needs for the unique `name`: its live card's where that differs from ours, else the higher of its text's
    and its base's."""
    from builder import rules10

    if not ON:
        return base_level
    if name in CARD and rules10.on():
        return CARD[name]
    return max(text_level(raw), base_level)
