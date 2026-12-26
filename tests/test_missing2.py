"""MISSING2: MISSING_LIST rows U4-U15 (builder/search/missing2.py). Pure: the models, and their constants against the
game's own tables of both 1.0 builds (1.0.0c's and 1.0.1's), no PoB."""

from __future__ import annotations

import json
import math
import types
from pathlib import Path

import pytest

from builder import rules10
from builder.preview import infiltrator
from builder.search import live_stats, missing2, models, objective
from builder.search.assumptions import Assumptions
from builder.search.state import Build as State

DATA = Path(__file__).resolve().parents[1] / "data"
BUILDS = [DATA / "game-27491293", DATA / "game-27643583"]
both = pytest.mark.parametrize("folder", BUILDS, ids=lambda p: p.name)


def held(folder: Path, stat_set: str) -> dict[str, float]:
    """The stat set's constants and flags in that build's tables (skipped on a PC without the export)."""
    if not (folder / "tables" / "GrantedEffectStatSets.json").exists():
        pytest.skip(f"no export {folder.name}")
    return live_stats._constants(str(folder), stat_set)


# --- U4: Chayula's Grasp ---------------------------------------------------------------------------------------------
class FakeBuild:
    def __init__(self, group, rates):
        self.group, self.rates, self.sets = group, rates, []

    def groups(self):
        return [self.group]

    def call(self, name, **kw):
        assert name == "setRates"
        return {"sets": self.rates}

    def set_group(self, **kw):
        self.sets.append(kw)


def _group(name="Chayula's Grasp", labels=("Hands", "Crushing Vacuum"), flagged=(), now=1, main=False):
    return {"index": 2, "main": main, "enabled": True, "mainActiveSkill": 1,
            "skills": [{"name": name, "statSets": list(labels), "noDamageSets": list(flagged), "statSet": now}]}


RATES = [{"label": "Hands", "TotalDPS": 0.0}, {"label": "Crushing Vacuum", "TotalDPS": 830.0}]


def _damage_sets(group):
    a = Assumptions.__new__(Assumptions)
    a.build, a.extra_groups, a.damage_set_notes = FakeBuild(group, RATES), {}, []
    return a.damage_sets(), a.build.sets, a.damage_set_notes


def test_a_pressed_chayulas_grasp_is_scored_on_its_vacuum(monkeypatch):
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", True)
    changed, sets, notes = _damage_sets(_group())
    assert changed is True and sets == [{"index": 2, "statSet": 2}]
    assert notes[0]["value"] == "Crushing Vacuum" and "holds no damage stat of its own" in notes[0]["basis"]
    assert "base_deal_no_damage" not in notes[0]["basis"]


def test_left_alone_on_the_vacuum_as_the_main_and_for_a_skill_not_named(monkeypatch):
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", True)
    for group in (_group(now=2), _group(main=True), _group(name="Another Skill")):
        assert _damage_sets(group) == (False, [], [])


def test_a_flagged_set_keeps_its_own_reason(monkeypatch):
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", True)
    _, sets, notes = _damage_sets(_group(name="Another Skill", flagged=(1,)))
    assert sets == [{"index": 2, "statSet": 2}] and "carry base_deal_no_damage" in notes[0]["basis"]


@both
def test_the_hands_hold_no_damage_stat_and_no_flag(folder):
    hands = held(folder, "ChayulasGraspPlayer")
    assert hands["breach_hand_mine_arming_delay_ms"] == 150 and hands["breach_hand_mine_trigger_radius"] == 15
    assert "base_deal_no_damage" not in hands and not [s for s in hands if "damage" in s]
    for stat in ("spell_minimum_base_physical_damage", "spell_maximum_base_chaos_damage"):
        assert live_stats._series(str(folder), "ChayulasGraspPlayer", stat) == {}
        assert live_stats._series(str(folder), "ChayulasGraspPlacedPlayer", stat)[20] > 100


# --- U6: Bonespear Field ---------------------------------------------------------------------------------------------
@both
def test_bonespears_layout_is_the_games_numbers(folder):
    field = held(folder, "BonespearFieldPlayer")
    per_metre, fixed, cap, _, base, reach = models.HAZARD_LAYOUTS[missing2.BONESPEAR]
    assert field["spear_wall_cm_per_spear"] == pytest.approx(100 / per_metre)
    assert field["bonespear_field_maximum_active_spears"] == cap
    assert field["active_skill_base_secondary_area_of_effect_radius"] / 10 == models.HAZARD_REACH_ROWS[missing2.BONESPEAR]
    assert (fixed, base, reach) == (0.0, None, 0.0)
    blast = held(folder, "BonespearFieldHazardPlayer")
    assert blast["active_skill_impale_magnitude_+%_final"] == 300 and blast["inflict_impale_X_times_on_hit"] == 1


def test_bonespears_under_the_boss():
    main, stats = models.Skill(missing2.BONESPEAR, attack=True), {"AreaOfEffectRadius": 69}
    made = models.hazards_made(main, stats)
    assert made == 36  # 6.9 m / 0.19 m
    cone = math.pi / 4 * 6.9 ** 2
    assert models.hazards_on_boss(main, stats, 0.3)[0] == 1.0  # a small boss: PoB's one a use
    assert models.hazards_on_boss(main, stats, 1.0)[0] == pytest.approx(36 * math.pi / cone)
    assert models.hazards_on_boss(main, stats, 9.0)[0] == 36  # never more than a use makes


def test_bonespear_count_model_says_the_count_and_scales_the_damage(monkeypatch):
    main, stats = models.Skill(missing2.BONESPEAR, attack=True), {"AreaOfEffectRadius": 69}
    monkeypatch.setattr(models.bosses, "hit_radius", lambda stats, *a: (1.0, "a 1 m boss"))
    mods, notes = models.hazard_count_model(main, stats)
    count = models.hazards_on_boss(main, stats, 1.0)[0]
    assert len(mods) == 1 and missing2.BONESPEAR in str(mods[0]) and str(round(100 * (count - 1), 2))[:4] in str(mods[0])
    assert notes[0]["value"] == round(count, 2) and "Lay Bonespear Field under the boss" in notes[0]["play"]
    assert models.delayed_reaction_blast(main, stats) == missing2.BONESPEAR_REACH


def test_bonespears_stats_are_credited_to_the_layout_for_this_skill():
    from builder.ledger import coverage

    covered = coverage.stat_entries()
    for stat in ("spear_wall_cm_per_spear", "bonespear_field_maximum_active_spears"):
        assert coverage.stat_covered(covered, stat, missing2.BONESPEAR) == (
            "model", "model-read-missing2-bonespear-field-spears")
    assert coverage.stat_covered(covered, "spear_wall_cm_per_spear", "Spearfield") == (
        "model", "model-read-mechc93-spearfield-spears")


