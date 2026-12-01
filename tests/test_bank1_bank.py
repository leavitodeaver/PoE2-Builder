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


def test_fight_start_headline_is_nothing_carried_in_with_a_carried_row():
    start = bank.fight_start(bank.MOUNTAIN, 30.0)
    assert start.value == 0.0 and start.empty == 0.0
    assert start.carried == 30.0  # 11 s under the 20 s
    assert dict(start.rows)["carried in full, a 17 s walk-in"] == 30.0
    rage = bank.fight_start(bank.rage_rule(4.0, 5.0), 30.0, press=8.0, press_how="Blood of Rage")
    assert rage.value == 8.0 and rage.carried == 8.0  # 30 carried in is gone after 10 s; the press is added after
    assert "R75-6" in rage.how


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
                                  "press_how": ""})
    # regenerating: the break keeps the maximum (never decays while regenerating); the start climbs from 11 (11 s x 1/s)
    found = C._rage_ramp((30.0, "b"), slow, on=True)
    assert found[0] == pytest.approx(30 - 19 * 19 / 6 / 20)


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


def test_charge_start_row_keeps_todays_headline(monkeypatch):
    monkeypatch.setattr(C, "CHARGE_START", False)
    after, how = C.charge_start_row({"_fight_on": 30.0}, "Power", 3.0, 0.5, 15.0, 3.0, ())
    assert after == 3.0 and "nothing carried in" in how
    monkeypatch.setattr(C, "CHARGE_START", True)
    after, _ = C.charge_start_row({"_fight_on": 30.0}, "Power", 3.0, 0.5, 15.0, 3.0, ())
    assert after == pytest.approx(3.0 - 9 / 1.0 / 30)


# --- Glory ---------------------------------------------------------------------------------------------------------

def test_glory_start_reads_timed_sources_and_carries_a_row():
    lines = {"flat": 2.5, "banner_flat": 0.0}
    more, how = M.glory_start("Hammer of the Gods", 20.0, 20.0, lines, False, {"_fight_on": 40.0})
    assert more == pytest.approx(20.0 / 20.0 / 40.0)  # 5 every 2 s fills 20 in 8 s of the 11 s walk-in
    assert "carried in full: 1.00 more uses a fight" in how
    none, how = M.glory_start("Hammer of the Gods", 20.0, 20.0, {"flat": 0.0}, False, {"_fight_on": 40.0})
    # no steady income: nothing banked when the boss leaves, so its pause takes nothing (BANK1's Boyfist probe)
    assert none == 0.0 and "carried in full: 1.00" in how
    # a steady user (one use a second here): the worst case's longest pause decays a half bank: -0.5 uses a fight
    half, _ = M.glory_start("Hammer of the Gods", 20.0, 20.0, {"flat": 0.0}, False, {"_fight_on": 40.0}, 1.0)
    assert half == pytest.approx(-10.0 / 20.0 / 40.0)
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

def test_onslaught_on_kill_carried_in_is_a_row(monkeypatch):
    lines = ["Gain Onslaught for 10 seconds on Kill"]
    head, how = C.onslaught_carried(lines, {"_fight_on": 5.0}, set())
    assert head == 0.0 and "0% of the 5.0 s on the field" in how and "100% with a 0 s walk-in" in how
    monkeypatch.setattr(bank, "WALK_IN", 8.0)
    monkeypatch.setattr(bank, "CARRY_IN", True)
    head, _ = C.onslaught_carried(lines, {"_fight_on": 5.0}, set())
    assert head == pytest.approx(2.0 / 5.0)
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
    assert int(bank.fight_start(A.SOUL_BANK, 50.0).carried) == 36  # 50 - 2 x (11 - 4)
    assert A.soul_eater_average(10.0, None, 0.0, 0.0, 50, start=0) == 0.0
    held = A.soul_eater_average(10.0, None, 0.0, 0.0, 50, start=36)
    assert 0 < held < 36  # held 4 s, then 2 a second
