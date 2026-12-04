"""RAMP10: meta-gem Energy carried into the boss fight (the manager's RULING 4 REVISED, 3 Dec 18:19; RESEARCH88 R88-4):
a Cast-on-X main's carried part-filled bar (the steady rate) with ruling 4's first trigger after one interval a row; an
Invocation's full bank at the opener (a play strategy) with 'nothing carried' a row. Pure: no PoB."""
import pytest

from builder.search import fight_ramp as fr
from builder.search.models import CurseUse


class _Obj:
    def __init__(self, dps, full=False):
        self._dps, self.whole_scales, self.life_factor, self.uptime_factor, self.full = dps, {}, 1.0, 1.0, full

    def dps(self, stats):
        return self._dps

    def whole(self):
        return 1.0

    def busy(self):
        return 0.0


class _Build:
    """A main Comet in group 2 with its meta gem; `fields` its PoB stats; `banks` build.invocation_banks."""
    def __init__(self, dps, fields, meta="Cast on Critical", banks=None, rates=None, groups=None, sets=None):
        self.objective, self.stats, self._fields = _Obj(dps, full=bool(groups)), {"CombinedDPS": dps}, fields
        self.trigger_rates = rates if rates is not None else {"Comet": fields["Speed"]}
        self.invocation_banks = banks or []
        self._main = {"index": 2, "mainActiveSkill": 1, "skills": [{"name": "Comet"}],
                      "gems": [{"name": meta, "support": False, "enabled": True},
                               {"name": "Comet", "support": False, "enabled": True}]}
        self._groups = groups or [self._main]
        self._sets = sets or []

    def main_group(self):
        return self._main

    def groups(self):
        return self._groups

    def call(self, what, **kw):
        return {"sets": self._sets} if what == "setRates" else self._fields


@pytest.fixture
def pool(monkeypatch):
    from builder.search import conditions as C2
    monkeypatch.setattr(C2, "boss_pool", lambda name, reading=None: 4000.0)
    monkeypatch.setattr(fr, "META_CARRY", True)


def test_cast_on_x_main_reads_the_carried_bar_at_the_steady_rate(pool):
    # one Comet every 10 s, 1,000 a use (100 DPS): 40 s at the steady rate
    b = _Build(100.0, {"Speed": 0.1, "CombinedDPS": 100.0, "TotalDPS": 100.0})
    note = fr.main_uses_scale(b)[0]
    assert b.objective.whole_scales[fr.USES_KEY] == pytest.approx(1.0, abs=1e-6)  # (the expected uses: T / interval)
    assert "carried part-filled Energy bar" in note["basis"] and note["confidence"] == "MEDIUM-LOW"
    # ruling 4's reading (the first trigger one full interval in): 40 / 45 s, the worst-case row
    assert "reset or just triggered" in note["basis"] and "x0.889, a row" in note["basis"]
    assert "about 4.0 uses of the main skill" in note["play"]  # (MECH131's step: a play-guide row)


def test_cast_on_x_main_old_reading_when_carry_is_off(pool, monkeypatch):
    monkeypatch.setattr(fr, "META_CARRY", False)
    b = _Build(100.0, {"Speed": 0.1, "CombinedDPS": 100.0, "TotalDPS": 100.0})
    note = fr.main_uses_scale(b)[0]
    assert b.objective.whole_scales[fr.USES_KEY] == pytest.approx(40.0 / 45.0, rel=1e-6)
    assert "x1.000, a row" in note["basis"]


def test_a_hand_cast_main_is_unchanged(pool):
    # not meta-triggered (no trigger rate for its name): no carried-Energy reading
    b = _Build(100.0, {"Speed": 0.1, "CombinedDPS": 100.0, "TotalDPS": 100.0}, rates={})
    notes = fr.main_uses_scale(b)
    assert notes and "Energy bar" not in notes[0]["basis"] and "full bank" not in notes[0]["basis"]
    assert "before the boss is targetable" in notes[0]["basis"]  # (a cast: begun in the arrival gap, as before)


