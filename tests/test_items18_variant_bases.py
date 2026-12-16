"""ITEMS18 (ITEMS17's open item; the manager's row 3): a tool unique's PoB base-variant lines follow 1.0's base renames.

Alpha's Howl: live listings (poe.ninja Conquerors, 13 Dec, 57) show it on a Plumed Cap; the tool's entry says Armoured Cap,
which renames10 already turned into Plumed Cap in the header, but its "{base:1}Armoured Cap" / "{base:2}Runemastered
Armoured Cap" lines (the ones PoB picks its base from) kept the 0.5 names, which 1.0's data doesn't hold. Pure: no PoB."""

from __future__ import annotations

import pytest

from builder import renames10
from builder.data import tool_uniques_for_rules


def alphas_howl() -> str:
    return next(row["raw"] for row in tool_uniques_for_rules() if row["name"] == "Alpha's Howl")


def test_alphas_howl_variant_lines_name_the_1_0_base(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    if renames10.base_name_10("Armoured Cap") == "Armoured Cap":
        pytest.skip("the active PoB data keeps 0.5's base names")
    raw = alphas_howl().split("\n")
    assert raw[2] == "Plumed Cap"
    assert "{base:1}Plumed Cap" in raw and "{base:2}Runemastered Plumed Cap" in raw
    assert not [line for line in raw if line.endswith("Armoured Cap")]


def test_0_5_keeps_the_old_names(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    raw = alphas_howl().split("\n")
    assert "{base:1}Armoured Cap" in raw and "{base:2}Runemastered Armoured Cap" in raw
