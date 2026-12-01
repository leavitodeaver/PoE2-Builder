"""BANK1 (AUDIT45 A45-1 / A45-19, R75-1, the manager's 30 Nov 16:46 brief): one shared 'bank through a gap' rule for
Rage, Glory, Mountain's Teachings and charges, at the fight's start and through every off-field gap."""
import pytest

from builder.search import bank, conditions as C, models as M


# --- the shared rule -----------------------------------------------------------------------------------------------

def test_rage_decays_after_its_pause_and_regeneration_keeps_it():
    rule = bank.rage_rule(4.0, 5.0)
    assert bank.through(rule, 30, 3.0, cap=30) == 30  # inside the pause
    assert bank.through(rule, 30, 10.0, cap=30) == pytest.approx(0.0)  # 6 s x 5
    assert bank.through(rule, 30, 6.0, cap=30) == pytest.approx(20.0)
    eternal = (bank.Timed(5.0, None, "Eternal Rage 5/s"),)
    assert bank.through(rule, 0, 11.0, eternal, cap=30) == 30  # fills 30 in 6 s
    assert bank.through(rule, 0, 4.0, eternal, cap=30) == pytest.approx(20.0)
    assert bank.through(rule, 12, 30.0, keeps=True, cap=30) == 12  # no inherent loss: kept, nothing gained


def test_all_lost_rules_and_periodic_gains():
    rule = bank.charges("Power", 15.0)
    assert bank.through(rule, 3, 11.0, cap=5) == 3
    assert bank.through(rule, 3, 17.0, cap=5) == 0
    every = (bank.Timed(1.0, 1.0, "a Power Charge every second"),)
    assert bank.through(rule, 0, 11.0, every, cap=5) == 5
    assert bank.through(rule, 3, 40.0, every, cap=5) == 5
    sparse = (bank.Timed(1.0, 20.0, "one every 20 s"),)  # longer than the duration: lost, then one gained
    assert bank.through(rule, 3, 21.0, sparse, cap=5) == 1


def test_glory_decays_two_a_second_after_fifteen():
    assert bank.through(bank.GLORY, 100, 20.0) == pytest.approx(90.0)
    assert bank.through(bank.GLORY, 100, 11.0) == 100


def test_lapse_chance():
    rule = bank.charges("Power", 15.0)
    assert bank.lapse_chance(rule, 38.0) == 1.0
    assert bank.lapse_chance(rule, 38.0, (bank.Timed(1.0, 1.0, "every second"),)) == 0.0
    rand = (bank.Timed(1.0, 5.0, "Thaumaturgy", random=True),)
    p = bank.lapse_chance(rule, 38.0, rand)
    assert 0.0 < p < 1.0
    assert p == pytest.approx(min(1.0, __import__("math").exp(-3.0) * (1 + 0.2 * 23)))


KING = {"_boss": "The King in the Mists"}  # (a 5 s load + ~2 s: 7 s)
XESHT = {"_boss": "Xesht, We That Are One"}  # (5 + 17 = 22 s)


def test_fight_start_headline_is_carried_in_through_the_bosses_own_gap():
    # BANK2: the manager's 30 Nov rulings 1-2: carried in is the headline, decayed over the load + the boss's arrival gap
    assert bank.fight_start(bank.MOUNTAIN, 30.0, stats=KING).value == 30.0  # 7 s, under the 20 s
    start = bank.fight_start(bank.MOUNTAIN, 30.0, stats=XESHT)
    assert start.value == 0.0 and start.carried == 0.0 and start.empty == 0.0  # 22 s: all lost
    assert dict(start.rows)["a 2 s load"] == 30.0 and "Xesht" in start.how  # (2 + 17 = 19 s: under the 20 s)
    rage = bank.fight_start(bank.rage_rule(4.0, 5.0), 30.0, press=8.0, press_how="Blood of Rage", stats=KING)
    assert rage.value == pytest.approx(30 - 5 * 3 + 8) and rage.empty == 8.0  # 7 s: 3 s of loss, then the press
    assert "R75-6" in rage.how and dict(rage.rows)["nothing carried in"] == 8.0
    # a build with no source carries nothing in
    assert bank.fight_start(bank.MOUNTAIN, 30.0, full=0.0, stats=KING).value == 0.0


