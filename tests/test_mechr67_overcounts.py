"""MECHR67: damage that counted too high (the fresh audit's group 2), the rules without Path of Building."""
import math
import types
from pathlib import Path

import pytest

from builder.search import models
from builder.search.models import Skill

ROOT = Path(__file__).resolve().parents[1]

LIONEYE = "Repeatable Attacks with this Bow Repeat +2 times if no enemies are in your Presence"
CHANCE = "Repeatable Attacks have 25% chance to Repeat an additional time"
FAR = {"PresenceRadius": 40}


# D95: Lioneye's Glare asks whether the skill can Repeat -------------------------------------------------------------

def test_lioneyes_glare_leaves_a_skill_without_the_repeatable_tag_alone():
    rain = Skill("Rain of Arrows", group=1, attack=True)
    mods, notes = models.lioneye_model([LIONEYE], FAR, rain, 5.0, True)
    assert mods == [] and notes[0]["value"] == "+0" and "isn't Repeatable" in notes[0]["basis"]
    arrow = Skill("Lightning Arrow", group=1, attack=True, repeatable_attack=True)
    assert models.lioneye_model([LIONEYE], FAR, arrow, 5.0, True)[1][0]["value"] == "x2.727"


def test_a_channelled_skill_with_the_tag_follows_one_rule_for_both_lines_and_says_so():
    snipe = Skill("Snipe", group=1, attack=True, repeatable_channel=True)
    for line, value in ((LIONEYE, "x2.727"), (CHANCE, f"x{1.25 / 1.0125:.3f}")):
        mods, notes = models.lioneye_model([line], FAR, snipe, 5.0, True)
        assert mods and notes[0]["value"] == value and notes[0]["confidence"] == "MEDIUM"  # (each Repeat hits the boss)
        assert "CHANNELLED is HIGH" in notes[0]["basis"] and "EVERY Repeat a perfect one" in notes[0]["basis"]
    squall = Skill("Perfect Squall", group=1, attack=True, repeatable_channel=True)
    assert "CHANNELLED is MEDIUM" in models.lioneye_model([LIONEYE], FAR, squall, 5.0, True)[1][0]["basis"]
    assert models.attack_repeats(Skill("Snipe", attack=True, repeatable_channel=True, triggered=True))[0] is False


# PATCH101: GGG withdrew the Feral fix -----------------------------------------------------------------------------------

def test_a_feral_build_that_shapeshifts_is_warned_and_nothing_is_taken_off():
    lines = ["{variant:2}Feral", "15% increased Damage while Shapeshifted", "+10 to Strength"]
    note, = models.feral_form_warning(lines, ["Maul", "Pounce"])
    assert note["value"] == "nothing taken off" and note["confidence"] == "UNVERIFIED"
    assert "Maul, Pounce" in note["basis"] and '"15% increased Damage while Shapeshifted"' in note["basis"]
    keystone = ["Shapeshifting Skills may be used with any Martial Melee Weapon", "Cannot Dual Wield"]
    assert "no \"while Shapeshifted\" line" in models.feral_form_warning(keystone, ["Maul"])[0]["basis"]


def test_no_feral_warning_without_the_keystone_or_a_shapeshift_skill():
    assert models.feral_form_warning(["Feral Invocation has 10% more Damage"], ["Maul"]) == []
    assert models.feral_form_warning(["Feral"], []) == []


# D51: a Mirage needs a shot ------------------------------------------------------------------------------------------

def deadeye(shots, **kw):
    main = Skill("Lightning Arrow", group=1, attack=True)
    eye, rain = Skill("Mirage Deadeye", group=3), Skill("Rain of Arrows", group=3, attack=True)
    return models.mirage_model([main, eye, rain], main, {"Mirage Deadeye": (20, 0)}, shots=shots, **kw)


@pytest.mark.parametrize("rate", [1e-300, 1e-12, 9e-11, 1.1e-10, 1e-6])
def test_nearly_no_shots_make_nearly_no_mirage_and_no_crash(rate):
    """POE2T38625: a rate that settled down to almost nothing counted 0 shots a Mirage, and the division by it ended the search."""
    ups: dict = {}
    mods, notes, _ = deadeye((rate, 2.0, "a rate settled down to almost nothing"), ups=ups)
    assert notes and all(0.0 <= up < 1e-4 for up in ups.values()) and ups


