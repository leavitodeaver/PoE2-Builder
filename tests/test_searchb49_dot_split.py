"""SEARCHB49 (AUDIT110 A67-563, A67-564): PoB's one unnamed row for all damage over time goes to the skills that deal it, so a required
skill with no hit of its own (Contagion) isn't failed for dealing nothing. Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import dot_split, involvement, objective, required_use, trial_pick
from builder.search.models import SIDE_DOT
from tests.test_searchb48_required_use import GEMS, group, presses

POOL = dot_split.POOL


def build_of(mains, entries, dots, groups=None, fail=False, **more):
    """A stand-in build: PoB's Full DPS `entries` {name: dps}, each Full DPS skill's own TotalDot (`dots`)."""
    o = objective.Objective.__new__(objective.Objective)
    o.__dict__.update({"base_full": True, "extra": False, "added_dps": 0.0, "added_parts": {}, "entry_scales": {}, "press_scales": {}, "on_death": set(), "life_factor": 1.0,
                       "uptime_factor": 1.0, "whole_scales": {}, "cull_scale": 1.0,
                       "involvement": {"main": mains[0], "mains": mains, "per": {m: {"weights": {}, "main_gems": []} for m in mains}}, **more})
    names = list(dict.fromkeys([*mains, *dots]))
    asked = []

    def call(method, indices, actives):
        assert method == "useRates"
        asked.append(list(zip(indices, actives)))
        if fail:
            raise RuntimeError("PoB error")
        return {"rates": [{"name": names[i - 1], **({"totalDot": dots[names[i - 1]]} if dots.get(names[i - 1]) else {})} for i in indices]}

    rows = [{**group(i, n), "skills": [{"name": n}]} for i, n in enumerate(names, 1)] if groups is None else groups
    return SimpleNamespace(objective=o, stats={"FullDPS": sum(entries.values()), "SkillDPS": [{"name": k, "dps": v, "count": 1} for k, v in entries.items()]},
                           groups=lambda: rows, call=call, trigger_rates={}, item_presses=None, asked=asked)


def judge(build, mains):
    found = required_use.evidence(build)
    return found["damage"], required_use.no_damage(mains, found)


def test_a_skill_with_no_hit_gets_its_own_damage_over_time():
    b = build_of(["Essence Drain", "Contagion"], {"Essence Drain": 120.0, POOL: 9000.0}, {"Essence Drain": 6000.0, "Contagion": 3000.0})
    damage, failed = judge(b, ["Essence Drain", "Contagion"])
    assert damage == pytest.approx({"Essence Drain": 6120.0, "Contagion": 3000.0}) and failed == {}
    assert sum(r["dps"] for r in b.objective.involved_rows(b.stats)) == pytest.approx(9120.0)
    own = involvement.own_split(b.objective.involved_rows(b.stats), ["Essence Drain", "Contagion"])
    assert own == pytest.approx({"Essence Drain": 6120.0, "Contagion": 3000.0})


def test_beside_an_unrequired_hit():
    b = build_of(["Contagion"], {"Fireball": 800.0, POOL: 9000.0}, {"Contagion": 9000.0, "Fireball": 0.0})
    damage, failed = judge(b, ["Contagion"])
    assert damage == pytest.approx({"Contagion": 9000.0}) and failed == {}
    # and a required skill that really deals nothing still fails
    b = build_of(["Tornado"], {"Fireball": 800.0, POOL: 9000.0}, {"Contagion": 9000.0, "Tornado": 0.0})
    assert judge(b, ["Tornado"]) == ({"Tornado": 0.0}, {"Tornado": "its sources add up to 0"})


def test_a_row_nobody_owns_judges_nobody():
    for more in ({"fail": True}, {"groups": []}):
        b = build_of(["Tornado"], {"Fireball": 800.0, POOL: 9000.0}, {"Contagion": 9000.0}, **more)
        assert judge(b, ["Tornado"])[1] == {} and b.objective.dot_split["unread"] == 9000.0
    b = build_of(["Tornado"], {"Fireball": 800.0, POOL: 9000.0}, {"Contagion": 4000.0})  # (5,000 of it with no owner)
    assert judge(b, ["Tornado"])[1] == {}
    rows = {r["name"]: r["dps"] for r in b.objective.involved_rows(b.stats)}
    assert rows == {"Fireball": 800.0, f"{POOL} (Contagion)": 4000.0, POOL: 5000.0}


def test_no_such_row_asks_pob_nothing():
    b = build_of(["Tornado"], {"Fireball": 800.0}, {})
    assert judge(b, ["Tornado"])[1] == {"Tornado": "its sources add up to 0"} and b.asked == []


def test_the_parts_never_exceed_the_row_and_hold_only_for_their_state():
    b = build_of(["Contagion"], {"Fireball": 800.0, POOL: 900.0}, {"Contagion": 1200.0, "Fireball": 600.0})
    assert dot_split.read(b)["parts"] == pytest.approx({"Contagion": 600.0, "Fireball": 300.0})
    moved = {**b.stats, "SkillDPS": [{"name": POOL, "dps": 1500.0, "count": 1}]}
    row, = b.objective.involved_rows(moved)
    assert row["name"] == POOL and row["dps"] == 1500.0


def test_presses_cut_each_skills_own_part():
    """(the cuts Objective.dps makes on the whole row: a pressed side skill's, and the main's own)"""
    b = build_of(["Contagion", "Essence Drain"], {POOL: 1000.0}, {"Contagion": 400.0, "Essence Drain": 600.0},
                 press_scales={SIDE_DOT + "Contagion": -300.0, "Essence Drain": 0.5}, main_entry="Essence Drain", main_dot_reach=None)
    b.stats["TotalDot"] = 600.0
    dot_split.read(b)
    rows = {r["skill"]: r["dps"] for r in b.objective.involved_rows(b.stats)}
    assert rows == pytest.approx({"Contagion": 100.0, "Essence Drain": 300.0})
    b.objective.press_scales = {}
    assert sum(r["dps"] for r in b.objective.involved_rows(b.stats)) == pytest.approx(b.objective.dps(b.stats))
    b.objective.press_scales = {SIDE_DOT + "Contagion": -300.0}
    assert sum(r["dps"] for r in b.objective.involved_rows(b.stats)) == pytest.approx(b.objective.dps(b.stats))


def test_a_minions_damage_over_time_counts_for_its_skill():
    b = build_of(["Raise Zombie"], {"Fireball": 800.0, POOL: 50.0}, {})
    b.call = lambda *a, **k: {"rates": [{"name": "Raise Zombie", "minionDot": 50.0}]}
    assert judge(b, ["Raise Zombie"]) == ({"Raise Zombie": 50.0}, {})


# A67-564 ----------------------------------------------------------------------------------------------------------------


def test_a_trigger_nobody_can_read_is_said():
    final = {"skeleton": {"main_skill": "Ice Shot"}, "assumptions": [], "press_choices": {}}
    belt = group(6, "Cast on Charm Use", "Essence Drain", item=True, full=False)
    found = {"groups": [group(1, "Ice Shot", main=True), belt], "triggers": {}, "own": {}, "kept": {}}
    got = trial_pick.reading(["Ice Shot", "Essence Drain"], final, GEMS, presses, set(), found)
    assert got["unused"] == {} and got["unread"] == {"Essence Drain": "how often Cast on Charm Use triggers it isn't read"}
    # in Full DPS its damage judges it, and a rate that was read needs no words
    for more in ({"groups": [found["groups"][0], {**belt, "fullDPS": True}]}, {"triggers": {"Essence Drain": 0.03}}):
        assert "unread" not in trial_pick.reading(["Ice Shot", "Essence Drain"], final, GEMS, presses, set(), {**found, **more})
