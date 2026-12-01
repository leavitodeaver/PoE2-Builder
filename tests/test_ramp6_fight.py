"""RAMP6: the real fight's readers after TRAIN 164 (BANK's 5-field Gap; the held rulings). Pure: no PoB."""
import math
import sys
import types
from dataclasses import dataclass

import pytest

from builder.search import fight_ramp as fr


@dataclass(frozen=True)
class _Gap5:  # (BANK4's Gap: the fifth field `usable`, read by name)
    load: float
    walk: float
    who: str
    how: str
    usable: float | None = None


def _fake_bank(monkeypatch, table, every):
    fake = types.ModuleType("builder.search.bank")
    fake.arrival_gaps = lambda stats: table.get(stats["_boss"], every)
    fake.gap_text = lambda g: f"{g.who} {g.load:g}+{g.walk:g}"
    monkeypatch.setitem(sys.modules, "builder.search.bank", fake)
    import builder.search as pkg
    monkeypatch.setattr(pkg, "bank", fake, raising=False)


def test_bank_gap_reads_the_usable_field_by_name(monkeypatch):
    # the Arbiter of Divinity: 20 s in the arena, ~5 s with skills usable (R78-4): a built state takes the 5 s
    table = {"Arbiter of Divinity": (_Gap5(5.0, 20.0, "Arbiter of Divinity", "a", 5.0),)}
    every = (_Gap5(5.0, 2.0, "K", "k", 2.0), _Gap5(5.0, 20.0, "A", "a", 5.0), _Gap5(5.0, 44.0, "R", "r", 44.0))
    _fake_bank(monkeypatch, table, every)
    assert fr.build_gap("Arbiter of Divinity")[0] == 5.0
    assert fr.carry_gap("Arbiter of Divinity")[0] == 25.0  # (a carried state decays over the whole gap)
    assert fr.build_gap("Pinnacle worst case")[0] == 2.0
    assert fr.carry_gap("Pinnacle worst case")[0] == 49.0
    # a 4-field Gap (no `usable`): its walk, as before
    every4 = (_Gap5(5.0, 3.0, "K", "k"),)
    _fake_bank(monkeypatch, {}, every4)
    assert fr.build_gap("Pinnacle worst case")[0] == 3.0


def test_her_declaration_first_entry_not_on_the_worst_case():
    # A46-36: the worst case takes the harsher reading (re-entries only); a named preset keeps its first entry
    from builder.search import bosses

    assert not fr.first_entry_counted(bosses.WORST)
    assert not fr.first_entry_counted("Atziri, the Fell Serpent")  # (a phase reached mid-fight: no fresh entry)
    assert fr.first_entry_counted("The Aberration")


class _Obj:
    def __init__(self, dps):
        self.value = dps

    def dps(self, stats):
        return self.value


class _Req:
    def __init__(self, boss):
        self.boss = boss


class _Ctx:
    def __init__(self, boss):
        self.request = _Req(boss)


class _Bld:
    def __init__(self, dps, boss):
        self.objective, self.stats, self.ctx = _Obj(dps), {"FullDPS": dps}, _Ctx(boss)


class _Own:
    def __init__(self, dps, boss):
        self.build, self.alt_uptimes = _Bld(dps, boss), {}


def test_her_declaration_box_per_boss(monkeypatch):
    from builder.search import bosses
    from builder.search import conditions as C

    monkeypatch.setattr(C, "boss_pool", lambda name, reading=None: 1000.0)
    var, st = fr.INTIMIDATED_VAR, {"_her_declaration": (0.63, 4.0)}
    # the worst case, a 0.6 s fight: the steady 63% heads it, the first-entry 100% a row
    own = _Own(1000.0 / 0.6, bosses.WORST)
    found = {var: (True, "Her Declaration")}
    out = fr.ramp_boxes(own, dict(st), found, {var: 0.63}, [])
    assert out[var] == pytest.approx(0.63)
    assert own.alt_uptimes[var][0] == pytest.approx(1.0) and "NOT counted" in found[var][1]
    # a named preset: the first entry counted, the steady share a row
    own = _Own(1000.0 / 0.6, "The Aberration")
    found = {var: (True, "Her Declaration")}
    out = fr.ramp_boxes(own, dict(st), found, {var: 0.63}, [])
    assert out[var] == pytest.approx(1.0) and own.alt_uptimes[var][0] == pytest.approx(0.63)


def test_walk_in_warcry_power_per_boss(monkeypatch):
    # R78-7: an absent boss gives a walk-in cry no Power (cast at the boss, the walk-in a row); a visible one keeps it
    import test_ramp1_fight as t1
    from builder.search import bosses
    from builder.search import conditions as C

    monkeypatch.setattr(C, "boss_pool", lambda name, reading=None: 2.0 * 1000.0)  # (a 2 s fight at 1000 DPS)
    assert not fr.walk_in_power("The King in the Mists")[0] and not fr.walk_in_power(bosses.WORST)[0]
    assert fr.walk_in_power("The Aberration")[0] and fr.walk_in_power("Arbiter of Ash")[0]

    def cry(boss):
        b = t1._CryBuild(1000.0)
        b.ctx = type("Ctx", (), {"gems": {"Cry": {"skillTypes": ["Warcry", "Cooldown", "Duration", "Buff"]}},
                                 "request": _Req(boss)})()
        notes = fr.warcry_fight_scale(b)
        return b.objective.whole_scales.get(fr.WARCRY_KEY, 1.0), notes[0]["basis"]

    king, king_how = cry("The King in the Mists")
    aber, aber_how = cry("The Aberration")
    # the buff (4 s of 8): steady 50%; cast at the boss lands at 0.8 s: 60% (w 0.2); cast in the walk-in: 100% (w 1)
    assert king == pytest.approx(1.0 + 0.2 * 0.5) and "x1.500, a row" in king_how
    assert aber == pytest.approx(1.5) and "x1.100, a row" in aber_how