def test_the_worst_case_takes_each_resources_harshest_gap():
    # ruling 4: carried and decaying: the longest gap (the Raven, 49 s); built in the gap: the shortest (the King, 7 s:
    # only 2 s of it after the load)
    worst = {"_boss": "Pinnacle (worst case)"}
    carried = bank.fight_start(bank.MOUNTAIN, 30.0, stats=worst)
    assert carried.value == 0.0 and "Raven" in carried.how
    regen = bank.fight_start(bank.rage_rule(4.0, 5.0), 30.0, (bank.Timed(1.0, None, "1/s"),), full=0.0, stats=worst)
    assert regen.value == pytest.approx(2.0) and "King" in regen.how
    # a player-paced boss: the load only; a phase reached mid-fight: no gap
    assert bank.fight_start(bank.MOUNTAIN, 30.0, stats={"_boss": "Vessel of Kulemak"}).value == 30.0
    assert bank.arrival_gaps({"_boss": "Atziri, the Fell Serpent"})[0].load == 0.0


def test_load_counts_as_elapsed_but_gains_nothing():
    rule = bank.charges("Power", 15.0)
    every = (bank.Timed(1.0, 1.0, "every second"),)
    # 5 s quiet then a gain each second: kept (each gap under 15 s)
    assert bank.through(rule, 3.0, 22.0, every, 3.0, quiet=5.0) == 3.0
    # 16 s quiet: lost before the first gain, then rebuilt to the cap by the gains
    assert bank.through(rule, 3.0, 22.0, every, 3.0, quiet=16.0) == 3.0
    assert bank.through(rule, 3.0, 17.5, every, 3.0, quiet=16.0) == 1.0
    # a random source: kept only with the chance it bridges
    rnd = (bank.Timed(1.0, 15.0, "Thaumaturgy, one kind", random=True),)
    mixed = bank.through(rule, 3.0, 22.0, rnd, 3.0, quiet=5.0)
    p = __import__("math").exp(-10 / 15) * (1 + 7 / 15)  # (no arrival in the first 10 s after the load, or a later gap)
    # (after a lapse: the renewal mean e^(r x 15) - 1 = e - 1, the count since the last 15 s without an arrival)
    assert mixed == pytest.approx((1 - p) * 3.0 + p * __import__("math").expm1(1.0))


def test_a_lapse_rebuilds_from_what_the_timer_alone_holds(monkeypatch):
    # AUDIT44 A44-1 (2b75c: Thaumaturgical Dynamism's Power at 0.067/s, a 45 s pause, 1.59 held): the timer alone holds
    # the steady count when the boss returns, so the lapse costs nothing; with no timer, the climb from 0
    monkeypatch.setattr(C, "lapse_events", lambda name: (((45.0, "phase"),), None, "x"))
    stats = {"_fight_on": 21.0}
    plain = C._lapse_against("Bodach", stats, 1.59, 0.07, 15.0, 0.07)[0]
    assert plain == pytest.approx(1.59 - 1.59 ** 2 / 0.14 / 21.0)
    timer = (bank.Timed(1.0, 1 / 0.067, "Thaumaturgical Dynamism", random=True),)
    held, how = C._lapse_against("Bodach", stats, 1.59, 0.07, 15.0, 0.07, timer)
    assert held == pytest.approx(1.59) and "A44-1" in how


# --- Rage ----------------------------------------------------------------------------------------------------------

def rage_stats(**extra):
    base = {"MaximumRage": 30.0, "_fight_on": 20.0, "_rage_steady": (3.0, 5.0, 4.0, False),
            C.RAGE_FILL_ON_HIT_KEY: 0.0, "_rage_own_events": 0.0}
    base.update(extra)
    return base


def test_rage_climb_starts_from_the_builds_walk_in_regeneration(monkeypatch):
    monkeypatch.setattr(C, "lapse_events", lambda name: ((), None, ""))
    plain = C._rage_ramp((30.0, "b"), rage_stats(), on=True)
    assert plain[0] == pytest.approx(30 - 150 / 20)  # no source: from 0, MECHC80's number kept
    eternal = rage_stats(_rage_bank={"timed": (bank.Timed(5.0, None, "Eternal Rage"),), "keeps": False, "press": 0.0,
                                     "press_how": ""})
    assert C._rage_ramp((30.0, "b"), eternal, on=True)[0] == pytest.approx(30.0)  # walks in full