def test_an_invocation_main_opens_with_its_full_bank(pool):
    bank = {"meta": "Spellslinger", "group": 2, "spells": ["Comet"], "store": 500.0, "round": 200.0, "rate": 0.1,
            "cadence": 0.0}
    b = _Build(100.0, {"Speed": 0.1, "CombinedDPS": 100.0, "TotalDPS": 100.0}, meta="Spellslinger", banks=[bank])
    note = fr.main_uses_scale(b)[0]
    # 2 rounds at the opener, then one each 10 s: 2 + t / 10 - 0.5 uses landed reach 4 at t = 25 s: x1.6
    assert b.objective.whole_scales[fr.USES_KEY] == pytest.approx(40.0 / 25.0, rel=1e-4)
    assert "full bank at the opener" in note["basis"] and "nothing carried" in note["basis"]
    assert "press it as the boss becomes targetable" in note["play"]


def test_a_side_invocation_bank_lands_at_the_opener(pool):
    main = {"index": 2, "mainActiveSkill": 1, "skills": [{"name": "Comet"}], "fullDPS": True,
            "gems": [{"name": "Comet", "support": False, "enabled": True}]}
    side = {"index": 9, "mainActiveSkill": 1, "fullDPS": True, "skills": [{"name": "Essence Drain", "statSet": 1}],
            "gems": [{"name": "Reaper's Invocation", "support": False, "enabled": True}]}
    bank = {"meta": "Reaper's Invocation", "group": 9, "spells": ["Essence Drain"], "store": 500.0, "round": 100.0,
            "rate": 0.0, "cadence": 0.0}
    b = _Build(100.0, {"Speed": 1.0, "CombinedDPS": 100.0, "TotalDPS": 100.0}, banks=[bank], rates={},
               groups=[main, side], sets=[{"index": 1, "AverageDamage": 100.0, "TotalDot": 50.0, "Duration": 4.0}])
    b._main = main
    note = fr.main_uses_scale(b)[0]
    # 5 rounds x 100 hit at the opener + its 50 DoT a second held 4 s
    assert "Reaper's Invocation's full bank" in note["basis"] and "5 x 100 hit + 50 a second over 4.0 s" in note["basis"]
    assert b.objective.whole_scales[fr.USES_KEY] > 1.0
    assert "nothing carried in the side Invocations" in note["basis"]


def test_a_triggered_curse_from_an_invocation_lands_at_the_delay():
    trig = CurseUse("Enfeeble", 1.0, "triggered by Elemental Invocation 0.500 times/s (its Energy), 7.4 s each",
                    duration=7.4, delay=0.5)
    got = fr.curse_fight([trig], 3.0, {}, {"Enfeeble": 0.5})[0]
    assert got.share == pytest.approx(2.5 / 3.0) and "nothing carried" in got.how


def test_a_side_invocation_bank_under_ritual_cadence_spreads_its_rounds(pool):
    main = {"index": 2, "mainActiveSkill": 1, "skills": [{"name": "Comet"}], "fullDPS": True,
            "gems": [{"name": "Comet", "support": False, "enabled": True}]}
    side = {"index": 9, "mainActiveSkill": 1, "fullDPS": True, "skills": [{"name": "Essence Drain", "statSet": 1}],
            "gems": [{"name": "Reaper's Invocation", "support": False, "enabled": True}]}
    bank = {"meta": "Reaper's Invocation", "group": 9, "spells": ["Essence Drain"], "store": 500.0, "round": 40.0,
            "rate": 0.0, "cadence": 2.0, "no_gain": True}
    b = _Build(100.0, {"Speed": 1.0, "CombinedDPS": 100.0, "TotalDPS": 100.0}, banks=[bank], rates={},
               groups=[main, side], sets=[{"index": 1, "AverageDamage": 100.0, "TotalDot": 50.0, "Duration": 4.0}])
    b._main = main
    dealt, total, words = fr.invocation_opener(b, 1.0)
    # 12 rounds, one each 2 s (0 .. 22 s); the DoT held 0 .. 26 s
    assert "12 rounds" in words and "Ritual Cadence: 22 s to the last" in words
    assert dealt(1.0) == pytest.approx(100.0 + 50.0) and total == pytest.approx(12 * 100.0 + 50.0 * 26.0, rel=1e-6)


