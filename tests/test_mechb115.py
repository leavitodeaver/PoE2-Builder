"""MECHB115: Stampede's use time by movement speed after its 0.5 s start (models.stampede_use_time, stampede_runup;
RESEARCH97 R96-3)."""
import pytest

from builder.search import models

SETS = [{"label": "Slam", "TotalDPS": 100.0, "Speed": 2.0, "AreaOfEffectRadius": 32},
        {"label": "Footsteps", "TotalDPS": 400.0, "Speed": 2.0, "AreaOfEffectRadius": 12},
        {"label": "Explosion", "TotalDPS": 200.0, "Speed": 2.0, "AreaOfEffectRadius": 12,
         "AreaOfEffectRadiusSecondary": 32}]


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setattr(models, "STAMPEDE_RUNUP", True)
    monkeypatch.setattr(models, "STAMPEDE_USE_TIME", True)
    monkeypatch.setattr(models, "stampede_start_by_move", lambda: False)  # (0.5's text; 1.0's: the test at the end)
    monkeypatch.setattr(models, "STAMPEDE_WINDUP", False)  # (U422: and 0.5's start)


def _time(mods):
    return sum(m["value"] for m in mods if m["name"] == "TotalAttackTime")


def _more(mods):
    return 1 + sum(m["value"] for m in mods if m["name"] == "DPS") / 100


def test_use_time_formula():
    # +50% attack speed (PoB 1 / 1.5 s), no movement speed: 0.5 / 1.5 + 0.54 = 0.873 s, not PoB's 0.667 s
    assert models.stampede_use_time(1 / 1.5, 1.0, 0.0) == pytest.approx(0.5 / 1.5 + 0.54)
    # +30% movement speed at base attack speed, a 1.4 m charge
    assert models.stampede_use_time(1.0, 1.3, 1.4) == pytest.approx(0.5 + (0.2 + 0.54) / 1.3)
    assert models.stampede_use_time(1.0, 1.3, 0.0, start_by_move=True) == pytest.approx((0.5 + 0.54) / 1.3)
    assert models.stampede_use_time(1.0, 1.0, 0.0, slam=1.25) == pytest.approx(1.75)


def test_attack_speed_stacking_no_longer_counts_whole():
    """Speed 2.0 (x2 attack speed): PoB 0.5 s a use; the game 0.25 + 0.54 s (Slam alone) or with the run-up."""
    fast = [dict(s, Speed=8.0) for s in SETS]  # x8 attack speed: PoB 0.125 s; game 0.0625 + 0.54
    mods, notes = models.multi_set_model("Stampede", "Slam", fast, 1.0, False)
    game_alone = 0.5 / 8 + 0.54
    run = 1.2
    game_run = 0.5 / 8 + run / 7.0 + 0.54 + run / 3.7
    more = 1 + run / models.STAMPEDE_STEP * 6
    take = more / game_run > 1 / game_alone
    assert take
    assert _time(mods) == pytest.approx(game_run - 0.125, rel=1e-4)
    assert _more(mods) == pytest.approx(more, rel=1e-4)
    assert "movement speed" in notes[0]["basis"] and "UNVERIFIED" in notes[0]["basis"]
    assert "attack speed only its 0.5 s start" in notes[0]["play"]


def test_slam_alone_negative_time_on_a_movement_speed_build():
    """Base attack speed (PoB 1.0 s), +50% movement speed, no extra sets: the use is shorter than PoB's."""
    slam_only = [{"label": "Slam", "TotalDPS": 100.0, "Speed": 1.0, "AreaOfEffectRadius": 32}]
    mods, notes = models.multi_set_model("Stampede", "Slam", slam_only, 1.5, False)
    # footsteps / explosions read PoB's base radii but deal 0 here, so the run-up only costs: the Slam alone
    assert "Slam alone" in notes[0]["label"]
    assert _time(mods) == pytest.approx(0.5 + 0.54 / 1.5 - 1.0, rel=1e-4)
    assert _time(mods) < 0
    assert all(m.get("tag") == models.STAMPEDE_RUNUP_TAG for m in mods if m["name"] == "TotalAttackTime")


def test_rows_name_the_old_reading_and_the_unverified_start():
    _, notes = models.multi_set_model("Stampede", "Slam", SETS, 1.0, False)
    basis = notes[0]["basis"]
    assert "start timed by movement speed too" in basis and "whole 1.25 s end animation" in basis
    assert "MECHB104's reading" in basis


def test_switch_off_is_mechb104(monkeypatch):
    monkeypatch.setattr(models, "STAMPEDE_USE_TIME", False)
    mods, _ = models.multi_set_model("Stampede", "Slam", SETS, 1.0, False)
    assert _time(mods) == pytest.approx(1.2 / 7.0 + 1.2 / 3.7, rel=1e-3)