def test_first_use_lands_at_the_fight_start_within_the_usable_gap(monkeypatch):
    # A46-33: a 0.132 s cast started in the gap's last moment lands at t = 0; "after targetable" a row
    import test_ramp1_fight as t1
    from builder.search import conditions as C

    monkeypatch.setattr(C, "boss_pool", lambda name, reading=None: 4.8 * 1000.0)
    b = t1._UsesBuild(7580.0, {"Speed": 7.58, "CombinedDPS": 7580.0, "TotalDPS": 7580.0})
    notes = fr.main_uses_scale(b)
    # 4.8 uses of 1000, the first at 0, one each 1 / 7.58 s, half a use late: (4.8 - 0.5) / 7.58 s
    assert b.objective.whole_scales[fr.USES_KEY] == pytest.approx((4.8 / 7.58) / (4.3 / 7.58), rel=1e-4)
    assert "x0.906, a row" in notes[0]["basis"] and "A46-33" in notes[0]["basis"]
    # a gap shorter than the wind-up: the part it holds
    monkeypatch.setattr(fr, "build_gap", lambda name: (0.05, "a short gap"))
    fr.main_uses_scale(b)
    assert 4.8 / 5.3 < b.objective.whole_scales[fr.USES_KEY] < 4.8 / 4.3


def test_a_channelled_first_use_only_whole_inside_the_usable_gap(monkeypatch):
    # A50-1: a charged channel (Plasma Blast's 2.85 s) needs its whole charge inside the usable gap
    class B:
        ctx = type("Ctx", (), {"gems": {"Plasma Blast": {"skillTypes": ["Attack", "Channel"]}}})()

        def main_group(self):
            return {"index": 1, "gems": [{"name": "Plasma Blast", "support": False, "enabled": True}]}

    monkeypatch.setattr(fr, "build_gap", lambda name: (2.0, "the King's 2 s"))
    assert fr.first_use_lead(B(), 2.85, "x")[0] == 0.0
    monkeypatch.setattr(fr, "build_gap", lambda name: (43.0, "Atziri's 43 s"))
    assert fr.first_use_lead(B(), 2.85, "x")[0] == pytest.approx(2.85)


def test_a_cursed_area_is_laid_in_the_usable_gap():
    # A46-34: a zone curse cast by hand is laid where the boss appears in the gap: on from t = 0 (the gap holds its
    # 0.5 s cast + 1 s delay); laid at the fight's start a row; a curse cast ON the boss is unchanged
    from dataclasses import replace

    from builder.search.models import CurseUse

    gems = {"Vulnerability": {"castTime": 0.5}}
    hand = CurseUse("Vulnerability", 1.0, "cast by hand every 7.4 s", True, 7.4, delay=1.0)
    zone = replace(hand, zone="Cursed Ground")
    got = fr.curse_fight([hand, zone], 3.0, gems, gap=(2.0, "the King's 2 s"))
    assert got[0].share == pytest.approx(1.5 / 3.0) and got[0].by_hand  # (on the boss: after cast + delay)
    assert got[1].share == pytest.approx(1.0) and not got[1].by_hand and "A46-34" in got[1].how
    assert "50%, a row" in got[1].how
    # a 1 s usable gap: 0.5 s of its delay still in the fight (its 0.5 s cast made in the gap: no time charged)
    part = fr.curse_fight([zone], 3.0, gems, gap=(1.0, "1 s"))[0]
    assert part.share == pytest.approx(2.5 / 3.0) and not part.by_hand
    assert fr.curse_fight([zone], 3.0, gems, gap=(0.3, "0.3 s"))[0].by_hand  # (its cast runs into the fight)
    # a long fight: recast at the steady charge (by hand kept)
    long = fr.curse_fight([zone], 100.0, gems, gap=(2.0, "2 s"))[0]
    assert long.by_hand and long.share == pytest.approx(1.0)


def test_a_ready_cooldown_minion_main_reads_minion_use_time(monkeypatch):
    # item 3: b06's Supporting Fire shape (a 3.27 s cooldown, one stored use) with MECHB84's Minion.UseTime 0.755 s: its
    # first wave lands 0.755 s in (less the lead), not kept steady; with no UseTime the steady rate stays
    import test_ramp1_fight as t1
    from builder.search import conditions as C

    monkeypatch.setattr(C, "boss_pool", lambda name, reading=None: 14_500_006.0)
    f = {"Minion.Speed": 0.30609121518212, "Minion.Cooldown": 3.267, "Minion.StoredUses": 1.0,
         "Minion.CombinedDPS": 3_436_963.0, "Minion.TotalDPS": 3_436_963.0, "CombinedDPS": 0.0}
    b = t1._UsesBuild(3_436_963.0, {**f, "Minion.UseTime": 0.755})
    b.stats = {"Minion.CombinedDPS": 3_436_963.0, "CombinedDPS": 0.0}
    notes = fr.main_uses_scale(b)
    assert fr.USES_KEY in b.objective.whole_scales and "stored use(s) ready at the start" in notes[0]["basis"]
    b = t1._UsesBuild(3_436_963.0, f)
    b.stats = {"Minion.CombinedDPS": 3_436_963.0, "CombinedDPS": 0.0}
    fr.main_uses_scale(b)
    assert fr.USES_KEY not in b.objective.whole_scales