def test_a_triggered_main_keeps_its_trigger_rate_when_the_player_is_busy(pool, monkeypatch):
    # (the manager's 4 Dec 05:16 ruling) half the player's time elsewhere: a press main's uses halve, a triggered one's don't
    b = _Build(100.0, {"Speed": 0.1, "CombinedDPS": 100.0, "TotalDPS": 100.0})
    monkeypatch.setattr(b.objective, "busy", lambda: 0.5)
    note = fr.main_uses_scale(b)[0]
    assert "0.10 uses a second" in note["basis"] and "50% of your time spent elsewhere not taken off" in note["basis"]
    # Cast While Channelling: fed by the player's own channel, still cut
    b2 = _Build(100.0, {"Speed": 0.1, "CombinedDPS": 100.0, "TotalDPS": 100.0})
    b2._main["gems"].append({"name": "Cast While Channelling", "support": False, "enabled": True})
    monkeypatch.setattr(b2.objective, "busy", lambda: 0.5)
    assert "0.05 uses a second" in fr.main_uses_scale(b2)[0]["basis"]


def test_a_triggered_main_at_full_busy_says_why_it_isnt_read(pool, monkeypatch):
    b = _Build(100.0, {"Speed": 0.1, "CombinedDPS": 100.0, "TotalDPS": 100.0})
    b.stats = {"CombinedDPS": 100.0}
    monkeypatch.setattr(b.objective, "busy", lambda: 1.0)
    note = fr.main_uses_scale(b)[0]
    assert note["value"] == "not read" and "100% busy" in note["basis"]


# ---- Q2 (the manager's 4 Dec 07:24 ruling): a side Invocation's bank on the ailment / Armour Break families ----
def _bank_build(cadence=0.0):
    class B:
        invocation_banks = [{"meta": "Spellslinger", "group": 3, "spells": ["Ball Lightning"], "store": 500.0,
                             "round": 100.0, "rate": 0.5, "cadence": cadence, "no_gain": bool(cadence)}]
    return B()


def test_side_banks_and_bank_cover(monkeypatch):
    monkeypatch.setattr(fr, "META_CARRY", True)
    banks = fr.side_banks(_bank_build())
    assert banks["Ball Lightning"] == ([0.0] * 5, 0.5, "Spellslinger")
    spread = fr.side_banks(_bank_build(cadence=2.0))["Ball Lightning"][0]
    assert spread == [0.0, 2.0, 4.0, 6.0, 8.0]
    # 5 rounds of 2 hits at 10%: 1 - 0.9^10 while held (4 s), none after
    src = [([0.0] * 5, 2.0, 0.1, 4.0)]
    assert fr.bank_cover(src, 1.0) == pytest.approx(1 - 0.9 ** 10) and fr.bank_cover(src, 5.0) == 0.0
    monkeypatch.setattr(fr, "META_CARRY", False)
    assert fr.side_banks(_bank_build()) == {}


def test_a_side_bank_shock_lifts_the_fight_mean_up_to_its_steady_share(monkeypatch):
    monkeypatch.setattr(fr, "META_CARRY", True)
    stats = {"ShockDuration": 4.0, "_ailment_others": {"Shock": [("Ball Lightning", 1.0, 0.1, 4.0)]}}

    def reader(st):  # (a stand-in: the cut window's share of the 4 s duration, at most 0.6)
        return 0.6 * min(st["ShockDuration"], 4.0) / 4.0
    sources, names = fr.ailment_bank_rows(stats, "Shock", fr.side_banks(_bank_build()))
    assert sources == [([0.0] * 5, 2.0, 0.1, 4.0)] and "Spellslinger, 5 rounds" in names[0]
    nothing, steady = fr.ailment_fight_share(reader, stats, "Shock", 10.0)
    carried = fr.ailment_bank_share(reader, stats, "Shock", 10.0, sources)
    assert nothing < carried <= steady