def test_hollow_form_free_runup_unchanged():
    old = models.stampede_model("Slam", SETS, {s["label"]: s["TotalDPS"] for s in SETS})
    assert models.multi_set_model("Stampede", "Slam", SETS, 1.0, True) == old and _time(old[0]) == 0


# --- Rampage (models.rampage_slam_model, R97) ---
from builder.search.models import Skill  # noqa: E402


def test_rampage_slams_by_movement_speed_not_attack_speed():
    main = Skill("Rampage", 1)
    mods, notes = models.rampage_slam_model(main, {"speed": 1.5, "speedMod": 1.5}, 1.2)
    more = next(m for m in mods if m["name"] == "DPS")
    assert 1 + more["value"] / 100 == pytest.approx(1.2 / 1.5, rel=1e-4)
    assert more.get("tag") == models.RAMPAGE_ENTRY
    assert "movement speed" in notes[0]["basis"] and "UNVERIFIED" in notes[0]["basis"]
    assert "25%" in notes[0]["basis"] and "R97-3" in notes[0]["basis"] and "Steer Rampage into the boss" in notes[0]["play"]


def test_rampage_left_alone_off_or_without_rate(monkeypatch):
    main = Skill("Rampage", 1)
    assert models.rampage_slam_model(main, None, 1.2)[0] == []
    assert models.rampage_slam_model(Skill("Furious Slam", 1), {"speed": 1, "speedMod": 1.5}, 1.0) == ([], [])
    monkeypatch.setattr(models, "RAMPAGE_MOVE_SPEED", False)
    assert models.rampage_slam_model(main, {"speed": 1, "speedMod": 1.5}, 1.0) == ([], [])


# --- Fissure branches: R93-8's side angles the headline (AUDIT61 A61-20), R96-6's rows ---
def _fsets(**dps):
    return [{"label": k.replace("_", " "), "TotalDPS": v, "Speed": 1.0} for k, v in dps.items()]


def test_fissure_branches_headline_is_the_side_angles():
    vf = Skill("Volcanic Fissure", 1, attack=True, melee=True)
    level = {models.FISSURE_BASE_STAT: 1, "number_of_branching_fissures": 2}
    upheaval = {models.FISSURE_EXTRA_STAT: 1}
    seen = models.fissure_branch_reach("line", 0.4, 2.0, seen=True)[0]
    mods, notes = models.fissure_count_model(vf, "Volcanic Fissure", _fsets(Volcanic_Fissure=100.0), level, upheaval,
                                             [], 0.4, distance=2.0)
    assert mods[0]["value"] == pytest.approx(100 * (2 + 4 * seen - 1), abs=0.01)
    basis = notes[0]["basis"]
    assert "LOW" in basis and "any direction (a70ccb08's reading" in basis
    assert "0.5 m branch half-width" in basis and "1.5 m branch half-width" in basis
    assert "anywhere along the main fissure" in basis and "UPPER" in basis


def test_half_width_rows_match_r96_table():
    # RESEARCH96's table at a 0.3 m boss, 2 m away: 0.131 / 0.225 / 0.356
    for w, want in ((0.5, 0.131), (1.0, 0.225), (1.5, 0.356)):
        assert models.fissure_branch_reach("line", 0.3, 2.0, half_width=w)[0] == pytest.approx(want, abs=0.001)


# --- Proximal Tangibility (models.PROXIMAL_MOD; R96 (a)) ---
from builder.search import bosses  # noqa: E402


def test_ethereal_melee_beast_at_the_boss_is_still_hit():
    melee = {"melee": True, "range": 10}  # 1 m from the boss: within 3 m
    plain = models.minion_boss_kills({}, 5000.0, 0.0, melee, "Companion: Bear", bosses.DEFAULT, player=2.0)[0]
    eth, how = models.minion_boss_kills({}, 5000.0, 0.0, melee, "Companion: Bear", bosses.DEFAULT, player=2.0,
                                        proximal=models.PROXIMAL_METRES)
    assert plain > 0 and eth == pytest.approx(plain) and "Ethereal" in how and "100%" in how


def test_ethereal_ranged_beast_far_from_the_boss_never_dies_to_it():
    ranged = {"melee": False, "range": 80}  # a ranged beast; you 9 m from the boss: its pack stays beyond 3 m
    plain = models.minion_boss_kills({}, 5000.0, 0.0, ranged, "Companion: Bear", bosses.DEFAULT, player=9.0,
                                     catch=models.MINION_CATCH_RANGE)[0]
    eth, how = models.minion_boss_kills({}, 5000.0, 0.0, ranged, "Companion: Bear", bosses.DEFAULT, player=9.0,
                                        catch=models.MINION_CATCH_RANGE, proximal=models.PROXIMAL_METRES)
    assert plain > 0 and eth == 0.0 and "never damage it" in how


