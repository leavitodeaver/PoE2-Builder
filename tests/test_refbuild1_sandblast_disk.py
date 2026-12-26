"""REFBUILD1 row k: Sandblast's own damage is its Sand Disk's hits (one every 0.15 s while the disk is up), not one hit a
use (mechr1.sandblast_disk_model; a private build read next to nothing before)."""
from __future__ import annotations

import pytest

from builder.search import mechr1


def test_a_disk_kept_up_hits_every_0_15_s_and_adds_what_the_press_missed():
    # once per its 22.84 s Duration (the press's "to keep it up"), 620 a hit, the press counted one hit a use
    uses = 1 / 22.84
    added, note = mechr1.sandblast_disk_model(uses, 22.84, 620.0, uses * 620.0)
    disk = 620.0 / 0.15
    assert added == pytest.approx(disk - uses * 620.0)
    assert note["entry"] == mechr1.SANDBLAST_DISK_ENTRY
    assert "0.15 s" in note["basis"] and "100%" in note["basis"]


def test_the_disk_is_up_only_its_share_of_the_fight():
    added, _ = mechr1.sandblast_disk_model(0.02, 10.0, 600.0, 0.0)  # up 20%
    assert added == pytest.approx(0.2 / 0.15 * 600.0)


def test_more_presses_than_keep_it_up_add_nothing_beyond_one_disk():
    one, _ = mechr1.sandblast_disk_model(0.1, 10.0, 600.0, 0.0)
    many, _ = mechr1.sandblast_disk_model(1.0, 10.0, 600.0, 0.0)
    assert one == pytest.approx(many) == pytest.approx(600.0 / 0.15)


def test_what_the_press_already_counts_is_taken_off_and_never_below_zero():
    added, _ = mechr1.sandblast_disk_model(0.1, 10.0, 600.0, 1000.0)
    assert added == pytest.approx(600.0 / 0.15 - 1000.0)
    floor, _ = mechr1.sandblast_disk_model(0.1, 10.0, 600.0, 1e9)
    assert floor == 0.0


def test_no_uses_no_disk_said_and_no_damage_no_note():
    added, note = mechr1.sandblast_disk_model(0.0, 22.84, 620.0, 0.0)
    assert added == 0.0 and "not used" in note["value"]
    assert mechr1.sandblast_disk_model(0.1, 10.0, 0.0, 0.0) == (0.0, None)
