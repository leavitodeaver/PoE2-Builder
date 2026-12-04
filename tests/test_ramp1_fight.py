"""(RAMP1) builder/search/fight_ramp.py: states averaged over the real fight; "Recently" windows from the events' own
timing. Pure functions, no PoB."""
import math

import pytest

from builder.search import fight_ramp as fr
from builder.search.fight_ramp import Events


def test_window_share_periodic_covers_all_at_one_every_window():
    # (A45-2 / A45-32) a source every 4 s or faster covers the whole fight; the random reading gave 63%
    assert fr.window_share([Events(0.25, True)]) == pytest.approx(1.0)
    assert fr.window_share([Events(0.25, False)]) == pytest.approx(1 - math.exp(-1))
    # Infernal Cry on its cooldown, one every 4.3 s: 4 / 4.3 periodic (A45-2's own example), 0.61 random
    assert fr.window_share([Events(1 / 4.3, True)]) == pytest.approx(4 / 4.3)


def test_window_share_mixed_sources_are_independent():
    got = fr.window_share([Events(0.1, True), Events(0.2, False)])
    assert got == pytest.approx(1 - (1 - 0.4) * math.exp(-0.8))
    assert fr.window_share([]) == 0.0
    assert fr.window_share([Events(0.0, True)]) == 0.0


def test_window_share_at_starts_from_nothing():
    # a random source t seconds in: only the window since the fight's start can hold an event
    e = [Events(0.5, False)]
    assert fr.window_share_at(e, 4.0, 1.0) == pytest.approx(1 - math.exp(-0.5))
    assert fr.window_share_at(e, 4.0, 10.0) == pytest.approx(fr.window_share(e))
    # a periodic source pressed at the fight's start covers [0, 4] at once, then every period
    p = [Events(0.2, True)]  # every 5 s: covered 4 s of each 5
    assert fr.window_share_at(p, 4.0, 3.9) == 1.0
    assert fr.window_share_at(p, 4.0, 4.5) == 0.0
    assert fr.window_share_at(p, 4.0, 5.1) == 1.0
    assert fr.window_share_at(p, 4.0, -1.0) == 0.0
    # carried in (BANK1's start rule): covers the first window's moments before the own events do
    assert fr.window_share_at([Events(0.5, True, first=2.0)], 4.0, 1.0, carried=1.0) == 1.0
    assert fr.window_share_at([Events(0.5, True, first=2.0)], 4.0, 1.0) == 0.0


def test_periodic_cover_mean_matches_the_pointwise_mean():
    for rate, seconds, first in ((0.2, 13.0, 0.0), (0.2, 3.0, 0.0), (1.0, 0.6, 0.3), (0.1, 60.0, 1.0)):
        exact = fr.periodic_cover_mean(rate, 4.0, seconds, first)
        num = fr.fight_mean(lambda t: fr.window_share_at([Events(rate, True, first)], 4.0, t), seconds,
                            breaks=[first + k / rate for k in range(int(seconds * rate) + 2)]
                            + [first + k / rate + 4.0 for k in range(int(seconds * rate) + 2)])
        assert num == pytest.approx(exact, abs=2e-3)


def test_fight_mean_and_stacks():
    # stacks at 2 a second lasting 2 s, cap 10: 4 held steady, a linear ramp over the first 2 s
    at = lambda t: fr.stacks_at(t, 2.0, 2.0, 10.0)  # noqa: E731
    assert at(100.0) == pytest.approx(4.0)
    assert fr.fight_mean(at, 1.0, breaks=[2.0]) == pytest.approx(1.0, rel=1e-6)  # mean of 2t over [0, 1]
    assert fr.fight_mean(at, 4.0, breaks=[2.0]) == pytest.approx((4.0 + 8.0) / 4.0, rel=1e-6)
    assert fr.ramp_share(4.0, fr.fight_mean(at, 4.0, breaks=[2.0])) == pytest.approx(0.75, rel=1e-6)
    # the cap binds before the duration ends
    assert fr.stacks_at(100.0, 10.0, 4.0, 10.0) == 10.0
    # carried stacks last their remaining duration
    assert fr.stacks_at(0.5, 0.0, 4.0, 10.0, start=6.0, start_lasts=1.0) == 6.0
    assert fr.stacks_at(1.5, 0.0, 4.0, 10.0, start=6.0, start_lasts=1.0) == 0.0
    assert fr.ramp_share(0.0, 0.0) == 1.0


def test_fight_seconds_solves_the_real_fight():
    # no ramp: pool / dps
    assert fr.fight_seconds(100.0, 10.0, lambda t: 1.0) == pytest.approx(10.0, rel=1e-6)
    # half the DPS for the first second, full after: one second lost at half pace, 0.5 s longer
    assert fr.fight_seconds(100.0, 10.0, lambda t: 0.5 if t < 1.0 else 1.0, breaks=[1.0]) == pytest.approx(10.5, rel=1e-4)
    # a ramp that never finishes before the cap
    assert fr.fight_seconds(1e9, 1.0, lambda t: 1.0, cap=60.0) == 60.0
    assert fr.fight_seconds(0.0, 1.0, lambda t: 1.0) == 0.0


# ---- family 1: the boss's ailments read by their duration ----
from builder.search import conditions as C  # noqa: E402

SHOCKER = {"Speed": 2.0, "HitChance": 100, "ShockChancePerHit": 25, "ShockDuration": 4}


