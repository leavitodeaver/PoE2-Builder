"""ITEMS18 (ITEMS17's routed OVERCOUNT): two-family hybrids keep one modifier per game FAMILY on a rare.

A hybrid modifier carries two (or three) game families (Mods 27404403 Families): "+(9-15) to Strength and Dexterity"
is in Strength AND Dexterity, so the game won't put it beside "+# to Strength", "+# to Dexterity" or another hybrid
holding either. PoB gives each its own group, so the rare search could build a Ring with both. rares.exclusion_keys
gives every affix a SET of keys (symmetric); rare builders test `a.group not in held_keys(chosen)`. Pure: no PoB."""

from __future__ import annotations

import collections
import json
import os
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import rares
from builder.search.rares import (FAMILY_SINGLE_GROUPS, HYBRID_GROUP_FAMILIES, exclusion_group, exclusion_keys,
                                  held_keys)

TABLES = Path(__file__).resolve().parent.parent / "data" / "game-27404403" / "tables"
ON_10 = (os.environ.get("POE2_RULES") or "1.0").strip() != "0.5"
needs_10 = pytest.mark.skipif(not ON_10, reason="the hybrid-family keys are a 1.0 rule (0.5 keeps PoB's groups)")
ATTRS = ("Strength", "Dexterity", "StrengthAndDexterity", "StrengthAndIntelligence", "DexterityAndIntelligence",
         "AttributeIncreasedLocalPhysicalDamageHybrid")