# --- U5: Werewolf Pack -----------------------------------------------------------------------------------------------
def _lua(code: str, name: str = "installWerewolfPack") -> list[str]:
    """Runs `code` after bridge.<name>'s own source, in PoB's LuaJIT with no PoB loaded."""
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no PoB runtime (LuaJIT) here")
    source = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8").replace("\r\n", "\n")
    start = source.index(f"function bridge.{name}()")
    body = source[start:source.index("\nend\n", start) + 5]
    lua = LuaState(POB_DIR / "runtime")
    try:
        return [b.decode() for b in lua.run("bridge = {}\n" + body + code, "werewolf")]
    finally:
        lua.close()


def test_the_bridge_adds_the_wolf_and_its_pack_size():
    got = _lua("""
data = { skills = { WerewolfPackPlayer = { } }, minions = { }, skillStatMap = { } }
bridge.installWerewolfPack()
local m, map = data.minions.WerewolfCompanion, data.skillStatMap.skill_werewolf_pack_size[1]
return data.skills.WerewolfPackPlayer.minionList[1], tostring(m.damage), tostring(m.life), tostring(m.attackTime),
    tostring(m.critChance), tostring(m.evasion), m.limit, map.name, map.type, table.concat(m.skillList, ",")""")
    assert got == ["WerewolfCompanion", "1.05", "1.05", "1.17", "5", "0.45", "WerewolfLimit", "WerewolfLimit", "BASE",
                   "MeleeAtAnimationSpeed,MAASBaronEndgameBasic"]


def test_the_bridge_leaves_pobs_own_wolf_and_old_data_alone():
    assert _lua("""
data = { skills = { WerewolfPackPlayer = { minionList = { "PobsOwn" } } }, minions = { }, skillStatMap = { } }
bridge.installWerewolfPack()
local own = data.skills.WerewolfPackPlayer.minionList[1]
data = { skills = { }, minions = { }, skillStatMap = { } }
bridge.installWerewolfPack()
return own, tostring(next(data.minions))""") == ["PobsOwn", "nil"]


@both
def test_the_wolfs_numbers_are_the_games(folder):
    from builder.search import support10_data

    held(folder, "WerewolfPackPlayer")
    wolf = next(m for m in support10_data._table(str(folder), "MonsterVarieties")
                if m["Id"].endswith("/WerewolfCompanionPlayerSummoned"))
    kind = support10_data._table(str(folder), "MonsterTypes")[wolf["MonsterType"]]
    assert (wolf["Name"], wolf["DamageMultiplier"], wolf["LifeMultiplier"], wolf["AttackSpeed"], wolf["MaximumAttackDistance"]
            ) == ("Werewolf Companion", 105, 105, 1170, 9)
    assert round(wolf["AttackCrit"], 4) == 0.05 and kind["Evasion"] == 45 and kind["DamageSpread"] == 20
    assert kind["BaseDamageIgnoresAttackSpeed"] is True
    sizes = live_stats._series(str(folder), "WerewolfPackPlayer", "skill_werewolf_pack_size")
    assert [sizes[n] for n in (1, 5, 6, 14, 15, 20, 24, 25)] == [2, 2, 3, 3, 4, 4, 4, 5]


def test_the_packs_wolves_count_through_the_minion_limit():
    pack = models.Skill(missing2.WEREWOLF_PACK, group=3, summon={"limit": 4, "duration": 0, "persistent": True})
    assert models.minion_alive_count(pack)[0] == 4


def test_only_the_named_granted_pack_joins_with_no_press():
    group = {"fromItem": True, "gems": [{"name": "Werewolf Pack", "enabled": True, "support": False}]}
    assert missing2.granted_minions(group)
    assert not missing2.granted_minions({"fromItem": True, "gems": [{"name": "Lightning Bolt", "enabled": True}]})
    assert not missing2.granted_minions({"gems": [{"name": "Werewolf Pack", "enabled": False}]})
    assert not missing2.granted_minions({"fromItem": True, "gems": []})
    assert missing2.werewolf_notes(["Wolf Pack"]) == []
    assert "Cold explosion" in missing2.werewolf_notes(["Werewolf Pack"])[0]["basis"]


def test_a_granted_werewolf_pack_joins_full_dps_beside_another_main_only_where_it_pays():
    """Search.include_in_full_dps skipped every item-granted group: the pack beside another main counted 0."""
    from builder.search.inner import Search

    class Objective:
        entry_scales: dict = {}

        def value(self, stats):
            return sum(g["dps"] for g in groups if g["fullDPS"] or g["main"])

    class Build:
        objective, stats = Objective(), {}

        def groups(self):
            return groups

        def set_group(self, index, fullDPS):
            groups[index - 1]["fullDPS"] = fullDPS

    class Quiet:
        def rate_presses(self):
            return []

    def group(index, name, dps, item=True, main=False):
        return {"index": index, "main": main, "fromItem": item, "enabled": True, "fullDPS": False, "dps": dps,
                "gems": [{"name": name, "enabled": True, "support": False}]}

    search = Search.__new__(Search)
    search.play_notes, search.assumptions = {}, Quiet()
    search.press_sync, search.required_damage_group = lambda: None, lambda g: False
    groups = [group(1, "Boneshatter", 100, item=False, main=True), group(2, "Werewolf Pack", 40),
              group(3, "Lightning Bolt", 40)]
    search.build = Build()
    search.include_in_full_dps()
    assert [g["fullDPS"] for g in groups] == [True, True, False]  # (a pressed granted skill still waits for the finish; the main one is in: SEARCHB48 row 4)
    groups = [group(1, "Boneshatter", 100, item=False, main=True), group(2, "Werewolf Pack", 0)]
    search.include_in_full_dps()
    assert [g["fullDPS"] for g in groups] == [True, False]


# --- U13: Skittering Stones ------------------------------------------------------------------------------------------
class StoneBuild:
    def __init__(self, support="Skittering Stone II", one=50.0, row=None):
        self.group = {"index": 1, "enabled": True, "gems": [{"name": "Earthshatter"}, {"name": support}],
                      "skills": [{"name": "Earthshatter", "id": "EarthshatterPlayer"},
                                 {"name": "Skittering Stone", "id": missing2.STONE_SUPPORTS[support][0]}]}
        self.one, self.row = one, row or {}

    def main_group(self):
        return self.group

    def call(self, name, **kw):
        if name == "useRates":
            assert kw == {"indices": [1], "actives": [2]}
            return {"rates": [self.row]}
        assert name == "minionTypes" and kw == {"index": 1, "active": 2}
        return {"types": [{"id": "SkitteringStone", "TotalDPS": self.one}]}


