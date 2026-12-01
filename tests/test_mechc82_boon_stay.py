"""(MECHC82; AUDIT45 A45-21) Boon of the Beast: the buff's duration x "Buffs on you expire slower", and the stay in form
priced as a play (models.beast_stay_play's note). Pure: no PoB."""
import math

import pytest

from builder.search import conditions, models

TEXT = ("When you Shapeshift to Human form, gain 10% increased Spell Damage per second you were Shapeshifted, up to "
        "a maximum of 80%, for 8 seconds")
SPELL = models.Skill(name="Spark", group=1, spell=True)


def test_buffs_expiring_slower_stretch_the_boon():
    stays = (0.25, [(0.25, 1.25)], "Howl")
    plain = models.beast_boon_model([TEXT], SPELL, stays)[0][0]["scale"]
    slow = conditions.buff_expiry(["Buffs on you expire 50% slower"])
    longer = models.beast_boon_model([TEXT], SPELL, stays, slow)
    assert plain == pytest.approx(10 * (1 - math.exp(-0.25 * 8)), abs=1e-4)
    assert longer[0][0]["scale"] == pytest.approx(10 * (1 - math.exp(-0.25 * 16)), abs=1e-4)
    assert "x2.00" in longer[1][0]["label"]


def test_a_cycle_from_no_shifts_never_pays_at_8_seconds():
    """D x per = 80 <= 100 + any non-negative increased total: never a gain."""
    text = models.beast_stay_play(10, 80, 8, 0.0, None, 0.0, 0.0)
    assert "never pays" in text
    # stretched to 16 s: pays below 16 x 10 - 100 = 60% increased Spell Damage
    assert "below 60%" in models.beast_stay_play(10, 80, 16, 0.0, None, 0.0, 0.0)
    note = models.beast_boon_model([TEXT], SPELL, (0.0, None, "none"))[1][0]
    assert "never pays" in note["play"]


def test_rounding_the_builds_own_stays_up_gives_its_break_even():
    """Stays of 0.72 s at 0.2 a second: to 1 s costs 0.2 x 0.28 = 5.6% of the main's time for 10% x up on average."""
    up = 1 - math.exp(-0.2 * 8)
    text = models.beast_stay_play(10, 80, 8, 0.2, [(0.2, 0.72)], up, 0.0)
    cost = 0.2 * 0.28
    edges = []
    for n in range(1, 9):
        c = 0.2 * (n - 0.72)
        g = up * 10 * n
        edges.append(((1 - c) * g / c - 100, n))
    edge, n = max(edges)
    assert n == 1 and f"to {n} s" in text and f"{cost:.1%}" in text and f"below {edge:.0f}%" in text
    # stays already 1.25 s at 0.25 a second: to 2 s costs 18.75% for 10% x up: never pays
    up2 = 1 - math.exp(-0.25 * 8)
    assert "doesn't pay" in models.beast_stay_play(10, 80, 8, 0.25, [(0.25, 1.25)], up2, 10 * up2)