def test_a_side_bank_break_brings_the_first_full_break_sooner():
    stats = {"_break_cycle": (10.0, 12.0, 0.0), "_enemy_armour": 1000.0, "_break_side_scale": 1.0,
             "_break_others": [("Ice Nova", 20.0, "Armour Demolisher II")]}
    burst, names = fr.break_bank_burst(stats, {"Ice Nova": ([0.0] * 5, 0.5, "Spellslinger")})
    assert burst == pytest.approx(20.0 / 0.5 * 5) and "Spellslinger's 5 rounds" in names[0]
    nothing = fr.cycle_box_share("conditionEnemyArmourBroken", stats, 0.5, 20.0)
    carried = fr.cycle_box_share("conditionEnemyArmourBroken", stats, 0.5, 20.0, burst)
    assert carried > nothing  # (the first Full Break at 8 s, not 10 s)


def test_an_essence_drain_bank_round_reads_its_projectile_hit_and_its_debuff(pool):
    """(RAMP11, POE2T10627: f6513fc2a1's level-3 Essence Drain, the group on its Damage over Time set) one use fires the
    Projectile that applies the debuff: each round counts both sets (fight_ramp.BANK_USE_SETS), not the calculated one."""
    main = {"index": 2, "mainActiveSkill": 1, "skills": [{"name": "Comet"}], "fullDPS": True,
            "gems": [{"name": "Comet", "support": False, "enabled": True}]}
    side = {"index": 9, "mainActiveSkill": 2, "fullDPS": True,
            "skills": [{"name": "Reaper's Invocation", "statSet": 1}, {"name": "Essence Drain", "statSet": 2}],
            "gems": [{"name": "Reaper's Invocation", "support": False, "enabled": True}]}
    bank = {"meta": "Reaper's Invocation", "group": 9, "spells": ["Essence Drain"], "store": 500.0, "round": 40.0,
            "rate": 0.0, "cadence": 2.0, "no_gain": True}
    sets = [{"index": 1, "label": "Projectile", "AverageDamage": 35.2786005, "TotalDot": 0, "Duration": 1.419},
            {"index": 2, "label": "Damage over Time", "AverageDamage": 0, "TotalDot": 41.7067596, "Duration": 7.029}]
    b = _Build(100.0, {"Speed": 1.0, "CombinedDPS": 100.0, "TotalDPS": 100.0}, banks=[bank], rates={},
               groups=[main, side], sets=sets)
    b._main = main
    dealt, total, words = fr.invocation_opener(b, 1.0)
    # 12 rounds (0 .. 22 s) x 35.28 hit + the debuff's 41.71 a second held 0 .. 29.03 s (its own 7.029 s, not the
    # Projectile set's 1.419)
    assert "12 x 35 hit + 42 a second over 29.0 s" in words
    assert total == pytest.approx(12 * 35.2786005 + 41.7067596 * (22 + 7.029), rel=1e-6)
    # a spell not in the table: the calculated set alone (here the Damage over Time set: 0 hit)
    bank2 = dict(bank, spells=["Essence Drain"])
    old = fr.BANK_USE_SETS
    try:
        fr.BANK_USE_SETS = {}
        b.invocation_banks = [bank2]
        _, total_old, words_old = fr.invocation_opener(b, 1.0)
    finally:
        fr.BANK_USE_SETS = old
    assert "12 x 0 hit" in words_old and total_old == pytest.approx(41.7067596 * (22 + 7.029), rel=1e-6)