def test_a_mirage_is_up_as_often_as_the_builds_shots_make_one():
    for rate, speed, up in ((1.5, 1.5, 5 / (10 + 1 / 3)), (1 / 24, 1.2, 5 / 24), (1 / 3000, 1.2, 5 / 3000)):
        mods, notes, groups = deadeye((rate, speed, "test"))
        assert groups == {3} and mods[0]["scale"] == pytest.approx(100 * (up - 1), rel=1e-3)
    mods, notes, groups = deadeye((0.0, 0.0, "no Projectile Attack of yours is used"))
    assert groups == set() and mods[0]["scale"] == pytest.approx(-100) and "no Projectile Attack" in notes[0]["basis"]


def test_a_starved_build_holds_a_shot_for_the_mirage_and_the_row_says_what_unheld_shots_give():
    _, notes, _ = deadeye((1 / 9, 1.2, "test"), free_shot="Bow Shot")
    assert notes[0]["value"] == round(5 / (10 + 0.5 / 1.2), 2)
    assert f"{5 / 18:.0%}" in notes[0]["basis"] and "keep the Mana of one shot" in notes[0]["play"]
    _, notes, _ = deadeye((1 / 24, 1.2, "test"), free_shot="Bow Shot")
    assert "Bow Shot costs no Mana" in notes[0]["play"] and "50%" in notes[0]["play"]  # (MISSING3: under a button cap)
    assert models.mirage_period(0.0, 1.0) == math.inf and models.mirage_period(2.0, 0.0) == 10.0


def test_more_shots_never_make_fewer_mirages():
    ups = [1 / models.mirage_period(r / 100, 1.3) for r in range(1, 131)]
    assert all(b >= a for a, b in zip(ups, ups[1:]))


# D76: a Wolf Pack is one pack ----------------------------------------------------------------------------------------

def test_a_wolf_pack_is_one_pack_whatever_a_minion_limit_says():
    wolves = Skill("Wolf Pack", 3, summon={"limit": 3, "persistent": True, "duration": 0})
    assert models.minion_alive_count(wolves, 6)[0] == 6


# D71: Selfless Remnants ----------------------------------------------------------------------------------------------

def test_selfless_remnants_sends_the_blooms_to_allies(monkeypatch):
    from builder.search import assumptions
    from builder.search.flasks import WILDWOOD, Charges, bloom_note, bloom_remnants

    monkeypatch.setattr(assumptions, "bloom_collected", lambda build, skills, texts: (1.0, "all"))
    gems = [{"name": WILDWOOD}, {"name": "Selfless Remnants"}]
    build = types.SimpleNamespace(groups=lambda: [{"enabled": True, "gems": gems}],
                                  call=lambda method, **kw: {"skills": [{"name": WILDWOOD, "supportStats": {}}]})
    gain = Charges.from_bridge({"blooms": {"rate": 0.8, "life": 5, "mana": 5, "charm": 5}})
    got = bloom_remnants(build, gain, [])
    assert got.bloom_rate == 0 and "allies" in bloom_note(got)
    gems.pop()
    assert bloom_remnants(build, gain, []).bloom_rate == pytest.approx(0.8)


# D74: a triggered skill's stored uses --------------------------------------------------------------------------------

def test_one_stored_use_keeps_the_old_formula_exactly():
    for uses, chance, wait in ((4, 0.25, 0.5), (3, 0.4, 0.25), (1.7, 0.9, 1.0), (2.0, 1.0, 0.5)):
        old = uses / (max(1, math.ceil(wait * uses - 1e-9)) + 1 / chance - 1)
        assert models.cooldown_trigger_rate(uses, chance, wait) == pytest.approx(old, rel=1e-12)


def test_more_stored_uses_lose_fewer_triggers_and_never_pass_either_limit():
    for uses in (0.7, 1.3, 2.0, 4.0, 9.0):
        for chance in (0.05, 0.3, 0.75, 1.0):
            rates = [models.cooldown_trigger_rate(uses, chance, 0.5, k) for k in range(1, 7)]
            assert all(b >= a - 1e-9 for a, b in zip(rates, rates[1:])), (uses, chance, rates)
            assert rates[-1] <= min(uses * chance, 1 / 0.5) + 1e-9
    assert models.cooldown_trigger_rate(4, 0.25, 0.5, 5) == pytest.approx(0.99, abs=0.02)  # (0.8 with one stored)


def test_stored_uses_by_skill_and_level():
    assert [models.trigger_stored("TriggeredMoltenShowerPlayer", lv) for lv in (None, 1, 8, 13, 19, 25)] == [3, 3, 4, 5, 6, 6]
    assert models.trigger_stored("UniqueBreachLightningBoltPlayer") == 5 and models.trigger_stored("Anything") == 1


