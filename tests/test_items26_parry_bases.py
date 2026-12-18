"""ITEMS26 (GEMR24 / GEMR25, an UNDERCOUNT): 1.0's Flourished / Balanced Longsword and Parrying Dagger grant Parry
through a stat implicit PoB's 1.0 export doesn't write; items10.PARRY_BASES_10 adds "Grants Skill: Parry" (the dagger's
in the off hand only) and shield_skill_level_10 scales PoB's buckler Parry to the weapon's own (PARRY_WEAPON_MULT_10)."""
from __future__ import annotations

from pathlib import Path

import pytest

from builder.search import items10
from builder.search.rares import rare_text

_ROOT = Path(__file__).resolve().parents[1]
# (ITEMS27) pbexport-8 b361bb792's game weapon Parry (engine/data10_parry.lua) and 2fb3a7ecf's crossbow row fix at load
# (engine/data10_patch.lua WEAPON_ROWS_10): the tests below check whichever state the branch is in
WEAPON_PARRY_LANDED = (_ROOT / "engine" / "data10_parry.lua").exists()
XBOW_ROW_FIXED_AT_LOAD = "WEAPON_ROWS_10" in (_ROOT / "engine" / "data10_patch.lua").read_text(encoding="utf-8")
SWORD = {"name": "Flourished Longsword", "type": "Two Hand Sword"}
DAGGER = {"name": "Parrying Dagger", "type": "Dagger"}


