"""GAP4 (11 Dec 2026): every 0.5 -> 1.0 correction over PoB's data follows the 1.0 PoB data overlay through ONE helper,
models.pob_data_05() (GAP3's): applied once while PoB's data is 0.5's, not at all over the overlay (which already holds
1.0's numbers), so no correction applies twice. Plus the reworked Bounty's flat charges, counted once."""
from __future__ import annotations

from pathlib import Path

import pytest

from builder.search import models
from builder.search.models import Skill


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    return monkeypatch


def both(monkeypatch, call):
    """(call() with PoB's 0.5 data, call() over the 1.0 overlay)."""
    monkeypatch.setattr(models, "POB_DATA_05", True)
    old = call()
    monkeypatch.setattr(models, "POB_DATA_05", False)
    return old, call()


def test_burst_nova_once(rules10):
    from builder.search import r10_mechb3

    spark = Skill(name="Spark", spell=True)
    old, new = both(rules10, lambda: r10_mechb3.burst_nova_model(spark, [{"name": "Nova Projectiles II"}]))
    assert len(old[0]) == 1 and old[0][0]["value"] == pytest.approx(100.0)
    assert new == ([], [])


def test_granted_skills_once(rules10):
    from builder.search import r10_mechb3

    skills = [Skill("Coiling Bolts", 1, spell=True), Skill("Starfall", 2, spell=True)]
    old, new = both(rules10, lambda: r10_mechb3.granted_skills_10(skills))
    assert len(old[0]) == 1 + 6
    assert new == ([], [])


def test_cast_time_once(rules10):
    rules10.setattr(models, "POB_DATA_05", True)
    assert models.cast_time_10(Skill("Snap", 1, spell=True, cast_time=0.5)).cast_time == pytest.approx(0.75)
    rules10.setattr(models, "POB_DATA_05", False)
    # (over the overlay a 0.5-looking time isn't PoB's 0.5 data: left as read)
    assert models.cast_time_10(Skill("Snap", 1, spell=True, cast_time=0.5)).cast_time == pytest.approx(0.5)


def test_totem_place_cost_once(rules10):
    old, new = both(rules10, lambda: models.totem_place_cost_1_0("Shockwave Totem")[0])
    assert old == pytest.approx(0.3) and new == 1.0


def test_alt_keep_once(rules10):
    old, new = both(rules10, lambda: models.alt_keep_10("Hammer of the Gods", 20.0))
    assert old == pytest.approx(8.0) and new == pytest.approx(20.0)


def test_rampage_once(rules10):
    from builder.search import r10_mechc2

    old, new = both(rules10, lambda: r10_mechc2.rampage_mods("Rampage"))
    assert old[0][0]["value"] == pytest.approx(6.0)
    assert new == ([], [])


def test_combo_finisher_once(rules10):
    from builder.search import r10_mechc2

    rules = {"Combo Finisher I": {"stats": {"support_combo_finisher_required_number_of_combo_stacks": 3}}}
    old, new = both(rules10, lambda: r10_mechc2.combo_finisher_mods("Spark", ["Combo Finisher I"], rules))
    assert old[0][0]["value"] == pytest.approx((1.4 / 1.25 - 1) * 100)
    assert new == ([], [])


def test_mysticism_cancels_the_05_increased_only_over_05_data(rules10):
    from builder.search import recovery

    def call():
        return recovery.mysticism_10({"ManaCost": 0.0}, "Spark", ["Mysticism I"])

    old, new = both(rules10, call)
    assert [m["scale"] for m in old[0]] == [-30.0, recovery.MYSTICISM_10["Mysticism I"]]
    assert [m["scale"] for m in new[0]] == [recovery.MYSTICISM_10["Mysticism I"]]
    assert "no 0.5 increased" in new[1][0]["basis"]


