"""SEARCHC9: a rune's quality cap (Legacy of Serle's Grit) and the corrupting routes socketing it, with its Whetstones,
BEFORE the Vaal Orb (the manager 28 Nov 07:37)."""
from __future__ import annotations

import dataclasses
import re

import pytest

from builder import clock
from builder.search.context import ItemOption
from builder.search.rares import special_corruption_enchants
from tests.test_searchc9_glimpse import CHAOS, EIGHT, ctx, engine  # noqa: F401 (fixtures)


# A rune's quality cap: Legacy of Serle's Grit, "One Hand Maces: Maximum Quality is 40%" (SEARCHC8's open UNDERCOUNT) ----

SERLE_RUNE = "Legacy of Serle's Grit"


def test_the_rune_data_gives_serles_rune_a_40_cap(ctx):
    from builder.search.rares import rune_quality_caps

    assert rune_quality_caps().get(SERLE_RUNE) == 40


def test_a_rare_mace_with_the_rune_is_written_at_quality_40_and_back_at_20_without(ctx):
    from builder.search.rares import rare_text, with_runes

    mace = max((b for b in ctx.data.bases if b["type"] == "One Hand Mace"), key=lambda b: (b.get("req") or {}).get("level") or 0)
    plain = rare_text("Weapon 1", mace, 82, [])
    assert re.search(r"^Quality: 20$", plain, re.M)
    raised = with_runes(plain, [SERLE_RUNE])
    assert re.search(r"^Quality: 40$", raised, re.M) and not re.search(r"^Quality: 20$", raised, re.M)
    assert re.search(r"^Quality: 40$", rare_text("Weapon 1", mace, 82, [], [SERLE_RUNE]), re.M)
    other = next(r["name"] for r in ctx.data.runes if r["name"] != SERLE_RUNE and "one hand mace" in (r.get("slots") or {}))
    assert re.search(r"^Quality: 20$", with_runes(raised, [other]), re.M)  # (the rune taken out: back to 20)
    # (sealed: quality currency can't touch it, its text is kept)
    sealed = with_runes(plain + "\nCorrupted", [SERLE_RUNE])
    assert re.search(r"^Quality: 20$", sealed, re.M)


def test_a_unique_keeps_its_own_raised_quality_without_the_rune(ctx):
    from builder.search.rares import with_runes

    raw = "Rarity: Unique\nSerle's Grit\nSome Mace\nQuality: 40\nImplicits: 0\nMaximum Quality is 40%"
    assert re.search(r"^Quality: 40$", with_runes(raw, []), re.M)


def test_a_corrupting_route_sockets_the_quality_cap_rune_and_fills_quality_before_the_vaal_orb(engine, monkeypatch):
    """The manager 28 Nov 07:37: socket a quality-cap rune and apply Whetstones BEFORE the Vaal Orb, so the Corrupted mace
    keeps Quality 40 (a rune socketed before corruption stays)."""
    from tests.test_searchc8_corrupt_enchant import enchant_gear
    from builder.search.rares import rare_text, with_runes

    ctx, gear, _, _ = enchant_gear(engine, monkeypatch)
    mace = max((b for b in ctx.data.bases if b["type"] == "One Hand Mace"), key=lambda b: (b.get("req") or {}).get("level") or 0)
    raw = with_runes(rare_text("Weapon 1", mace, 82, []), [SERLE_RUNE])
    assert re.search(r"^Quality: 40$", raw, re.M)
    option = ItemOption("Rare Mace", mace["name"], "One Hand Mace", None, raw, False, 2.01, "x", 1, rare=True,
                        runes=(SERLE_RUNE,))
    pre, cost, order = gear.before_vaal(option)
    assert pre == (SERLE_RUNE,) and cost == pytest.approx(gear.runes.price(SERLE_RUNE) or 0.0)
    assert "Whetstones BEFORE the Vaal Orb" in order and "40%" in order
    out = gear.corrupt_enchant_trial("Weapon 1", option, clock.now() + 60)
    assert out is not option and out.raw.rstrip().endswith("Corrupted")
    assert re.search(r"^Quality: 40$", out.raw, re.M), out.raw
    assert SERLE_RUNE in out.bound and f"Rune: {SERLE_RUNE}" in out.raw
    assert "Whetstones BEFORE the Vaal Orb" in out.craft_route[-1]
    # (an item with no quality-cap rune: only its bound runes go first, nothing added)
    plain = dataclasses.replace(option, raw=rare_text("Weapon 1", mace, 82, []), runes=())
    assert gear.before_vaal(plain) == ((), 0.0, "")