def test_a_skill_storing_one_use_loses_the_hits_during_its_cooldown():
    """Volcanic Eruption (0.4 s, one stored use): 2.6 hits a second all on an Ignited boss trigger every 2nd hit."""
    one = models.event_trigger_model(models.VOLCANIC_ERUPTION, 2.6, 1 / 0.4, 10.0, "t", "Sunder", 0.0, 2.6)[0]
    assert one == pytest.approx(13.0)  # (before: min(2.6, 2.5) x 10 = 25.0)
    slow = models.event_trigger_model(models.VOLCANIC_ERUPTION, 0.7, 1 / 0.4, 10.0, "t", "Sunder", 0.0, 1.4)[0]
    assert slow == pytest.approx(7.0)  # (slower than the cooldown: every hit on an Ignited boss)


# D42 / D46 / D23: the clear score ------------------------------------------------------------------------------------

def clearing(full, scales=None, busy=0.0):
    from builder.search.objective import Objective

    class Clearing(Objective):
        full = None  # (a plain value in place of the property)

    obj = object.__new__(Clearing)
    obj.full, obj.added_dps, obj.press_scales, obj.press_share = full, 0.0, scales or {}, busy
    return obj


def test_presses_take_time_off_the_main_skill_while_clearing_too(monkeypatch):
    from builder.search import objective

    for name, got in (("busy", lambda self: self.press_share), ("main_entry_scale", lambda self: 1.0),
                      ("walk_main", lambda self: 1.0), ("clear_added_dps", lambda self: 0.0),
                      ("rescaled", lambda self, stats: 0.0), ("map_rares", lambda self: 1.0)):
        monkeypatch.setattr(objective.Objective, name, got)
    monkeypatch.setattr(objective, "main_dps", lambda stats: 100.0)
    monkeypatch.setattr(objective, "alloy_scale", lambda stats: 1.0)
    for full, stats in ((False, {}), (True, {"FullDPS": 140.0})):
        free, busy = clearing(full).clear_damage(stats), clearing(full, busy=0.8).clear_damage(stats)
        assert free - busy == pytest.approx(80.0)
    assert clearing(False, {objective.MAIN_TIME: 0.3}).clear_damage({}) == pytest.approx(30.0)
    monkeypatch.setattr(objective, "CLEAR_PRESS_TIME", False)
    assert clearing(False, busy=0.8).clear_damage({}) == pytest.approx(100.0)


def test_an_unsettled_number_s_clear_score_reads_the_lower_dps():
    from builder.search import objective

    high = objective.clear_estimate({"Speed": 2.0}, 1000.0)
    low = objective.clear_estimate({"Speed": 2.0}, 400.0)
    got = objective.settled_clear(high, 40.0, 100.0)
    assert got["score"] == pytest.approx(low["score"]) and got["unsettled"] and got["delivered_score"] == high["score"]
    assert objective.settled_clear(high, 100.0, None) == high and objective.settled_clear(None, 1.0, 2.0) == {}


def test_map_magic_and_rare_monsters_take_less_from_curses_exposure_and_slows():
    from builder.search import packs

    plain = packs.map_debuff_less(None)
    assert 0 < plain < 30
    assert packs.map_enemy_config(80)[packs.DEBUFF_KEY] == plain


# D67: Blinded on High Alert, and while Engulfed ----------------------------------------------------------------------

def share(got):
    return got[2] if len(got) > 2 else float(got[0])


def test_a_boss_on_high_alert_cannot_be_blinded_and_an_engulfed_one_is():
    from builder.search import conditions

    blinded = conditions.debuff_uptime("conditionEnemyBlinded")
    base = {"_debuff_extra": {"conditionEnemyBlinded": (0.8, "a Blind of yours")}}
    assert share(blinded([], base)) == pytest.approx(0.8)
    got = blinded([], {**base, "_high_alert": 0.5})
    assert share(got) == pytest.approx(0.4) and "High Alert 50%" in got[1]
    got = blinded([], {"_engulf_up": (0.6, "Duplicity", False)})
    assert share(got) == pytest.approx(0.6) and "Engulfed" in got[1]
    # (a main that can't Blind and makes the Engulf itself: not counted)
    assert conditions.engulf_blind({"_engulf_up": (0.6, "x", True), "_main_no_blind": True}) is None
    # (other debuffs don't ask)
    maimed = conditions.debuff_uptime("conditionEnemyMaimed")
    got = maimed([], {"_high_alert": 1.0, "_debuff_extra": {"conditionEnemyMaimed": (0.5, "x")}})
    assert share(got) == pytest.approx(0.5) and "High Alert" not in got[1]


