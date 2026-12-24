"""ROLES18 (PATCH101's find; an OVERCOUNT from patch 1.0.1's data on): the item-granted Accelerated Growth ("Trigger Accelerated
Growth when you Drench an enemy", Bloodforged) carries Malignant Growth's numbers on 1.0.0's data, as that game did, and
Accelerated Growth's own from 1.0.1 (the notes: "Fixed a bug where the Accelerated Growth skill granted by modifiers was using
the stats granted by the Malignant Growth skill instead"). The numbers below are the game files' (27491293 and 27643583,
GrantedEffectStatSets, level 20). No Path of Building: its LuaJIT alone."""
import json
from types import SimpleNamespace

import pytest

from builder import POB_DIR, ROOT
from builder.search import bosses, live_stats, r10_gemr1 as g

RADIUS, DELAY = "active_skill_base_area_of_effect_radius", "support_explosive_growth_explosion_delay_X_ms"
TIER_1, TIER_2 = (18, 1200, 150, 225), (25, 3000, 225, 338)
BUILDS = [("27491293", TIER_2), ("27643583", TIER_1)]


def _plant(name, numbers, extra):
    radius, delay, low, high = numbers
    return f"""
skills["{name}"] = {{ name = "x", hidden = true, skillTypes = {{ [SkillType.SkillGrantedBySupport] = true }},
	levels = {{ [1] = {{ critChance = 10 }} }},
	statSets = {{ [1] = {{ label = "x", constantStats = {{ {{ "{RADIUS}", {radius} }}, {{ "{DELAY}", {delay} }} }},
		stats = {{ "spell_minimum_base_physical_damage", "spell_maximum_base_physical_damage", "triggerable_in_any_set",
			"skill_triggered_by_support_which_grants_it"{extra} }}, levels = {{ [20] = {{ {low}, {high} }} }} }} }} }}
"""


@pytest.mark.parametrize("build, numbers", BUILDS)
def test_pobs_data_gets_the_plant_of_its_own_build(build, numbers, tmp_path, monkeypatch):
    if not (POB_DIR / "runtime").exists():
        pytest.skip("no vendor PoB")
    from builder.pob.lua import LuaState

    over = tmp_path / f"game-{build}"
    (over / "Data" / "Skills").mkdir(parents=True)
    (over / "manifest.json").write_text(json.dumps({"game_build": build, "files": []}, indent=1), encoding="utf-8")
    (over / "Data" / "Skills" / "sup_int.lua").write_text(
        "return function(skills)\n" + _plant("TriggeredExplosiveGrowthPlayer", TIER_1, "")
        + _plant("TriggeredExplosiveGrowthPlayerTwo", TIER_2, ', "explosive_growth_use_tier2_plant"') + "end\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("POE2_DATA10_PATCH", raising=False)
    lua = LuaState(POB_DIR / "runtime")
    try:
        lua.run("SkillType = { SkillGrantedBySupport = 1 }", "types")
        hook = ROOT / "engine" / "data10.lua"
        lua.run(hook.read_text(encoding="utf-8"), hook.as_posix(), over.as_posix())
        got = lua.run("""
            local skills = { }
            loadfile("Data/Skills/sup_int.lua")()(skills)
            local s = skills["TriggeredAcceleratedGrowthOnDrenchPlayer"]
            local set = s.statSets[1]
            local two = skills["TriggeredExplosiveGrowthPlayerTwo"].statSets[1]
            return table.concat({ set.constantStats[1][2], set.constantStats[2][2], set.levels[20][1], set.levels[20][2],
                s.name, tostring(s.fromItem), tostring(s.skillTypes[1]), table.concat(set.stats, ","), two.levels[20][1] }, "|")
        """, "check").pop().decode().split("|")
    finally:
        lua.close()
    assert tuple(int(x) for x in got[:4]) == numbers
    assert got[4:7] == ["Accelerated Growth", "true", "nil"] and "skill_triggered_by_support" not in got[7]
    assert got[8] == "225"  # (the support's own tier-2 plant keeps its numbers)


def _export(root, build, numbers):
    tables = root / f"game-{build}" / "tables"
    tables.mkdir(parents=True)
    (tables / "Stats.json").write_text(json.dumps([{"Id": RADIUS}, {"Id": DELAY}]), encoding="utf-8")
    (tables / "GrantedEffectStatSets.json").write_text(json.dumps([
        {"_index": 0, "Id": g.BF_GROWTH_ID, "ConstantStats": [0, 1], "ConstantStatsValues": list(numbers[:2]), "ImplicitStats": []}]),
        encoding="utf-8")
    return str(root / f"game-{build}")


@pytest.mark.parametrize("build, numbers", BUILDS)
def test_our_model_reads_its_radius_and_delay_from_the_live_build(build, numbers, tmp_path, monkeypatch):
    folder = _export(tmp_path, build, numbers)
    monkeypatch.setattr(live_stats, "_folder", lambda: folder)
    assert g.bf_growth_plant() == pytest.approx((numbers[0] / 10, numbers[1] / 1000))
    asked = []
    monkeypatch.setattr(bosses, "still_there", lambda boss, radius, delay, **k: asked.append((radius, delay)) or (0.5, "half"))
    monkeypatch.setattr(g, "bf_drenches", lambda b, m, s: (0.25, "a storm", 0.25))
    skill = {"name": "Accelerated Growth", "id": g.BF_GROWTH_ID}
    build_ = SimpleNamespace(groups=lambda: [{"index": 7, "enabled": True, "fullDPS": True, "skills": [skill], "gems": []}],
                             call=lambda what, **k: {"rates": [{"AverageHit": 400.0}]}, main_group=lambda: {"index": 1},
                             ctx=SimpleNamespace(gems={}, request=SimpleNamespace(boss=None)))
    from builder import rules10

    monkeypatch.setattr(rules10, "on", lambda: True)
    dps, notes, _ = g.bloodforged_triggers(build_, SimpleNamespace(name="Spark", attack=False, group=1), {"Speed": 1.0})
    assert dps == pytest.approx(0.25 * 0.5 * 400) and asked == [pytest.approx((numbers[0] / 10, numbers[1] / 1000))]
    said = json.dumps(notes)
    assert f"explodes {numbers[1] / 1000:g} s later" in said and f"its {numbers[0] / 10:g} m" in said


def test_without_an_export_the_1_0_0_numbers_stand_and_both_sides_name_one_last_build(monkeypatch):
    monkeypatch.setattr(live_stats, "_folder", lambda: None)
    assert g.bf_growth_plant() == (g.BF_GROWTH_RADIUS, g.BF_GROWTH_DELAY) == (2.5, 3.0)
    patch = (ROOT / "engine" / "data10_patch.lua").read_text(encoding="utf-8")
    assert f"M.LAST_1_0_0_BUILD = {live_stats.LAST_1_0_0_BUILD} " in patch
