"""(PBEXPORT5, AUDIT87 A80-45 / A80-44; the manager 12 Dec 01:34) over the 1.0 overlay our readers' 0.5 stat ids read
their 1.0 rename's value through ONE lookup (bridge.statRenamed10, the overlay's Data/BridgeStatRenames10.lua written by
gemmap-1's regen); over PoB's own 0.5 data nothing is renamed. And Mysticism's MORE has one owner (MECHC103's
recovery.mysticism_10): PoB adds none over the overlay, so the whole bonus is the model's x1.15. Real PoB (probe server)."""
from __future__ import annotations

import faulthandler
import json
import os
from pathlib import Path

import pytest

from builder.pob import data10

# (a scratch copy can stand in: POE2_PBEXPORT5_OVERLAY=<folder>)
OVERLAY = Path(os.environ.get("POE2_PBEXPORT5_OVERLAY") or data10.OUT_DIR / "game-27335028")

# (reader, the support / skill carrying it in the 27331740 overlay, the 0.5 id the reader asks for, its 1.0 value)
READERS = [
    ("pobaudit1.ARAKAALI_MAX", "SupportArakaalisLustPlayer", "support_debilitate_hit_damage_max_poison_stacks", 40),
    ("pobaudit1.RAPID_CASTING_STAT", "SupportRapidCastingPlayerThree",
     "cast_speed_+%_per_num_unique_spells_cast_in_last_8_seconds", 10),
    ("models.RISING_TEMPEST_STAT", "SupportTempestuousTempoPlayer",
     "support_elemental_damage_+%_final_per_different_elemental_skill_used_recently", 12),
    ("models.MUSTER_STAT", "SupportMusterPlayer", "support_varied_troops_damage_+%_final_per_different_persistent_ominion",
     7),
    ("recovery.COMPANION_REDIRECT_STAT", "SupportRomirasRequitalPlayer", "companion_takes_%_damage_before_you_from_support",
     10),
    ("models.MEDVED_STAT", "SupportMedvedsFelling", "lose_x%_of_life_per_5_rage_on_supported_skill_use", 1),
    ("flasks.GORGE_STATS Life", "SupportGorgePlayer", "support_grants_X_life_flask_charges_on_using_corpse", 10),
    ("flasks.GORGE_STATS Mana", "SupportGorgePlayer", "support_grants_X_mana_flask_charges_on_using_corpse", 10),
    ("models.CRYSTAL_IMPALE_STAT", "SupportCrystallineShardsPlayer", "ice_crystal_explosion_impale_chance_%", 100),
    ("conditions.INCINERATE_SUSTAIN_STAT", "IncineratePlayer", "incinerate_sustains_every_%_of_cast_time", 500),
    # (REWORK1 759ff0dce, AUDIT87 pass 32) models.emergency_reload_clip's level_stats read: 1.0 moved it to base_osm_duration
    ("models.emergency_reload_clip", "EmergencyReloadPlayer", "base_skill_effect_duration", 6000),
]


@pytest.fixture(scope="module", params=["plain", "overlay"])
def engine(request):
    if request.param == "overlay" and not (OVERLAY / "manifest.json").is_file():
        pytest.skip(f"no 1.0 overlay at {OVERLAY}")
    from builder.pob.engine import PobEngine, base_overrides_lua

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    with pytest.MonkeyPatch.context() as mp:
        mp.delenv("POE2_RULES", raising=False)
        if request.param == "overlay":
            mp.setenv("POE2_POB_DATA", "1.0")
            mp.setenv("POE2_POB_DATA_DIR", str(OVERLAY))
        else:
            mp.setenv("POE2_POB_DATA", "off")
        made = PobEngine()
        made.lua.run(base_overrides_lua(True), "rules10")
        made.kind = request.param
    yield made
    made.close()
    if enabled:
        faulthandler.enable()


def _run(engine, code: str, name: str) -> str:
    answer = engine.lua.run(code, name)[0]
    return answer.decode() if isinstance(answer, bytes) else str(answer)