def test_the_05_rules_never_apply_them(monkeypatch):
    from builder.search import r10_mechc2

    monkeypatch.setenv("POE2_RULES", "0.5")
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert r10_mechc2.rampage_mods("Rampage") == ([], [])
    assert models.totem_place_cost_1_0("Shockwave Totem")[0] == 1.0
    assert models.alt_keep_10("Hammer of the Gods", 50.0) == 50.0


def test_vanguard_reads_the_1_0_table_by_level():
    """(GAP2's VANGUARD rows) the 1.0 files' per-level table (27312575 GrantedEffectStatSetsPerLevel), above 20 too."""
    from pathlib import Path

    from builder.search import recovery, support10_data

    folder = Path(__file__).resolve().parents[1] / "data" / "game-27312575"
    if not (folder / "tables" / "GrantedEffectStatSetsPerLevel.json").exists():
        pytest.skip("the 1.0 export isn't in this checkout's data")
    got = {lv: support10_data.support_level_stats("Vanguard I", lv, folder)[0] for lv in (1, 10, 20, 21, 40)}
    assert [got[lv]["gain_X_guard_on_stun"] for lv in (1, 10, 20, 21, 40)] == [10, 28, 66, 70, 146]
    assert [got[lv]["gain_X_guard_on_heavy_stun"] for lv in (1, 10, 20, 21, 40)] == [10, 100, 200, 210, 400]
    two = support10_data.support_level_stats("Vanguard II", 20, folder)[0]
    assert two["gain_X_guard_on_heavy_stun"] == 300
    if support10_data.newest_game_dir().name == "game-27312575":
        assert recovery.vanguard_10_amounts("Vanguard I", 10) == (28.0, 100.0)
        assert recovery.vanguard_10_amounts("Vanguard II", 25) == (86.0, 375.0)