def test_stones_come_from_the_builds_own_shatters():
    main = models.Skill("Earthshatter", group=1)
    dps, notes = missing2.skittering_stones(StoneBuild(), main, (0.25, "Infernal Cry 0.25/s"))
    assert dps == pytest.approx(0.25 * 20 * 50) and notes[0]["value"] == "+250.0 DPS"
    # the limit holds them; the build's own limit and duration are read where the bridge gives them
    assert missing2.skittering_stones(StoneBuild(), main, (5.0, ""))[0] == pytest.approx(12 * 50)
    assert missing2.skittering_stones(StoneBuild("Skittering Stone I"), main, (5.0, ""))[0] == pytest.approx(8 * 50)
    longer, more = StoneBuild(row={"duration": 30.0}), ["Temporary Minion Skills have +2 to Limit of Minions summoned"]
    assert missing2.skittering_stones(longer, main, (0.1, ""))[0] == pytest.approx(3 * 50)
    assert missing2.skittering_stones(longer, main, (5.0, ""), more)[0] == pytest.approx(14 * 50)


def test_no_breaker_no_stones_and_an_unread_formation_says_so():
    main = models.Skill("Earthshatter", group=1)
    dps, notes = missing2.skittering_stones(StoneBuild(), main, (0.0, "no Warcry in the build"))
    assert dps == 0 and "add a Warcry" in notes[0]["play"]
    dps, notes = missing2.skittering_stones(StoneBuild(), models.Skill("Karui Standard", group=1), None)
    assert dps == 0 and "isn't read" in notes[0]["basis"]
    assert missing2.skittering_stones(StoneBuild(), None, (1.0, "")) == (0.0, [])


def test_your_walls_shatter_at_the_wall_models_own_rate():
    how = "your shatters: Rolling Slam"
    assert missing2.wall_shatters(1.0, 0.0, 0.5, 2, 6.0, how) == (0.0, how)
    rate, _ = missing2.wall_shatters(1.0, 0.5, 0.0, 2, 6.0, how)
    assert rate == pytest.approx(models.locus_explosions(1.0, 0.5, 6.0) * models.shield_wall_hits(1.0, 0.5, 2, 6.0))
    assert 0 < rate <= 1.0  # (never more walls than casts)
    assert missing2.wall_shatters(1.0, 0.5, 0.5, 2, 6.0, how)[0] < rate  # (the boss breaks some first)


def test_the_stones_count_is_its_own_models():
    stone = models.Skill(missing2.STONE, group=1, summon={"limit": 12, "duration": 20, "persistent": False})
    assert models.minion_alive_count(stone)[2] == "-"  # (no second count, no second note)


@both
def test_the_stones_numbers_are_the_games(folder):
    from builder.search import support10_data

    for skill_id, each, seconds, limit in missing2.STONE_SUPPORTS.values():
        stats = held(folder, skill_id)
        assert stats["base_skill_effect_duration"] == seconds * 1000
        assert stats["maximum_hatching_elementals_allowed"] == limit
        assert stats["support_hatching_elementals_number_of_elementals_per_hatch"] == each
    rows = [m for m in support10_data._table(str(folder), "MonsterVarieties")
            if m["Id"].endswith("/BugbotRockyNoEmergePlayerSummoned")]
    assert [(m["Name"], m["DamageMultiplier"], m["LifeMultiplier"], m["AttackSpeed"]) for m in rows] == [
        ("Skittering Stone", 100, 150, 670)]


def test_the_bridge_gives_all_three_stone_skills_one_monster():
    got = _lua("""
data = { skills = { TriggeredSkitteringStonePlayer = { }, TriggeredSkitteringStonePlayerTwo = { minionList = { "PobsOwn" } },
    TriggeredSkitteringStoneOnSlamPlayer = { } }, minions = { } }
bridge.installSkitteringStone()
local s, m = data.skills, data.minions.SkitteringStone
return s.TriggeredSkitteringStonePlayer.minionList[1], s.TriggeredSkitteringStonePlayerTwo.minionList[1],
    s.TriggeredSkitteringStoneOnSlamPlayer.minionList[1], tostring(m.damage), tostring(m.attackTime), m.limit""",
               "installSkitteringStone")
    assert got == ["SkitteringStone", "PobsOwn", "SkitteringStone", "1", "0.67", "ActiveSkitteringStoneLimit"]


# --- U7: Empower Medallion -------------------------------------------------------------------------------------------
class MedallionBuild:
    """A build whose DPS grows with the amulet's bonuses and falls with the main skill's lost time; `floor`: the amulet
    bonus above which the drawbacks cost a floor."""

    def __init__(self, gain=0.10, floor=None, skills=("Empower Medallion",), duration=8.0, cast=1 / 0.6):
        self.gain, self.floor, self.installed, self.trials = gain, floor, "nothing", []
        self.rows, self.skills = {"duration": duration, "castRate": cast}, skills
        self.objective = types.SimpleNamespace(
            fields=[], dps=lambda s: s["dps"],
            deficits=lambda s: [("Fire Resistance", s["short"], False)] if s["short"] else [],
            choice_key=lambda s: (True, -0.0, math.log1p(s["dps"]) - 10 * s["short"]))

    def groups(self):
        return [{"index": 1, "main": True, "skills": [{"name": "Comet"}]},
                {"index": 3, "enabled": True, "skills": [{"name": n} for n in self.skills]}]

    def call(self, name, **kw):
        if name == "useRates":
            return {"rates": [self.rows]}
        assert name == "setAssumptions"
        self.installed = kw["mods"]
        bonus = sum(m["value"] for m in kw["mods"] if m.get("name") == "EffectOfBonusesFromAmulet")
        lost = next((m for m in kw["mods"] if m.get(models.PLAYER_TIME_KEY) == "Empower Medallion"), None)
        kept = 1 + number_of(lost) / 100 if lost else 1.0
        short = max(bonus - self.floor, 0) / 100 if self.floor is not None else 0.0
        self.trials.append(bonus)
        return {"stats": {"dps": 1000 * (1 + self.gain * bonus / 50) * kept, "short": short}}


def number_of(mod):
    return float(mod["value"] if mod["kind"] == "Raw" else mod["scale"])


COMET = types.SimpleNamespace(name="Comet", group=1, triggered=False)
HELD = [{"name": "Other", "value": 1.0}, {"name": "EffectOfBonusesFromAmulet", "type": "INC", "value": 200.0,
                                         "tag": missing2.MEDALLION_ENTRY}]