def test_high_alert_lasts_eight_seconds_an_entry():
    from builder.preview import stealth

    assert stealth.high_alert_share(0.05, 2.0) == pytest.approx(0.05 * (stealth.HIGH_ALERT_SECONDS + 0.5))
    assert stealth.high_alert_share(0.0, 2.0) == 0.0 and stealth.high_alert_share(5.0, 0.0) == 1.0


# D5 / D82 / D110: names and words the live files use -----------------------------------------------------------------

def test_the_live_wordings_are_read():
    assert set(models.MINION_NO_EXTRACT) == {"cannot_extract_impale", "cannot_consume_impale"}
    for text, every in (("Gain 1 Explosive Rhythm every 1 time you use a Grenade Skill", "1"),
                        ("Gain 1 Explosive Rhythm every 2 times you use a Grenade Skill", "2")):
        got = models.RHYTHM_EVERY.search(text)
        assert got and got.group(1) == every
    rows = [q for table in vars(models).values() if isinstance(table, tuple) for q in table
            if isinstance(q, tuple) and len(q) == 2 and hasattr(q[0], "pattern") and q[1] == "bleed"]
    for text in ("20% chance to Knock Back Bleeding Enemies", "100% chance to Knock Back Bleeding Enemies with Hits"):
        assert any(q[0].search(text) for q in rows), text


# Row 14 (the manager, 23 Dec): one stance entry serves one skill, at the presses the build gets ----------------------

PROWESS = "Gladiator's Prowess"


@pytest.fixture()
def stance_build(monkeypatch):
    """Prowess asked 0.5 times a second and granted 0.02 (one a Frenzy Charge), a main skill used 0.32 times a second."""
    from builder.preview import buried
    from builder.search import mechr1, r10_models10

    row = {"name": PROWESS, "speed": 1.0}
    monkeypatch.setattr(buried, "_uses", lambda build, main, stats, name: (0.5, "asked", row) if name == PROWESS else (0.0, "", {}))
    monkeypatch.setattr(models, "at_main_share", lambda stats: stats)
    monkeypatch.setattr(mechr1, "cleaving_supported", lambda build, enters: set())
    build = types.SimpleNamespace(objective=types.SimpleNamespace(press_scales={PROWESS: 0.02}), ctx=None, lines=[])
    monkeypatch.setattr(r10_models10, "build_lines", lambda b: b.lines)
    return build


def test_a_stance_is_entered_at_the_granted_presses_not_the_asked(stance_build):
    from builder.search import assumptions

    assert assumptions.stance_uses(stance_build, None, {}, PROWESS)[0] == pytest.approx(0.02)
    stance_build.objective.press_scales = {}  # (a press charged outside the ledger keeps its own rate)
    assert assumptions.stance_uses(stance_build, None, {}, PROWESS)[0] == pytest.approx(0.5)


def test_a_main_that_gains_nothing_leaves_the_entry_to_the_side_channel(stance_build):
    from builder.search import assumptions

    main, stats = Skill("Tear Through Reality", group=1, attack=True), {"Speed": 0.32}
    stance_build.side_stance_worth, stance_build.ttr_stance_worth = (0.02, 100000.0, "Cyclone"), -50000.0
    enter, why = assumptions.stance_for_main(stance_build, main, stats)
    assert enter == {} and "Cyclone" in why and "0.020/s" in why
    assert assumptions.main_stance_spent(stance_build, main, stats, 0.02, 0.02, {}) == {}
    # (worth more to the main than to the side channel: the main has it, and the side channel doesn't)
    stance_build.ttr_stance_worth = 200000.0
    enter, why = assumptions.stance_for_main(stance_build, main, stats)
    assert enter[PROWESS][0] == pytest.approx(0.02) and why == ""
    assert assumptions.main_stance_spent(stance_build, main, stats, 0.02, 0.02, {})["blood"] == pytest.approx(0.02)


def test_a_readied_line_that_works_for_the_main_keeps_the_entry_there(stance_build):
    from builder.search import assumptions

    main, stats = Skill("Boneshatter", group=1, attack=True), {"Speed": 1.0}
    assert assumptions.stance_for_main(stance_build, main, stats)[0] == {}
    stance_build.lines = ["Sword Skills used from Ready Stance have 20% chance to be Echoed"]  # (not a Sword skill)
    assert assumptions.stance_for_main(stance_build, main, stats)[0] == {}
    stance_build.lines = ["Skills used while Readied have 40% increased Critical Damage Bonus"]
    assert assumptions.stance_for_main(stance_build, main, stats)[0][PROWESS][0] == pytest.approx(0.02)
    # (plain Ready Stance entries go to the main first: only what it takes beyond them leaves the Blood / Sand ones)
    assert assumptions.main_stance_spent(stance_build, main, stats, 0.005, 0.005, {})["sand"] == pytest.approx(0.005)