def test_ailment_fight_share_builds_from_nothing():
    steady = C.shock_share(SHOCKER)
    short, s0 = fr.ailment_fight_share(C.shock_share, SHOCKER, "Shock", 0.6)
    long, _ = fr.ailment_fight_share(C.shock_share, SHOCKER, "Shock", 60.0)
    assert s0 == pytest.approx(steady)
    assert short < 0.2 < long < steady
    # past the window the share is steady: the loss is the ramp's alone, ~ shrinking as 1 / L
    longer, _ = fr.ailment_fight_share(C.shock_share, SHOCKER, "Shock", 120.0)
    assert (steady - longer) == pytest.approx((steady - long) / 2, rel=0.02)
    # no fight read: steady
    assert fr.ailment_fight_share(C.shock_share, SHOCKER, "Shock", 0.0) == (steady, steady)


def test_cut_window_cuts_every_source():
    stats = {**SHOCKER, "_ailment_others": {"Shock": [("Spark", 3.0, 0.5, 8.0)]},
             "_side_rows": [{"name": "Frost", "hits": 2.0, "chill": 0.5}]}
    cut = fr.cut_window(stats, "Chill", 2.0)
    assert cut["ChillDuration"] == 2.0  # (no duration given: the 8 s default, cut)
    assert cut["_ailment_others"]["Shock"][0][3] == 2.0
    assert cut["_side_rows"][0]["hits"] == pytest.approx(0.5)
    assert stats["_side_rows"][0]["hits"] == 2.0  # (the caller's stats untouched)
    assert fr.cut_window(stats, "Shock", 0.0)["ShockDuration"] == fr.TINY


class _Objective:
    def __init__(self, dps):
        self.value = dps

    def dps(self, stats):
        return self.value


class _Build:
    def __init__(self, dps):
        self.objective, self.stats, self.ctx = _Objective(dps), {"FullDPS": dps}, None


class _Owner:
    def __init__(self, dps):
        self.build, self.alt_uptimes = _Build(dps), {}


def test_ramp_boxes_short_and_long_fights(monkeypatch):
    pool = C.boss_pool(C.bosses.of({"_boss": C.bosses.DEFAULT}).name)
    steady = C.shock_share(SHOCKER)
    found = {"conditionEnemyShocked": (True, "PoB: ShockChancePerHit 25")}
    # a sub-second fight: the box reads its fight mean, the steady share a row
    owner = _Owner(pool / 0.6)
    got = fr.ramp_boxes(owner, dict(SHOCKER), found, {"conditionEnemyShocked": steady})
    assert got["conditionEnemyShocked"] < 0.2
    assert owner.steady_uptimes["conditionEnemyShocked"][0] == pytest.approx(steady)
    assert owner.alt_uptimes["conditionEnemyShocked"][0] == pytest.approx(steady)
    assert "over the real fight" in found["conditionEnemyShocked"][1]
    # no DPS: no fight read, steady
    owner = _Owner(0.0)
    assert fr.ramp_boxes(owner, dict(SHOCKER), dict(found), {"conditionEnemyShocked": steady}) == {
        "conditionEnemyShocked": steady}
    # switched off
    monkeypatch.setattr(fr, "ON", False)
    owner = _Owner(pool / 0.6)
    assert fr.ramp_boxes(owner, dict(SHOCKER), dict(found), {"conditionEnemyShocked": steady}) == {
        "conditionEnemyShocked": steady}


def test_window_share_chance_tries_match_conditions():
    # chance-on-hit tries, evenly spaced: the same reading as conditions.periodic_absent (MECH99)
    e = [Events(2.0, True, chance=0.3)]
    assert fr.window_share(e) == pytest.approx(1 - C.periodic_absent(0.3, 8.0))
    assert fr.periodic_absent(0.3, 2.5) == pytest.approx(C.periodic_absent(0.3, 2.5))
    # at chance 1: min(1, rate x W); a low chance at a high try rate: near the random reading of the same event rate
    assert fr.window_share([Events(0.2, True, chance=1.0)]) == pytest.approx(0.8)
    many = fr.window_share([Events(100.0, True, chance=0.002)])
    assert many == pytest.approx(1 - math.exp(-0.8), abs=1e-3)


# ---- family 2: Sigil of Power's stages ----
def test_sigil_fight_stages_from_the_first_placement():
    st = {"_sigil": (10.0, 1175.0, 1274.0, 1.0)}  # (a stage every 1.00 s: 50% of 1,175 Mana at 1,274/s, the 1 s floor)
    steady = C.sigil_stages([], st)[0]
    assert steady == pytest.approx(2.25)
    mean, s, at_start, words = fr.sigil_fight_stages(st, 0.6)  # (no gap, no walk-in spend: placed at the start)
    assert (mean, s, at_start) == (0.0, pytest.approx(2.25), 0.0)  # (no stage in a 0.6 s fight)
    assert fr.sigil_fight_stages(st, 3.0)[0] == pytest.approx(0.75 * (0 + 1 + 2) / 3)
    assert fr.sigil_fight_stages(st, 10.0)[0] == pytest.approx(steady)  # (one whole Sigil: its steady mean)
    assert fr.sigil_curve(10.0, 1.0, 4, 13.5) == 3.0 and fr.sigil_curve(10.0, 1.0, 4, 0.5, start=4) == 4.0
    assert fr.sigil_fight_stages({}, 5.0) is None and fr.sigil_fight_stages(st, 0.0) is None