@pytest.fixture
def tens(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


def test_the_medallion_is_kept_at_four_stages_where_it_pays(tens):
    build = MedallionBuild(gain=0.10)
    mods, notes, presses = missing2.empower_medallion(build, COMET, HELD)
    assert build.trials[:2] == [0, 200] and len(build.trials) == 3  # (no floor lost: the two trials, then the put-back)
    assert build.installed is HELD  # (the pass's own mods are back)
    amulet = next(m for m in mods if m["name"] == "EffectOfBonusesFromAmulet")
    assert amulet["type"] == "INC" and amulet["value"] == 200.0
    time = next(m for m in mods if m.get(models.PLAYER_TIME_KEY))
    assert number_of(time) == pytest.approx(-100 * 0.6 / 8, abs=0.01)  # (one stage's channel each 8 s)
    assert presses["Empower Medallion"][0] == pytest.approx(1 / 8)
    assert "x3" in notes[0]["play"] and "without it 1,000 DPS" in notes[0]["play"]


def test_the_medallion_is_left_alone_where_it_costs_more_than_it_gives(tens):
    mods, notes, presses = missing2.empower_medallion(MedallionBuild(gain=0.0), COMET, [])
    assert mods == [] and presses == {} and "not pressed" in notes[0]["label"]


def test_fewer_stages_where_the_amulets_drawbacks_would_cost_a_floor(tens):
    build = MedallionBuild(gain=0.20, floor=100)
    mods, notes, _ = missing2.empower_medallion(build, COMET, [])
    assert sorted(set(build.trials)) == [0, 50, 100, 150, 200]
    assert mods[0]["value"] == 100.0 and "2 stages" in notes[0]["label"]
    assert number_of(mods[1]) == pytest.approx(-100 * 1.2 / 8, abs=0.01)  # (below the most: channelled from nothing)


def test_no_medallion_no_model(tens, monkeypatch):
    assert missing2.empower_medallion(MedallionBuild(skills=("Purity of Fire",)), COMET, []) == ([], [], {})
    assert missing2.empower_medallion(MedallionBuild(), None, []) == ([], [], {})
    assert missing2.empower_medallion(MedallionBuild(), COMET, [], {missing2.MEDALLION_ENTRY}) == ([], [], {})
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert missing2.empower_medallion(MedallionBuild(), COMET, []) == ([], [], {})


def test_the_medallions_time():
    assert missing2.medallion_time(0, 8.0, 0.6) == (0.0, 0.0)
    assert missing2.medallion_time(4, 8.0, 0.6) == pytest.approx((0.075, 0.3))
    assert missing2.medallion_time(2, 8.0, 0.6) == pytest.approx((0.15, 0.15))
    assert missing2.medallion_time(4, 0.5, 0.6) == (1.0, 1.0)


@both
def test_the_medallions_numbers_are_the_games(folder):
    stats = held(folder, "EmpoweredMedallionPlayer")
    assert stats["empowered_medallion_amulet_effect_of_bonuses_+%"] == missing2.MEDALLION_PER_STAGE
    assert stats["base_skill_effect_duration"] == 1000 * missing2.MEDALLION_SECONDS
    rows = json.loads((folder / "tables" / "BuffDefinitions.json").read_text(encoding="utf-8"))
    limits = {r["Id"]: r["BuffLimit"] for r in rows if r["Id"] in ("empowered_medallion", "tailwind", "critical_weakness")}
    assert limits == {"empowered_medallion": missing2.MEDALLION_STAGES, "tailwind": 10, "critical_weakness": 10}


def test_pob_reads_the_amulet_lever_after_the_tools_own_modifiers():
    text = (Path(__file__).resolve().parents[1] / "vendor/PathOfBuilding-PoE2/src/Modules/CalcSetup.lua")
    if not text.exists():
        pytest.skip("no vendored PoB")
    lines = text.read_text(encoding="utf-8")
    assert 0 < lines.index("env.modDB:AddList(build.configTab.modList)") < lines.index(
        'env.modDB:Sum("INC", nil, "EffectOfBonusesFromAmulet")')


# --- U12: Atmospheric Mana -------------------------------------------------------------------------------------------
class ManaBuild:
    ctx = types.SimpleNamespace(gems={"Comet": {"skillTypes": ["Spell", "Damage"]},
                                      "Boneshatter": {"skillTypes": ["Attack", "Melee"]}})

    def __init__(self, supports=("Atmospheric Mana",)):
        self.gems = [{"name": "Arctic Armour", "enabled": True, "support": False},
                     *({"name": s, "enabled": True, "support": True} for s in supports)]

    def groups(self):
        return [{"index": 1, "main": True, "gems": [{"name": "Comet", "enabled": True}]},
                {"index": 2, "enabled": True, "gems": self.gems}]


STATS = {"Mana": 1000.0, "ManaCost": 100.0}


def _atmospheric(income=100.0, spend=300.0, hit=0.0, main=COMET, build=None, feeders=(), stats=STATS):
    return missing2.atmospheric_mana(build or ManaBuild(), main, {"Mana": (income, "regeneration", spend)}, {"Mana": hit},
                                     list(feeders), stats, 0.35)


def test_the_four_free_seconds_then_the_climb():
    # 300 a second against 100: 350 Mana gone inside the 4 s, then 3.5 s back to 35%
    worth, paid, notes = _atmospheric()
    assert worth == pytest.approx(300 * 4 / 7.5) and paid == pytest.approx(100 / 160)
    assert "x0.333 -> x0.533" in notes[0]["value"]
    # the cap then reads exactly that pace
    assert models.cost_pace(worth, 300.0) == pytest.approx(4 / 7.5)


def test_it_adds_nothing_where_the_mana_lasts_the_window_or_pays_all():
    worth, paid, notes = _atmospheric(income=100.0, spend=150.0)  # (200 of the 350 in 4 s: no cast was free)
    assert (worth, paid) == (0.0, 1.0) and "adds nothing" in notes[0]["basis"]
    assert _atmospheric(income=400.0)[0] == 0.0 and "pays every use" in _atmospheric(income=400.0)[2][0]["basis"]


def test_the_wait_has_no_income_from_your_own_hits_and_no_income_means_no_windows():
    slower = _atmospheric(income=100.0, hit=50.0)[0]
    assert slower == pytest.approx(300 * 4 / (4 + 350 / 50))
    assert _atmospheric(income=0.0)[0] == 0.0 and _atmospheric(income=100.0, hit=100.0)[0] == 0.0


def test_a_dear_spell_climbs_to_its_own_cost_and_one_above_the_pool_is_never_free():
    assert missing2.atmospheric_pace(100, 300, 0, 1000, 600, 0.35) == pytest.approx(4 / (4 + 6))
    assert missing2.atmospheric_pace(100, 300, 0, 1000, 1200, 0.35) == 0.0


def test_attacks_still_need_their_mana():
    slam = types.SimpleNamespace(name="Boneshatter", group=1, triggered=False)
    assert _atmospheric(main=slam)[0] == 0.0 and "Boneshatter still needs" in _atmospheric(main=slam)[2][0]["basis"]
    fed = [{"name": "Boneshatter", "row": {"manaPerSecond": 50.0}, "used": 1.0, "speed": 1.0}]
    assert _atmospheric(feeders=fed)[0] == 0.0


def test_no_atmospheric_mana_no_model():
    assert _atmospheric(build=ManaBuild(supports=("Mysticism I",))) == (0.0, 1.0, [])
    assert missing2.atmospheric_mana(ManaBuild(), None, {}, {}, [], STATS, 0.35) == (0.0, 1.0, [])


@both
def test_atmospheric_manas_number_is_the_games(folder):
    stats = held(folder, "SupportAtmosphericManaPlayer")
    name = "support_atmospheric_mana_spells_usable_without_mana_cost_for_X_ms_on_reaching_low_mana"
    assert stats[name] == 1000 * missing2.ATMOSPHERIC_SECONDS


def test_the_search_tries_atmospheric_mana_for_real_only_while_mana_is_short():
    gems = {"Arctic Armour": {"skillTypes": ["Buff", "Persistent"]}, "Comet": {"skillTypes": ["Spell", "Damage"]},
            "Atmospheric Mana": {"support": True, "grantedEffectId": "SupportAtmosphericManaPlayer"}}
    groups = {n: {"index": n, "gems": [{"name": g, "enabled": True, "support": False}]}
              for n, g in ((1, "Comet"), (2, "Arctic Armour"))}
    cases = [{"group": 1, "slot": 2, "gem": "Atmospheric Mana"}, {"group": 2, "slot": 2, "gem": "Atmospheric Mana"}]
    support = {0: "Atmospheric Mana", 1: "Atmospheric Mana"}
    scored = [(1.0, {}), (1.0, {})]

    def picks(scale):
        build = types.SimpleNamespace(ctx=types.SimpleNamespace(gems=gems), mana_cap_scale=scale)
        return State._hooked_picks(build, cases, groups, support, scored)

    assert picks(0.4) == [1] and picks(1.0) == []


# --- the search tries the items these models read for real ------------------------------------------------------------
@pytest.mark.parametrize("skill", ["Empower Medallion", "Werewolf Pack"])
def test_an_item_granting_these_gets_a_real_trial(skill):
    assert models.item_read_by_models(f"Item\nBase\nGrants Skill: Level 20 {skill}", [])


# --- U15: Cadigan's Forge's chosen skill -----------------------------------------------------------------------------
class ForgeBuild:
    def __init__(self, line="Grants Skill: Fragments Of The Past", skill="Fragments of the Past"):
        self.line, self.skill = line, skill

    def groups(self):
        return [{"index": 1, "skills": [{"name": "Comet"}]}, {"index": 2, "skills": [{"name": self.skill}]}]

    def call(self, name, **kw):
        if name == "sourceLines":
            return {"lines": [{"source": "passive:Leylines Notable", "text": "Grants Skill: Leylines"},
                              {"source": "passive:Target: Cadigan's Forge", "text": self.line}]}
        assert name == "stats"
        return {"ArmourOnBody Armour": 400.0, "EvasionOnBody Armour": 0.0, "EnergyShieldOnBody Armour": 0.0}


def test_the_chosen_skill_gets_its_ward_efficiency():
    mods, notes = infiltrator.cadigans_forge_model(ForgeBuild(), None, {})
    assert [m["line"] for m in mods] == ["+1 to maximum Runic Ward", "1% increased Runic Ward Cost Efficiency"]
    assert mods[1]["scale"] == 100 and mods[1]["skill"] == "Fragments of the Past"  # (PoB's own name for it)
    assert "Fragments of the Past" in notes[0]["basis"] and "GAP" not in notes[0]["basis"]


def test_no_option_chosen_keeps_the_gap_said():
    mods, notes = infiltrator.cadigans_forge_model(ForgeBuild(line="+5 to Strength"), None, {})
    assert len(mods) == 1 and "GAP" in notes[0]["basis"]


def _reserved(lua: str) -> list[str]:
    """What the bridge's wrapper leaves of a 30-Spirit skill's reservation, in PoB's LuaJIT with no PoB loaded."""
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no PoB runtime (LuaJIT) here")
    source = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8").replace("\r\n", "\n")
    start = source.index("bridge.uniqueGrantNoReservation = {")
    body = source[start:source.index("\nend\n", source.index("local function installNoReservation()")) + 5]
    state = LuaState(POB_DIR / "runtime")
    try:
        return [b.decode() for b in state.run(
            "bridge = {}\nlocal calcs = { buildActiveSkillModList = function() end }\n"
            "local require = function() return calcs end\n" + body + "installNoReservation()\n"
            "local function left(from, node)\n"
            "  local s = { activeEffect = { srcInstance = { fromTree = from }, grantedEffectLevel = "
            "{ spiritReservationFlat = 30 } }, skillData = {}, socketGroup = { sourceNode = node } }\n"
            "  calcs.buildActiveSkillModList(nil, s)\n"
            "  return tostring(s.activeEffect.grantedEffectLevel.spiritReservationFlat)\nend\n" + lua, "forge")]
    finally:
        state.close()


def test_the_chosen_skill_reserves_nothing_and_other_passives_skills_still_do():
    assert _reserved("""return left(true, { dn = "Target: Cadigan's Forge" }), left(true, { dn = "Called Shots" }),
        left(false, { dn = "Target: Cadigan's Forge" }), left(true, nil)""") == ["0", "30", "30", "30"]


@both
def test_the_forges_line_is_the_games(folder):
    path = folder / "tables" / "PassiveSkills.json"
    if not path.exists():
        pytest.skip(f"no export {folder.name}")
    names = [s["Id"] for s in json.loads((folder / "tables" / "Stats.json").read_text(encoding="utf-8"))]
    options = [r for r in json.loads(path.read_text(encoding="utf-8"))
               if str(r.get("Id")).startswith("AscendancyShadow2Notable3") and r.get("GrantedSkill")]
    assert len(options) == 4
    for r in options:
        held_stats = [names[s] for s in r["Stats"]]
        at = held_stats.index("infilitrator_stolen_kalguuran_skill_ward_cost_efficiency_+%")
        assert r[f"Stat{at + 1}Value"] == infiltrator.FORGE_EFFICIENCY
        assert "infilitrator_stolen_kalguuran_skill_no_reservation" in held_stats


# --- U10: Self Sacrifice ---------------------------------------------------------------------------------------------
class SacrificeBuild:
    """DPS falls with the time lost; `wants`: the Energy Shield recovery a second below which a floor is short; `shield`: the
    maximum Energy Shield, which a boss hit larger than it empties every 2 s."""

    def __init__(self, wants=0.0, life=5000.0, worn=True, shield=4000.0):
        self.wants, self.life, self.worn, self.installed, self.shield = wants, life, worn, None, shield
        self.recovery = {}
        self.objective = types.SimpleNamespace(
            fields=[], dps=lambda s: s["dps"], prepare=lambda s: s,
            choice_key=lambda s: (True, -0.0, math.log1p(s["dps"])
                                  - 10 * (objective.es_offered_counted(s) < self.wants)))

    def added_stats(self):
        return self.recovery

    def groups(self):
        return [{"index": 1, "main": True, "skills": [{"name": "Comet"}]},
                {"index": 4, "enabled": True, "skills": [{"name": "Self Sacrifice"}] if self.worn else []}]

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": [{"name": "Self Sacrifice", "levelStats": {missing2.SACRIFICE_LIFE_STAT: 20,
                                                                         missing2.SACRIFICE_BACK_STAT: 395}}]}
        if name == "useRates":
            return {"rates": [{"castRate": 1.0}]}
        if name == "stats":
            return {"Life": self.life, "EnergyShieldRecoveryRateMod": 1.0}
        assert name == "setAssumptions"
        self.installed = kw["mods"]
        return {"stats": {"dps": 1000 * (1 + sum(number_of(m) for m in kw["mods"]) / 100), "EnergyShield": self.shield,
                          "enemySkillTime": 2.0, "_boss": "pinnacle",
                          **{f"{t}TakenHit": 9000.0 for t in objective.RECOVERY_DAMAGE_TYPES}}}