def test_rage_press_at_the_bosses_arrival_shortens_the_climb(monkeypatch):
    monkeypatch.setattr(C, "lapse_events", lambda name: ((), None, ""))
    cry = rage_stats(_rage_bank={"timed": (), "keeps": False, "press": 12.0, "press_how": "Raging Cry"})
    held = C._rage_ramp((30.0, "b"), cry, on=True)
    assert held[0] == pytest.approx(30 - 18 * 18 / 6 / 20)
    assert "Raging Cry" in held[1]


def test_rage_break_keeps_regeneration_running(monkeypatch):
    monkeypatch.setattr(C, "lapse_events", lambda name: (((9.0, "gate"),), None, "gates"))
    slow = rage_stats(_rage_bank={"timed": (bank.Timed(1.0, None, "1/s"),), "keeps": False, "press": 0.0,
                                  "press_how": ""}, **KING)
    # carried in 30: the 5 s load loses 5 (no gain in it), then 2 s regenerating: 27; the break keeps the maximum
    found = C._rage_ramp((30.0, "b"), slow, on=True)
    assert found[0] == pytest.approx(30 - 3 * 1 / 2 / 20)


def test_rage_bank_sources_read_from_lines():
    found = C.rage_bank_sources(["Gain 8 Rage when you use a Life Flask", "No Inherent loss of Rage"],
                                {"MaximumRage": 30.0, "_raging_cry": (("Infernal Cry", 0.2, 12.0, "x"),)}, 0.0)
    assert found["press"] == pytest.approx(20.0) and found["keeps"]
    regen = C.rage_bank_sources([], {"MaximumRage": 30.0}, 5.0)
    assert regen["timed"][0].amount == 5.0 and regen["timed"][0].every is None


# --- charges -------------------------------------------------------------------------------------------------------

def test_charge_timed_reads_only_no_target_lines():
    found = [("Gain a Power Charge every Second if you haven't lost Power Charges Recently", "Power", (0.6, "x")),
             ("Gain 1 Endurance Charge every second if you've been Hit Recently", "Endurance", (1.0, "x")),
             ("10% chance to gain a Power Charge on Critical Hit", "Power", (0.3, "x"))]
    timed = C.charge_timed(found, "Power", {})
    assert len(timed) == 1 and timed[0].every == 1.0 and not timed[0].random
    assert C.charge_timed(found[1:], "Endurance", {}) == ()  # (when Hit Recently: no boss in a gap, no hits)
    # Resonance: a Power source feeding Endurance Charges still runs through the gap (c050647a8a)
    moved = C.charge_timed(found[:1], "Endurance", {})
    assert len(moved) == 1 and moved[0].every == 1.0


def test_a_timed_gain_bridges_the_lapse(monkeypatch):
    monkeypatch.setattr(C, "lapse_events", lambda name: (((38.0, "maze"),), None, "gates"))
    stats = {"_fight_on": 60.0}
    lost = C._lapse_against("King", stats, 3.0, 0.5, 15.0, 0.5)
    assert lost[0] < 3.0
    kept = C._lapse_against("King", stats, 3.0, 0.5, 15.0, 0.5, (bank.Timed(1.0, 1.0, "every second"),))
    assert kept[0] == 3.0 and "bridged 100%" in kept[1]


def test_charge_start_row_carried_in_through_the_bosses_gap(monkeypatch):
    monkeypatch.setattr(C, "CHARGE_START", False)
    after, how = C.charge_start_row({"_fight_on": 30.0, **XESHT}, "Power", 3.0, 0.5, 15.0, 3.0, ())
    assert after == 3.0 and "nothing carried in" in how
    monkeypatch.setattr(C, "CHARGE_START", True)
    after, _ = C.charge_start_row({"_fight_on": 30.0, **XESHT}, "Power", 3.0, 0.5, 15.0, 3.0, ())
    assert after == pytest.approx(3.0 - 9 / 1.0 / 30)  # 22 s past the 15 s: lost, the climb from 0
    after, _ = C.charge_start_row({"_fight_on": 30.0, **KING}, "Power", 3.0, 0.5, 15.0, 3.0, ())
    assert after == 3.0  # 7 s: kept


# --- Glory ---------------------------------------------------------------------------------------------------------

