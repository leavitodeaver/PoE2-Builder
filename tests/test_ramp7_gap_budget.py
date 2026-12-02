"""RAMP7: one budget for the usable arrival gap (AUDIT51 A51-9; the manager's Q2 / Q3 of 1 Dec 17:08). Pure: no PoB."""
import math

import pytest

from builder.search import fight_ramp as fr
from builder.search.fight_ramp import GapPlay


class _B:
    pass


def _plan(gap, *plays, first=()):
    b = _B()
    b.gap_first = first
    fr.gap_plays(b, "x", plays)
    return fr.gap_plan(b, gap)


MAIN = GapPlay("main:first use", "main", 0.8, divisible=True)
BUFF = GapPlay("press:Buff", "press", 0.7)
ZONE = GapPlay("zone:Despair", "zone", 0.7, after=1.0, divisible=True)


def test_plays_that_fit_get_everything():
    plan = _plan(3.0, MAIN, BUFF, ZONE)
    assert not plan.binding and plan.given == {"main:first use": 0.8, "press:Buff": 0.7, "zone:Despair": 0.7}
    assert plan.after["zone:Despair"] == 1.0  # (laid first: its delay runs while the rest is cast)
    many = _plan(math.inf, MAIN, BUFF, ZONE)
    assert not many.binding and many.whole("press:Buff")


def test_the_player_has_the_gap_once():
    # the King's 2 s: 0.7 + 0.7 + 0.8 = 2.2 s asked: the wind-up, which may run over the start, gets the 0.6 s left
    plan = _plan(2.0, MAIN, BUFF, ZONE)
    assert plan.binding and sum(plan.given.values()) == pytest.approx(2.0)
    assert plan.whole("press:Buff") and plan.whole("zone:Despair") and plan.given["main:first use"] == pytest.approx(0.6)
    assert plan.after["zone:Despair"] == pytest.approx(1.0)
    # a whole play that doesn't fit is skipped, never part-counted
    plan = _plan(1.0, GapPlay("press:Long", "press", 1.2), MAIN)
    assert plan.given == {"press:Long": 0.0, "main:first use": 0.8}


def test_the_order_is_by_what_pays_most_and_can_be_chosen():
    poor = GapPlay("press:Poor", "press", 0.7, payoff=0.3)
    plan = _plan(1.0, poor, MAIN)
    assert plan.whole("main:first use") and not plan.whole("press:Poor")
    plan = _plan(1.0, poor, MAIN, first=("press:Poor",))
    assert plan.whole("press:Poor") and plan.given["main:first use"] == pytest.approx(0.3)


def test_one_action_at_most_runs_over_the_start():
    # the whole wind-up ends at the fight's start, so a zone's cast can't run over it too: no part of it
    plan = _plan(1.0, MAIN, GapPlay("zone:Despair", "zone", 0.7, payoff=0.0, divisible=True))
    assert plan.whole("main:first use") and plan.given["zone:Despair"] == 0.0
    # with no wind-up the zone's cast may run over the start
    assert _plan(0.3, ZONE).given["zone:Despair"] == pytest.approx(0.3)


def test_one_cast_registered_by_two_families_is_one_cast():
    b = _B()
    fr.gap_plays(b, "presses", [GapPlay("press:Cry", "cry", 0.8)])
    fr.gap_plays(b, "cries", [GapPlay("press:Cry", "cry", 0.8, payoff=2.0)])
    plan = fr.gap_plan(b, 1.0)
    assert plan.given == {"press:Cry": 0.8} and plan.plays[0].payoff == 2.0
    b.press_fight_hold = True  # (the steady row's pass keeps the headline's plays)
    fr.gap_plays(b, "cries", ())
    assert b.gap_plays["cries"]


def test_a_fuse_never_goes_off_before_the_boss_is_targetable():
    bomb = GapPlay("fuse:Grenade", "fuse", 0.5, 1.5, after=1.0, early=False)
    plan = _plan(5.0, bomb, MAIN)
    assert plan.whole("fuse:Grenade") and plan.after["fuse:Grenade"] == pytest.approx(1.0)
    # a fuse shorter than the wind-up cast after it: not thrown in the gap (and nothing else is held back by it)
    plan = _plan(5.0, GapPlay("fuse:Grenade", "fuse", 0.5, 1.5, after=0.3, early=False), MAIN)
    assert plan.given["fuse:Grenade"] == 0.0 and plan.whole("main:first use") and not plan.binding
    # the gap holds only part of the fuse
    plan = _plan(1.0, bomb)
    assert plan.after["fuse:Grenade"] == pytest.approx(0.5)


