"""ITEMS17 (MAINFIX1's finding, the manager's 16 Dec row 1: an OVERCOUNT): one natural affix per GAME family on a rare.

PoB's mod groups (the game's ModType) are finer than the game's families (Mods.Families): a Talisman's "chance to gain an
additional Endurance Charge" and "... Power Charge" are two PoB groups but one family, AdditionalChargeChance, so the rare
search could put both on one Talisman, which the game can't roll (live trade, 16 Dec: 2,243 / 2,512 Talismans with one
line each, 0 with both). rares.GAME_FAMILY_GROUPS maps such groups to their family under 1.0. Pure: no PoB."""

from __future__ import annotations

import collections
import json
import os
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, GearTier
from builder.search import rares
from builder.search.rares import FAMILY_OF_GROUP, GAME_FAMILY_GROUPS, AffixPools, exclusion_group

TABLES = Path(__file__).resolve().parent.parent / "data" / "game-27404403" / "tables"
ON_10 = (os.environ.get("POE2_RULES") or "1.0").strip() != "0.5"
needs_10 = pytest.mark.skipif(not ON_10, reason="the game-family table is a 1.0 rule (0.5 keeps PoB's groups)")
ENDURANCE, POWER = "AdditionalEnduranceChargeChance", "AdditionalPowerChargeChance"
# groups whose rows sit in TWO game families: one exclusion key can't hold them (routed to SEARCH-B: a set check)
MULTI_FAMILY = {"AttributeIncreasedLocalPhysicalDamageHybrid", "DexterityAndIntelligence", "StrengthAndDexterity",
                "StrengthAndIntelligence", "IncreasedAttackSpeedNoCastSpeed", "IncreasedCastSpeedNoAttackSpeed",
                "CompanionAndLocalAttackSpeed", "LocalAttackSpeedAndAttackSpeedWithCompanion",
                "ManaCostEfficiencyIfDodgeRolledRecently", "AbyssMinionAndMoreSpellDamageHybridWand",
                "MinionAndSpellDamageHybrid"}