def test_glory_start_reads_timed_sources_and_carries_a_row():
    lines = {"flat": 2.5, "banner_flat": 0.0}
    more, how = M.glory_start("Hammer of the Gods", 20.0, 20.0, lines, False, {"_fight_on": 40.0, **KING})
    # a timed source: carried in full, kept over the King's 7 s (+20 refilled in its maze, the off-field gap)
    assert more == pytest.approx(40.0 / 20.0 / 40.0)
    assert "nothing carried in: 0.25 more uses a fight" in how  # 5 Glory at 7 s (the first beat 2 s after the load)
    none, how = M.glory_start("Hammer of the Gods", 20.0, 20.0, {"flat": 0.0}, False, {"_fight_on": 40.0, **KING})
    # no source at all: nothing held while mapping, nothing banked when the boss leaves (BANK1's Boyfist probe)
    assert none == 0.0
    # a steady user (one use a second here): the worst case's longest pause decays a half bank: -0.5 uses a fight
    half, _ = M.glory_start("Hammer of the Gods", 20.0, 20.0, {"flat": 0.0}, False, {"_fight_on": 40.0}, 1.0)
    assert half == pytest.approx(-10.0 / 20.0 / 40.0)  # (and the 20 carried in is gone over the Raven's 49 s)
    # one use in 1,000,000 s: almost nothing banked, almost nothing lost
    tiny, _ = M.glory_start("Hammer of the Gods", 20.0, 20.0, {"flat": 0.0}, False, {"_fight_on": 40.0}, 1e-6)
    assert abs(tiny) < 1e-6


# --- Mountain's Teachings -------------------------------------------------------------------------------------------

def test_mountain_first_gap():
    assert M.mountain_first_gap(0.05, 1.5, 0) == 0.0
    long = M.mountain_first_gap(0.05, 1.5, 30)
    assert 0 < long < 20
    assert M.mountain_first_gap(0.0, 0.0, 30) == pytest.approx(20.0, rel=1e-6)  # nothing spends it: 20 s, then lost


# --- Onslaught from a kill before the arena (A45-39) ---------------------------------------------------------------

def test_onslaught_on_kill_carried_in_through_the_bosses_gap(monkeypatch):
    lines = ["Gain Onslaught for 10 seconds on Kill"]
    head, how = C.onslaught_carried(lines, {"_fight_on": 5.0, **KING}, set())
    assert head == pytest.approx(3.0 / 5.0) and "60% of the 5.0 s on the field" in how
    assert C.onslaught_carried(lines, {"_fight_on": 5.0}, set())[0] == 0.0  # the worst case: the Raven's 49 s
    monkeypatch.setattr(bank, "CARRY_IN", False)
    assert C.onslaught_carried(lines, {"_fight_on": 5.0, **KING}, set())[0] == 0.0
    assert C.onslaught_carried(["Gain Onslaught on Critical Hit"], {"_fight_on": 5.0}, set()) is None


def test_glory_off_field_gap_decays_a_half_bank_and_timed_gains_refill(monkeypatch):
    monkeypatch.setattr(bank, "off_gaps", lambda stats, fight: [(45.0, 1.0, "the Bodach's phase")])
    monkeypatch.setattr(M, "name_worst", lambda stats: False)
    # no timed source: a 10-Glory half bank loses 2/s past 15 s: gone, -10 Glory = -0.5 uses a fight
    more, how = M.glory_start("Hammer of the Gods", 20.0, 20.0, {"flat": 0.0}, False, {"_fight_on": 40.0}, 1.0)
    assert more == pytest.approx(-10.0 / 20.0 / 40.0) and "45 s" in how
    # 5 every 2 s: start full (20) and the gap refills to the cap: +10
    more, _ = M.glory_start("Hammer of the Gods", 20.0, 20.0, {"flat": 2.5}, False, {"_fight_on": 40.0}, 1.0)
    assert more == pytest.approx(30.0 / 20.0 / 40.0)
    monkeypatch.setattr(M, "name_worst", lambda stats: True)
    more, _ = M.glory_start("Hammer of the Gods", 20.0, 20.0, {"flat": 2.5}, False, {"_fight_on": 40.0}, 1.0)
    assert more == pytest.approx(20.0 / 20.0 / 40.0)


def test_soul_eater_start_bank():
    from builder.search import assumptions as A
    assert int(bank.fight_start(A.SOUL_BANK, 50.0, stats=KING).carried) == 44  # 50 - 2 x (7 - 4)
    assert int(bank.fight_start(A.SOUL_BANK, 50.0, stats=XESHT).carried) == 14  # 50 - 2 x (22 - 4)
    assert A.soul_eater_average(10.0, None, 0.0, 0.0, 50, start=0) == 0.0
    held = A.soul_eater_average(10.0, None, 0.0, 0.0, 50, start=36)
    assert 0 < held < 36  # held 4 s, then 2 a second
