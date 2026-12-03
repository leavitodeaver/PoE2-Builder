"""MECH130: the boss's own Shocked / Chilled / Ignited Ground switches the "while on ... Ground" lines on at the preset's
own rate (conditions.boss_ground_share; RESEARCH86); your own and an ally's still give 0 (THE USER, 2 Dec 2026)."""
import math

from builder.search import bosses, conditions

STORM = ["Gain 15% of Damage as Extra Lightning Damage while on Shocked Ground"]
FROST = "Gain 15% of Damage as Extra Cold Damage while on Chilled Ground"
FLAME = "Gain 15% of Damage as Extra Fire Damage while on Ignited Ground"


def test_atziri_phase_one_puts_you_on_her_shocked_ground_at_her_combo_rate():
    share, how, play = conditions.boss_ground_share("Shocked", {"_boss": "Atziri, the Red Queen"})
    assert abs(share - 5 / 25) < 1e-9 and "MEDIUM-LOW" in how and play is None
    assert f"{1 - math.exp(-5 / 9):.0%}" in how and f"{1 - math.exp(-5 / 3):.0%}" in how  # (the throw rows)
    on, basis, up = conditions._on_shocked_ground(STORM, {"_boss": "Atziri, the Red Queen", "_shocked_ground": (0.6, "")})
    assert on is True and abs(up - 0.2) < 1e-9 and "if it counted" in basis  # (your own ground: the row only)


def test_no_boss_ground_gives_zero_and_says_why():
    for boss in (bosses.WORST, "Atziri, the Fell Serpent", "Xesht, We That Are One"):
        on, basis = conditions._on_shocked_ground(STORM, {"_boss": boss, "_shocked_ground": (0.6, "")})
        assert on == 0 and "if it counted" in basis
    assert conditions.boss_ground_share("Chilled", {"_boss": "Atziri, the Red Queen"})[0] == 0.0  # (Shocked only)


def test_the_ravens_pillar_patches_light_flamewalker():
    share, how, play = conditions.boss_ground_share("Ignited", {"_boss": "The Raven Trickster"})
    assert share == conditions.RAVEN_FIGHT_SHARE and "R86-2" in how and "Fury" in how and play is None
    on, basis, up = conditions._on_own_ground("Ignited")([FLAME], {"_boss": "The Raven Trickster"})
    assert on is True and up == conditions.RAVEN_FIGHT_SHARE


def test_the_arbiters_arena_chill_with_the_white_orb_play_as_the_guides_row():
    share, how, play = conditions.boss_ground_share("Chilled", {"_boss": "Arbiter of Ash"})
    assert abs(share - 0.35 / 1.45) < 1e-9 and "WHOLE arena" in how and play[0] == 0.5 and "white" in play[1]
    got = conditions._on_own_ground("Chilled")([FROST], {"_boss": "Arbiter of Ash"})
    assert got[0] is True and abs(got[2] - share) < 1e-9 and got[3] is False and got[4] == play  # (alt_uptimes row)
