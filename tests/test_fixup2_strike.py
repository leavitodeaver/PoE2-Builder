"""(FIXUP2 row 1, PARSE5's find, an UNDERCOUNT) The Strike skill type: the tool's types say "MeleeSingleTarget" (PoB's
name for the game's Strike type), never "Strike", so readers that tested "Strike" never fired. Pure: no PoB."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

from builder.preview import echoing, knight, master_at_arms
from builder.search import r10_models10
from builder.search.context import STRIKE_TYPES, has_strike_type, is_strike

ICE_STRIKE = {"name": "Ice Strike", "tags": ["attack", "area", "melee", "strike", "cold"],
              "skillTypes": ["Attack", "Melee", "MeleeSingleTarget", "Area", "Cold"]}
MAUL = {"name": "Maul", "tags": [], "skillTypes": ["Attack", "Melee", "MeleeSingleTarget", "Area"]}  # (a form's skill)
SLAM = {"name": "Earthquake", "tags": ["attack", "melee", "slam"], "skillTypes": ["Attack", "Melee", "Slam", "Area"]}
NIGHTMARE = {"name": "Nightmare", "tags": ["attack", "strike"], "skillTypes": ["Attack", "Duration"]}


def _ctx():
    gems = {g["name"]: g for g in (ICE_STRIKE, SLAM, NIGHTMARE)}
    return SimpleNamespace(gems=gems, any_gems={**gems, "Maul": MAUL})


def test_strike_type_both_names():
    assert STRIKE_TYPES == {"Strike", "MeleeSingleTarget"}
    assert has_strike_type(ICE_STRIKE["skillTypes"])
    assert has_strike_type(["Attack", "Strike"])
    assert not has_strike_type(SLAM["skillTypes"])
    assert not has_strike_type(None)


def test_is_strike_reads_types_tags_and_granted_skills():
    ctx = _ctx()
    assert is_strike(ctx, "Ice Strike")
    assert is_strike(ctx, "Maul")  # not in ctx.gems, no tag: its type
    assert is_strike(ctx, "Nightmare")  # the tag (its Strike is the granted Shade Whip)
    assert not is_strike(ctx, "Earthquake")
    assert not is_strike(ctx, None)
    assert not is_strike(ctx, "Unknown")


def test_preview_readers_see_a_granted_strike():
    build = SimpleNamespace(ctx=_ctx())
    assert echoing.is_strike(build, "Maul")
    assert "strike" in master_at_arms._tags(build, "Maul")
    assert "strike" in knight._tags(build, "Maul")
    assert "strike" not in knight._tags(build, "Earthquake")
    assert "slam" in master_at_arms._tags(build, "Earthquake")


def test_boosted_share_default_reads_meleesingletarget():
    line = ["Your Strikes are Vampirically Boosted once every 4 seconds"]
    b, how = r10_models10.boosted_share(line, "Ice Strike", ICE_STRIKE["skillTypes"], 1.0)
    assert abs(b - 0.25) < 1e-9, how  # before: 0, "the main skill isn't a Strike"
    b, how = r10_models10.boosted_share(line, "Earthquake", SLAM["skillTypes"], 1.0)
    assert b == 0.0 and "isn't a Strike" in how


def test_no_reader_tests_the_strike_name_alone():
    """Guard: a type check must go through STRIKE_TYPES / has_strike_type / is_strike, not '"Strike" in <types>'."""
    root = Path(__file__).resolve().parents[1] / "builder"
    bad = re.compile(r"""["']Strike["']\s+(not\s+)?in\s|\{[^}]*["']Strike["'][^}]*\}\s*<=""")
    hits = [f"{p.relative_to(root)}:{i}" for p in root.rglob("*.py") if p.name != "context.py"
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if bad.search(line)]
    assert not hits, hits


def test_overlay_names_strike_as_meleesingletarget():
    """The 1.0 overlay's Global.lua: the game's Strike shares MeleeSingleTarget's value and is listed as its alias (the
    bridge then names it MeleeSingleTarget). Skipped where the junctioned data isn't present."""
    root = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"
    current = root / "current.txt"
    if not current.exists():
        import pytest
        pytest.skip("no 1.0 overlay data here")
    text = (root / current.read_text().strip() / "Data" / "Global.lua").read_text(encoding="utf-8")
    mst = re.search(r"\bMeleeSingleTarget = (\d+)", text).group(1)
    strike = re.search(r"\n\s*Strike = (\d+)", text).group(1)
    assert mst == strike
    assert 'Strike = "MeleeSingleTarget"' in text