def test_ethereal_switch_off(monkeypatch):
    monkeypatch.setattr(models, "PROXIMAL_TANGIBILITY", False)
    ranged = {"melee": False, "range": 80}
    a = models.minion_boss_kills({}, 5000.0, 0.0, ranged, "Companion: Bear", bosses.DEFAULT, player=9.0,
                                 catch=models.MINION_CATCH_RANGE)
    b = models.minion_boss_kills({}, 5000.0, 0.0, ranged, "Companion: Bear", bosses.DEFAULT, player=9.0,
                                 catch=models.MINION_CATCH_RANGE, proximal=models.PROXIMAL_METRES)
    assert a == b


def test_a_tamed_beasts_kept_ethereal_reaches_its_boss_deaths_with_a_row():
    from builder.search.assumptions import Assumptions, minion_boss_kill_rates
    from tests.test_mechb111 import _GuardBuild

    class Far(_GuardBuild):  # a ranged minion copy, you 9 m from the boss: its pack mostly beyond 3 m of it
        ROW = {**_GuardBuild.ROW, "minionMelee": False, "minionRange": 80.0}

        def call(self, method, **kw):
            if method == "getConfig":
                return {"input": {"enemyDistance": 90}}
            return super().call(method, **kw)
    name = "Skeletal Warrior Minion"
    found = [Skill(name, group=1, summon={"limit": 2, "duration": 0, "persistent": True})]
    build = Far(arbiter=False)
    rows = Assumptions(build).minion_rows(found)
    plain = minion_boss_kill_rates(build, found, rows, None)[(name, 1)]
    eth = minion_boss_kill_rates(build, found, rows, None, {1: {"mods": [models.PROXIMAL_MOD]}})[(name, 1)]
    other = minion_boss_kill_rates(build, found, rows, None, {2: {"mods": [models.PROXIMAL_MOD]}})[(name, 1)]
    assert plain[0] > 0 and eth[0] < plain[0] and other[0] == pytest.approx(plain[0])
    assert eth[2][models.MINION_NO_PROXIMAL] == pytest.approx(plain[0]) and "Ethereal" in eth[1]
    assert models.MINION_NO_PROXIMAL not in plain[2]


def test_a_totem_both_destroyed_and_left_keeps_both_readings_in_its_note():
    """POE2T12714's failure: the boss-walks-away branch replaced the boss-kill note (numbers were right)."""
    shock = Skill("Shockwave Totem", group=1, totem_limit=1.0)
    rates = {"Shockwave Totem": {"name": "Shockwave Totem", "totemDuration": 12.0}}
    killed = {"Shockwave Totem": (0.1, "test")}
    alone = models.totem_deaths([shock], shock, rates, killed=killed)[0]
    rate, how = models.totem_deaths([shock], shock, rates, killed=killed, leave={"Shockwave Totem": 0.05})
    assert rate == pytest.approx(alone + 0.05)
    assert "until the boss's hits destroy it" in how and "walks out of reach" in how


# --- Conductive Runes' detonation delay at its quality (DELAYED_LANDING_STAT; AUDIT62 A62-28) ---
def test_delayed_landing_reads_the_gems_own_delay_at_its_quality(monkeypatch):
    monkeypatch.setitem(models.DELAYED_LANDING, "Conductive Runes", 0.3)  # (MECH-A's c07a2cd1, on master)
    runes = Skill("Conductive Runes", 1, spell=True)
    boss = {"_boss": bosses.WORST}
    base_mods, base = models.delayed_landing_model(runes, boss, 1.4)
    q20_mods, q20 = models.delayed_landing_model(runes, boss, 1.4, {"rune_hazard_detonate_time_ms": 200})
    assert "0.3 s after" in base[0]["basis"]
    assert "0.2 s after" in q20[0]["basis"] and "200 ms at its level and quality" in q20[0]["basis"]
    assert q20_mods[0]["value"] == pytest.approx(100 * (bosses.still_there(boss, 1.4, 0.2)[0] - 1), abs=1e-3)
    assert q20_mods[0]["value"] > base_mods[0]["value"]  # (a shorter delay: less cut)
    comet = Skill("Comet", 1, spell=True)  # (no such stat: its table value)
    assert models.delayed_landing_model(comet, boss, 1.4, {"rune_hazard_detonate_time_ms": 200}) ==         models.delayed_landing_model(comet, boss, 1.4)