def rows(name: str) -> list[dict]:
    data = json.loads((TABLES / name).read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data["rows"]


@pytest.fixture(scope="module")
def data():
    return GameData()


def pools(data, gear_tier=GearTier.ENDGAME):
    ctx = SimpleNamespace(data=data, bases_by_name={b["name"]: b for b in data.bases},
                          request=BuildRequest(name="t", budget={"gear_tier": gear_tier}))
    return AffixPools(ctx)


def weight(mod: dict, tags: set[str]) -> int:
    return next((v for k, v in zip(mod["weightKey"], mod["weightVal"]) if k in tags), 0)


@needs_10
@pytest.mark.skipif(not TABLES.exists(), reason="game tables 27404403 not extracted")
def test_the_table_is_the_game_data_and_only_two_family_hybrids_still_clash(data):
    families = rows("ModFamily.json")
    family_of = {m["Id"]: {families[f]["Id"] for f in m.get("Families") or []} for m in rows("Mods.json")}
    pool = [m for s in ("Item", "Desecrated") for m in data.mods[s] if m.get("type") in ("Prefix", "Suffix")]
    by_group = collections.defaultdict(list)
    for m in pool:
        by_group[m["group"]].append(m)
    # every mapped group: each of its rows carries exactly that one family
    for family, groups in GAME_FAMILY_GROUPS.items():
        for g in groups:
            assert by_group.get(g), (family, g)
            assert all(family_of[m["id"]] == {family} for m in by_group[g]), (family, g)
    # no family key is another group's own name (a key collision would join unrelated lines)
    assert not {k for k in GAME_FAMILY_GROUPS if k in by_group and k not in GAME_FAMILY_GROUPS[k]}
    # rescan every base: what still puts two lines of one game family on one base is a two-family hybrid only
    for base in data.bases:
        tags, keys = set(base["tags"]), collections.defaultdict(set)
        for m in pool:
            if weight(m, tags) > 0:
                for f in family_of[m["id"]]:
                    keys[f].add(exclusion_group(m["group"]))
        for f, k in keys.items():
            if len(k) > 1:
                assert k & MULTI_FAMILY, (f, base["name"], sorted(k))


@needs_10
def test_a_talismans_endurance_and_power_charge_lines_are_one_key(data):
    assert exclusion_group(ENDURANCE) == exclusion_group(POWER) == "AdditionalChargeChance"
    talisman = next(b["name"] for b in data.bases if b["type"] == "Talisman" and not b.get("hidden"))
    pool = pools(data).pool(talisman)
    charge = [a for a in pool if a.pob_group in (ENDURANCE, POWER)]
    assert {a.pob_group for a in charge} == {ENDURANCE, POWER}, [a.id for a in pool]
    assert {a.group for a in charge} == {"AdditionalChargeChance"}
    # an Exalt on a Talisman holding the Endurance line can't add the Power one
    endurance = next(a for a in charge if a.pob_group == ENDURANCE)
    open_rows = pools(data)._open_rows(talisman, "Suffix", [endurance], 0)
    assert not [m for m, _ in open_rows if m["group"] in (ENDURANCE, POWER)]
    # and the odds of the Power line on a bare Talisman count the Power rows only, not its family's Endurance rows
    power = next(a for a in charge if a.pob_group == POWER)
    rows_ = pools(data)._open_rows(talisman, "Suffix", [], 0)
    total = sum(w for _, w in rows_)
    mine = sum(w for m, w in rows_ if m["group"] == POWER and int(m.get("level") or 0) >= power.level)
    assert pools(data).exalt_share(talisman, power, []) == pytest.approx(mine / total)


def test_unmapped_groups_and_the_0_5_rules_keep_pobs_groups(monkeypatch):
    for kept in ("IncreasedLife", "FireResistance", "StrengthAndDexterity", "IncreasedAttackSpeedNoCastSpeed"):
        assert exclusion_group(kept) == kept
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert exclusion_group(ENDURANCE) == ENDURANCE and exclusion_group(POWER) == POWER
    assert exclusion_group("GlobalIncreaseSpellSkillGemLevelWeapon") == rares.SKILL_LEVEL_FAMILY  # (as before)
    assert set(FAMILY_OF_GROUP) == {g for gs in GAME_FAMILY_GROUPS.values() for g in gs}


@needs_10
def test_the_rare_fill_never_puts_both_charge_lines_on_a_talisman():
    """A stand-in score that pays for both lines: before ITEMS17 the fill took both (two PoB groups)."""
    from builder import clock
    from builder.search.context import Context, make_payload
    from builder.search.gear import Gear, SlotSpec

    talisman = next(b["name"] for b in GameData().bases if b["type"] == "Talisman" and not b.get("hidden"))
    ctx = Context(make_payload(BuildRequest(
        level=95, class_name="Druid", budget={"divines": 100000},
        slot_picks=[{"slot": "Weapon 1", "base": talisman,
                     "mods": [{"group": ENDURANCE, "line": "chance to gain an additional Endurance Charge"}]}])))
    assert not ctx.compiled.errors, ctx.compiled.errors

    class _Build:
        def __init__(self, ctx):
            self.ctx, self.equipped, self.locked_slots = ctx, {}, set()

        def equip(self, slot, option, active=True):
            self.equipped[slot] = option
            return 0.0

    build = _Build(ctx)
    build.spent = lambda: 0.0
    gear = Gear(build, SlotSpec("Talisman"), None, random.Random(0))
    gear.restriction = lambda slot: None
    gear.deltas = lambda slot, raws: [(1000.0 * r.count("additional Power Charge") + float(len(r)), {}) for r in raws]
    rare = gear.build_rare("Weapon 1", clock.now() + 30)
    assert rare is not None
    assert "additional Endurance Charge" in rare.raw  # (the pick)
    assert "additional Power Charge" not in rare.raw, rare.raw


@needs_10
def test_check_request_refuses_two_picked_lines_of_one_family():
    from builder import preview
    from builder.request import slot_picks

    base = dict(level=95, class_name="Druid")
    data = preview.data_for(BuildRequest(**base), GameData())
    talisman = next(b["name"] for b in data.bases if b["type"] == "Talisman" and not b.get("hidden"))
    pick = {"slot": "Weapon 1", "base": talisman,
            "mods": [{"group": ENDURANCE, "line": "Endurance line"}, {"group": POWER, "line": "Power line"}]}
    found = " | ".join(slot_picks.check(BuildRequest(**base, slot_picks=[pick]), data))
    assert "Endurance line and Power line can't both roll on one item" in found
    one = {**pick, "mods": pick["mods"][:1]}
    assert not [p for p in slot_picks.check(BuildRequest(**base, slot_picks=[one]), data) if "game family" in p]