def test_self_sacrifice_is_pressed_only_where_the_build_needs_it(tens):
    idle = SacrificeBuild()
    mods, notes, presses = missing2.self_sacrifice(idle, COMET, [])
    assert mods == [] and presses == {} and idle.self_sacrifice == (0.0, 0.0)
    assert "one every 4 s 750 DPS with +988 Energy Shield and -250 Life" in notes[0]["basis"]
    short = SacrificeBuild(wants=400.0)
    mods, notes, presses = missing2.self_sacrifice(short, COMET, [])
    assert presses["Self Sacrifice"][0] == 1 / 8  # (enough for the floor, at half the time)
    assert number_of(mods[0]) == pytest.approx(-12.5) and short.self_sacrifice == pytest.approx((125.0, 493.75))
    assert short.installed == []  # (the pass's own mods are back)


def test_self_sacrifices_second_pass_does_not_count_its_first_twice(tens):
    build = SacrificeBuild(wants=400.0)
    missing2.self_sacrifice(build, COMET, [])
    income = types.SimpleNamespace(rates={"LifeSacrificed": 0.0, "EnergyShieldExtraIncome": 0.0}, parts=[])
    missing2.self_sacrifice_income(build, income)
    # (MISSING5, A67-596: the Energy Shield is no income row of its own any more: Build.added_stats publishes it)
    assert income.rates == pytest.approx({"LifeSacrificed": -125.0, "EnergyShieldExtraIncome": 0.0})
    assert build.self_sacrifice_in == pytest.approx((125.0, 493.75))
    build.recovery = {**income.rates, objective.ES_OFFERED: 493.75}
    assert missing2.self_sacrifice(build, COMET, [])[2]["Self Sacrifice"][0] == 1 / 8
    assert build.self_sacrifice == pytest.approx((125.0, 493.75))
    build.worn = False  # (the talisman taken off: its recovery goes)
    assert missing2.self_sacrifice(build, COMET, []) == ([], [], {}) and build.self_sacrifice == (0.0, 0.0)