def test_sigil_staged_during_the_arrival_gap():
    # (RAMP2, the manager's ruling 1) the Sigil's cast 0.6 s, 1,274 Mana/s spent at nothing, no regeneration
    st = {"_sigil": (10.0, 1175.0, 1274.0, 1.0, False, 0.0, "", (0.6, 1274.0, 0.0))}
    # the King's 2 s gap: placed 1.0 s before (a stage every 1 s; 1.4 s of room): 1 stage at the start
    mean, steady, at_start, words = fr.sigil_fight_stages(st, 0.6, 2.0, "2 s")
    assert mean == pytest.approx(0.75) and at_start == 0.0 and "1 stage(s) at the start" in words
    # a 20 s gap: 4 stages need 4 x 50% = 200% of the pool: the full pool pays only 2 (no regeneration)
    assert fr.sigil_fight_stages(st, 0.6, 20.0)[0] == pytest.approx(0.75 * 2)
    rich = {"_sigil": (10.0, 1175.0, 1274.0, 1.0, False, 0.0, "", (0.6, 1274.0, 600.0))}  # (600 Mana/s regenerated: 4 stages in 4 s)
    assert fr.sigil_fight_stages(rich, 0.6, 20.0)[0] == pytest.approx(0.75 * 4)
    # a long fight: the lead is chosen for the most over the fight (the staged Sigil ends sooner), never below at-start
    long = fr.sigil_fight_stages(rich, 60.0, 20.0)
    assert long[0] >= long[2] - 1e-9
    # no skill spends Mana with no target (a Cast on Critical main): no walk-in stage, the headline = placed at the start
    dry = {"_sigil": (10.0, 1175.0, 1274.0, 1.0, False, 0.0, "", (0.6, 0.0, 0.0))}
    got = fr.sigil_fight_stages(dry, 0.6, 44.0)
    assert got[0] == got[2] == 0.0 and "no skill spends Mana with no target" in got[3]
    assert fr.sigil_walk_stages(1.4, 1.0, 587.5, 1175.0, 0.0, 4) == 1
    assert fr.sigil_curve(10.0, 1.0, 4, 0.0, start=2, lead=9.5) == 2.0 and fr.sigil_curve(10.0, 1.0, 4, 0.6, 2, 9.5) == 0.0


def test_arrival_gaps_per_boss_and_the_worst_case():
    assert fr.build_gap("The King in the Mists")[0] == 2.0
    assert fr.build_gap("Pinnacle (worst case)")[0] == 2.0  # (the SHORTEST for a built state)
    assert fr.carry_gap("Pinnacle (worst case)")[0] == fr.LOAD + 44.0  # (the LONGEST forced gap for a carried one)
    assert fr.carry_gap("Olroth, Origin of the Fall")[0] == fr.LOAD  # (player-paced: engaged at once)
    assert math.isinf(fr.build_gap("Vessel of Kulemak")[0])


# ---- family 3: immobilised from a buildup bar ----
from builder.search import models as M  # noqa: E402

FREEZER = {"Speed": 7.54, "HitChance": 100, "FreezeBuildupAvg": 0.58, "PinBuildupAvg": 40}


def test_immobilise_waits_for_the_first_whole_bar():
    up, _ = M.immobilised_share(FREEZER, "Freeze")
    first = fr.first_fill(FREEZER, "Freeze")
    assert first == pytest.approx(1 / (7.54 * 0.0058 * M.ailment_scale(FREEZER, "Freeze")), rel=1e-6)  # (the boss's threshold)
    assert fr.immobilise_fight_share(FREEZER, "Freeze", up, 0.63) == 0.0  # (no Freeze in a 0.63 s fight)
    # a Pin: the first bar at the plain threshold comes sooner than the steady period's x6 refill: ABOVE steady
    pin, _ = M.immobilised_share(FREEZER, "Pin")
    first_pin, period = fr.first_fill(FREEZER, "Pin"), M.immobilise_period(FREEZER, "Pin")
    got = fr.immobilise_fight_share(FREEZER, "Pin", pin, 5.0)
    assert got == pytest.approx(min(pin * period, 5.0 - first_pin) / 5.0) and got > pin
    # a long fight tends to the steady share
    assert fr.immobilise_fight_share(FREEZER, "Pin", pin, 600.0) == pytest.approx(pin, rel=0.02)
    assert fr.first_fill({"Speed": 1.0}, "Freeze") == math.inf


# ---- family 4: Exposure from the hits in its 4 s window ----
def test_exposure_counts_only_the_hits_since_the_start():
    reader = C._exposure_uptime("Fire")
    lines = ["25% chance to inflict Exposure on Hit"]
    stats = {"Speed": 2.0, "HitChance": 100}
    on, how, steady = reader(lines, stats)
    assert steady == pytest.approx(1 - 0.75 ** 8)
    mean, s = fr.window_fight_share(reader, lines, stats, 4.0, 0.63)
    assert s == pytest.approx(steady) and mean < 0.2
    long, _ = fr.window_fight_share(reader, lines, stats, 4.0, 60.0)
    assert steady * 0.95 < long < steady
    assert fr.hits_scaled({"Speed": 2.0, "_full_break_rate": 1.0}, 0.5) == {"Speed": 1.0, "_full_break_rate": 0.5}