def test_dexterity_accuracy_is_the_games_1_0_six(monkeypatch):
    """(GAP2's DEX_ACCURACY_USER row) 1.0's Dexterity keyword says +6 (0.5's +8, the user's ruling): no override under 1.0,
    the +8 a row; 0.5 rules keep +8."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.dex_accuracy_mods([], 100.0)
    assert mods == [] and "+200 Accuracy" in notes[0]["basis"] and notes[0]["value"] == "PoB's"
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.dex_accuracy_mods([], 100.0)[0][0]["value"] == 8.0


def test_pob_data_files_are_the_overlays_when_active(monkeypatch, tmp_path):
    """data10.pob_data_file: the active overlay's copy where it holds the file, vendor PoB's otherwise; so mechd10's Bleed
    base reads the overlay's 1800 (no second x2 over 1.0 data) and vendor's 900 without it."""
    from builder import POB_DIR
    from builder.pob import data10
    from builder.search import mechd10

    (tmp_path / "Data").mkdir()
    (tmp_path / "Data" / "Misc.lua").write_text('["BleedingHitDamagePercentPerMinute"] = 1800,\n', encoding="utf-8")
    monkeypatch.setattr(data10, "active", lambda: True)
    monkeypatch.setattr(data10, "overlay_dir", lambda: tmp_path)
    assert data10.pob_data_file("Misc.lua") == tmp_path / "Data" / "Misc.lua"
    assert data10.pob_data_file("Skills/spectre.lua") == POB_DIR / "src" / "Data" / "Skills" / "spectre.lua"
    assert mechd10.pob_bleed_per_minute() == 1800.0
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert mechd10.bleed_magnitude_mods() == ([], [])  # (factor 1: nothing added over 1.0 data)
    monkeypatch.setattr(data10, "active", lambda: False)
    assert data10.pob_data_file("Misc.lua") == POB_DIR / "src" / "Data" / "Misc.lua"
    assert mechd10.pob_bleed_per_minute() == 900.0


def test_supports_read_their_1_0_stat_ids(monkeypatch):
    """(GAP2 ledger rows 58-60) over PoB's 1.0 data Practical Magic, Thrill of the Kill and Retaliate carry 1.0 stat ids
    (27312575); their ledger entries read them (else 0: an UNDERCOUNT)."""
    from tests.test_gemb1 import BOSS, PM

    monkeypatch.delenv("POE2_RULES", raising=False)
    pm10 = {k: v for k, v in PM.items() if "grant_spell_damage" not in k}
    pm10["support_stunning_magic_grant_spell_damage_+%_final_buff_on_heavy_stunning"] = 15
    axe = Skill("Boneshatter", group=1, attack=True, support_stats=pm10)
    rate = models.heavy_stun_rate(BOSS)[0]
    mods, _ = models.gem_stat_model([axe], stats=BOSS, main=axe)
    assert mods[0]["line"] == "1% more Spell Damage"
    assert mods[0]["scale"] == pytest.approx(15 * min(1.0, 8 * rate), rel=1e-4)
    thrill = {"support_thrill_of_the_kill_buff_grant_%_added_lightning_damage": 25,
              "support_thrill_of_the_kill_buff_base_duration_ms": 8000}
    attack = Skill("Lightning Arrow", group=1, attack=True, support_stats=thrill)
    # (TRAIN178: RECHECK4 a3f3adf23, 1.0 Thrill needs a Shocked Culled target: Shocked on every hit here)
    mods, _ = models.gem_stat_model([attack], main=attack, stats={models.CULLS_STAT: 1 / 25, "ShockChanceOnHit": 100.0})
    assert [(m["line"], round(m["scale"], 6)) for m in mods] == [("Gain 1% of Damage as Extra Lightning Damage", 8.0)]
    strike = Skill("Falling Thunder", group=1, attack=True,
                   support_stats={"support_max_attack_damage_+%_final_if_current_poise_is_nonzero": 35})
    mods, notes = models.gem_stat_model([strike], main=strike, stats={})
    assert mods == [] and "no buildup source" in notes[0]["basis"]  # (read, and 0 without a buildup source)


def test_remnant_recently_regen_reads_the_builds_remnants():
    """(GAP4, 1.0 Arcane / Vigorous Remnants) N% of the pool a second for the share of the fight a Remnant was collected in
    the past 4 s, at the build's own collected Remnants; no Remnant: 0, said."""
    import math

    from builder.search import recovery

    line = "Regenerate 2% of maximum Life per second if you have collected a Remnant Recently"
    income = recovery.Income()
    recovery.remnant_income(income, {}, {"Life": 1000, "Mana": 500}, [line], hits=0, crits=0, ailment_share=0,
                            ailment_how="", enemies=0, others=(0.25, "Into the Breach"))
    share = 1 - math.exp(-4 * 0.25)
    assert income.rates["LifeRemnantRecovery"] == pytest.approx(0.02 * 1000 * share)
    assert income.rates["ManaRemnantRecovery"] == 0
    none = recovery.Income()
    recovery.remnant_income(none, {}, {"Life": 1000}, [line], hits=0, crits=0, ailment_share=0, ailment_how="",
                            enemies=0)
    assert none.rates["LifeRemnantRecovery"] == 0 and any("makes no Remnant" in p for p in none.parts)


def test_banner_removes_ailments_at_its_placements():
    """(GAP4, 1.0 Reinforced Rallying) each Banner placement is an Ignite removal and cuts the build's own Poison."""
    import math

    from builder.search import r10_models10

    line = ["Remove all Damaging Ailments on you when you place a Banner"]
    out = r10_models10.banner_removals({}, line, lambda: (0.1, "War Banner"))
    assert out["Ignite"][0] == pytest.approx(0.1) and out["Ignite"][1].startswith("your next Banner")
    both = r10_models10.banner_removals({"Ignite": (0.2, "your next Warcry")}, line, lambda: (0.1, "x"))
    assert both["Ignite"][0] == pytest.approx(0.3)
    assert r10_models10.banner_removals({}, ["other"], lambda: (0.1, "x")) == {}
    scale, _ = r10_models10.banner_poison_scale(line, lambda: (0.5, "x"), 2.0)
    assert scale == pytest.approx((1 - math.exp(-1.0)) / 1.0)
    assert r10_models10.banner_poison_scale(line, lambda: (0.0, "none"), 2.0)[0] == 1.0


