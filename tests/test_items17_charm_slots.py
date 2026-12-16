"""ITEMS17 row 2 (MAINFIX1's note): Headhunter / Ryslatha's Coil read "Has (1-2) Charm Slot" under the 1.0 rules.

PoB's 1.0 overlay export (and the game export, BeltImplicitCharmSlots3) gives both uniques "Has (1-3) Charm Slot"; the
live game rolls (1-2): poe.ninja Conquerors (13 Dec) lists Headhunter (22 listings) and Ryslatha's Coil (517) with
"Has (1-2) Charm Slots", and every unique belt there (29,778 listings) shows (1-2), none (1-3). ITEMS4's 1.0 belt
implicit swap (items10.BASE_IMPLICITS_10 ("*", "Belt")) already reaches both through unique_10; this pins it. Pure."""
from __future__ import annotations

import os

import pytest

from builder.data import GameData

pytestmark = pytest.mark.skipif((os.environ.get("POE2_RULES") or "1.0").strip() == "0.5",
                                reason="a 1.0 rule (0.5 keeps PoB's own text)")


@pytest.mark.parametrize("name", ["Headhunter", "Ryslatha's Coil"])
def test_the_unique_belts_read_the_live_1_2_charm_slots(name):
    raws = [u["raw"] for u in GameData().uniques if u["name"] == name]
    assert raws, name
    for raw in raws:
        slots = [line for line in raw.splitlines() if "Charm Slot" in line and not line.startswith("Charm Slots:")]
        assert slots and all("Has (1-2) Charm Slot" in line for line in slots), slots