# ---- family 5: Withered stacks ----
def test_withered_builds_from_none():
    lines = ["50% chance to inflict Withered for 2 seconds on Hit"]
    stats = {"Speed": 4.0, "HitChance": 100}
    assert C._withered_stacks(lines, stats)[0] == pytest.approx(4.0)  # (0.5 x 4 hits/s x 2 s)
    assert C._withered_stacks(lines, {**stats, "_fight_t": 0.7})[0] == pytest.approx(1.4)  # (unfloored at a time)
    mean, s = fr.wither_fight_stacks(lines, stats, 1.0)
    assert s == pytest.approx(4.0) and mean == pytest.approx(1.0, rel=0.02)  # (2t over [0, 1])
    mean, _ = fr.wither_fight_stacks(lines, stats, 60.0)
    assert mean == pytest.approx(4.0 * (1 - 1 / 60), rel=0.01)  # (the first 2 s at half on average)
    # infinite Duration: from none at the hit rate, not 10 at once
    forever = lines + ["Withered you inflict has infinite Duration"]
    assert C._withered_stacks(forever, stats)[0] == 10.0
    mean, s = fr.wither_fight_stacks(forever, stats, 2.0)
    assert s == 10.0 and mean == pytest.approx(2.0, rel=0.05)  # (2 a second for 2 s: 2 on average)


def test_ramp_boxes_hands_fractional_wither_through_the_share():
    pool = C.boss_pool(C.bosses.of({"_boss": C.bosses.DEFAULT}).name)
    lines = ["50% chance to inflict Withered for 2 seconds on Hit"]
    stats = {"Speed": 4.0, "HitChance": 100}
    owner = _Owner(pool / 3.0)  # (a 3 s fight)
    owner.off_values = {}
    found = {fr.WITHER_VAR: (4.0, "steady")}
    out = fr.ramp_boxes(owner, dict(stats), found, {}, lines)
    mean = owner.steady_values[fr.WITHER_VAR][1]
    assert mean == pytest.approx((4.0 + 4.0 * 1) / 3, rel=0.02)  # (2t for 2 s: 4 stack-seconds, then 4 for 1 s)
    assert found[fr.WITHER_VAR][0] == math.ceil(mean) and owner.off_values[fr.WITHER_VAR] == math.floor(mean)
    assert out[fr.WITHER_VAR] == pytest.approx(mean - math.floor(mean))


# ---- family 6 (RAMP2): the real fight in whole uses of the main skill ----
def test_use_times_plain_and_cooldown_bound():
    assert fr.use_times(3, 2.0) == pytest.approx([0.5, 1.0, 1.5])
    # Explosive Grenade: 3 stored, 0.5 s a throw, 5 s cooldown, a 1 s fuse: three at once, then one each 5 s
    assert fr.use_times(5, 0.2, 5.0, 3, 0.5, 1.0) == pytest.approx([1.5, 2.0, 2.5, 6.5, 11.5])


def test_kill_time_in_whole_uses():
    # 4.8 uses' damage at 7.58 uses a second, nothing else: (4.8 + 0.5) / 7.58 s, not 4.8 / 7.58 (x0.906)
    times = fr.use_times(10, 7.58)
    T = fr.uses_kill_time(4.8, 1.0, times, 0.0, 0.0, 0.0, 0.0)
    assert T == pytest.approx(5.3 / 7.58, rel=1e-6)
    # a long fight: the same half use, negligible
    assert fr.uses_kill_time(1000.0, 1.0, fr.use_times(1100, 10.0), 0.0, 0.0, 0.0, 0.0) == pytest.approx(100.05)
    # other damage at its rate from the first moment: the kill comes sooner
    assert fr.uses_kill_time(4.8, 1.0, times, 0.0, 0.0, 0.0, 7.58) < T
    # stored grenades: a kill needing 4.5 throws' damage, 3 stored: the 5th lands at 6.5 s; the steady 22.5 s
    T2 = fr.uses_kill_time(4.5, 1.0, fr.use_times(8, 0.2, 5.0, 3, 0.5, 1.0), 0.0, 0.0, 0.0, 0.0)
    assert T2 == pytest.approx(11.5) and 4.5 / 0.2 / T2 == pytest.approx(22.5 / 11.5)  # (the 5th throw: x1.96)


def test_poison_builds_over_its_duration():
    # Poison alone at 1 a second steady, 2 s duration, first use at 0.5 s: by t the damage is the ramp's area
    times = fr.use_times(5, 2.0)
    T = fr.uses_kill_time(1.0, 0.0, times, 0.0, 1.0, 2.0, 0.0)
    assert T == pytest.approx(0.5 + 2.0)  # (area of the ramp min(1, on / 2) over [0, 2] = 1)


class _UsesObj:
    def __init__(self, dps):
        self.whole_scales, self.life_factor, self.uptime_factor, self._dps = {}, 1.0, 1.0, dps

    def dps(self, stats):
        return self._dps * self.whole()

    def whole(self):
        return math.prod(self.whole_scales.values()) if self.whole_scales else 1.0

    def busy(self):
        return 0.0


class _UsesBuild:
    def __init__(self, dps, fields):
        self.objective, self.stats, self._fields = _UsesObj(dps), {"CombinedDPS": dps}, fields

    def call(self, what, **kw):
        return self._fields


def test_main_uses_scale_sets_a_whole_scale(monkeypatch):
    from builder.search import conditions as C2
    monkeypatch.setattr(C2, "boss_pool", lambda name, reading=None: 4.8 * 1000.0)
    monkeypatch.setattr(fr, "FIRST_LEAD", False)  # (RAMP6: the first use started at t = 0, as RAMP2 wrote this)
    b = _UsesBuild(7580.0, {"Speed": 7.58, "CombinedDPS": 7580.0, "TotalDPS": 7580.0})
    notes = fr.main_uses_scale(b)
    assert b.objective.whole_scales[fr.USES_KEY] == pytest.approx(4.8 / 5.3, rel=1e-4) and notes
    # applied again: its own scale isn't read back in (popped first)
    fr.main_uses_scale(b)
    assert b.objective.whole_scales[fr.USES_KEY] == pytest.approx(4.8 / 5.3, rel=1e-4)


