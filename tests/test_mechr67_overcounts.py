"""MECHR67: damage that counted too high (the fresh audit's group 2), the rules without Path of Building."""
import math
import types

import pytest

from builder.search import models
from builder.search.models import Skill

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
        assert mods and notes[0]["value"] == value and notes[0]["confidence"] == "LOW"
        assert "Channelling skills cannot Repeat" in notes[0]["basis"] and "if it can't, x1" in notes[0]["basis"]
    assert models.attack_repeats(Skill("Snipe", attack=True, repeatable_channel=True, triggered=True))[0] is False


# D51: a Mirage needs a shot ------------------------------------------------------------------------------------------

def deadeye(shots, **kw):
    main = Skill("Lightning Arrow", group=1, attack=True)
    eye, rain = Skill("Mirage Deadeye", group=3), Skill("Rain of Arrows", group=3, attack=True)
    return models.mirage_model([main, eye, rain], main, {"Mirage Deadeye": (20, 0)}, shots=shots, **kw)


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
    assert "Bow Shot costs no Mana" in notes[0]["play"] and "50%" in notes[0]["play"]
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
