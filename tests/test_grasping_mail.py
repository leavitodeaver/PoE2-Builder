"""Grasping Mail's "Can roll Ring Modifiers" widens its rare mod pool (COV36; RESEARCH27, loreweave-grasping-mail.md)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.rares import IMPLICIT_POOL_TAGS, AffixPools, pool_tags

ROOT = Path(__file__).resolve().parents[1]


def pools() -> AffixPools:
    return AffixPools(Context(make_payload(BuildRequest(main_skill="Spark", budget={"gear_tier": "endgame"}))))


def test_grasping_mail_rolls_ring_caster_and_minion_mods_but_other_body_armours_do_not():
    p = pools()
    grasping = p.pool("Grasping Mail")
    lines = [line for a in grasping for line in a.lines]
    assert any("Level of all Spell Skills" in line for line in lines)  # a Genesis Tree caster mod
    assert any("Cast Speed" in line for line in lines)  # a ring suffix
    assert any(line.startswith("Minions") for line in lines)  # a Genesis Tree minion mod
    assert any("maximum Energy Shield" in line or "Armour" in line for line in lines)  # its own body-armour mods stay
    assert len({(a.group, a.type) for a in grasping}) == len(grasping)  # still one affix per group
    # the mod's own spawn order decides: flat-% Evasion lists body_armour 0 before ring 1, so it stays out
    assert not any(a.id.startswith("IncreasedEvasionRating") for a in grasping)
    other = next(b["name"] for b in p.ctx.data.bases if b.get("subType") == "Armour/Evasion/Energy Shield"
                 and b["type"] == "Body Armour" and "Grasping" not in b["name"] and not b.get("hidden"))
    assert not any("Level of all Spell Skills" in line for a in p.pool(other) for line in a.lines)
    for name in ("Runeforged Grasping Mail", "Runefather's Grasping Mail"):
        assert {"ring", "genesis_tree_caster", "genesis_tree_minion"} <= pool_tags(p.ctx.bases_by_name[name])


def test_the_implicits_pool_tags_match_the_game_files():
    games = sorted(ROOT.glob("data/game-*/tables/Mods.json"))
    if not games:
        pytest.skip("no extracted game files")
    tables = games[-1].parent
    mods = json.loads(tables.joinpath("Mods.json").read_text(encoding="utf-8"))
    tags = json.loads(tables.joinpath("Tags.json").read_text(encoding="utf-8"))
    row = next(m for m in mods if m.get("Id") == "ItemCanAlsoRollRingMods")
    assert tuple(tags[i]["Id"] for i in row["Tags"]) == IMPLICIT_POOL_TAGS["Can roll Ring Modifiers"]
    assert [m["Id"] for m in mods if "CanAlsoRoll" in str(m.get("Id"))] == ["ItemCanAlsoRollRingMods"]


GENESIS_TAGS = {"genesis_tree_caster", "genesis_tree_minion"}


def genesis_only(mod: dict) -> bool:
    positive = [k for k, v in zip(mod.get("weightKey") or [], mod.get("weightVal") or []) if v > 0]
    return bool(positive) and set(positive) <= GENESIS_TAGS


def test_no_plain_jewellery_base_is_offered_a_genesis_tree_only_mod():
    """SEARCHB23 (RESEARCH99 R98-11, a possible OVERCOUNT): mods that spawn ONLY under genesis_tree_caster / _minion
    (ring Spell Damage, ring / belt Minion Damage ...) roll on items the Genesis Tree births, never on a dropped ring,
    amulet, belt or jewel: no base in the game's BaseItemTypes carries those tags (checked: 26650308 BaseItemTypes.Tags;
    only Grasping Mail's implicit adds them, IMPLICIT_POOL_TAGS). The pool's first-matching-tag rule must keep them out."""
    p = pools()
    only = {m["id"] for m in p.mods if genesis_only(m)}
    games = sorted(ROOT.glob("data/game-*/tables/Mods.json"))
    if games:  # (the same family in the game files: 135 rows in 26650308)
        tables = games[-1].parent
        tags = {t["_index"]: t["Id"] for t in json.loads((tables / "Tags.json").read_text(encoding="utf-8"))}
        game_only = {m["Id"] for m in json.loads((tables / "Mods.json").read_text(encoding="utf-8"))
                     if (pos := [tags[t] for t, v in zip(m.get("SpawnWeight_Tags") or [], m.get("SpawnWeight_Values") or [])
                                 if v > 0]) and set(pos) <= GENESIS_TAGS}
        assert len(game_only) >= 100 and len(only) >= 0.8 * len(game_only)  # (PoB carries the family)
        bases = json.loads((tables / "BaseItemTypes.json").read_text(encoding="utf-8"))
        genesis_idx = {i for i, name in tags.items() if name in GENESIS_TAGS}
        assert not any(set(b.get("Tags") or []) & genesis_idx for b in bases)  # (no base's OWN tags hold them)
    assert only
    for base in p.ctx.data.bases:
        if base["type"] in ("Ring", "Amulet", "Belt", "Jewel") and not base.get("hidden"):
            assert not GENESIS_TAGS & pool_tags(base), base["name"]
            offered = {a.id for a in p.pool(base["name"])}
            assert not offered & only, (base["name"], sorted(offered & only)[:5])
    assert {a.id for a in p.pool("Grasping Mail")} & only  # (the one base whose implicit carries the tags)


def test_pobs_reading_comes_back_with_the_switch(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_GENESIS_BASE_TAGS", "1")
    p = pools()
    ring = p.ctx.bases_by_name["Ruby Ring"]
    assert GENESIS_TAGS <= pool_tags(ring)  # (PoB's base data: every ring carries them)