# ---- family 7 (RAMP2): curses over the real fight ----
def test_curse_fight_hand_cast_triggered_aura_and_on_hit():
    from builder.search.models import CurseUse
    gems = {"Vulnerability": {"castTime": 0.5}}
    hand = CurseUse("Vulnerability", 1.0, "cast by hand every 7.4 s", True, 7.4, delay=1.0)
    aura = CurseUse("Despair", 1.0, "an Aura (Blasphemy) on enemies within ...")
    trig = CurseUse("Enfeeble", 1.0, "triggered by Cast on Critical 0.500 times/s (its Energy), 7.4 s each", duration=7.4,
                    delay=0.5)
    onhit = CurseUse("Despair", 1.0, "'Curse Enemies with Despair on Hit': up while the main skill hits", delay=0.5)
    got = fr.curse_fight([hand, aura, trig, onhit], 3.0, gems, {"Enfeeble": 0.5}, hits=4.0)
    assert got[0].share == pytest.approx((3.0 - 1.5) / 3.0) and got[0].fight == 3.0
    assert got[1].share == 1.0  # (the aura: up from the first moment)
    # (RAMP10, RULING 4 REVISED) the carried part-filled bar: the first trigger a uniform share of the 2 s interval in
    # (1 s on average) + 0.5 s; ruling 4's one full interval (2 s + 0.5 s: 17%) a row
    assert got[2].share == pytest.approx((3.0 - 1.5) / 3.0) and "17%, a row" in got[2].how
    assert got[3].share == pytest.approx((3.0 - 0.75) / 3.0)
    # a long fight: near steady; the first cast's 1.5 s only
    assert fr.curse_fight([hand], 100.0, gems)[0].share == pytest.approx(98.5 / 100.0)
    # a fight shorter than the cast and delay: never on
    never = fr.curse_fight([hand], 1.0, gems)[0]
    assert never.share == 0.0 and not never.by_hand  # (not cast: no time charged)
    assert fr.curse_fight([hand], 0.0, gems)[0] is hand  # (no fight read: unchanged)


# ---- family 8 (RAMP2): Armour Broken / Heavy Stunned from a whole Armour / an empty bar ----
def test_cycle_fight_share():
    # Armour Broken: 2 s to Break, 12 s held: steady 12 / 14; a 1 s fight never Broken; a 4 s fight 2 / 4
    assert fr.cycle_fight_share(2.0, 14.0, 12.0, 1.0) == 0.0
    assert fr.cycle_fight_share(2.0, 14.0, 12.0, 4.0) == pytest.approx(0.5)
    assert fr.cycle_fight_share(2.0, 14.0, 12.0, 1400.0) == pytest.approx(12 / 14, abs=2e-3)
    # Full Break chances: 0.1 a second x 12 s held, built from the start: by 2 s, 20%
    got = fr.cycle_fight_share(math.inf, 14.0, 12.0, 2.0, 0.1, 12.0)
    assert got == pytest.approx(0.1, abs=1e-3)
    # Heavy Stun: a stun of 4 s every 7 s (3 s to fill): a 3 s fight none; 7 s: 4 / 7
    assert fr.cycle_fight_share(3.0, 7.0, 4.0, 3.0) == 0.0
    assert fr.cycle_fight_share(3.0, 7.0, 4.0, 7.0) == pytest.approx(4 / 7)


def test_cycle_box_share_armour():
    st = {"_break_cycle": (2.0, 12.0, 0.0)}
    assert fr.cycle_box_share("conditionEnemyArmourBroken", st, 12 / 14, 4.0) == pytest.approx(0.5)
    assert fr.cycle_box_share("conditionEnemyArmourBroken", {"_break_cycle": None}, 0.5, 4.0) is None


# ---- family 9 (RAMP2): Her Declaration's first entry ----
def test_intimidate_first_entry():
    # Her Declaration's steady 63% (re-entries), no other source: a 0.6 s fight is all inside the first 4 s
    assert fr.intimidate_fight_share(0.63, 0.63, 4.0, 0.6) == pytest.approx(1.0)
    # a 40 s fight: 4 s whole, then 63%
    assert fr.intimidate_fight_share(0.63, 0.63, 4.0, 40.0) == pytest.approx((4 + 36 * 0.63) / 40)
    # another steady source at 50% beside it
    tot = 1 - 0.5 * 0.37
    assert fr.intimidate_fight_share(tot, 0.63, 4.0, 2.0) == pytest.approx(1.0)


def test_real_fight_prefers_the_weighed_headline():
    b = _UsesBuild(1000.0, {})
    plain = fr.real_fight(b)[0]
    b.weighed_dps = 500.0
    assert fr.real_fight(b)[0] == pytest.approx(min(plain * 2, 1800.0))


