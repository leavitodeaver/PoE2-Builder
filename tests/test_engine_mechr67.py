"""MECHR67 (real PoB): damage that counted too high (the fresh audit's group 2), the rules that live in the engine. Every test
fails on 8c605c129 (scratch/mechr67/out: r_base.log, r2_base.log are its numbers)."""
from __future__ import annotations

import faulthandler
import types

import pytest

from builder.data import GameData
from builder.search import models, packs

WEAPON = "Adds 50 to 60 Physical Damage"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def item(base, *lines):
    return f"Rarity: RARE\nTest\n{base}\nItem Level: 82\nImplicits: 0\n" + "\n".join(lines) + "\n"


def build(engine, cls, asc, text, *items):
    engine.call("newBuild")
    engine.call("setLevel", level=92)
    engine.call("setClass", className=cls, ascendancy=asc)
    for slot, raw in items:
        engine.call("equip", slot=slot, fields=[], raw=raw)
    engine.call("addSkillGroup", text=text, main=True, fullDPS=True)


def stats(engine, *fields):
    got = engine.call("stats", fields=list(fields))
    return [got.get(f) for f in fields]


@pytest.mark.parametrize("supports", ["Spell Echo", "Zarokh's Refrain"])
def test_an_echo_makes_no_use_cheaper(engine, supports):
    """Row 2 (D102): Mana a second = Mana cost x uses, whatever the Repeats (before: divided by them). Zarokh's Refrain has a
    Cooldown: a use at most once in it."""
    build(engine, "Sorceress", "Stormweaver", f"Comet 20/0 1\n{supports} 1/0 1")
    speed, cost, a_second, repeats, cooldown = stats(engine, "Speed", "ManaCost", "ManaPerSecondCost", "Repeats", "Cooldown")
    assert repeats and repeats > 1
    assert a_second == pytest.approx(cost * (min(speed, 1 / cooldown) if cooldown else speed), rel=0.02)


def test_a_cooldown_is_not_a_use(engine):
    """Row 3 (D58): a skill at 0 uses a second is unused, with Hourglass' Cooldown too; one used on its Cooldown isn't."""
    build(engine, "Witch", "Infernalist", "Profane Ritual 20/0 1\nHourglass 1/0 1")
    speed, cooldown, unused = stats(engine, "Speed", "Cooldown", "LedgerNoUse")
    assert speed > 0 and cooldown > 0 and not unused
    engine.call("setAssumptions", mods=[models.raw_mod("Speed", "MORE", -100, "Profane Ritual")], fields=[])
    speed, cooldown, unused = stats(engine, "Speed", "Cooldown", "LedgerNoUse")
    assert speed == 0 and cooldown > 0 and unused == 1


def test_a_temporary_minion_line_passes_a_wolf_pack_by(engine):
    """Row 4 (D76): Companions revive, so "Temporary Minion Skills have +2 to Limit" isn't theirs."""
    limits = {}
    for name in ("Wolf Pack", "Raging Spirits"):
        for line in ("+10 to Strength", "Temporary Minion Skills have +2 to Limit of Minions summoned"):
            build(engine, "Witch", "Infernalist", f"{name} 20/0 1", ("Ring 1", item("Iron Ring", line)))
            limits[name, line[:3]] = next((models.Skill.of(x).summon or {}).get("limit")
                                          for x in engine.call("activeSkills")["skills"] if x.get("summon"))
    assert limits["Wolf Pack", "Tem"] == limits["Wolf Pack", "+10"]
    assert limits["Raging Spirits", "Tem"] == limits["Raging Spirits", "+10"] + 2


@pytest.mark.parametrize("skill, weapon, usable, refused", [
    ("Shield Wall", "Wooden Club", ("Vaal Tower Shield", "Hardwood Targe"), ("Leather Buckler",)),
    ("Shield Charge", "Wooden Club", ("Blazon Crest Shield",), ("Leather Buckler",)),
    ("Duplicity", "Glass Shank", ("Leather Buckler", "Hardwood Targe", "Glass Shank"), ("Vaal Tower Shield", "Twig Focus", None))])
def test_the_off_hand_a_skill_asks_for(engine, skill, weapon, usable, refused):
    """Row 7 (D114): "Armoured Shield" = not a Buckler; Duplicity = a Buckler, a Targe or a second Dagger."""
    for off in (*usable, *refused):
        line = WEAPON if off == weapon else "+50 to maximum Life"
        build(engine, "Warrior", "Titan", f"{skill} 20/0 1", ("Weapon 1", item(weapon, WEAPON)),
              *([("Weapon 2", item(off, line))] if off else []))
        dps, = stats(engine, "TotalDPS")
        said = next(s.get("offHandRefused") for s in engine.call("activeSkills")["skills"] if s.get("name") == skill)
        assert (dps or 0) > 0 and not said if off in usable else not dps and said, (skill, off)


def test_a_curse_is_weaker_on_the_map_s_magic_and_rare_monsters(engine):
    """Row 8 (D23): Flammability's gain on the map enemy is its Curse effect cut by packs.map_debuff_less."""
    got = {}
    for less in (0.0, packs.map_debuff_less(None)):
        for curse in (False, True):
            build(engine, "Sorceress", "Stormweaver", "Fireball 20/0 1")
            if curse:
                engine.call("addSkillGroup", text="Flammability 20/0 1", main=False, fullDPS=False)
            engine.call("resetConfig", boss={**packs.map_enemy_config(80), packs.DEBUFF_KEY: less})
            got[less, curse], = stats(engine, "TotalDPS")
    full, cut = (got[k, True] / got[k, False] - 1 for k in (0.0, packs.map_debuff_less(None)))
    assert got[0.0, False] == pytest.approx(got[packs.map_debuff_less(None), False])  # (nothing but the Curse moves)
    assert cut == pytest.approx(full * (1 - packs.map_debuff_less(None) / 100), rel=0.05) and cut < full


def test_a_skill_that_cannot_extract_impales_does_not(engine):
    """Row 9 (D5): the 1.0 flag cannot_extract_impale, on the stat set being scored."""
    bow = ("Weapon 1", item("Siege Crossbow", "Adds 40 to 60 Physical Damage"))
    build(engine, "Mercenary", "Witchhunter", "Glacial Bolt 20/0 1", bow)
    plain, = stats(engine, "LedgerImpaleExtract")
    build(engine, "Mercenary", "Witchhunter", "Glacial Bolt 20/0 1\nCrystalline Shards 1/0 1", bow)
    held, = stats(engine, "LedgerImpaleExtract")
    assert plain and not held


def test_innervate_halves_the_chance_to_shock(engine):
    """Row 10 (D29): "50% less chance to Shock" (support_innervate_chance_to_shock_+%_final)."""
    got = {}
    for support in ("", "\nInnervate 1/0 1"):
        build(engine, "Sorceress", "Stormweaver", "Arc 20/0 1" + support)
        got[support] = max(v or 0 for v in stats(engine, "ShockChancePerHit", "ShockChance"))
    assert got["\nInnervate 1/0 1"] == pytest.approx(got[""] / 2, rel=0.02)
