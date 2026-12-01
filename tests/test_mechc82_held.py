"""(MECHC82; MECHD10's HELD_INPUT, the manager 30 Nov 21:48) Twister's and Orb of Storms' boss-walks-off readers take
the build's hold on the boss (bosses.HELD_INPUT): a boss held part of the fight relocates less. Pure: no PoB."""
from builder.search import bosses, recovery


def test_a_held_boss_leaves_the_twisters_less():
    base = {"ProjectileCount": 3, "Duration": 3.0}
    name = "Zarokh, the Temporal"
    free = recovery.twister_hits(base, 0.4, {"_boss": name})[0]
    held = recovery.twister_hits(base, 0.4, {"_boss": name, bosses.HELD_INPUT: (0.5, "held half the fight")})[0]
    still = recovery.twister_hits(base, 0.4)[0]
    assert free < held < still
    # no hold read yet (None): the plain reading
    assert recovery.twister_hits(base, 0.4, {"_boss": name, bosses.HELD_INPUT: None})[0] == free


def test_a_held_boss_stays_with_the_orb_longer():
    plain = bosses.still_there({"_boss": "Zarokh, the Temporal"}, 3.0, 2.0)[0]
    held = bosses.still_there({"_boss": "Zarokh, the Temporal", bosses.HELD_INPUT: (0.5, "x")}, 3.0, 2.0)[0]
    assert plain < held < 1.0
