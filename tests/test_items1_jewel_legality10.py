"""ITEMS1 for TREE1 (1.0.0 lines 1521 / 1551; TREE1's cbbf50c8d): in 1.0 the "+1 Prefix / Suffix Modifier(s) Allowed"
jewel lines are Fractured, so another crafted line (Melancholy's radius) can no longer stand in their place: a Time-Lost
jewel with that craft and 3 modifiers on the other side is ILLEGAL; under 0.5 it stays legal. The +1 line itself
beside 3 of the other side stays legal under both."""
from __future__ import annotations

import pytest

from builder.search.legality import ILLEGAL, Checker
from builder.search.rares import roll


@pytest.fixture(scope="module")
def check():
    return Checker()


def _jewel(check):
    base = next(b["name"] for b in check.data.bases if b.get("type") == "Jewel" and "Time-Lost" in b["name"])
    tags = check.tags({"base": base})
    suffixes, groups = [], set()
    for key, rows in check.index["Jewel"].items():
        row = rows[0]
        if (len(key) == 1 and row.type == "Suffix" and row.kind == "natural" and "#" in key[0]
                and row.group not in groups and any(check.spawns(row, t) for t in tags)):
            groups.add(row.group)
            suffixes.append(key[0].replace("#", "5"))
    line = {}
    for key, rows in check.index["Jewel"].items():
        for row in rows:
            if row.id in ("CraftedJewelRadiusExtraLargeSize", "CraftedJewelAdditionalSuffixAllowed"):
                line[row.id] = " / ".join(k.replace("#", "1") for k in key)
    return base, suffixes[:3], line


def _counts(check, base, lines):
    item = {"name": "Rare Jewel", "base": base, "type": "Jewel", "unique": False, "rare": True, "affixes": lines,
            "runes": []}
    return {(f.rule, f.status) for f in check.check(item) if f.rule in ("affix_count", "jewel_shape")}


@pytest.mark.parametrize("rules, illegal", [("1.0", True), ("0.5", False)])
def test_a_radius_craft_beside_three_suffixes(check, monkeypatch, rules, illegal):
    monkeypatch.setenv("POE2_RULES", rules)
    base, suffixes, line = _jewel(check)
    assert len(suffixes) == 3 and "CraftedJewelRadiusExtraLargeSize" in line, (base, line)
    found = _counts(check, base, [line["CraftedJewelRadiusExtraLargeSize"]] + suffixes)
    assert (("affix_count", ILLEGAL) in found) is illegal, found


@pytest.mark.parametrize("rules", ["1.0", "0.5"])
def test_the_plus_one_line_beside_three_suffixes_is_legal(check, monkeypatch, rules):
    monkeypatch.setenv("POE2_RULES", rules)
    base, suffixes, line = _jewel(check)
    found = _counts(check, base, [line["CraftedJewelAdditionalSuffixAllowed"]] + suffixes)
    assert not found, found


@pytest.mark.parametrize("rules, illegal", [("1.0", True), ("0.5", False)])
def test_an_effect_craft_beside_three_suffixes_follows_tree1s_reading(check, monkeypatch, rules, illegal):
    """(TREE1's PLAIN_CONTEMPT_FRACTURED_10, reading (a)) under 1.0 the "Effect of Suffixes" craft can't stand in the +1's
    place either: the 4-mod + effect jewel is ILLEGAL; 0.5 keeps it."""
    from builder.search import legality

    monkeypatch.setenv("POE2_RULES", rules)
    base, suffixes, _ = _jewel(check)
    found = _counts(check, base, ["50% increased Effect of Suffixes"] + suffixes)
    assert (("affix_count", ILLEGAL) in found) is illegal, found
    monkeypatch.setattr(legality, "plain_contempt_fractured_10", lambda: False)  # (reading (b): the effect craft stays)
    found = _counts(check, base, ["50% increased Effect of Suffixes"] + suffixes)
    assert ("affix_count", ILLEGAL) not in found, found
