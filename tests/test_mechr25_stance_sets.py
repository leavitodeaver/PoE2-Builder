"""MECHR25 row 1 (the manager's CROSS-LANE CHECK, 17 Dec): a stance-only set with no use in its stance is no choice."""
from builder.search import mechr1


def test_no_blood_stance_makes_blood_ground_no_choice():
    shares = mechr1.stance_shares(0.0, 1.0, 0.0, 0.0)
    notes = mechr1.stance_set_never("Blade Plunge", shares, ["Plunge", "Lightning Bolts", "Blood Ground", "Sand Disks"])
    assert notes and notes[0]["set_never"] == ["Blood Ground", "Sand Disks"]


def test_blood_entries_keep_blood_set_only():
    shares = mechr1.stance_shares(0.5, 1.0, 0.2, 0.0)
    notes = mechr1.stance_set_never("Worldcutter", shares, ["Strike", "Blood-Enhanced", "Sand-Enhanced"])
    assert notes[0]["set_never"] == ["Sand-Enhanced"]


def test_coat_keeps_the_set():
    raw = mechr1.stance_shares(0.0, 1.0, 0.0, 0.0)
    coated = mechr1.coat_shares(raw, 1.0, 0.0)  # (You are Blood-Soaked)
    notes = mechr1.stance_set_never("Blade Plunge", coated, ["Plunge", "Blood Ground", "Sand Disks"])
    assert notes[0]["set_never"] == ["Sand Disks"]


def test_both_stances_and_unlisted_skill():
    shares = mechr1.stance_shares(1.0, 1.0, 1.0, 1.0, both=1.0)  # (Gladiator's Prowess with a Frenzy Charge)
    assert mechr1.stance_set_never("Cyclone", shares, ["Cyclone", "Blood-Enhanced", "Sand-Enhanced"]) == []
    assert mechr1.stance_set_never("Earthrend", {"plain": 1.0}, ["Slam"]) == []


def test_only_the_skills_own_labels():
    shares = mechr1.stance_shares(0.0, 1.0, 0.0, 0.0)
    notes = mechr1.stance_set_never("Sword Slash", shares, ["Strike", "Shockwave", "Blood Wave"])
    assert notes[0]["set_never"] == ["Blood Wave"]