def test_unleash_burst_and_kill_time(monkeypatch):
    class B:
        def call(self, what, **kw):
            return {"skills": [{"group": 2, "supportStats": {fr.UNLEASH_STAT: -50}}]}

        def main_group(self):
            return {"index": 2}
    # 2 Seals, one per 2 s, cast rate 1/s: steady m = 0.5 / 1.1 x 0.5 = 0.227 extra a cast; full: 2 x 0.5 = 1.0
    m = 0.5 / 1.1 * 0.5
    # (RAMP6, A46-52) carried in full: 2 x 0.5 on every gap; the worst case's 2 s gap builds 1 Seal of 2: the row's 1 x 0.5
    burst, words, row = fr.unleash_burst(B(), 1.227, 2.0, 2.0, 1.0)
    assert burst == pytest.approx((1.0 - m) * 1.227 / (1 + m)) and "carried in full" in words
    assert row == pytest.approx((0.5 - m) * 1.227 / (1 + m)) and "1 of 2" in words
    monkeypatch.setattr(fr, "build_gap", lambda name: (17.0, "Xesht's"))  # (a long gap: the row both Seals too)
    burst, words, row = fr.unleash_burst(B(), 1.227, 2.0, 2.0, 1.0)
    assert burst == pytest.approx((1.0 - m) * 1.227 / (1 + m)) and row == pytest.approx(burst) and "2 of 2" in words
    monkeypatch.setattr(fr, "build_gap", lambda name: (0.5, "a phase change"))  # (no Seal in the gap: the row none)
    burst, words, row = fr.unleash_burst(B(), 1.227, 2.0, 2.0, 1.0)
    assert burst > 0 and row == 0.0
    times = fr.use_times(10, 1.0)
    assert fr.uses_kill_time(3.0, 1.0, times, 0, 0, 0, 0, burst=1.0) < fr.uses_kill_time(3.0, 1.0, times, 0, 0, 0, 0)


def test_main_uses_scale_on_a_fight_past_the_old_cap(monkeypatch):
    # (POE2T4535) a 174 DPS build against 14.5M: a steady 83,000 s fight; the solve's cap must lie past it (x1, not x46)
    from builder.search import conditions as C2
    monkeypatch.setattr(C2, "boss_pool", lambda name, reading=None: 14_500_006.0)
    b = _UsesBuild(174.0, {"Speed": 1.5, "CombinedDPS": 174.0, "TotalDPS": 174.0})
    fr.main_uses_scale(b)
    assert b.objective.whole_scales.get(fr.USES_KEY, 1.0) == pytest.approx(1.0, abs=1e-4)


# (RAMP3, family 10: A45-40, the press model's start of the fight)
def test_precast_ok_buffs_without_damage_and_the_sigil():
    assert fr.precast_ok(["Spell", "Buff", "Cooldown", "Lightning"], "Mana Tempest")
    assert fr.precast_ok(["Buff", "Warcry", "Duration"], "Ancestral Cry")
    assert not fr.precast_ok(["Warcry", "Damage", "Cooldown"], "Seismic Cry")
    assert not fr.precast_ok(["Spell", "Buff", "Damage"], "Arctic Armour")
    assert not fr.precast_ok(["Warcry", "Duration", "Cooldown"], "Infernal Cry")  # (Combust needs enemies)
    assert fr.precast_ok(["Spell", "Area", "Duration", "Cooldown"], "Sigil of Power")


def test_press_fight_factor_a_ready_cooldown_opens_the_fight_both_ways():
    bomb = {"index": 2, "name": "Bomb", "speed": 0.25, "cooldown": 4.0, "repeats": 1}
    fight = {"seconds": 1.0, "precast": set(), "gap": 2.0}
    uses, time, words = fr.press_fight_factor(bomb, 0.25, 0.5, fight)
    # first use lands at 0.5 s, then 0.25/s: 1.125 uses in a 1 s fight where the steady rate gives 0.25 (its time
    # follows its uses: no other factor)
    # (RAMP4, whole uses since the manager's 1 Dec 07:37 ruling: 1 use lands by 1 s, its time 1.125 casts)
    assert uses == pytest.approx(4.0) and time == pytest.approx(1.125) and "ready at the fight's start" in words
    assert fight["moved"]
    # a fight shorter than the use time: no use lands (RAMP4, whole uses: the manager, 1 Dec 07:37)
    assert fr.press_fight_factor(bomb, 0.25, 0.5, {"seconds": 0.25})[0] == pytest.approx(0.0, abs=1e-6)
    # a long fight converges to the steady rate
    long_k = fr.press_fight_factor(bomb, 0.25, 0.5, {"seconds": 4000.0})[0]
    assert long_k == pytest.approx(1.0, abs=2e-3)
    # held below its cooldown by a pace / cap: not cooldown-bound, unchanged
    assert fr.press_fight_factor(bomb, 0.1, 0.5, {"seconds": 1.0})[:2] == (1.0, 1.0)


def test_press_fight_factor_a_buff_cast_in_the_arrival_gap_costs_no_fight_time_at_first():
    buff = {"index": 3, "name": "Tempest", "speed": 1.0, "cooldown": 10.0, "repeats": 1}
    fight = {"seconds": 4.0, "precast": {3}, "gap": 2.0, "gap_how": "the King's"}
    assert fr.press_fight_factor(buff, 0.1, 0.6, fight)[:2] == (1.0, 0.0)  # (its uses kept, no time in a 4 s fight)
    uses, time, _ = fr.press_fight_factor(buff, 0.1, 0.6, {**fight, "seconds": 40.0})
    assert uses == 1.0 and time == pytest.approx(30.0 / 40.0)
    # an arrival gap shorter than its use time: cast in the fight (the cooldown reading)
    assert fr.press_fight_factor(buff, 0.1, 0.6, {**fight, "gap": 0.5})[0] > 1.0