def test_banner_place_rate_without_a_banner():
    from types import SimpleNamespace

    from builder.search import assumptions

    build = SimpleNamespace(call=lambda what, **_: {"groups": [{"enabled": True, "gems": [{"name": "Fireball"}]}]})
    assert assumptions.banner_place_rate(build, "Fireball")[0] == 0.0


def test_frostfire_reads_its_1_0_values_from_the_data(monkeypatch):
    """(GAP4) Over PoB's 1.0 data Frostfire carries ignite_effect_+%_final_against_frozen_enemies 25 (0.5: 50) and the new
    per-consumption stat 25: base and per come from the gem; PoB's 25% vs Frozen cancelled. A one-Freeze-in-10-s boss, a
    4 s Ignite: 40% of the fight at 25 + 3 x 25 = 100% more."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.frostfire_10(25, 0.1, 4.0, "Fireball", per_10=25)
    cancel, boost = mods
    assert cancel["value"] == pytest.approx(100 / 1.25 - 100, abs=0.01) and cancel["enemyCondition"] == "Frozen"
    assert boost["value"] == pytest.approx(40.0) and "the gem's own 1.0 values" in notes[0]["basis"]
    other, _ = models.frostfire_10(25, 0.1, 4.0, "Fireball", per_10=40)  # (a data value, not the constant)
    assert other[1]["value"] == pytest.approx(0.4 * (25 + 3 * 40))


def test_1_0_gem_names_on_bare_name_lookups():
    """(GAP4 item 4) the gems 1.0 renames by a numeral are found under the name PoB's 1.0 data gives them."""
    from builder.search import assumptions, conditions

    assert assumptions.SIPHONING["Mark of Siphoning I"] == ("Mana",)
    assert conditions.MARK_BREAK_TAKEN_10["Mark for Death I"] == 30.0
    assert conditions.has_gem({"Jagged Ground"}, conditions.JAGGED_I_NAMES)


def test_support_row_finds_a_renamed_gem_in_the_1_0_export(monkeypatch):
    from builder.search import support10_data

    gem = {"BaseItemType": 0, "GemEffects": []}
    monkeypatch.setattr(support10_data, "_by_name", lambda folder: {"Practical Magic": gem})
    seen = []
    monkeypatch.setattr(support10_data, "_table", lambda folder, name: seen.append(name) or [])
    support10_data.support_row("Practical Magic I", folder="x")
    assert seen  # (found under its 1.0 name: the row is read)


def test_zerphis_base_move_names_the_base_pob_holds(monkeypatch):
    from builder.search import items10

    moves = items10.BASE_MOVES_10["Zerphi's Serape"][0]
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert items10.pob_base_names_10(moves) == moves
    monkeypatch.setattr(models, "POB_DATA_05", False)
    got = items10.pob_base_names_10(moves)
    assert got["Scalper's Jacket"] == "Reckoner Jacket"
    assert got["Runeforged Scalper's Jacket"] == "Runeforged Reckoner Jacket"
    assert got["Runemastered Scalper's Jacket"] == "Runemastered Reckoner Jacket"  # (1.0.1 renamed it from "Runemastered Torment Jacket")


# (GAP4, the manager 15:00) every base runeforging.json, tool_uniques.json and preview/uniques.json name exists in the
# active version's PoB base list: vendor src/Data/Bases (0.5), or that with the 1.0 overlay's Bases files in place of
# theirs (engine/data10.lua serves overlay files first). Known gap, both versions, not a rename: poe2db's Runeforged /
# Runemastered quarterstaffs, in the game's BaseItemTypes (26744644 and 27312575) but not in PoB's base list.
_BASES_ROOT = Path(__file__).resolve().parents[1]
_OVERLAY = _BASES_ROOT / "data" / "pob-data-1_0"  # (the export in use: 1.0.1 added the bases of eight uniques' upgrades, U348)
_OVERLAY_BASES = (_OVERLAY / ((_OVERLAY / "current.txt").read_text(encoding="utf-8").strip() if (_OVERLAY / "current.txt").is_file()
                              else "game-27312575") / "Data" / "Bases")