def rows(name: str) -> list[dict]:
    data = json.loads((TABLES / name).read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data["rows"]


@pytest.fixture(scope="module")
def data():
    return GameData()


def weight(mod: dict, tags: set[str]) -> int:
    return next((v for k, v in zip(mod["weightKey"], mod["weightVal"]) if k in tags), 0)


def a_ring(data) -> str:
    """A ring base rolling +Strength (the attribute hybrids reach rings as Desecrated lord rows: Ulaman's Str+Dex,
    Kurgal's Dex+Int; Abyssal Signet, the first Ring, rolls no +Strength)."""
    pool = [m for m in data.mods["Item"] if m.get("type") == "Suffix" and m["group"] == "Strength"]
    return next(b["name"] for b in data.bases if b["type"] == "Ring" and not b.get("hidden")
                and any(weight(m, set(b["tags"])) > 0 for m in pool))


def clash(a: str, b: str) -> bool:
    return exclusion_group(b) in exclusion_keys(a)


@needs_10
@pytest.mark.skipif(not TABLES.exists(), reason="game tables 27404403 not extracted")
def test_the_tables_are_the_game_data_and_every_shared_family_on_a_base_clashes(data):
    families = rows("ModFamily.json")
    family_of = {m["Id"]: frozenset(families[f]["Id"] for f in m.get("Families") or []) for m in rows("Mods.json")}
    pool = [m for s in ("Item", "Desecrated") for m in data.mods[s] if m.get("type") in ("Prefix", "Suffix")]
    by_group = collections.defaultdict(set)
    for m in pool:
        by_group[m["group"]] |= family_of.get(m["id"], frozenset())
    assert {g: frozenset(f) for g, f in by_group.items() if len(f) > 1} == HYBRID_GROUP_FAMILIES
    touched = set().union(*HYBRID_GROUP_FAMILIES.values())
    singles = collections.defaultdict(set)
    for g, f in by_group.items():
        if len(f) == 1 and next(iter(f)) in touched:
            singles[next(iter(f))].add(g)
    assert {f: frozenset(g) for f, g in singles.items()} == FAMILY_SINGLE_GROUPS
    # every base: two pool groups that share a game family and both roll there clash (hybrids included); the only pairs
    # left apart are two single-family groups of one family that GAME_FAMILY_GROUPS doesn't map (ITEMS17's scope:
    # its own test asserts none of those meet on a base)
    for base in data.bases:
        tags = set(base["tags"])
        here = {m["group"] for m in pool if weight(m, tags) > 0}
        for a in here:
            for b in here:
                if a < b and by_group[a] & by_group[b] and (a in HYBRID_GROUP_FAMILIES or b in HYBRID_GROUP_FAMILIES):
                    assert clash(a, b) and clash(b, a), (base["name"], a, b)


@needs_10
def test_keys_are_symmetric_and_the_attribute_hybrids_exclude_their_singles():
    groups = set(HYBRID_GROUP_FAMILIES) | {g for gs in FAMILY_SINGLE_GROUPS.values() for g in gs}
    for a in groups:
        for b in groups:
            assert clash(a, b) == clash(b, a), (a, b)
    assert clash("StrengthAndDexterity", "Strength") and clash("StrengthAndDexterity", "Dexterity")
    assert clash("StrengthAndDexterity", "StrengthAndIntelligence")  # (Strength in both)
    assert not clash("StrengthAndDexterity", "Intelligence")
    assert clash("IncreasedAttackSpeedNoCastSpeed", "IncreasedCastSpeed")
    assert clash("MinionAndSpellDamageHybrid", "WandMoreSpellDamage")  # (its family key, WeaponCasterDamagePrefix)
    assert not clash("Strength", "Dexterity") and not clash("IncreasedLife", "Strength")
    assert exclusion_keys("IncreasedLife") == {"IncreasedLife"}


def test_the_0_5_rules_keep_one_key(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    for g in ATTRS:
        assert exclusion_keys(g) == {g}


def _ring_gear(monkeypatch, ring):
    from builder.search.context import Context, make_payload
    from builder.search.gear import Gear, SlotSpec

    monkeypatch.setenv("POE2_SEARCH_DESECRATED", "1")
    ctx = Context(make_payload(BuildRequest(level=95, class_name="Warrior", budget={"divines": 100000})))

    class _Build:
        def __init__(self, ctx):
            self.ctx, self.equipped, self.locked_slots = ctx, {}, set()

        def equip(self, slot, option, active=True):
            self.equipped[slot] = option
            return 0.0

    build = _Build(ctx)
    build.spent = lambda: 0.0
    gear = Gear(build, SlotSpec("Ring"), None, random.Random(0))
    gear.restriction = lambda slot: None
    return gear


@needs_10
def test_affix_keys_held_keys_and_the_exalt_rows(data, monkeypatch):
    ring = a_ring(data)
    gear = _ring_gear(monkeypatch, ring)
    strength = next(a for a in gear.pools.pool(ring) if a.pob_group == "Strength")
    hybrid = next(a for a in gear.desecrated_pools("bone").pool(ring) if a.pob_group == "StrengthAndDexterity")
    assert hybrid.group in held_keys([strength]) and strength.group in held_keys([hybrid])
    # an Exalt on a ring holding the Str+Dex hybrid can't add +Strength or +Dexterity
    assert not [m for m, _ in gear.pools._open_rows(ring, "Suffix", [hybrid], 0) if m["group"] in ATTRS]
    assert [m for m, _ in gear.pools._open_rows(ring, "Suffix", [strength], 0) if m["group"] == "Intelligence"]


@needs_10
def test_the_desecration_never_adds_the_str_dex_hybrid_beside_strength(data, monkeypatch):
    """A stand-in score paying for the hybrid: before ITEMS18 the Desecrated trial added it beside +Strength."""
    from builder import clock

    ring = a_ring(data)
    gear = _ring_gear(monkeypatch, ring)
    strength = next(a for a in gear.pools.pool(ring) if a.pob_group == "Strength" and a.tier == 1)
    gear.ctx.desecration_prices = {m: 1.0 for m in rares.desecrated.MATERIALS}
    gear.deltas = lambda slot, raws: [(1000.0 * r.count("to Strength and Dexterity") + 10.0 * r.count("Intelligence")
                                       + float(len(r)), {}) for r in raws]
    base = gear.ctx.bases_by_name[ring]
    found = gear.desecrated_trial("Ring 1", base, SimpleNamespace(level=82), 82, gear.pools, {"Prefix": 3, "Suffix": 3},
                                  [strength], 0.0, 1e9, clock.now() + 30)
    assert found is None or "to Strength and Dexterity" not in found.raw, found.raw
    # the control: without +Strength the same score takes the hybrid (the trial does run)
    bare = gear.desecrated_trial("Ring 1", base, SimpleNamespace(level=82), 82, gear.pools, {"Prefix": 3, "Suffix": 3},
                                 [], 0.0, 1e9, clock.now() + 30)
    assert bare is not None and "to Strength and Dexterity" in bare.raw


@needs_10
def test_check_request_refuses_a_picked_single_beside_its_hybrid():
    from builder import preview
    from builder.request import slot_picks

    base = dict(level=95, class_name="Warrior")
    data = preview.data_for(BuildRequest(**base), GameData())
    ring = a_ring(data)
    pick = {"slot": "Ring 1", "base": ring,
            "mods": [{"group": "Strength", "line": "Str line"}, {"group": "StrengthAndDexterity", "line": "Hybrid line"}]}
    found = " | ".join(slot_picks.check(BuildRequest(**base, slot_picks=[pick]), data))
    assert "Str line and Hybrid line can't both roll on one item" in found
    ok = {**pick, "mods": [pick["mods"][0], {"group": "Intelligence", "line": "Int line"}]}
    assert not [p for p in slot_picks.check(BuildRequest(**base, slot_picks=[ok]), data) if "share a game family" in p]


@needs_10
def test_the_astrid_alloy_pair_clashes_by_family():
    """(A67-336) The Astrid pair loop compares keys: AlloyCastSpeedGloves1 (IncreasedCastSpeedNoAttackSpeed: Cast +
    Attack Speed families) and AlloyAttackSpeedIfMissingWardRecently1 (AttackSpeedWhileMissingRunicWard: Attack Speed)
    are two PoB groups of one game family, so gloves can't hold both."""
    import inspect

    from builder.search import gear

    assert clash("IncreasedCastSpeedNoAttackSpeed", "AttackSpeedWhileMissingRunicWard")
    source = inspect.getsource(gear)
    assert "if first.group == second.group" not in source and "if second.group in first.keys" in source