def test_press_model_reads_the_fight():
    from builder.search import models

    rates = [{"index": 1, "name": "Main", "speed": 2.0, "repeats": 1, "castTime": 1.0},
             {"index": 2, "name": "Bomb", "speed": 0.25, "cooldown": 4.0, "repeats": 1, "castTime": 0.5},
             {"index": 3, "name": "Debuff", "speed": 1.6, "duration": 8.0}]
    steady, _ = models.press_model(rates, 1, {2, 3})
    real, notes = models.press_model(rates, 1, {2, 3}, fight={"seconds": 2.0, "precast": {3}, "gap": 2.0,
                                                              "gap_how": "x"})
    # Bomb: 1 + (2 - 0.5) x 0.25 = 1.375 uses in 2 s (x2.75); Debuff cast before the fight: no time (2 s < 8 s)
    assert real["Bomb"] == pytest.approx(steady["Bomb"] * 2.0)  # (RAMP4: 1 whole use lands by 2 s, x2.0)
    assert real["Debuff"] == pytest.approx(steady["Debuff"])
    assert real["Main"] == pytest.approx(1 - 0.25 * 2.75 * 0.5)
    assert any("ready at the fight's start" in n["basis"] for n in notes)


def test_bank_gap_reads_banks_arrival_gaps(monkeypatch):
    # (RAMP3, item 4) BANK2's bank.arrival_gaps(stats) -> Gap(load, walk, who, how) once bank.py is in the folder
    import sys
    import types
    from collections import namedtuple

    Gap = namedtuple("Gap", "load walk who how")
    fake = types.ModuleType("builder.search.bank")
    table = {"The King in the Mists": (Gap(5.0, 2.0, "The King in the Mists", "k"),),
             "Olroth, Origin of the Fall": (Gap(5.0, 0.0, "Olroth, Origin of the Fall", "paced"),)}
    every = (Gap(5.0, 2.0, "K", "k"), Gap(5.0, 44.0, "R", "r"))
    fake.arrival_gaps = lambda stats: table.get(stats["_boss"], every)
    fake.gap_text = lambda g: f"{g.who} {g.load:g}+{g.walk:g}"
    monkeypatch.setitem(sys.modules, "builder.search.bank", fake)
    import builder.search as pkg
    monkeypatch.setattr(pkg, "bank", fake, raising=False)
    assert fr.build_gap("The King in the Mists")[0] == 2.0
    assert fr.carry_gap("The King in the Mists")[0] == 7.0
    assert fr.build_gap("Pinnacle worst case")[0] == 2.0 and "SHORTEST" in fr.build_gap("Pinnacle worst case")[1]
    assert fr.carry_gap("Pinnacle worst case")[0] == 49.0 and "LONGEST" in fr.carry_gap("Pinnacle worst case")[1]
    assert fr.build_gap("Olroth, Origin of the Fall")[0] == math.inf  # (player-paced: this table's)
    assert fr.carry_gap("Olroth, Origin of the Fall")[0] == 5.0


# (RAMP3, family 11: A45-40's warcries ready at the fight's start)
def test_warcry_parts_ready_at_the_start():
    row = {"index": 4, "name": "Cry", "cooldown": 8.0, "castRate": 1 / 0.8, "duration": 4.0, "warcryEmpowers": 4.0}
    parts = fr.warcry_parts([row], 2.0, 2.0, set())
    (buff_label, u_b, real_b), (emp_label, u_e, real_e) = parts
    assert u_b == pytest.approx(0.5) and real_b == pytest.approx(1.2 / 2.0)  # (lands at 0.8 s, up the rest of 2 s)
    assert u_e == pytest.approx(2.0 / 8.8) and real_e == pytest.approx(1.2 / 2.0)
    w = fr.warcry_weight(parts)
    assert w == pytest.approx(((0.6 - 0.5) + (0.6 - 2.0 / 8.8)) / ((1 - 0.5) + (1 - 2.0 / 8.8)))
    # cast in the arrival gap (needs no target): both up from 0
    pre = fr.warcry_parts([row], 2.0, 2.0, {4})
    assert [p[2] for p in pre] == [pytest.approx(1.0), pytest.approx(1.0)]
    # a fight shorter than the cast: nothing yet, below the steady share (w < 0)
    assert fr.warcry_weight(fr.warcry_parts([row], 2.0, 0.5, set())) < 0
    # a long fight: back to the steady share
    assert abs(fr.warcry_weight(fr.warcry_parts([row], 2.0, 4000.0, set()))) < 0.01
    # no cooldown or a part already at 100%: no part
    assert fr.warcry_parts([{**row, "cooldown": 0.0}], 2.0, 2.0, set()) == []
    assert fr.warcry_parts([{**row, "duration": 9.0, "warcryEmpowers": 0}], 2.0, 2.0, set()) == []


class _CryBuild(_UsesBuild):
    """A stand-in with one Warcry group (index 4) whose PoB DPS is 1000 at AVERAGE, 1500 at MAX."""

    def __init__(self, dps):
        super().__init__(dps, {})
        self.mode, self.calls = "AVERAGE", []
        self.ctx = type("Ctx", (), {"gems": {"Cry": {"skillTypes": ["Warcry", "Cooldown", "Duration"]}}})()

    def groups(self):
        return [{"index": 4, "enabled": True, "gems": [{"name": "Cry", "support": False, "enabled": True}]}]

    def call(self, what, **kw):
        self.calls.append((what, kw.get("vars")))
        if what == "useRates":
            return {"rates": [{"index": 4, "name": "Cry", "cooldown": 8.0, "castRate": 1 / 0.8, "duration": 4.0}]}
        if what == "stats":
            return {"Speed": 2.0}
        if what == "getConfig":
            return {"input": {}}
        if what == "setConfig":
            self.mode = kw["vars"]["warcryMode"]
            return {"stats": {"FullDPS": 1500.0 if self.mode == "MAX" else 1000.0}}
        return {}