def _read(engine, skill: str, old: str) -> str:
    """the 0.5 id's value on the skill's own level-1 stats (first set), through bridge.statRenamed10"""
    return _run(engine, f'''
local g = data.skills["{skill}"]
if not g then return "no skill" end
local ok, stats = pcall(calcLib.buildSkillInstanceStats, {{ level = 1, quality = 0, grantedEffect = g, actorLevel = 100 }},
    g, g.statSets[1], true)
if not ok then return "error " .. tostring(stats) end
local direct = stats["{old}"]
local renamed = bridge.statRenamed10(stats, "{old}")
return tostring(direct) .. "|" .. tostring(renamed)''', "pbexport5_read")


def test_the_lookup_is_loaded_exactly_with_the_overlay(engine):
    count = _run(engine, 'local n = 0; for _ in pairs(BRIDGE_STAT_RENAMES_10 or { }) do n = n + 1 end; '
                         'return tostring(BRIDGE_STAT_RENAMES_10 ~= nil) .. "|" .. n', "pbexport5_count")
    if engine.kind == "overlay":
        assert (OVERLAY / "Data" / "BridgeStatRenames10.lua").is_file(), "an overlay made before PBEXPORT5's regen"
        assert count == "true|19"  # (18 + REWORK1 759ff0dce's base_skill_effect_duration)
    else:
        assert count == "false|0"


@pytest.mark.parametrize("reader,skill,old,value", READERS, ids=[r[0] for r in READERS])
def test_each_readers_0_5_id_reads_its_1_0_value(engine, reader, skill, old, value):
    got = _read(engine, skill, old)
    if engine.kind == "overlay":
        # the 1.0 skill carries only the new id; the lookup answers the old one with the 1.0 value
        assert got == f"nil|{value}", (reader, got)
    else:
        # PoB's 0.5 data: never renamed (the 0.5 skill ids differ; where one exists it reads its own id)
        assert got.endswith("|nil"), (reader, got)


def test_activeskills_answers_the_old_ids_end_to_end(engine):
    if engine.kind != "overlay":
        pytest.skip("1.0 gem names")
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1\nArakaali's Lust 1/0 1\nShifting Rapid Casting 1/0 1\n"
                                      "Rising Tempest 1/0 1", main=True)
    engine.call("addSkillGroup", text="Incinerate 20/0 1")
    olds = [r[2] for r in READERS[:3]]
    rows = engine.call("activeSkills", supportStats=olds, levelStats=["Incinerate"])["skills"]
    spark = next(r for r in rows if r.get("name") == "Spark")
    assert {k: spark["supportStats"].get(k) for k in olds} == dict(zip(olds, (40, 10, 12))), spark["supportStats"]
    inc = next(r for r in rows if r.get("name") == "Incinerate")
    assert inc["levelStats"].get("incinerate_sustains_every_%_of_cast_time") == 500
    assert inc["levelStats"].get("main_channelling_action_sustains_every_%_of_cast_time") == 500


def test_pob_adds_no_mysticism_more_over_the_overlay(engine):
    """(A80-44) PoB's part of Mysticism I is x1.00 on full Energy Shield over the overlay (no statMap entry), so the whole
    bonus is recovery.mysticism_10's 15% more (x1.15), not x1.15 x 1.15."""
    if engine.kind != "overlay":
        pytest.skip("1.0 gem names")
    mapped = _run(engine, 'local out = { }; for _, id in ipairs({ "SupportMysticismPlayer", "SupportMysticismPlayerTwo" }) do '
                          'local g = data.skills[id]; local m = g and g.statSets[1].statMap or { }; '
                          'out[#out + 1] = id .. "=" .. tostring(m["you_have_mysticism_while_on_full_energy_shield"] ~= nil) end; '
                          'out[#out + 1] = "global=" .. tostring(data.skillStatMap["you_have_mysticism_while_on_full_energy_shield"] ~= nil); '
                          'return table.concat(out, " ")', "pbexport5_myst")
    assert mapped == "SupportMysticismPlayer=false SupportMysticismPlayerTwo=false global=false", mapped
    fields = ["TotalDPS"]
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    plain = engine.call("setConfig", vars={"conditionFullEnergyShield": True}, fields=fields)["stats"]["TotalDPS"]
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1\nMysticism I 1/0 1", main=True)
    with_it = engine.call("setConfig", vars={"conditionFullEnergyShield": True}, fields=fields)["stats"]["TotalDPS"]
    assert plain > 0 and with_it == pytest.approx(plain), json.dumps({"without": plain, "with": with_it})