def test_press_fight_factor_a_fuse_press_thrown_in_the_gap():
    bomb = {"index": 2, "name": "Grenade", "speed": 0.25, "cooldown": 4.0, "repeats": 1}
    fight = {"seconds": 1.0, "precast": set(), "gap": 2.0, "gap_how": "the King's", "delay": {2: 1.0}}
    uses, time, _ = fr.press_fight_factor(bomb, 0.25, 0.5, fight)
    assert uses == pytest.approx(0.0, abs=1e-6)  # (thrown at t = 0 it lands at 1.5 s: past the kill)
    uses, time, words = fr.press_fight_factor(bomb, 0.25, 0.5, {**fight, "lead": {2: 1.5}})
    # thrown 1.5 s before: lands at t = 0: one use where the steady rate gives 0.25; its cast outside the fight, the
    # next begun casting 0.5 s before it is ready again at 4 s: 0.5 of a cast in the fight (2.5 s timeline)
    assert uses * 0.25 == pytest.approx(1.0) and "thrown 1.50 s before" in words
    assert uses * 0.25 * time == pytest.approx((2.5 - 0.5) / 4.0)


def test_press_fight_shares_the_gap_and_casts_cries_at_an_absent_boss(monkeypatch):
    from builder.search import context
    from builder.search import models

    kinds = {"Buff A": ["Buff"], "Buff B": ["Buff"], "Cry": ["Warcry", "Buff", "Duration"]}
    monkeypatch.setattr(context, "skill_types_of", lambda ctx, name: kinds.get(name, ["Damage"]))
    monkeypatch.setattr(fr, "real_fight", lambda build: (10.0, "x"))
    rows = [{"index": i, "name": n, "speed": 1 / 1.2, "cooldown": 8.0, "castRate": 1 / 1.2}
            for i, n in enumerate(("Buff A", "Buff B", "Cry"), start=2)]
    assert models.press_action(rows[0]) == pytest.approx(1.2)

    def fight(boss, gap):
        monkeypatch.setattr(fr, "build_gap", lambda name: (gap, "x"))
        monkeypatch.setattr(fr, "boss_name", lambda build: boss)
        b = _B()
        b.ctx, b.stats = object(), {}
        return fr.press_fight(b, rows, 1, {2, 3, 4})
    assert fight("The Aberration", 8.5)["precast"] == {2, 3, 4}
    assert fight("The King in the Mists", 8.5)["precast"] == {2, 3}  # (absent: the cry is cast at the boss)
    got = fight("The King in the Mists", 2.0)  # (2 s holds one 1.2 s buff, not two)
    assert got["precast"] == {2} and got["first"]["Buff A"][0] == 0.0 and got["first"]["Buff B"][0] == pytest.approx(1.2)
    monkeypatch.setattr(fr, "GAP_BUDGET", False)
    assert fight("The King in the Mists", 2.0)["precast"] == {2, 3}  # (the switch: each the whole gap)


def test_the_main_lead_gives_way_to_the_other_plays(monkeypatch):
    class B(_B):
        def main_group(self):
            return {}
    monkeypatch.setattr(fr, "build_gap", lambda name: (2.0, "the King's 2 s"))
    b = B()
    assert fr.first_use_lead(b, 0.9, "x")[0] == pytest.approx(0.9)
    fr.gap_plays(b, "presses", [BUFF, GapPlay("press:Other", "press", 0.8)])
    assert fr.first_use_lead(b, 0.9, "x")[0] == pytest.approx(0.5)
    fr.gap_plays(b, "presses", [GapPlay("press:Whole", "press", 2.0)])
    lead, words = fr.first_use_lead(b, 0.9, "x")
    assert lead == 0.0 and "A51-9" in words


def test_a_cooldown_mains_gap_time_is_its_own_casts():
    # a 0.5 s throw with a 2 s fuse, 2 stored: started 2.5 s before, its casts take 1.0 s of the player's gap
    times = fr.use_times(4, 0.2, 5.0, 2, 0.5, 2.0)
    assert fr.main_gap_busy(times, 0.5, 2.0, 2.5) == pytest.approx(1.0)


def test_zone_leads_and_the_sigil_share(monkeypatch):
    from builder.search.models import CurseUse

    gems = {"Despair": {"castTime": 0.5}}
    zone = CurseUse("Despair", 1.0, "cast by hand every 7.4 s", True, 7.4, delay=1.0, zone="Cursed Ground")
    b = _B()
    assert fr.zone_leads(b, [zone], 3.0, gems, 2.0) == {"Despair": pytest.approx(1.5)}
    fr.gap_plays(b, "presses", [GapPlay("press:A", "cry", 1.0, 5.0), GapPlay("press:B", "cry", 0.8, 5.0)])
    leads = fr.zone_leads(b, [zone], 3.0, gems, 2.0)  # (0.2 s left: the part of its cast the gap holds)
    assert leads == {"Despair": pytest.approx(0.2)}
    got = fr.curse_fight([zone], 3.0, gems, gap=(2.0, "x"), zones=leads)[0]
    assert got.by_hand and got.share == pytest.approx(1.7 / 3.0)
    none = fr.curse_fight([zone], 3.0, gems, gap=(2.0, "x"), zones={"Despair": 0.0})[0]
    assert none.by_hand and none.share == pytest.approx(0.5)