def test_warcry_fight_scale_reads_pob_average_and_max(monkeypatch):
    from builder.search import conditions as C2
    monkeypatch.setattr(C2, "boss_pool", lambda name, reading=None: 2.0 * 1000.0)  # (a 2 s fight at 1000 DPS)
    b = _CryBuild(1000.0)
    notes = fr.warcry_fight_scale(b)
    # one part (the buff, 4 s of 8): steady 50%, real 1.2 / 2 = 60% (lands at its 0.8 s cast): w = 0.1 / 0.5 = 0.2
    assert b.objective.whole_scales[fr.WARCRY_KEY] == pytest.approx(1.0 + 0.2 * 0.5) and notes
    assert b.mode == "AVERAGE"  # (put back)
    b.press_fight_hold = True  # (the steady row's recalculation: no scale)
    assert fr.warcry_fight_scale(b) == [] and fr.WARCRY_KEY not in b.objective.whole_scales


def test_press_fight_factor_a_fuse_delays_the_damage_not_the_cast():
    bomb = {"index": 2, "name": "Grenade", "speed": 0.25, "cooldown": 4.0, "repeats": 1}
    fight = {"seconds": 1.0, "precast": set(), "gap": 2.0, "delay": {2: 1.0}}
    uses, time, words = fr.press_fight_factor(bomb, 0.25, 0.5, fight)
    # lands at 1.5 s: 1 / 1.5 of a use by 1 s (x2.67 on uses); casts 1.125 (time per landed use 1.125 / 0.667)
    # (RAMP4, whole uses: none lands by 1 s, so ~0 uses; its 1.125 casts' time still counts)
    assert uses == pytest.approx(0.0, abs=1e-6) and uses * 0.25 * time == pytest.approx(1.125)
    assert "fuse" in words


def test_main_uses_scale_reads_a_totem_main_as_waves(monkeypatch):
    # (RAMP3) a totem main is no longer skipped: its totems open in step; placing past the arrival gap delays them
    from builder.search import conditions as C2
    monkeypatch.setattr(C2, "boss_pool", lambda name, reading=None: 4.8 * 1000.0)

    class TotemBuild(_UsesBuild):
        def __init__(self, place):
            super().__init__(7580.0, {"Speed": 7.58, "CombinedDPS": 7580.0, "TotalDPS": 7580.0, "TotemsSummoned": 3.0})
            self.place = place

        def main_group(self):
            return {"index": 1}

        def call(self, what, **kw):
            if what == "useRates":
                return {"rates": [{"index": 1, "totemPlacementTime": self.place}]}
            return self._fields
    quick, slow = TotemBuild(0.5), TotemBuild(1.0)  # (3 x 0.5 s fits the worst case's 2 s gap; 3 x 1.0 s is 1 s past)
    fr.main_uses_scale(quick)
    fr.main_uses_scale(slow)
    assert quick.objective.whole_scales[fr.USES_KEY] == pytest.approx(4.8 / 5.3, rel=1e-4)  # (as a single skill)
    assert slow.objective.whole_scales[fr.USES_KEY] < quick.objective.whole_scales[fr.USES_KEY]


def test_main_uses_scale_reads_a_minion_main_as_waves(monkeypatch):
    # (RAMP3) a minion main is no longer skipped: its Minion.* numbers, one wave of its minions a use
    from builder.search import conditions as C2
    monkeypatch.setattr(C2, "boss_pool", lambda name, reading=None: 4.8 * 1000.0)
    b = _UsesBuild(7580.0, {"Minion.Speed": 7.58, "Minion.CombinedDPS": 7580.0, "Minion.TotalDPS": 7580.0,
                            "CombinedDPS": 10.0})
    b.stats = {"Minion.CombinedDPS": 7580.0, "CombinedDPS": 10.0}
    fr.main_uses_scale(b)
    assert b.objective.whole_scales[fr.USES_KEY] == pytest.approx(4.8 / 5.3, rel=1e-3)
    monkeypatch.setattr(fr, "MINION_WAVES", False)
    fr.main_uses_scale(b)
    assert fr.USES_KEY not in b.objective.whole_scales  # (the switch: RAMP2's skip)


def test_main_uses_scale_keeps_steady_for_a_ready_cooldown_main_with_no_use_time(monkeypatch):
    # (RAMP3, POE2T4553: b06's Supporting Fire, a minion main on a 3.27 s cooldown with no Minion.CastRate)
    from builder.search import conditions as C2
    monkeypatch.setattr(C2, "boss_pool", lambda name, reading=None: 14_500_006.0)
    b = _UsesBuild(3_436_963.0, {"Minion.Speed": 0.30609121518212, "Minion.Cooldown": 3.267, "Minion.StoredUses": 1.0,
                                 "Minion.CombinedDPS": 3_436_963.0, "Minion.TotalDPS": 3_436_963.0, "CombinedDPS": 0.0})
    b.stats = {"Minion.CombinedDPS": 3_436_963.0, "CombinedDPS": 0.0}
    fr.main_uses_scale(b)
    assert fr.USES_KEY not in b.objective.whole_scales