@both
def test_self_sacrifices_numbers_are_the_games(folder):
    stats = held(folder, "SelfSacrificePlayer")
    assert stats[missing2.SACRIFICE_LIFE_STAT] == missing2.SACRIFICE_LIFE
    assert stats["self_sacrifice_energy_shield_recovery_duration_ms"] == 1000 * missing2.SACRIFICE_SECONDS


# --- U11: Arctic Tomb ------------------------------------------------------------------------------------------------
class TombBuild:
    def __init__(self, skills=("Arctic Tomb", "Arctic Force"), hit=85.0):
        self.names, self.hit = skills, hit

    def groups(self):
        return [{"index": 5, "enabled": True, "skills": [{"name": n} for n in self.names]}]

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": [{"name": "Arctic Tomb", "levelStats": {
                missing2.TOMB_ARMOUR_STAT: 10, missing2.TOMB_STAGES_STAT: 10, missing2.TOMB_EVERY_STAT: 870}}]}
        assert name == "setRates" and kw == {"index": 5, "active": 2}
        return {"sets": [{"AverageDamage": self.hit}]}


@pytest.fixture
def two_seconds(tens, monkeypatch):
    from builder.search import boss_hits, bosses

    monkeypatch.setattr(boss_hits, "land_share", lambda s: 0.6)
    monkeypatch.setattr(boss_hits, "block_share", lambda s: 0.4)
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda s, stand=True: 4.0)
    monkeypatch.setattr(bosses, "hit_radius", lambda s: (0.3, "the default boss"))


def test_the_stages_a_hit_finds():
    assert missing2.tomb_stages(0.0, 0.87, 10) == (10.0, 10.0)
    random, clock = missing2.tomb_stages(0.5, 0.87, 10)
    assert clock == 2 and random == pytest.approx(sum(math.exp(-0.435 * k) for k in range(1, 11)))
    assert missing2.tomb_stages(1 / 60, 0.87, 10)[1] == 10


def test_arctic_tomb_gives_armour_and_bursts_up_close(two_seconds):
    mods, dps, notes = missing2.arctic_tomb(TombBuild(), {"enemySkillTime": 2.0}, 1.5)
    assert mods[0]["name"] == "Armour" and mods[0]["type"] == "MORE"
    assert mods[0]["value"] == pytest.approx(10 * missing2.tomb_stages(0.5, 0.87, 10)[0], abs=0.01)
    # (every stage gained goes into a burst: hits a second x the mean stages x one stage's damage)
    assert dps == pytest.approx(0.25 * missing2.tomb_stages(0.25, 0.87, 10)[0] * 85.0)
    assert "without it 0" in notes[0]["play"]