# --- Umbral Well: PoB's minion count taken off as PoB counted it (POE2T12736) ---
def test_umbral_correction_never_takes_more_than_pob_counted():
    notes = [{models.UMBRAL_COUNT_KEY: 2}]
    assert models.umbral_presence_mods(notes, 0.0) == []  # (PoB counted none: nothing taken off)
    mods = models.umbral_presence_mods(notes, 3.0)  # (PoB counts the shared ActiveSkeletonLimit once: 3)
    assert [m["value"] for m in mods] == [-3.0, -3.0]
    assert [m["value"] for m in models.umbral_presence_mods(notes)] == [-2.0, -2.0]  # (no count read: the notes')
    assert models.umbral_presence_mods([], 3.0) == []


def test_no_attack_speed_shortens_stampede_in_1_0(monkeypatch):
    """MECHR65, A67-557: "The speed of this Skill is affected by movement speed instead of Attack speed", and "This Skill's
    Attack Speed cannot be modified": the start goes by movement speed too. (U422) It is 0.5 x 0.27 s since patch 1.0.0."""
    monkeypatch.undo()
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert models.stampede_start_by_move()
    for pob in (1.0, 1 / 1.5, 1 / 8):
        assert models.stampede_use_time(pob, 1.3, 0.0) == pytest.approx((0.135 + 0.54) / 1.3)
    rates = set()
    for speed in (1.0, 2.0, 8.0):  # (PoB's DPS and rate both follow Attack Speed: the game's use rate does not)
        sets = [dict(x, Speed=speed, TotalDPS=x["TotalDPS"] * speed) for x in SETS]
        mods, notes = models.multi_set_model("Stampede", "Slam", sets, 1.0, False)
        rates.add(round(_more(mods) * 100 / (1 / speed + _time(mods)), 2))
        assert "attack speed nothing of it" in notes[0]["play"] and "0.5's text" in notes[0]["basis"]
    assert max(rates) - min(rates) < 0.05
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not models.stampede_start_by_move()


def test_the_added_time_is_the_games_seconds_at_any_action_speed():
    """MECHR65: PoB divides an added attack time by Action Speed, so the line holds the seconds times it."""
    plain = _time(models.multi_set_model("Stampede", "Slam", SETS, 1.0, False)[0])
    slowed = _time(models.multi_set_model("Stampede", "Slam", SETS, 1.0, False, 0.9)[0])
    assert plain > 0 and slowed == pytest.approx(0.9 * plain, abs=1e-4)


def test_the_windup_is_short_since_patch_1_0_0(monkeypatch):
    """U422: 1.0.0 cut "the windup time before beginning to run ... by approximately 70%"; the skill's own time went from 1 s to
    0.27 s in the data. The start is half of it, as before; the Slam and the run stand."""
    monkeypatch.undo()
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert models.stampede_start() == pytest.approx(0.135)
    assert 1 - models.stampede_start() / models.STAMPEDE_START == pytest.approx(0.7, abs=0.05)
    assert models.stampede_use_time(1.0, 1.0, 0.0) == pytest.approx(0.675)
    assert models.stampede_use_time(1.0, 1.0, 1.4) == pytest.approx(0.875)
    note = models.multi_set_model("Stampede", "Slam", SETS, 1.0, False)[1][0]
    assert "a use takes 0.135 s to start (patch 1.0.0" in note["basis"] and "a 0.5 s start (as before patch 1.0.0) x" in note["basis"]
    monkeypatch.setattr(models, "STAMPEDE_WINDUP", False)
    assert models.stampede_start() == 0.5
    old = models.multi_set_model("Stampede", "Slam", SETS, 1.0, False)[1][0]
    assert "a use takes 0.5 s to start + the charge" in old["basis"] and "as before patch 1.0.0" not in old["basis"]
    monkeypatch.setattr(models, "STAMPEDE_WINDUP", True)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.stampede_start() == 0.5


def test_the_games_data_has_the_short_time():
    """The number the start is worked out from, in the live game's own table (skipped without the tables)."""
    import json
    from pathlib import Path

    tables = Path(__file__).parents[1] / "data" / "game-27643583" / "tables"
    if not (tables / "GrantedEffectStatSets.json").exists():
        pytest.skip("no game tables here")
    names = [row["Id"] for row in json.loads((tables / "Stats.json").read_text(encoding="utf-8"))]
    effects = json.loads((tables / "GrantedEffects.json").read_text(encoding="utf-8"))
    sets = json.loads((tables / "GrantedEffectStatSets.json").read_text(encoding="utf-8"))
    own = sets[next(e["StatSet"] for e in effects if e["Id"] == "StampedePlayer")]
    constants = {names[k]: v for k, v in zip(own["ConstantStats"], own["ConstantStatsValues"])}
    assert constants["active_skill_base_attack_time_override"] == 1000 * models.STAMPEDE_TIME_10
    assert "attack_speed_cannot_be_modified" in [names[k] for k in own["ImplicitStats"]]