def test_the_three_bases_grant_parry_under_1_0_only(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    for base in (SWORD, {"name": "Balanced Longsword", "type": "Two Hand Sword"}, DAGGER):
        got = items10.parry_grant_10(base)["implicit"].split("\n")
        assert got == ["Grants Skill: Parry"], base
        assert items10.parry_grant_10(items10.parry_grant_10(base)) == items10.parry_grant_10(base)  # (once)
    kept = items10.parry_grant_10({**SWORD, "implicit": "Some line"})["implicit"].split("\n")
    assert kept == ["Some line", "Grants Skill: Parry"]
    assert "implicit" not in items10.parry_grant_10({"name": "Shortsword", "type": "One Hand Sword"})
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "implicit" not in items10.parry_grant_10(SWORD)


def test_the_game_data_bases_carry_it(monkeypatch):
    from builder.data import GameData

    monkeypatch.setenv("POE2_RULES", "1.0")
    try:
        bases = {b["name"]: b for b in GameData().bases}
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    for name in items10.PARRY_BASES_10:
        if name in bases:
            assert (bases[name].get("implicit") or "").split("\n").count("Grants Skill: Parry") == 1, name


def test_the_dagger_grants_it_in_the_off_hand_only(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    dagger = items10.parry_grant_10(DAGGER)
    assert "Grants Skill: Parry" in rare_text("Weapon 2", dagger, 80, []).split("\n")
    assert "Grants Skill: Parry" in rare_text("Weapon 2 Swap", dagger, 80, []).split("\n")
    assert "Grants Skill: Parry" not in rare_text("Weapon 1", dagger, 80, []).split("\n")
    sword = items10.parry_grant_10(SWORD)
    assert "Grants Skill: Parry" in rare_text("Weapon 1", sword, 80, []).split("\n")


def test_the_parry_hit_follows_the_weapons_own_table(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    sword = rare_text("Weapon 1", items10.parry_grant_10(SWORD), 80, [])
    dagger = rare_text("Weapon 2", items10.parry_grant_10(DAGGER), 80, [])
    buckler = "Rarity: Rare\nOptimizer Weapon 2\nLeather Buckler\nImplicits: 1\nGrants Skill: Parry"
    assert items10.parry_weapon_mult_10([sword])[0] == "two-hand sword"
    assert items10.parry_weapon_mult_10([dagger])[0] == "dagger"
    assert items10.parry_weapon_mult_10([buckler]) is None  # (PoB's own Parry)
    assert items10.parry_weapon_mult_10([dagger, buckler]) is None
    assert items10.parry_weapon_mult_10(["Rarity: Rare\nx\nFlourished Longsword"]) is None  # (no grant line)
    # level 20 multipliers from the game data: buckler 1.71, two-hand sword 1.45, dagger 0.87
    assert items10.SHIELD_SKILL_MULT_10["Parry"][19] == 1.71
    assert items10.PARRY_WEAPON_MULT_10["two-hand sword"][19] == 1.45 and items10.PARRY_WEAPON_MULT_10["dagger"][19] == 0.87
    monkeypatch.setattr("builder.search.models.pob_data_05", lambda: False)
    mods, rows = items10.shield_skill_level_10([{"name": "Parry", "gemLevel": 1}], [sword])
    assert len(mods) == 1 and len(rows) == 1 and "two-hand sword" in rows[0]["label"]
    assert "-23% more" in rows[0]["value"]  # (0.50 / 0.65 - 1 at level 1)
    mods, rows = items10.shield_skill_level_10([{"name": "Parry", "gemLevel": 1}], [buckler])
    assert not mods  # (a buckler's level-1 Parry is PoB's own: nothing changes)


def test_a_weapons_own_parry_skill_is_not_scaled_again(monkeypatch):
    """ITEMS27 (A67-432, the manager's decision): pbexport-8's game weapon Parry (ParrySwordTwoHandPlayer /
    ParryDaggerPlayer, named "Parry", its own table) gets no PARRY_WEAPON_MULT_10 scaling and no level row; PoB's
    buckler ParryPlayer still does."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr("builder.search.models.pob_data_05", lambda: False)
    sword = rare_text("Weapon 1", items10.parry_grant_10(SWORD), 80, [])
    dagger = rare_text("Weapon 2", items10.parry_grant_10(DAGGER), 80, [])
    for raw, skill_id in ((sword, "ParrySwordTwoHandPlayer"), (dagger, "ParryDaggerPlayer")):
        mods, rows = items10.shield_skill_level_10([{"name": "Parry", "gemLevel": 1, "skillId": skill_id}], [raw])
        assert not mods and not rows, skill_id
        mods, rows = items10.shield_skill_level_10([{"name": "Parry", "gemLevel": 1, "skillId": "ParryPlayer"}], [raw])
        assert len(mods) == 1 and "more" in rows[0]["value"], skill_id  # (a ParryPlayer stand-in: still scaled)
    buckler = "Rarity: Rare\nOptimizer Weapon 2\nLeather Buckler\nImplicits: 1\nGrants Skill: Level 5 Parry"
    mods, rows = items10.shield_skill_level_10([{"name": "Parry", "gemLevel": 1, "skillId": "ParryPlayer"}], [buckler])
    assert len(mods) == 1 and "stated level 5" in rows[0]["label"]


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_pob_grants_parry_from_the_weapons(engine, monkeypatch):
    """The probe: PoB (1.0 overlay) lists Parry once a rare Flourished Longsword is worn, and from a Parrying Dagger in the
    off hand, not in the main hand; with the sword, PoB computes a Parry hit (no shield needed)."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    from builder.data import GameData

    bases = {b["name"]: b for b in GameData().bases}

    def parry_rows():
        return [s for s in engine.call("activeSkills")["skills"] if s.get("name") == "Parry"]

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    assert not parry_rows()
    engine.call("equip", slot="Weapon 1", fields=[], raw=rare_text("Weapon 1", bases["Flourished Longsword"], 80, []))
    sword_rows = parry_rows()
    print("PROBE sword", sword_rows)
    assert sword_rows, "a worn Flourished Longsword grants Parry"

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw=rare_text("Weapon 1", bases["Parrying Dagger"], 80, []))
    main_rows = parry_rows()
    engine.call("equip", slot="Weapon 2", fields=[], raw=rare_text("Weapon 2", bases["Parrying Dagger"], 80, []))
    off_rows = parry_rows()
    print("PROBE dagger main", main_rows, "off", off_rows)
    assert not main_rows and off_rows
    if WEAPON_PARRY_LANDED:
        # (ITEMS27, A67-432) with pbexport-8 b361bb792 merged, each weapon parries with the game's own skill, enabled,
        # and shield_skill_level_10 leaves it as it is (PARRY_BUCKLER_ID_10)
        assert not any(r.get("disabled") for r in sword_rows + off_rows)
        assert {r.get("skillId") for r in sword_rows} == {"ParrySwordTwoHandPlayer"}
        assert {r.get("skillId") for r in off_rows} == {"ParryDaggerPlayer"}
        assert items10.shield_skill_level_10(sword_rows, [
            rare_text("Weapon 1", items10.parry_grant_10(bases["Flourished Longsword"]), 80, [])]) == ([], [])
    else:
        # (POE2T31666) without it PoB lists the granted Parry (the buckler's ParryPlayer) but DISABLES it: its statSet
        # has baseFlags shieldAttack (CalcActiveSkill 500), so the parry plan (which skips disabled skills) gets none
        assert all(r.get("disabled") for r in sword_rows + off_rows)


def test_the_watcher_in_the_dark_is_offered_under_1_0(monkeypatch):
    """ITEMS26 (GEMR24 / 25): The Watcher in the Dark is a tool unique (only_1_0), not only a preview row, so a plain 1.0
    search can wear it and reach its Lightless Stalker."""
    from builder.data import tool_uniques, tool_uniques_for_rules

    monkeypatch.setenv("POE2_RULES", "1.0")
    row = next(u for u in tool_uniques() if u["name"] == "The Watcher in the Dark")
    assert row["only_1_0"] and row["base"] == "Rotwood Oar"
    assert "Grants Skill: Level (1-20) Lightless Stalker" in row["raw"] and "(10-20)% reduced Cast Speed" in row["raw"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert all(u["name"] != "The Watcher in the Dark" for u in tool_uniques_for_rules())
    monkeypatch.setenv("POE2_RULES", "1.0")
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    try:
        ctx = Context(make_payload(BuildRequest(main_skill="Lightless Stalker")))
    except (FileNotFoundError, ValueError) as error:
        pytest.skip(f"no 1.0 search context: {error}")
    assert ("unique", "The Watcher in the Dark", None) in ctx.granted_by.get("Lightless Stalker", [])


def test_pob_wears_the_watcher_and_grants_lightless_stalker(engine, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    from builder.data import tool_uniques_for_rules

    row = next(u for u in tool_uniques_for_rules() if u["name"] == "The Watcher in the Dark")
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", fields=[], raw="Rarity: UNIQUE\n" + row["raw"])
    names = {s.get("name") for s in engine.call("activeSkills")["skills"]}
    print("PROBE watcher", sorted(n for n in names if n))
    assert "Lightless Stalker" in names


def test_a_copy_on_runeforged_sturdy_crossbow_takes_the_games_row(monkeypatch):
    """ITEMS26 (MECHR26's hidden-lightning rows): PoB's 1.0 overlay writes the base's LightningMax twice (230, then 67:
    Lua keeps 67); a copy on it (Gatecrasher's anvil base) carries weapon_bases_10's whole row (Lightning 25-297)."""
    from builder.pob import data10
    from builder.search import base_variants

    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(data10, "active", lambda: True)
    copy = {"name": "Gatecrasher", "base": "Runeforged Sturdy Crossbow",
            "raw": "Gatecrasher\nRuneforged Sturdy Crossbow\nImplicits: 0\n+10 to Strength"}
    out = base_variants.weapon_row_copies("Gatecrasher", copy)
    assert out and len(out) == 1
    lines = out[0]["raw"].split("\n")
    assert "LedgerWeaponBase:LightningMin 25" in lines and "LedgerWeaponBase:LightningMax 297" in lines
    assert "+10 to Strength" in lines
    monkeypatch.setattr(data10, "active", lambda: False)  # (off the overlay base_10 already applies the row)
    assert base_variants.weapon_row_copies("Gatecrasher", copy) is None


def test_pob_reads_the_crossbows_fixed_row(engine, monkeypatch):
    """The probe: on the overlay, PoB's own Runeforged Sturdy Crossbow row hits for less Lightning than the game's row
    the copy carries (25-67 vs 25-297)."""
    from builder.search.items10 import weapon_bases_10

    monkeypatch.setenv("POE2_RULES", "1.0")
    row = weapon_bases_10()["Runeforged Sturdy Crossbow"]
    plain = "Rarity: Rare\nTest Crossbow\nRuneforged Sturdy Crossbow\nItem Level: 82\nImplicits: 0"
    fixed = plain + "\n" + "\n".join(f"LedgerWeaponBase:{k} {v:g}" if isinstance(v, float) else f"LedgerWeaponBase:{k} {v}"
                                     for k, v in row.items() if k.endswith(("Min", "Max")) or k in (
                                         "AttackRateBase", "CritChanceBase", "Range"))
    hits = []
    for raw in (plain, fixed):
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("equip", slot="Weapon 1", raw=raw, fields=[])
        engine.call("addSkillGroup", text="Rapid Shot 20/0 1", main=True)
        hits.append(engine.call("stats", fields=["MainHand.LightningHitAverage", "MainHand.PhysicalHitAverage"]))
    print("PROBE xbow", hits)
    lightning = [float(h.get("MainHand.LightningHitAverage") or 0) for h in hits]
    if XBOW_ROW_FIXED_AT_LOAD:
        # (ITEMS27; PBEXPORT9 2fb3a7ecf puts PoB's own row right at load: plain is right, the copy's absolute row the same)
        assert lightning[0] > 0 and lightning[1] == pytest.approx(lightning[0], rel=0.01)
    else:
        assert lightning[1] > 2 * lightning[0] > 0
