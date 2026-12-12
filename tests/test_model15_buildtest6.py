"""MODEL15 (BUILDTEST6, the manager 11 Dec 11:13): (a) bt1's dodge rolls counted twice: a dodge-roll meta's rolls carry
the build out of the boss's forced moves (models.red_flash_left); (b) bt2's false "not counted" note for a granted skill
the search switched off (Assumptions.unbuilt_grants)."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions


def test_meta_rolls_cover_the_red_flashes():
    # bt1: 12 forced moves a minute x 0.75 s = 15%; Cast on Dodge rolls every 2 s (0.5/s): all covered
    left, how = models.red_flash_left(0.15, 0.2, 1 / models.DODGE_EVERY)
    assert left == 0.0 and "100%" in how
    # rolls slower than the forced moves: only the excess costs time
    left, _ = models.red_flash_left(0.15, 0.2, 0.05)
    assert left == pytest.approx(0.15 * 0.75)
    # no meta rolls: unchanged
    assert models.red_flash_left(0.15, 0.2, 0.0) == (0.15, "")


def test_a_switched_off_granted_skill_is_not_called_missing():
    lines = [{"source": "item:Body Armour", "text": "Grants Skill: Conductive Runes"},
             {"source": "passive:X", "text": "Grants Skill: Some Unbuilt Skill"}]
    groups = [{"index": 3, "enabled": False, "gems": [{"name": "Conductive Runes"}]}]
    fake = SimpleNamespace(build=SimpleNamespace(call=lambda name, **_: {"lines": lines}, groups=lambda: groups))
    notes = Assumptions.unbuilt_grants(fake, [], [])
    by = {n["label"]: n for n in notes}
    assert "Conductive Runes: switched off*" in by and "Conductive Runes: not counted" not in by
    assert "Some Unbuilt Skill: not counted" in by  # (a skill PoB has no data for keeps its note)