# Rows 14b and 14c (THE USER's Cyclone and Gladiator's Prowess): the disks' hits and a Frenzy use's own explosion ----------

def test_a_side_cyclones_disk_lands_the_same_hits_as_a_main_ones():
    from builder.search import mechr1

    sets = [{"label": "Cyclone", "Speed": 2.0, "TotalDPS": 1000.0}, {"label": "Blood-Enhanced", "Speed": 2.0, "TotalDPS": 300.0},
            {"label": "Sand-Enhanced", "Speed": 2.0, "TotalDPS": 150.0, "IgniteDPS": 20.0}]
    path = mechr1.side_disk_path("Cyclone", [], 0.3)
    assert path[0] == mechr1.disk_path_model("Cyclone", [], 0.3)[0] == {"Sand-Enhanced": 7}
    one = mechr1.side_channel_stance("Cyclone", "Cyclone", sets, {"blood": 0.0, "sand": 0.05}, 0.0, 1.0)[2]
    many = mechr1.side_channel_stance("Cyclone", "Cyclone", sets, {"blood": 0.0, "sand": 0.05}, 0.0, 1.0, path=path)
    assert one == pytest.approx(0.05 * 6 * 75.0 / 0.333) and many[2] == pytest.approx(7 * one)
    assert "7 hit(s) a disk" in many[1]["basis"]
    mods = [mechr1.side_stance_more("Cyclone", "Sand-Enhanced", sets[:1] + [{**sets[2], "IgniteDPS": 0.0}], 1.0, 2.0, path=p)[0]
            for p in (None, path)]
    k = 0.5 / 0.333
    assert (mods[1][0]["value"] - mods[0][0]["value"]) / 100 == pytest.approx(k * 6, rel=1e-3)


def test_the_side_disk_switch_and_a_skill_without_disks(monkeypatch):
    from builder.search import mechr1

    assert mechr1.side_disk_path("Boneshatter", [], 0.3) == ({}, "")
    monkeypatch.setenv("POE2_SIDE_DISK_PATH", "0")
    assert mechr1.side_disk_path("Cyclone", [], 0.3) == ({}, "")


def test_a_charge_fed_side_use_adds_its_explosion_and_disks_once():
    from builder.search import mechr1

    hits = {"Explosion": 9000.0, "Sand Disks": 2000.0}
    each, how = mechr1.side_frenzy_use(PROWESS, "Strike", hits, {"Sand Disks": 4})
    assert each == pytest.approx(9000 + 3 * 4 * 2000) and "3 Sand Disks x 4 hits" in how
    # (half its uses already make a Parried explosion; a set PoB scores it on is in its own entry)
    assert mechr1.side_frenzy_use(PROWESS, "Strike", hits, {"Sand Disks": 4}, 0.5)[0] == pytest.approx(4500 + 24000)
    assert mechr1.side_frenzy_use(PROWESS, "Sand Disks", hits)[0] == pytest.approx(9000)
    assert mechr1.side_frenzy_use("Cyclone", "Cyclone", hits) == (0.0, "")
    total, note = mechr1.side_frenzy_note([(PROWESS, 0.02, each, how)])
    assert total == pytest.approx(0.02 * each) and note["entry"] == mechr1.SIDE_FRENZY_ENTRY
    assert mechr1.side_frenzy_note([(PROWESS, 0.0, each, how)]) == (0.0, None)  # (no Frenzy Charge: nothing)


def test_the_live_files_give_each_frenzy_skill_the_sets_we_read():
    from builder.search import mechr1

    lua = ROOT / "data/pob-data-1_0/game-27491293/Data/Skills/act_str.lua"
    if not lua.exists():
        pytest.skip("no live game data here")
    text = lua.read_text(encoding="utf-8", errors="replace")
    for name, sets in mechr1.FRENZY_USE_SETS.items():
        block = text.split(f'name = "{name}"', 1)[1].split('\nskills["', 1)[0]
        assert "Frenzy Charge" in block.split("skillTypes", 1)[0], name
        for label, count in sets.items():
            assert f'label = "{label}"' in block, (name, label)
            if label == "Sand Disks":
                assert f'"sand_disk_base_number_of_disks_to_create", {count:g}' in block