_NOT_IN_POB = {"Runeforged Crescent Quarterstaff", "Runeforged Gothic Quarterstaff", "Runeforged Long Quarterstaff",
               "Runeforged Steelpoint Quarterstaff", "Runeforged Wrapped Quarterstaff", "Runemastered Gothic Quarterstaff",
               "Runemastered Long Quarterstaff", "Runemastered Maji Platemail"}  # (U348: under 1.0 the preview adds them)


def _pob_base_names(overlay: bool) -> set[str]:
    import re

    files = {f.name: f for f in (_BASES_ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "Bases").glob("*.lua")}
    if overlay:
        files.update({f.name: f for f in _OVERLAY_BASES.glob("*.lua")})
    return {m.group(1) for f in files.values()
            for m in re.finditer(r'itemBases\["([^"]+)"\]', f.read_text(encoding="utf-8"))}


def _named_bases() -> dict[str, str]:
    from builder.data import tool_uniques_for_rules
    from builder.preview import base_rows
    from builder.search.base_variants import recipes

    named = {}
    for part in recipes():
        for rows in part.values():
            for r in rows:
                named.setdefault(r["from"], "runeforging.json")
                named.setdefault(r["to"], "runeforging.json")
    for row in tool_uniques_for_rules():
        named.setdefault(row["base"], f"tool_uniques.json {row['name']}")
    for row in base_rows():
        if row.get("like"):
            named.setdefault(row["like"], f"preview/uniques.json {row['name']}")
    return named


@pytest.mark.parametrize("rules,data05", [("0.5", True), ("1.0", False)])
def test_data_files_name_bases_the_active_pob_data_holds(monkeypatch, rules, data05):
    if not data05 and not _OVERLAY_BASES.is_dir():
        pytest.skip("no 1.0 overlay in this checkout")
    if rules == "0.5":
        monkeypatch.setenv("POE2_RULES", "0.5")
    else:
        monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", data05)
    have = _pob_base_names(overlay=not data05)
    missing = {n: w for n, w in _named_bases().items() if n not in have and n not in _NOT_IN_POB}
    assert missing == {}
    if rules == "1.0":
        from builder.preview import base_rows

        assert _NOT_IN_POB <= {row["name"] for row in base_rows()} and not _NOT_IN_POB & have


def test_base_renames_follow_the_base_id(monkeypatch):
    """1.0 swaps names: each 0.5 name goes to ITS base's 1.0 name, once; 0.5 (or 0.5 data) keeps the names."""
    from builder import renames10
    from builder.data import tool_uniques_for_rules

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert renames10.base_name_10("Enlightened Robe") == "Arcane Raiment"
    assert renames10.base_name_10("Arcane Raiment") == "Enlightened Robe"
    assert renames10.base_name_10("Ultra Greatsword") == "Montante"
    assert renames10.base_name_10("Studded Boots") == "Studded Boots"  # (0.5's Studded Boots keeps its name)
    thunder = next(r for r in tool_uniques_for_rules() if r["name"] == "Thunderstep")
    assert thunder["base"] == "Studded Boots" and thunder["key"] == "Thunderstep, Studded Boots"
    assert thunder["raw"].split("\n")[2] == "Studded Boots"
    monkeypatch.setattr(models, "POB_DATA_05", True)
    assert renames10.base_name_10("Enlightened Robe") == "Enlightened Robe"
    monkeypatch.setenv("POE2_RULES", "0.5")
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert renames10.base_name_10("Enlightened Robe") == "Enlightened Robe"


def test_spiralling_conspiracy_is_the_raven_flock_under_1_0():
    """(GAP4) 1.0's spelling (renames_1_0.yaml) finds the flock as the 0.5 one does."""
    assert {"Spiraling Conspiracy", "Spiralling Conspiracy"} <= set(models.RAVEN_SKILLS)
