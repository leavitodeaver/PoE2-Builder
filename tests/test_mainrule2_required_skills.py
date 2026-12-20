"""(MAINRULE2; THE USER 19 Dec 2026, the later ruling, card "One list, flag + variant (Recommended)"; memory
named-main-involvement's last section) No main-skill category: ONE list of required skills; the search maximizes total
boss DPS with no share requirement; the result shows each skill's share, FLAGS a required skill a skill the search added
out-damages, and offers the best variant the search saw where that skill carries the damage. Pure tests."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.request.schema import BuildRequest, Objective as Goal
from builder.search import advice, involvement, run
from builder.search.objective import Objective


def stand_in(required, full=True):
    o = object.__new__(Objective)
    o.base_full, o.extra = full, False
    o.points_slack = 0.0
    o.goal = Goal.BOSS
    o.involvement = {"main": required[0], "weights": {}, "main_gems": (), "mains": list(required)}
    o.floor_deltas = []
    o.multipliers = {}
    o.value = lambda s: s["v"]
    o.dps = lambda s: s["v"]
    o._deficits = lambda s: []
    o.involved_rows = lambda s: s["rows"]
    o.penalty = lambda s: o._weight(o.deficits(s))
    return o


def spark_build(v, spark):
    """Spark (required) deals `spark` of the boss DPS, Frost Bomb (the search added it) the rest."""
    return {"v": v, "rows": [{"name": "Spark", "dps": v * spark, "weight": 1.0, "why": "its own"},
                             {"name": "Frost Bomb", "dps": v * (1 - spark), "weight": 0.0,
                              "why": "deals its damage on its own"}]}


def deliver(o, stats, required):
    """The result's required-skills view of the delivered stats, the run's pool from `o`."""
    rows = stats["rows"]
    inv = {**involvement.report(rows, required), "skills": involvement.skill_table(rows, required)}
    final = {"dps": stats["v"], "deficits": [], "groups": [], "gear": {}}
    return run.required_skills_view(required, inv, advice.better(None, advice.task_field(o)), final)


def test_spark_required_frost_bomb_bigger_is_delivered_flagged_with_a_variant(monkeypatch):
    """THE USER's 9 Dec worry ("I just don't want to pick ... spark ... and the optimizer chooses frost bomb ... ignoring
    spark entirely"), answered with information: the build with the most DPS wins (Frost Bomb carrying), Spark is
    FLAGGED, and the variant where Spark carries is offered with its DPS."""
    monkeypatch.delenv(involvement.MAIN_RULE_SWITCH, raising=False)
    o = stand_in(["Spark"])
    spark_led, bomb_led = spark_build(6000.0, 0.7), spark_build(10000.0, 0.1)
    assert o.score(bomb_led) > o.score(spark_led)  # (no floor: the higher total boss DPS scores higher)
    assert o.involved_short(bomb_led) == 0.0
    view = deliver(o, bomb_led, ["Spark"])["view"]
    assert view["flagged"] == ["Spark"]
    rows = {r["skill"]: r for r in view["table"]["rows"]}
    assert rows["Spark"]["required"] and rows["Spark"]["flagged"] and rows["Spark"]["dps"] == 1000.0
    assert rows["Frost Bomb"]["required"] is False and rows["Frost Bomb"]["share"] == pytest.approx(0.9)
    v = view["variants"]["Spark"]
    assert v["found"] and v["dps"] == 6000.0 and v["change"] == pytest.approx(-0.4)
    assert v["involved"] == 4200.0 and v["bar_skill"] == "Frost Bomb"
    lines = deliver(o, bomb_led, ["Spark"])["lines"]
    assert lines and lines[0].startswith("Spark (required) is a minor part of this build's damage")
    assert "Variant where Spark carries the damage: 6,000 boss DPS (40% less" in lines[0]


def test_the_ab_switch_puts_the_older_floor_back(monkeypatch):
    o = stand_in(["Spark"])
    monkeypatch.setenv(involvement.MAIN_RULE_SWITCH, "outdamage")
    # (the objective's involved_short reads involved_rows from stats: a stand-in rows list suffices)
    o.involved_rows = lambda s: s["rows"]
    assert involvement.floor_short(spark_build(10000.0, 0.1)["rows"], ["Spark"]) > 0
    monkeypatch.setenv(involvement.MAIN_RULE_SWITCH, "half")
    assert involvement.half_rule() and involvement.floor_on()
    monkeypatch.setenv(involvement.MAIN_RULE_SWITCH, "")
    assert involvement.rule_mode() is None and not involvement.floor_on()


def test_leap_slam_alone_required_caps_nothing_and_flags_with_a_variant_only_if_one_exists(monkeypatch):
    """A required movement skill (Leap Slam): the build's damage isn't capped by it (no floor; the score is the total
    DPS); it is flagged as minor; with no reading where it carries, the result says no variant was found."""
    monkeypatch.delenv(involvement.MAIN_RULE_SWITCH, raising=False)
    o = stand_in(["Leap Slam"])
    big = {"v": 50000.0, "rows": [{"name": "Leap Slam", "dps": 50.0, "weight": 1.0, "why": "its own"},
                                  {"name": "Lightning Spear", "dps": 49950.0, "weight": 0.0, "why": "on its own"}]}
    small = {"v": 5000.0, "rows": [{"name": "Leap Slam", "dps": 50.0, "weight": 1.0, "why": "its own"},
                                   {"name": "Lightning Spear", "dps": 4950.0, "weight": 0.0, "why": "on its own"}]}
    assert o.score(big) > o.score(small) and o.involved_short(big) == 0.0
    out = deliver(o, big, ["Leap Slam"])
    assert out["view"]["flagged"] == ["Leap Slam"]
    assert out["view"]["variants"]["Leap Slam"]["found"] is False
    assert "No variant" in out["lines"][0]
    # one reading where Leap Slam does carry (nothing else damaging): then the variant is that one
    o.score({"v": 300.0, "rows": [{"name": "Leap Slam", "dps": 300.0, "weight": 1.0, "why": "its own"}]})
    assert deliver(o, big, ["Leap Slam"])["view"]["variants"]["Leap Slam"]["dps"] == 300.0


def test_a_required_skill_that_carries_is_not_flagged():
    rows = spark_build(1000.0, 0.8)["rows"]
    table = involvement.skill_table(rows, ["Spark"])
    assert table["flagged"] == [] and table["rows"][0]["skill"] == "Spark" and table["rows"][0]["carries"]
    assert run.required_skills_view(["Spark"], {**involvement.report(rows, ["Spark"]), "skills": table}, None,
                                    {"dps": 1000.0})["lines"] == []


def test_the_share_table_counts_what_a_required_skill_triggers_and_primes():
    """Each required skill's row counts its parts (own, triggered, primed) with the involvement weights; a skill the
    search added shows only the part no required skill is involved in; PoB's pooled DoT spreads over the added skills."""
    rows = [{"name": "Cast on Critical: Comet", "skill": "Comet", "dps": 600.0, "weight": 0.5,
             "why": "Cast on Critical fed by Spark's crits (half of them)"},
            {"name": "Spark", "dps": 300.0, "weight": 1.0, "why": "its own"},
            {"name": "Frost Bomb", "dps": 200.0, "weight": 0.0, "why": "on its own"},
            {"name": "Full DoT DPS", "dps": 100.0, "weight": 0.0, "why": "pooled"}]
    table = involvement.skill_table(rows, ["Spark"])
    by = {r["skill"]: r for r in table["rows"]}
    assert by["Spark"]["dps"] == 600.0 and {p["name"] for p in by["Spark"]["parts"]} == {"Spark", "Cast on Critical: Comet"}
    assert by["Comet"]["dps"] == pytest.approx(300.0 + 100.0 * 300.0 / 500.0)
    assert by["Frost Bomb"]["dps"] == pytest.approx(200.0 + 100.0 * 200.0 / 500.0)
    assert table["flagged"] == [] and "can sum past 100%" in table["note"]


