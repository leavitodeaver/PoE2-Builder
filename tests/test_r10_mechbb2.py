"""R10 MECHBB2 (MECH-B2): the 1.0 rules of the MECHB2 queue's rows, each with its 0.5 path (POE2_RULES=0.5)."""
from __future__ import annotations

import pytest

from builder.search import models
from builder.search.models import Skill


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(FIXUP11, the manager's 18 Dec 01:29 decision: the approved 1.0 overlay stays ON; tests are made data-aware) Each
    1.0 correction tested here applies only while PoB's data is 0.5's (models.pob_data_05): over the overlay the data
    carries the 1.0 numbers itself and the code stands down (right). The tests pin the 0.5-data path they test (as
    test_r10_mechbc1, FIXUP8); test_overlay_stands_down below checks the stand-down."""
    monkeypatch.setattr(models, "POB_DATA_05", True)


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


# ---- AUDIT67 A67-21: 852's per-skill lines, one table; the Mace skills' 100% of base; Embrace the Fall's base ----

def test_a67_21_every_line_is_a_table_entry():
    for name in ("Shattering Spite", "Embrace the Fall", "Starborn Onslaught", "Escape Shot", "Spiral Volley", "Pounce",
                 "Wing Blast", "Blood Hunt", "Disengage", "Rake", "Spear of Solaris", "Hand of Chayula",
                 "Whirling Assault", "Armour Breaker", "Forge Hammer", "Sunder", "Volcanic Fissure",
                 "Righteous Descent"):
        assert name in models.ADDED_ATTACK_TIME_1_0, name

def _use_delta(mods, m):
    """(R10 MECHBB3, A67-31) the seconds a use moves: TotalAttackTime / TotalCastTime BASE as written, PoB's Speed BASE
    (additional_weapon_base_attack_time_ms: in the base time) over the speed multiplier `m`."""
    return (sum(x["value"] for x in mods if x.get("name") in ("TotalAttackTime", "TotalCastTime"))
            + sum(x["value"] for x in mods if x.get("name") == "Speed" and x.get("type") == "BASE") / m)


def test_1038_whirling_assault_1_s_total_to_1_5_s_added(rules10):
    wa = Skill("Whirling Assault", group=3, attack=True, attack_time_added=1.0, speed_mult=2.0,
               attack_speed_multiplier=-15)
    mods, notes = models.added_attack_time_1_0(wa)
    named = [m for m in mods if m.get("name")]
    assert [m["name"] for m in named] == ["TotalAttackTime", "Speed"]
    assert named[0]["value"] == pytest.approx(-1.0) and named[1]["value"] == pytest.approx(1.5)  # (A67-31: Speed BASE)
    assert _use_delta(mods, 2.0) == pytest.approx(1.5 / 2.0 - 1.0, abs=1e-6)
    # (RECHECK3D: its -15% is 0 in the 1.0 export, WhirlingAssaultPlayer AttackSpeedMultiplier -15 -> 0, though no
    # patch-note line says so: the game data wins)
    assert [m["value"] for m in mods if m.get("kind") == "SkillData"] == [0.0]


def test_965_sunder_loses_its_penalty_and_gains_0_7_s_added(rules10):
    sunder = Skill("Sunder", group=4, attack=True, melee=True, speed_mult=1.4, attack_speed_multiplier=-60)
    mods, notes = models.added_attack_time_1_0(sunder)
    data = [m for m in mods if m.get("kind") == "SkillData"]
    assert data == [{"kind": "SkillData", "skill": "Sunder", "key": "attackSpeedMultiplier", "value": 0, "group": 4}]
    added = [m for m in mods if m.get("name") == "Speed"]
    assert added[0]["value"] == pytest.approx(0.7) and added[0]["group"] == 4  # (A67-31: Speed BASE, PoB divides)
    assert _use_delta(mods, 1.4) == pytest.approx(0.7 / 1.4, abs=1e-6)
    assert "100% of base" in notes[0]["basis"] and "40%" in notes[0]["basis"]


def test_the_mace_lines_wait_on_05_data_only(rules10):
    # 1.0 data: no penalty, no Total Attack Time read: nothing (no double count)
    assert models.added_attack_time_1_0(Skill("Sunder", group=4, attack=True, speed_mult=1.4,
                                              attack_speed_multiplier=None)) == ([], [])
    assert models.added_attack_time_1_0(Skill("Forge Hammer", group=4, attack=True, speed_mult=1.4,
                                              attack_speed_multiplier=0)) == ([], [])


def test_1030_hand_of_chayula_both_parts(rules10):
    hoc = Skill("Hand of Chayula", group=1, attack=True, attack_time_added=0.35, speed_mult=2.0,
                attack_speed_multiplier=-11)
    mods, _ = models.added_attack_time_1_0(hoc)
    assert any(m.get("key") == "attackSpeedMultiplier" for m in mods)
    assert _use_delta(mods, 2.0) == pytest.approx(0.25 - 0.35)


def test_466_embrace_the_fall_1_5_s_base(rules10):
    etf = Skill("Embrace The Fall", group=5, attack=True, attack_time_added=0.6, speed_mult=1.25, base_attack_time=650)
    mods, notes = models.added_attack_time_1_0(etf)
    assert {"kind": "SkillData", "skill": "Embrace The Fall", "key": "attackTime", "value": 1500.0, "group": 5} in mods
    assert next(m for m in mods if m.get("name") == "TotalAttackTime")["value"] == pytest.approx(-0.6)
    assert "0.65 s base" in notes[0]["basis"]
    # 1.0 data (no Total read): nothing
    assert models.added_attack_time_1_0(Skill("Embrace The Fall", group=5, attack=True, speed_mult=1.25)) == ([], [])


def test_a67_21_the_05_path(rules05):
    sunder = Skill("Sunder", group=4, attack=True, speed_mult=1.4, attack_speed_multiplier=-60)
    assert models.added_attack_time_1_0(sunder) == ([], [])


def test_a67_21_a_triggered_attack_is_not_timed(rules10):
    rake = Skill("Rake", group=1, attack=True, triggered=True, attack_time_added=0.4, speed_mult=2.0)
    assert models.added_attack_time_1_0(rake) == ([], [])


# ---- AUDIT67 A67-25: the build's "+N second to Total / Added Cast / Attack Time" lines, one mechanism ----

def test_a67_25_doedres_total_cast_time_on_spells(rules10):
    texts = ["Spells have +0.1 second to Total Cast Time", "100% increased Spell Damage"]
    comet = Skill("Comet", group=2, spell=True, speed_mult=1.3)
    mods, notes = models.item_use_time_1_0(comet, texts)
    assert mods == [{**models.raw_mod("TotalCastTime", "BASE", 0.1, "Comet", tag="ItemUseTime10"), "group": 2}]
    assert "if it scaled" in notes[0]["value"]
    # an attack: not reached
    assert models.item_use_time_1_0(Skill("Sunder", group=3, attack=True, speed_mult=1.3), texts) == ([], [])


def test_a67_25_an_added_line_scales(rules10):
    texts = ["Attacks have +0.2 seconds to Added Attack Time"]
    mods, _ = models.item_use_time_1_0(Skill("Sunder", group=3, attack=True, speed_mult=2.0), texts)
    assert mods[0]["name"] == "Speed" and mods[0]["type"] == "BASE" and mods[0]["value"] == pytest.approx(0.2)
    assert _use_delta(mods, 2.0) == pytest.approx(0.1)


def test_a67_25_gates(rules10, monkeypatch):
    texts = ["Spells have +0.1 second to Total Cast Time"]
    assert models.item_use_time_1_0(Skill("Comet", group=2, spell=True, triggered=True), texts) == ([], [])
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.item_use_time_1_0(Skill("Comet", group=2, spell=True), texts) == ([], [])


def test_a67_25_the_05_path(rules05):
    texts = ["Spells have +0.1 second to Total Cast Time"]
    assert models.item_use_time_1_0(Skill("Comet", group=2, spell=True), texts) == ([], [])


# ---- R10 rule 2: 1.0's gem damage over PoB's 0.5 data (937 Firestorm, 1004 Volcano, 984 Skeletal Brute) ----

def test_937_1004_the_notes_base_damage(rules10):
    fs = Skill("Firestorm", group=2, spell=True, stat_set="Ice Bolts")
    mods, notes = models.gem_damage_1_0(fs)
    assert mods[0]["name"] == "Damage" and mods[0]["value"] == pytest.approx(100 * (285 / 238 - 1), abs=1e-3)
    assert mods[0]["group"] == 2 and "937" in notes[0]["basis"]
    # (RECHECK3C, A80-4) Volcano by gem level from the 1.0 export: level 20 is the notes' ratio (to their rounding)
    vol = Skill("Volcano", group=3, spell=True, stat_set="Projectiles")
    assert models.gem_damage_1_0(vol)[0][0]["value"] == pytest.approx(100 * (248 / 230 - 1), abs=0.2)
    # an unknown scored set: the first set's
    first = models.gem_damage_1_0(Skill("Volcano", group=3))[0][0]["value"]
    assert first == pytest.approx(100 * (323 / 302 - 1), abs=0.02)


def test_a80_4_volcano_by_gem_level(rules10):
    """AUDIT81 A80-4: Volcano's 1.0 ratio grows with gem level (the 1.0 export, VolcanoPlayer / VolcanoProjectilePlayer):
    no change at 1 (the old level-20 constant was an OVERCOUNT there), x1.036 at 13, x1.221 / x1.256 at 40 (UNDER)."""
    def at(level, set_label):
        mods, notes = models.gem_damage_1_0(Skill("Volcano", group=3, spell=True, stat_set=set_label, gem_level=level))
        return (1 + mods[0]["value"] / 100, notes[0]["basis"]) if mods else (1.0, "")
    assert at(1, "Eruption")[0] == 1.0 and at(1, "Projectiles")[0] == 1.0
    assert at(13, "Eruption")[0] == pytest.approx(1.0363, abs=1e-4)
    ratio, basis = at(40, "Projectiles")
    assert ratio == pytest.approx(1.2562, abs=1e-4) and "export" in basis
    assert at(40, "Eruption")[0] == pytest.approx(1.2207, abs=1e-4)
    # Firestorm's ratio is one at every level in the export: its constant stays
    fs = models.gem_damage_1_0(Skill("Firestorm", group=2, spell=True, stat_set="Firestorm", gem_level=1))[0][0]
    assert fs["value"] == pytest.approx(100 * (333 / 278 - 1), abs=1e-3)


def test_984_the_brutes_20_more(rules10):
    mods, notes = models.gem_damage_1_0(Skill("Skeletal Brute", group=4, summon={"limit": 2}))
    assert mods[0]["minion"] is True
    assert mods[0]["value"] == 20.0 and "Shattering Roar" in notes[0]["basis"]


def test_gem_damage_gates(rules10, monkeypatch):
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.gem_damage_1_0(Skill("Firestorm", group=2)) == ([], [])


def test_gem_damage_the_05_path(rules05):
    assert models.gem_damage_1_0(Skill("Firestorm", group=2)) == ([], [])
    assert models.gem_damage_1_0(Skill("Skeletal Brute", group=4)) == ([], [])


# ---- 1.0.0 line 1736: Rapid Assault takes Limit modifiers ----

def test_1736_rapid_assaults_limit_reads_the_builds_sources():
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    class FakeBuild:
        ctx = SimpleNamespace(gems={"Rapid Assault": {"skillTypes": ["Attack", "Melee", "Spear"]}})

        def call(self, what, **_):
            return {"skills": [{"name": "Rapid Assault", "group": 3,
                                "levelStats": {models.RAPID_ASSAULT_LIMIT_STAT: 5},
                                "supportStats": {"base_limit_+": 1}}]}

    fake = SimpleNamespace(build=FakeBuild())
    limit = Assumptions.stat_limit(fake, models.RAPID_ASSAULT, models.RAPID_ASSAULT_LIMIT_STAT,
                                   models.DETONATED_SETS[models.RAPID_ASSAULT][2], ["Skills have +1 to Limit"], 3)
    assert limit == 7
    # the share set off rises with it where uses x 30 s passed 5
    assert models.detonated_share(models.RAPID_ASSAULT, 1.0, 0.1, limit=7) > models.detonated_share(
        models.RAPID_ASSAULT, 1.0, 0.1)


# ---- 1.0.0 line 1702: echoed Warcries shatter Earthshatter's spikes ----

def test_1702_each_echo_finds_the_spikes_slammed_since():
    # one slam a second, a cry every 10 s with Echoing Cry's 2 Echoes 1.3 s apart, Limit 6 / 6 s: a cycle's gaps give
    # the cry 6 spikes (detonated_share's 0.6) and each Echo 1.3: (6 + 1.3 + 1.3) / 10 = 0.86
    extra = models.echo_shatter_share(1.0, [(0.1, 2, 1.3)], 6, 6.0)
    assert extra == pytest.approx(0.26)
    assert models.detonated_share("Earthshatter", 1.0, 0.1, 6, 6.0) + extra == pytest.approx(0.86)
    # the Limit caps what an Echo finds; no Echo or no slams: nothing
    assert models.echo_shatter_share(10.0, [(0.1, 2, 1.3)], 6, 6.0) == pytest.approx(0.1 * 2 * 6 / 10)
    assert models.echo_shatter_share(1.0, [(0.1, 0, 1.3)], 6, 6.0) == 0.0
    assert models.echo_shatter_share(0.0, [(0.1, 2, 1.3)], 6, 6.0) == 0.0


# ---- 1.0.0 lines 925 / 926: Stormblast Bolts set off by Galvanic Rounds' arcs; 30% more when Detonated ----

def test_926_arcs_add_set_offs_and_the_detonated_part_is_30_more(monkeypatch):
    monkeypatch.setattr(models, "POB_DATA_05", False)  # (the base-damage ratio apart)
    # 1 shot / s; Detonators 0.1 / s (each sets off all lying: limit 10 shots, 10 s: 1.0 share alone would be 1) ->
    # take a slow Detonator: 0.02 / s -> 0.2 share; arcs 0.6 hits / s x 2 bolts / 3 -> 0.4
    share, more, how = models.stormblast_1_0(1.0, 0.02, 0.6, None, None)
    assert share == pytest.approx(0.6)
    assert more == pytest.approx(1 + 0.3 * 0.2 / 0.6)
    assert "arcing shots and chaining Lightning beams 40%" in how  # (RECHECK3C: the beams named)
    # no arcs: the Detonated part is all of it: x1.3
    assert models.stormblast_1_0(1.0, 0.02, 0.0, None, None)[1] == pytest.approx(1.3)
    # capped together at 1, the parts scaled
    share, more, _ = models.stormblast_1_0(1.0, 0.08, 0.9, None, None)
    assert share == 1.0 and more == pytest.approx(1 + 0.3 * 0.8 / (0.8 + 0.6))
    # nothing sets them off: 0
    assert models.stormblast_1_0(1.0, 0.0, 0.0, None, None)[0] == 0.0


def test_926_the_explosions_base_damage_by_level():
    # (RECHECK3: the 1.0 export, StormblastBoltsExplosionPlayer 164% at 9 / 347% at 20 against 0.5's 222% / 470%: x0.739,
    # lower; the note's 267-632% isn't the game's)
    assert models.stormblast_explosion_ratio(20) == pytest.approx(347 / 470)
    assert models.stormblast_explosion_ratio(9) == pytest.approx(164 / 222)
    assert models.stormblast_explosion_ratio(3) == pytest.approx(164 / 222)
    assert models.stormblast_explosion_ratio(15) == pytest.approx(0.7385, abs=0.002)


def test_926_galvanic_rounds_by_both_names(monkeypatch):
    beams = {"Arc", "Lightning Arrow", "Ball Lightning", "Orb of Storms"}  # (RECHECK3C: the counted beam sources)
    assert models.arcing_sources() == {"Galvanic Rounds", "Shockburst Rounds"} | beams
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.arcing_sources() == {"Galvanic Rounds"} | beams
    assert models.stormblast_explosion_ratio(20) == 1.0


def test_926_any_chaining_lightning_beam_sets_the_bolts_off(rules10):
    """(RECHECK3C) the 1.0 text: '[Lightning] beams and [Detonator] Skills will cause these bolts to explode'. Arc /
    Lightning Arrow / Ball Lightning / Orb of Storms count (exact gem names: Arctic Armour is no Arc); the conditional
    and triggered beam sources are named as not counted."""
    from types import SimpleNamespace
    from builder.search.assumptions import Assumptions

    class FakeBuild:
        ctx = SimpleNamespace(gems={})
        objective = SimpleNamespace(press_scales={}, press_choices={"Arc": 0.5, "Arctic Armour": 0.25,
                                                                    "Galvanic Rounds": 1.0})

        def groups(self):
            return [{"index": i, "gems": [{"name": n}]} for i, n in
                    ((0, "Stormblast Bolts"), (1, "Arc"), (2, "Arctic Armour"))]

        def call(self, what, **kw):
            if what == "activeSkills":
                return {"skills": []}
            return {"rates": [{"name": {1: "Arc", 2: "Arctic Armour"}[i], "speed": 2.0} for i in kw["indices"]]}

    a = Assumptions.__new__(Assumptions)
    a.build = FakeBuild()
    rate, how = a.detonator_rate(0, models.arcing_sources(), exact=models.BEAM_SOURCES_1_0)
    assert rate == pytest.approx(0.5, abs=1e-6)  # (Arc's chosen rate; Arctic Armour not matched)
    # without `exact`, the substring match would take Arctic Armour too (the reason for it)
    assert a.detonator_rate(0, models.arcing_sources())[0] == pytest.approx(0.75, abs=1e-6)
    share, more, sb_how = models.stormblast_1_0(1.0, 0.0, 0.5, None, None, 20)
    assert share == pytest.approx(0.5 * models.ARC_BOLTS_A_HIT / models.STORMBLAST_BOLTS_A_SHOT)
    assert "chaining Lightning beams" in sb_how and "Ember Fusillade" in sb_how and "UNDERCOUNT" in sb_how


def test_926_det_more_scales_the_set_off_part_only():
    sets = [{"label": "Impact", "TotalDPS": 100.0}, {"label": "Explosion", "TotalDPS": 300.0}]
    sb = Skill("Stormblast Bolts", group=1, attack=True)
    _, plain = models.detonated_set_model(sb, "Impact", sets, 1.0, 0.0, "x", share=0.5)
    _, more = models.detonated_set_model(sb, "Impact", sets, 1.0, 0.0, "x", share=0.5, det_more=1.3)
    print(plain[0]["value"], more[0]["value"])
    assert plain[0]["value"] == "x2.500" and more[0]["value"] == "x2.950"


# ---- 1.0.0 line 592: a Hazard's duration ticks only while armed ----

def test_592_a_caltrop_lives_its_arming_time_plus_8_s(rules10, monkeypatch):
    assert models.caltrops_life() == models.CALTROPS_SECONDS  # (no arming time found: CALTROPS_ARMING 0)
    monkeypatch.setattr(models, "CALTROPS_ARMING", 0.5)
    assert models.caltrops_life() == pytest.approx(8.5)


def test_592_r101_59_a_caltrop_arms_as_it_lands(rules10):
    # (R10 MECHBB3: its flight at 4 m/s, the support's 3 m ~0.75 s, Trail's 0.8 m 0.2 s; Controlled Hazard +3 s)
    assert models.caltrops_life(3.0) == pytest.approx(8.75)
    assert models.caltrops_life(models.TRAIL_CALTROPS_SPREAD) == pytest.approx(8.2)
    assert models.caltrops_life(3.0, controlled=True) == pytest.approx(11.75)
    # the support's cap (20 active over the life) binds on a fast spear: 20 / 11.75 a second with Controlled Hazard
    dps, notes = models.caltrops_support_model(100.0, 1.0, "", 3.0, 2.0, "", 10.0, 100.0, "Spear", controlled=True)
    assert "11.75 s" in " ".join(n.get("basis", "") + n.get("value", "") for n in notes)


def test_592_the_05_path(rules05, monkeypatch):
    monkeypatch.setattr(models, "CALTROPS_ARMING", 0.5)
    assert models.caltrops_life() == models.CALTROPS_SECONDS
    assert models.caltrops_life(3.0, controlled=True) == models.CALTROPS_SECONDS


# ---- 1.0.0 line 980: Hexblast may detonate a curse early, at 65% less damage ----

def _curse(by_hand=True, duration=9.0):
    return models.CurseUse("Vulnerability", 1.0, "x", by_hand, duration, hexblast=True, delay=1.5)


def test_980_a_hand_cast_curse_still_waits(rules10):
    # (RECHECK6: shares of PoB's 0.5 hit, the 1.0 game files: early 2.75 / 7.8 = 0.353, waited x3 = 1.058)
    # cast 0.7: early 0.353 x (1 - 0.7 / 2.2) / 2.2 = 0.109 a second against waiting 1.058 x (1 - 0.7 / 6.7) / 6.7 = 0.141
    # (FIXUP11: data-aware) the shares are of the hit PoB scores: 0.5's base (2.75 / 7.8, x3 waited) or, over the 1.0
    # overlay, the cut 1.0 base itself (1.0, x3 waited); models.hexblast_shares_10 picks by the data in force
    left, full = models.hexblast_shares_10()
    assert full == pytest.approx(3 * left)
    cycle, value, early = models.hexblast_play(_curse(), 0.7)
    assert not early and value == pytest.approx(full) and cycle == pytest.approx(0.7 + 1.5 + 4.5)


def test_980_a_curse_put_back_by_itself_is_detonated_as_it_lands(rules10):
    # no recast: early 0.353 / 1.5 = 0.235 a second against waiting 1.058 / 6.0 = 0.176 (RECHECK6's shares)
    left, _ = models.hexblast_shares_10()  # (FIXUP11: data-aware, as above)
    cycle, value, early = models.hexblast_play(_curse(by_hand=False), 0.0)
    assert early and value == pytest.approx(left) and cycle == pytest.approx(1.5)
    # a short curse: waiting wins again (1.058 / (1.5 + 1) = 0.423 > 0.235)
    assert not models.hexblast_play(_curse(by_hand=False, duration=2.0), 0.0)[2]


def test_980_the_model_weights_the_detonations_by_their_damage(rules10):
    main = Skill("Hexblast", group=1, spell=True)
    # an auto-applied curse: 1 / 1.5 s detonations at 35.3% (RECHECK6) against 2 casts a second: 0.667 / 2 x 0.353
    # -> 88.2% less on PoB's 0.5 data; over the 1.0 overlay 0.667 / 2 x 1.0 -> 66.7% less (FIXUP11: data-aware)
    left, _ = models.hexblast_shares_10()
    mods, notes = models.hexblast_model([main], [_curse(by_hand=False)], {"Speed": 2.0}, main)
    less = next(m for m in mods if "less" in str(m))
    assert less["scale"] == pytest.approx(100 * (1 - (1 / 1.5) / 2.0 * left), abs=0.01), less
    assert "detonated as it lands" in notes[0]["basis"]


def test_980_the_05_path(rules05):
    assert not models.hexblast_play(_curse(by_hand=False), 0.0)[2]


# ---- 1.0.0 line 1226: Profane Decay deals no damage (it inflicts Decay) ----

def _decay_parts(in_full=True):
    return [{"curse": "Despair", "dot": 300.0, "seconds": 8.0, "landings": 0.2, "how": "x", "in_full": in_full}]


def test_1226_profane_decay_adds_nothing_and_takes_pobs_count_off(rules10):
    added, notes = models.profane_decay_model(_decay_parts())
    assert added == pytest.approx(-300.0) and "no damage" in notes[0]["label"] and "1226" in notes[0]["basis"]
    assert models.profane_decay_model(_decay_parts(in_full=False))[0] == 0.0


def test_1226_the_05_path(rules05):
    added, _ = models.profane_decay_model(_decay_parts(in_full=False))
    assert added == pytest.approx(300.0)


def test_overlay_stands_down(rules10, monkeypatch):
    """(FIXUP11) Over the approved 1.0 overlay (models.pob_data_05 False) the by-level corrections stand down: PoB's
    data already holds the 1.0 numbers (applying them again would count them twice)."""
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.gem_damage_1_0(Skill("Volcano", group=3, spell=True, stat_set="Projectiles", gem_level=40)) == ([], [])