def test_arctic_force_doesnt_reach_a_boss_far_away_and_no_hit_makes_no_burst(two_seconds, monkeypatch):
    from builder.search import boss_hits

    mods, dps, notes = missing2.arctic_tomb(TombBuild(), {"enemySkillTime": 2.0}, 7.0)
    assert mods and dps == 0.0 and "stands 7.0 m away" in notes[0]["basis"]
    assert missing2.arctic_tomb(TombBuild(skills=("Arctic Tomb",)), {"enemySkillTime": 2.0}, 1.5)[1] == 0.0
    monkeypatch.setattr(boss_hits, "land_share", lambda s: 0.0)
    monkeypatch.setattr(boss_hits, "block_share", lambda s: 0.0)
    mods, dps, _ = missing2.arctic_tomb(TombBuild(), {"enemySkillTime": 2.0}, 1.5)
    assert mods[0]["value"] == 100.0 and dps == 0.0  # (never hit: all ten stages, no burst)
    assert missing2.arctic_tomb(TombBuild(skills=("Comet",)), {}, 1.5) == ([], 0.0, [])


@both
def test_arctic_tombs_numbers_are_the_games(folder):
    stats, burst = held(folder, "ArcticTombPlayer"), held(folder, "TriggeredArcticTombPlayer")
    assert stats[missing2.TOMB_ARMOUR_STAT] == missing2.TOMB_ARMOUR
    assert stats[missing2.TOMB_STAGES_STAT] == missing2.TOMB_STAGES
    assert burst["active_skill_base_area_of_effect_radius"] == 10 * missing2.TOMB_RADIUS
    assert burst["arctic_tomb_area_of_effect_+%_final_per_stage"] == 100 * missing2.TOMB_AREA_A_STAGE
    assert burst["chance_to_trigger_arctic_tomb_on_taken_hit_%"] == 100


# --- U14: Eclipse ----------------------------------------------------------------------------------------------------
def test_eclipse_lasts_until_the_darkness_runs_out():
    assert missing2.eclipse_seconds(30, 7.3) == pytest.approx(3 + 2 + (30 - 7.3 - 14.6) / 29.2)
    assert missing2.eclipse_seconds(10, 7.3) == pytest.approx(3 + 1 + 2.7 / 14.6)
    assert missing2.eclipse_seconds(60, 7.3, most=60) > missing2.eclipse_seconds(30, 7.3)
    assert missing2.eclipse_seconds(20, 7.3, gained=0.6) > missing2.eclipse_seconds(20, 7.3)
    assert missing2.eclipse_seconds(0, 7.3) == 0.0


def test_eclipses_cycle_is_its_glory_its_cast_and_its_seconds():
    up, lost, seconds, uses = missing2.eclipse_cycle(30, 3.0, 7.3, 0.75)
    assert seconds == pytest.approx(missing2.eclipse_seconds(30, 7.3, 0.6))
    assert 1 / uses == pytest.approx(100 / 3 + 0.75 + seconds)
    assert up == pytest.approx(seconds * uses) and lost == pytest.approx(0.75 * uses)
    assert missing2.eclipse_cycle(30, 0.0, 7.3, 0.75) == (0.0, 0.0, 0.0, 0.0)  # (no Darkness gained: never)
    assert missing2.eclipse_cycle(30, 3.0, 7.3, 0.75, inc=50)[3] > uses  # (Glory generation)


def test_shades_that_dont_expire_gather_up_to_the_limit():
    assert missing2.shades_kept(1, 0.0, 3, 5) == 1 and missing2.shades_kept(3, 1.0, 3, 5) == 3
    assert missing2.shades_kept(1, 0.1, 3, 5) == pytest.approx(1.25)
    assert missing2.shades_kept(1, 1.0, 3, 5) == pytest.approx((2 * 2 + 3 * 3) / 5)  # (1 to 3 in 2 s, then 3)


def _ambusher(nodes, eclipse=True, level=None):
    """An Assassin whose Bloodstalker Ambushes every 10 s (9 s and one use), with Eclipse beside it."""
    passives = [{"name": n, "ascendancy": "Assassin"} for n in nodes]
    groups = [{"index": 1, "gems": [{"name": "Bloodstalker"}]}]
    if eclipse:
        groups.append({"index": 2, "gems": [{"name": "Eclipse", "enabled": True}]})

    def call(name, **kw):
        if name == "facts":
            return {"passives": passives, "items": []}
        if name == "groups":
            return {"groups": groups}
        if name == "stats":
            return {"Speed": 1.0}
        if name == "activeSkills":
            return {"skills": [{"name": "Eclipse", "levelStats": level or {}}] if kw.get("levelStats") else []}
        return {"rates": []}
    return types.SimpleNamespace(call=call, ctx=types.SimpleNamespace(
        gems={"Test Strike": {"skillTypes": ["Attack", "Melee"]}}, request=None))


@pytest.fixture
def unseen(tens, monkeypatch):
    from builder.preview import duplicity

    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.0, 0.0, "no boss cadence read"))


STRIKE = types.SimpleNamespace(name="Test Strike", group=9)
AT_20 = {"eclipse_base_darkness_drain_per_minute": 438, "chance_to_retain_40%_of_glory_on_use_%": 25}


def _more(mods):
    return next(number_of(m) for m in mods if m.get("line") == "1% more Damage")


def test_eclipse_makes_every_attack_an_ambush_while_it_lasts(unseen):
    from builder.preview import stealth
    from builder.search import press_charge

    nodes = ["First Blood", "Dark Fortune"]
    without, _ = stealth.ambush_model(_ambusher(nodes, eclipse=False), STRIKE, {"Speed": 1.0})
    build = _ambusher(nodes, level=AT_20)
    mods, notes = stealth.ambush_model(build, STRIKE, {"Speed": 1.0})
    # Dark Fortune fills all 30 Darkness in each 10 s cycle: 3 a second, 100 less 40% x 25% = 90 Glory in 30 s
    up, lost, seconds, uses = missing2.eclipse_cycle(30, 3.0, 7.3, 0.75, cost=90)
    shades = missing2.shades_kept(1, 0.1, 3, seconds)
    each = (1 + 0.02 * 30) * (1 + 0.5 * shades)
    share = up / (1 - lost)
    average = 1 + _more(without) / 100
    assert _more(mods) == pytest.approx(100 * ((1 - share) * average + share * each - 1), abs=0.01)
    assert _more(mods) > _more(without)
    time = next(m for m in mods if m.get(models.PLAYER_TIME_KEY) == "Eclipse")
    assert number_of(time) == pytest.approx(-100 * lost, abs=0.01)
    assert press_charge.own(build, "Eclipse").uses == pytest.approx(uses)  # (its time and cost charged once, there)
    assert build.ambush_share[0] == pytest.approx(0.1 + share * 0.9)
    assert build.ambush_hit["rate"] == pytest.approx((1 - up - lost) / 10 + share)
    assert build.ambush_hit["more"] == pytest.approx(_more(mods) / 100, abs=1e-3)
    note = next(n for n in notes if n["label"].startswith("Eclipse"))
    assert note["entry"] == missing2.ECLIPSE_ENTRY and "without it" in note["play"]