def test_sigil_plays_one_a_stage():
    import test_ramp1_fight as t1

    from builder.search import conditions as C
    st = {"_sigil": (11.0, 1000.0, 500.0, 1.0, False, 0.0, "", (0.6, 500.0, 0.0))}
    plays = fr.sigil_plays(st, 3.0, 20.0)
    assert t1 and C.SIGIL_STAGES == 4
    assert [p.key for p in plays] == ["sigil:1", "sigil:2"]  # (the full pool pays 2 stages)
    assert plays[0].seconds == pytest.approx(1.6) and plays[1].seconds == pytest.approx(1.0)
    assert fr.sigil_plays(st, 3.0, 1.5) == [] and fr.sigil_plays({}, 3.0, 20.0) == []


def test_the_absent_boss_cry_gets_its_buff_only_row(monkeypatch):
    # Q3: the headline casts the cry at the boss; the walk-in cast for its buff alone is a row
    rows = [{"index": 4, "name": "Cry", "cooldown": 8.0, "castRate": 1 / 0.8, "duration": 4.0, "warcryEmpowers": 4}]
    plain = fr.warcry_parts(rows, 2.0, 2.0, {4})
    quiet = fr.warcry_parts(rows, 2.0, 2.0, {4}, no_power=True)
    assert quiet[0][2] == plain[0][2] == pytest.approx(1.0)  # (the buff: up from 0)
    assert plain[1][2] == pytest.approx(1.0) and quiet[1][2] == 0.0  # (its Empowers: none until the next cry)


def test_cry_walked_takes_one_cast_off_the_fight(monkeypatch):
    b = _B()
    monkeypatch.setattr(fr, "build_gap", lambda name: (8.5, "x"))
    monkeypatch.setattr(fr, "boss_name", lambda build: "The Aberration")
    monkeypatch.setattr(fr, "real_fight", lambda build: (10.0, "x"))
    assert fr.cry_walked(b, "Cry", 0.2) == (0.2, "")
    fr.gap_plays(b, "cries", [GapPlay("press:Cry", "cry", 0.8)])
    uses, words = fr.cry_walked(b, "Cry", 0.2)
    assert uses == pytest.approx(0.1) and "arrival gap" in words
    assert fr.cry_walked(b, "Cry", 0.05)[0] == 0.0


def test_the_gap_note(monkeypatch):
    b = _B()
    monkeypatch.setattr(fr, "build_gap", lambda name: (2.0, "the King's 2 s"))
    monkeypatch.setattr(fr, "boss_name", lambda build: "x")
    assert fr.gap_plan_note(b) == []
    fr.gap_plays(b, "x", [MAIN, BUFF, ZONE])
    note = fr.gap_plan_note(b)[0]
    assert note["value"] == "2.00 s of 2.00 s" and "main:first use: 0.60 of 0.80 s" in note["basis"]
    assert "Despair (0.70 s)" in note["play"]


def test_a_channelled_opener_against_a_player_paced_boss(monkeypatch):
    # A50-1 / A51-5: RAMP's reader covers MECH-B's retired Plasma opener on an unlimited gap too, and beside other plays
    class B(_B):
        ctx = type("Ctx", (), {"gems": {"Plasma Blast": {"skillTypes": ["Attack", "Channel"]}}})()

        def main_group(self):
            return {"index": 1, "gems": [{"name": "Plasma Blast", "support": False, "enabled": True}]}
    monkeypatch.setattr(fr, "build_gap", lambda name: (math.inf, "player-paced"))
    b = B()
    fr.gap_plays(b, "presses", [BUFF])
    assert fr.first_use_lead(b, 2.85, "x")[0] == pytest.approx(2.85)
    # the whole charge must fit beside what pays more: never part of it
    monkeypatch.setattr(fr, "build_gap", lambda name: (3.0, "3 s"))
    fr.gap_plays(b, "presses", [GapPlay("press:Cry", "cry", 0.8, 3.0)])
    assert fr.first_use_lead(b, 2.85, "x")[0] == 0.0


def test_a_zone_goes_before_the_mains_lead(monkeypatch):
    # POE2T4590's 2b75b: the main (33% of the damage) leads 1.52 s, Despair's zone (0.7 s cast + 1.5 s delay) is recast
    # in a 60 s fight: the zone pays more (its 2.2 s sooner on the boss for 0.7 s), the lead gets the 1.3 s left
    from builder.search.models import CurseUse

    b = _B()
    b.gap_main_share = 0.33
    fr.gap_plays(b, "main", [GapPlay("main:first use", "main", 1.52, fr.gap_main_share(b), divisible=True)])
    zone = CurseUse("Despair", 1.0, "cast by hand every 7.4 s", True, 7.4, delay=1.5, zone="Cursed Ground")
    leads = fr.zone_leads(b, [zone], 60.0, {"Despair": {"castTime": 0.7}}, 2.0)
    assert leads == {"Despair": pytest.approx(2.0)}  # (its 0.7 s cast, then 1.3 s of its delay before the start)
    assert fr.gap_plan(b, 2.0).given["main:first use"] == pytest.approx(1.3)
