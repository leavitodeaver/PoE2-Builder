"""TRAIN177 (AUDIT78 A67-143): cov-r10a and model10 both tagged main_cap's one "DPS" MORE line, cov-r10a "PressCap" (the
bridge's setUseShare: the main's own DoT reads it as fewer uses) and model10 "MainPressCap" (main_press_share: mana_cap
charges the cost at the held pace). Taking either string alone silently breaks the other reader (a DoT overcount, or
BUILDTEST5 bt28's undercount back). One string, and both readers see main_cap's line. Pure."""
from pathlib import Path

import pytest

from builder.search import assumptions, models

ROOT = Path(__file__).resolve().parents[1]


def test_main_caps_line_has_one_tag_both_readers_know():
    assert assumptions.MAIN_PRESS_TAG == assumptions.PRESS_CAP_TAG == "PressCap"
    src = (ROOT / "builder" / "search" / "assumptions.py").read_text(encoding="utf-8")
    assert 'models.raw_mod("DPS", "MORE", 100 * (share - 1), main, tag=PRESS_CAP_TAG)' in src
    assert "MainPressCap" not in src


def test_main_press_share_reads_the_line_main_cap_writes():
    line = models.raw_mod("DPS", "MORE", -60, "Spark", tag=assumptions.PRESS_CAP_TAG)
    assert assumptions.main_press_share([line], "Spark") == pytest.approx(0.4)


def test_the_bridge_reads_the_same_line_as_a_use_cut():
    lua = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    line = models.raw_mod("DPS", "MORE", -60, "Spark", tag=assumptions.PRESS_CAP_TAG)
    source = "Assumption:" + assumptions.PRESS_CAP_TAG  # (raw_mod's tag becomes this source, models.raw_mod's note)
    assert line.get("tag") == assumptions.PRESS_CAP_TAG
    assert f'["{source}"] = true' in lua.split("bridge.USE_CUT_SOURCES = {", 1)[1].split("}", 1)[0]