def test_eclipse_never_comes_with_no_darkness(unseen):
    from builder.preview import stealth
    from builder.search import press_charge

    plain, _ = stealth.ambush_model(_ambusher(["First Blood"], eclipse=False), STRIKE, {"Speed": 1.0})
    build = _ambusher(["First Blood"], level=AT_20)
    mods, notes = stealth.ambush_model(build, STRIKE, {"Speed": 1.0})
    assert mods == plain and press_charge.own(build, "Eclipse").uses == 0.0
    assert any(n["value"] == 0 and "Darkness" in n["basis"] and n["label"].startswith("Eclipse") for n in notes)


def test_eclipse_isnt_pressed_where_its_cast_costs_more_or_it_is_switched_off(unseen):
    from builder.preview import stealth
    from builder.search import press_charge

    build = _ambusher([], level=AT_20)
    out = missing2.eclipse(build, STRIKE, {"index": 2}, [], 30, 3.0, 30, 1.5, lambda shades: 1.55, 1, 0.1, 3)
    assert out["share"] == 0.0 and out["mods"] == [] and press_charge.own(build, "Eclipse").uses == 0.0
    assert "isn't pressed" in out["notes"][0]["basis"]
    nodes = ["First Blood", "Dark Fortune"]
    off = stealth.ambush_model(_ambusher(nodes, level=AT_20), STRIKE,
                               {"Speed": 1.0, "_forbidden": {missing2.ECLIPSE_ENTRY}})[0]
    assert off == stealth.ambush_model(_ambusher(nodes, eclipse=False), STRIKE, {"Speed": 1.0})[0]


def test_eclipse_is_no_longer_barred_beside_a_main_skill(tens, monkeypatch):
    from builder.search import usage

    rule = {"stats": {usage.GLORY: 100, usage.GLORY_FROM_DARKNESS: 100}, "usageCondition": True}
    assert [r.kind for r in usage.requirements("Eclipse", rule)] == ["glory from darkness"]
    build = types.SimpleNamespace(main_group=lambda: {"gems": [{"name": "Test Strike", "support": False}]})
    use = usage.Usage(build, types.SimpleNamespace(main_skill="Test Strike"))
    monkeypatch.setattr(use, "talisman_blockers", lambda name: [], raising=False)
    monkeypatch.setattr(usage.Usage, "rules", property(lambda self: {"Eclipse": rule}))
    assert use.blockers("Eclipse") == []
    use.conditions.main_skill = "Eclipse"
    assert "can't be the main skill" in use.blockers("Eclipse")[0]
    monkeypatch.setattr(rules10, "on", lambda *a: False)
    assert [r.kind for r in usage.requirements("Eclipse", rule)] == ["never"]


class RoundGems:
    """What missing2.eclipse_round asks of the search's Gems."""

    def __init__(self, darkness, score=2.0, after=2.0):
        self.placed, self.trials, self.left_out, self.resolve, self.score = [], [], {}, None, score
        self.ctx = types.SimpleNamespace(request=types.SimpleNamespace(max_buttons=5), rules={})
        self.build = types.SimpleNamespace(
            ambush_hit={"darkness": darkness} if darkness is not None else None, score=1.0, ctx=self.ctx,
            main_group=lambda: {"index": 1}, groups=lambda: [{"fromItem": False, "gems": [{"name": "Test Strike"}]}],
            set_group=self.place)
        self.after = after

    def place(self, **kw):
        self.placed.append(kw)
        self.build.score = self.after

    def usable_level(self, name):
        return 20

    def _offered(self, name, budget, stats):
        return True

    def budget_left(self):
        return {}

    def usage_stats(self):
        return {}

    def trial_mark(self, place, cap):
        self.trials.append(place)
        return self.score


def test_the_search_tries_eclipse_only_on_a_build_that_ambushes_with_darkness(tens, monkeypatch):
    from builder.search import gems as gems_module

    monkeypatch.setattr(gems_module, "gem_group_limit", lambda build: 9)
    end = float("inf")
    for darkness in (None, 0.0):
        idle = RoundGems(darkness)
        assert missing2.eclipse_round(idle, end) is False and idle.trials == []
    good = RoundGems(30.0)
    assert missing2.eclipse_round(good, end) is True
    assert good.placed[0]["gems"][0]["name"] == "Eclipse" and good.trials
    bad = RoundGems(30.0, score=0.9)
    assert missing2.eclipse_round(bad, end) is False and bad.placed == [] and "no gain" in bad.left_out["Eclipse"]
    full = RoundGems(30.0, score=None)
    assert missing2.eclipse_round(full, end) is False and "button" in full.left_out["Eclipse"]
    assert missing2.eclipse_round(types.SimpleNamespace(), end) is False  # (a stand-in search)


@both
def test_eclipses_numbers_are_the_games(folder):
    stats = held(folder, "EclipsePlayer")
    assert stats["active_skill_requires_X_glory"] == missing2.ECLIPSE_GLORY
    assert stats[missing2.GLORY_FROM_DARKNESS] == 100
    assert stats["eclipse_duration_until_darkness_drain_starts_ms"] == 1000 * missing2.ECLIPSE_GRACE
    assert stats["eclipse_darkness_drain_+%"] == 100 and stats["eclipse_darkness_drain_update_delay_ms"] == 1000
    assert stats["darkness_gained_+%_final_from_eclipse_to_grant"] == -100 * missing2.ECLIPSE_LESS
    buffs = folder / "tables" / "BuffDefinitions.json"
    if buffs.exists():
        names = [s["Id"] for s in json.loads((folder / "tables" / "Stats.json").read_text(encoding="utf-8"))]
        rows = json.loads(buffs.read_text(encoding="utf-8"))
        flags = {names[i] for i in next(r for r in rows if r.get("Id") == "eclipse")["GrantedFlags"]}
        assert {"eclipse_cannot_gain_glory", "shades_do_not_expire", "base_skills_count_as_used_from_stealth",
                "ambushing_skills_count_as_consuming_maximum_darkness_instead"} == flags