def test_an_old_main_skill_request_loads_as_required():
    r = BuildRequest.model_validate({"main_skill": "Spark", "require": {"skills": ["Herald of Thunder"]},
                                     "skill_supports": [{"skill": "Spark", "supports": ["Arcane Tempo"]}]})
    assert r.main_skill is None and r.require.skills == ["Spark", "Herald of Thunder"]
    assert involvement.required_of(r) == ["Spark", "Herald of Thunder"]


def test_the_search_screens_every_skill_and_only_continue_starts_from_a_central_skill():
    from builder.search.skeletons import central_of

    r = BuildRequest.model_validate({"main_skill": "Spark"})
    assert central_of(r) is None and not r.main_skill  # (the screen runs: Spark is a candidate, not forced central)
    c = BuildRequest.model_validate({"seed_code": "x", "origin": {"kind": "continue", "central_skill": "Spark"}})
    assert central_of(c) == "Spark" and c.require.skills == []


def test_every_required_skills_group_counts_in_full_dps():
    from builder.search.assumptions import named_main_groups

    build = SimpleNamespace(ctx=SimpleNamespace(request=BuildRequest.model_validate({"require": {"skills": ["Spark"]}})),
                            main_group=lambda: {"index": 1})
    skills = [{"name": "Frost Bomb", "group": 1}, {"name": "Spark", "group": 2}]
    assert named_main_groups(build, skills) == [2]  # (the search chose Frost Bomb as the centre; Spark still counts)


def test_one_skills_entries_are_one_row_and_set_the_bar_together():
    """(POE2T35267, THE USER's build: Herald of Chayula's PoB entry 1,940 and the model's 'Herald Of Chayula Gem
    (computed outside PoB)' 965 showed as two skills) One skill: one row, one bar."""
    rows = [{"name": "Cyclone", "dps": 2500.0, "weight": 1.0, "why": "the main skill's own damage"},
            {"name": "Herald of Chayula", "dps": 1940.0, "weight": 0.0, "why": "on its own"},
            {"name": "Herald Of Chayula Gem (computed outside PoB)", "dps": 965.0, "weight": 0.0, "why": "on its own"}]
    table = involvement.skill_table(rows, ["Cyclone"])
    by = {r["skill"]: r for r in table["rows"]}
    assert set(by) == {"Cyclone", "Herald of Chayula"} and by["Herald of Chayula"]["dps"] == 2905.0
    assert len(by["Herald of Chayula"]["parts"]) == 2
    assert table["bar"] == 2905.0 and table["flagged"] == ["Cyclone"]
    assert by["Cyclone"]["parts"][0]["why"] == "its own damage"  # (no "main skill" wording in the table)


def test_a_utility_skill_flag_says_it_deals_nothing_itself():
    rows = [{"name": "Gladiator's Prowess", "dps": 0.0, "weight": 1.0, "why": ""},
            {"name": "Cyclone", "dps": 900.0, "weight": 0.0, "why": "on its own"}]
    table = involvement.skill_table(rows, ["Gladiator's Prowess"])
    row = next(r for r in table["rows"] if r["skill"] == "Gladiator's Prowess") if any(
        r["skill"] == "Gladiator's Prowess" for r in table["rows"]) else {"skill": "Gladiator's Prowess", "dps": 0.0,
                                                                           "share": 0.0}
    assert table["flagged"] == ["Gladiator's Prowess"]
    assert "deals no damage in this build" in involvement.flag_text(row, table)  # (MAINRULE3: the Q2 wording)
