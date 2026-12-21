"""(MAINRULE1) THE USER's 19 Dec 2026 named-main rule (memory named-main-involvement, its 19 Dec section), replacing the
9 Dec "over half": "I think hard-coding 50% of damage as a requirement is a mistake"; the card answer "Out-damage unnamed
skills": no fixed %, several mains may be named, and each one (with what it triggers or primes) must deal more than any
skill the request didn't name. Pure tests: the schema's main_skills, involvement.verdict / floor_short / check_row /
combine, the objective's floor over several mains, and the POE2_SEARCH_MAIN_RULE=half switch.

(MAINRULE2; THE USER 19 Dec, the later ruling: no main-skill category, one list of required skills, flag + variant) The
verdict tests below stand: the same verdict (the required skills as the "mains") now decides a required skill's FLAG
(a skill the search added out-damages it) and its variant ("carries"), and is the floor only under
POE2_SEARCH_MAIN_RULE=outdamage (A/B). The request tests are rewritten: main_skill / main_skills fold into require.skills."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.request.schema import BuildRequest
from builder.search import advice, complements, involvement


def sk(name, group, **kw):
    return {"name": name, "group": group, "spell": kw.get("spell", False), "attack": kw.get("attack", False),
            "melee": kw.get("melee", False), "triggered": kw.get("triggered", False), "energy": kw.get("energy", False),
            "summon": kw.get("summon"), "by_totem": kw.get("by_totem", False)}


def row(name, dps, weights, skill=None):
    return {"name": name, "dps": dps, "weights": weights, "weight": min(1.0, sum(weights.values())), "why": "",
            "skill": skill or name}


# --- the rule --------------------------------------------------------------------------------------------------------

def test_three_named_mains_none_over_half_each_above_every_unnamed_skill_pass():
    """THE USER's own build's shape: Archon tornadoes, Sandblast and Cyclone each well under half, every one above the
    biggest unnamed source."""
    mains = ["Tornado", "Sandblast", "Cyclone"]
    rows = [row("Tornado", 4000.0, {"Tornado": 1.0, "Sandblast": 0.0, "Cyclone": 0.0}),
            row("Sandblast", 3500.0, {"Tornado": 0.0, "Sandblast": 1.0, "Cyclone": 0.0}),
            row("Cyclone", 3000.0, {"Tornado": 0.0, "Sandblast": 0.0, "Cyclone": 1.0}),
            row("Shockwave", 1500.0, {m: 0.0 for m in mains}),
            row("Herald of Ash", 1000.0, {m: 0.0 for m in mains})]
    v = involvement.verdict(rows, mains)
    assert all(m["share"] < 0.5 for m in v["mains"])  # (none could claim half: 4,000 of 13,000 the biggest)
    assert v["ok"] is True and v["bar_skill"] == "Shockwave" and v["bar"] == 1500.0
    assert v["headroom"] == pytest.approx((3000 - 1500) / 13000, abs=1e-6)
    assert involvement.floor_short(rows, mains) == 0.0
    out = involvement.check_row(mains, involvement.report(rows, mains))
    assert out["ok"] is True and out["requested"] == "each of Tornado, Sandblast, Cyclone deals more than any skill not named"
    assert "Tornado 4,000 (31%)" in out["delivered"] and "Shockwave 1,500" in out["delivered"]
    # under the 9 Dec rule each alone was under half; the joint share (10,500 / 13,000) is what =half reads
    assert v["share"] == pytest.approx(10500 / 13000, abs=1e-4)


def test_the_users_spark_example_still_fails():
    """THE USER 9 Dec: 'I just don't want to pick spark as the main skill, and the optimizer chooses frost bomb and comet
    ... ignoring spark entirely'. Spark used a little, Frost Bomb feeding Cast on Critical's Comet: FAIL."""
    skills = [sk("Spark", 1, spell=True), sk("Frost Bomb", 3, spell=True), sk("Cast on Critical", 2, energy=True),
              sk("Comet", 2, spell=True, triggered=True)]
    own = {"Spark": 100.0, "Frost Bomb": 900.0, "Comet": 2000.0}
    w = involvement.classify("Spark", skills, own_dps=own)
    assert w["Comet"][0] == pytest.approx(0.1)  # (Spark's part of the crits that feed it, by their own DPS)
    rows = [{"name": n, "dps": d, "weight": w[n][0], "why": w[n][1]} for n, d in own.items()]
    v = involvement.verdict(rows, ["Spark"])
    assert v["mains"][0]["involved"] == pytest.approx(100 + 200)
    assert v["bar_skill"] == "Comet" and v["bar"] == pytest.approx(1800.0) and v["ok"] is False
    assert involvement.floor_short(rows, ["Spark"]) == pytest.approx((1800 - 300) / 1800 + 1e-3)
    # Spark not used at all: involved 0, still a FAIL
    rows0 = [{"name": "Frost Bomb", "dps": 900.0, "weight": 0.0, "why": ""},
             {"name": "Comet", "dps": 2000.0, "weight": 0.0, "why": ""}]
    assert involvement.verdict(rows0, ["Spark"])["ok"] is False
    assert involvement.floor_short(rows0, ["Spark"]) == pytest.approx(1.0 + 1e-3)


def test_a_main_that_only_primes_a_payoff_counts_the_primed_damage(monkeypatch):
    """Leap Slam named, dealing little itself; Boneshatter (not named) reads the Heavy Stun Leap Slam builds: its damage
    is Leap Slam's, so the bar is the next unnamed skill and Leap Slam passes."""
    ids = {"LeapSlam": frozenset({"active_skill_hit_damage_stun_multiplier_+%_final"}),
           "Boneshatter": frozenset({"crushing_blow_vs_primed"})}
    monkeypatch.setattr(complements, "effect_stat_ids", lambda eid: ids.get(eid, frozenset()))
    gems = {"Leap Slam": {"name": "Leap Slam", "grantedEffectId": "LeapSlam", "skillTypes": ["Attack", "Melee", "Slam"]},
            "Boneshatter": {"name": "Boneshatter", "grantedEffectId": "Boneshatter", "skillTypes": ["Attack", "Melee"]}}
    skills = [sk("Leap Slam", 1, attack=True, melee=True), sk("Boneshatter", 2, attack=True, melee=True),
              sk("Spark", 3, spell=True)]
    w = involvement.classify("Leap Slam", skills, {1: ["Leap Slam"], 2: ["Boneshatter"], 3: ["Spark"]}, gems)
    assert w["Boneshatter"][0] == 1.0
    dps = {"Leap Slam": 200.0, "Boneshatter": 5000.0, "Spark": 1000.0}
    rows = [{"name": n, "dps": d, "weight": w[n][0], "why": w[n][1]} for n, d in dps.items()]
    v = involvement.verdict(rows, ["Leap Slam"])
    assert v["mains"][0]["involved"] == 5200.0 and v["bar_skill"] == "Spark" and v["ok"] is True


def test_a_tie_with_an_unnamed_skill_fails():
    rows = [{"name": "Spark", "dps": 1000.0, "weight": 1.0, "why": ""},
            {"name": "Comet", "dps": 1000.0, "weight": 0.0, "why": ""}]
    v = involvement.verdict(rows, "Spark")
    assert v["ok"] is False and v["headroom"] == 0.0
    assert involvement.floor_short(rows, "Spark") == pytest.approx(1e-3)  # (a tie: the margin alone)
    assert involvement.check_row("Spark", involvement.report(rows, "Spark"))["ok"] is False
    rows[0]["dps"] = 1000.5
    assert involvement.verdict(rows, "Spark")["ok"] is True and involvement.floor_short(rows, "Spark") == 0.0


def test_one_named_main_must_be_the_single_biggest_source():
    rows = [{"name": "Spark", "dps": 400.0, "weight": 1.0, "why": ""},
            {"name": "Comet", "dps": 300.0, "weight": 0.0, "why": ""},
            {"name": "Frost Bomb", "dps": 300.0, "weight": 0.0, "why": ""}]
    v = involvement.verdict(rows, ["Spark"])
    assert v["ok"] is True and v["mains"][0]["share"] == 0.4  # (40%: under half, yet the single biggest: PASS)


def test_a_named_main_with_no_damage_fails_even_when_the_other_named_ones_deal_it_all():
    """The purpose stays: the search may not ignore a skill you named (a bar of 0 still needs damage over it)."""
    mains = ["Spark", "Comet"]
    rows = [row("Comet", 1000.0, {"Spark": 0.0, "Comet": 1.0})]
    v = involvement.verdict(rows, mains)
    assert v["bar"] == 0.0 and v["bar_skill"] is None and v["ok"] is False
    assert involvement.floor_short(rows, mains) == pytest.approx(1.0 + 1e-3)
    assert "no skill outside the named ones" in involvement.check_row(mains, involvement.report(rows, mains))["delivered"]


def test_the_bar_counts_only_the_part_no_named_main_is_involved_in():
    """Comet in a Cast on Critical fed 60% by Spark (named) and 40% by Frost Bomb: only Comet's 40% can set the bar.
    An ailment entry is its source skill's (Ignite (Fireball) is Fireball's); an added source is its own skill's."""
    rows = [{"name": "Spark", "dps": 500.0, "weight": 1.0, "why": ""},
            {"name": "Comet", "dps": 2000.0, "weight": 0.6, "why": ""},
            {"name": "Fireball", "dps": 500.0, "weight": 0.0, "why": ""},
            {"name": "Ignite (Fireball)", "dps": 400.0, "weight": 0.0, "why": ""},
            {"name": "Living Lightning (computed outside PoB)", "dps": 100.0, "weight": 0.0, "why": ""}]
    v = involvement.verdict(rows, ["Spark"])
    assert v["mains"][0]["involved"] == pytest.approx(500 + 1200)
    assert v["bar_skill"] == "Fireball" and v["bar"] == pytest.approx(900.0)  # (its hit 500 + its Ignite 400 > Comet's 800)
    assert v["ok"] is True


def test_pobs_combined_entries_spread_over_the_unnamed_skills():
    rows = [{"name": "Spark", "dps": 600.0, "weight": 1.0, "why": "", "skill": "Spark", "pob": True},
            {"name": "Comet", "dps": 400.0, "weight": 0.0, "why": "", "skill": "Comet", "pob": True},
            {"name": "Full DoT DPS", "dps": 500.0, "weight": 0.6, "why": "", "skill": None, "pob": True}]
    v = involvement.verdict(rows, ["Spark"])
    # the DoT pool's uninvolved 200 goes to Comet, the only unnamed skill: 600; Spark's 600 + 300 > 600
    assert v["bar"] == pytest.approx(600.0) and v["mains"][0]["involved"] == pytest.approx(900.0) and v["ok"] is True


def test_combine_joins_the_mains_rows_and_reweighs_the_pool():
    a = [{"name": "Spark", "dps": 600.0, "weight": 1.0, "why": "own", "skill": "Spark", "pob": True},
         {"name": "Comet", "dps": 400.0, "weight": 0.5, "why": "crits", "skill": "Comet", "pob": True},
         {"name": "Arc", "dps": 1000.0, "weight": 0.0, "why": "", "skill": "Arc", "pob": True},
         {"name": "Full DoT DPS", "dps": 200.0, "weight": 0.4, "why": "", "skill": None, "pob": True}]
    b = [dict(r, weight=w) for r, w in zip(a, (0.0, 0.5, 1.0, 0.5))]
    rows = involvement.combine({"Spark": a, "Arc": b})
    assert [r["weights"] for r in rows[:3]] == [{"Spark": 1.0, "Arc": 0.0}, {"Spark": 0.5, "Arc": 0.5},
                                                {"Spark": 0.0, "Arc": 1.0}]
    assert rows[1]["weight"] == 1.0  # (the feeder halves are disjoint: jointly the whole Comet)
    assert rows[3]["weight"] == pytest.approx(1.0)  # (the pool: the joint share of the named entries)
    v = involvement.verdict(rows, ["Spark", "Arc"])
    assert v["bar_skill"] is None and v["ok"] is True
    rep = involvement.report(rows, ["Spark", "Arc"])
    assert rep["rule"]["ok"] is True and next(s for s in rep["sources"] if s["name"] == "Comet")["by_main"] == {
        "Spark": 0.5, "Arc": 0.5}


def test_the_half_switch_restores_the_9_dec_rule(monkeypatch):
    rows = [{"name": "Spark", "dps": 400.0, "weight": 1.0, "why": ""},
            {"name": "Comet", "dps": 300.0, "weight": 0.0, "why": ""},
            {"name": "Frost Bomb", "dps": 300.0, "weight": 0.0, "why": ""}]
    assert involvement.verdict(rows, "Spark")["ok"] is True  # (the bar rule: the single biggest)
    monkeypatch.setenv(involvement.MAIN_RULE_SWITCH, "half")
    v = involvement.verdict(rows, "Spark")
    assert v["rule"] == "half" and v["ok"] is False and v["headroom"] == pytest.approx(-0.1)
    assert involvement.floor_short(rows, "Spark") == pytest.approx(involvement.deficit(0.4))
    out = involvement.check_row("Spark", involvement.report(rows, "Spark"))
    assert out["requested"] == "> 50% from Spark" and out["delivered"] == "40.0%" and out["ok"] is False


# --- the objective's floor --------------------------------------------------------------------------------------------

def test_the_objective_floor_reads_every_named_main(monkeypatch):
    """(MAINRULE2 rewrite) No floor by default; POE2_SEARCH_MAIN_RULE=outdamage restores MAINRULE1's over the list."""
    from builder.search.objective import Objective

    obj = Objective.__new__(Objective)
    obj.base_full, obj.extra = True, False
    obj.entry_scales, obj.press_scales, obj.on_death = {}, {}, set()
    obj.added_parts, obj.added_dps = {}, 0.0
    per = {"Spark": {"main": "Spark", "weights": {"Spark": (1.0, "")}, "main_gems": ["Spark"]},
           "Arc": {"main": "Arc", "weights": {"Arc": (1.0, "")}, "main_gems": ["Arc"]}}
    obj.involvement = {**per["Spark"], "mains": ["Spark", "Arc"], "per": per}
    stats = {"FullDPS": 1.0, "SkillDPS": [{"name": "Spark", "dps": 500.0}, {"name": "Arc", "dps": 300.0},
                                          {"name": "Comet", "dps": 400.0}]}
    assert obj.named_mains() == ["Spark", "Arc"]
    monkeypatch.delenv(involvement.MAIN_RULE_SWITCH, raising=False)
    assert obj.involved_short(stats) == 0.0  # (THE USER 19 Dec: no share requirement of any kind)
    monkeypatch.setenv(involvement.MAIN_RULE_SWITCH, "outdamage")
    # Arc's 300 under Comet's 400: short (400 - 300) / 400; Spark's 500 over it
    assert obj.involved_short(stats) == pytest.approx(0.25 + 1e-3)
    stats["SkillDPS"][2]["dps"] = 250.0
    assert obj.involved_short(stats) == 0.0
    # an involvement written the old way (one main, no "mains") still reads
    obj.involvement = per["Spark"]
    assert obj.named_mains() == ["Spark"] and obj.involved_short(stats) == 0.0


def test_the_verdict_flags_and_carries_per_skill():
    """(MAINRULE2 rewrite of test_advice_reads_the_delivered_rule: advice.delivered_meets_rule is retired) Each required
    skill: flagged when a skill the search added out-damages it, carrying when it out-damages every one of them."""
    rows = [{"name": "Spark", "dps": 500.0, "weight": 1.0, "weights": {"Spark": 1.0, "Arc": 0.0}, "why": ""},
            {"name": "Arc", "dps": 300.0, "weight": 1.0, "weights": {"Spark": 0.0, "Arc": 1.0}, "why": ""},
            {"name": "Comet", "dps": 400.0, "weight": 0.0, "weights": {"Spark": 0.0, "Arc": 0.0}, "why": ""}]
    v = involvement.verdict(rows, ["Spark", "Arc"])
    by = {m["name"]: m for m in v["mains"]}
    assert by["Spark"]["carries"] and not by["Spark"]["flagged"]
    assert by["Arc"]["flagged"] and not by["Arc"]["carries"]
    assert v["rule"] == "flag" and v["others"] == {"Comet": 400.0}


# --- the request ------------------------------------------------------------------------------------------------------

def test_an_old_single_main_request_still_loads():
    """(MAINRULE2 rewrite) An old main_skill folds into require.skills; both legacy fields come back empty."""
    r = BuildRequest.model_validate({"main_skill": "Spark"})
    assert r.main_skill is None and r.main_skills == [] and r.require.skills == ["Spark"]
    again = BuildRequest.model_validate(r.model_dump(mode="json"))
    assert again.require.skills == ["Spark"] and again.main_skill is None
    none = BuildRequest.model_validate({})
    assert none.main_skill is None and none.main_skills == [] and none.require.skills == []


def test_several_mains_one_source_of_truth_and_kept_as_required():
    """(MAINRULE2 rewrite) MAINRULE1's main_skills fold in too, first and in order; the required list's rules apply."""
    r = BuildRequest.model_validate({"main_skills": ["Sandblast", "Cyclone", " ", "Sandblast"],
                                     "require": {"skills": ["Herald of Ash", "Cyclone"]}})
    assert r.main_skills == [] and r.main_skill is None
    assert r.require.skills == ["Sandblast", "Cyclone", "Herald of Ash"]
    r = BuildRequest.model_validate({"main_skill": "Cyclone", "main_skills": ["Sandblast", "Cyclone"]})
    assert r.require.skills == ["Cyclone", "Sandblast"]
    again = BuildRequest.model_validate(r.model_dump(mode="json"))  # (a round trip changes nothing)
    assert again.require.skills == r.require.skills
    with pytest.raises(ValueError, match="Cyclone is both required and forbidden"):
        BuildRequest.model_validate({"main_skills": ["Sandblast", "Cyclone"], "forbid": {"skills": ["Cyclone"]}})
    ok = BuildRequest.model_validate({"main_skills": ["Sandblast", "Cyclone"],
                                      "skill_supports": [{"skill": "Cyclone", "supports": ["Rage"]}],
                                      "owned_gems": ["Cyclone"]})
    assert ok.skill_supports[0].skill == "Cyclone"


def test_named_main_groups_puts_the_other_mains_in_full_dps():
    from builder.search.assumptions import named_main_groups, named_mains

    req = SimpleNamespace(main_skills=["Sandblast", "Cyclone"], main_skill="Sandblast")
    build = SimpleNamespace(ctx=SimpleNamespace(request=req), main_group=lambda: {"index": 1})
    skills = [{"name": "Sandblast", "group": 1}, {"name": "Cyclone", "group": 3}, {"name": "Shockwave", "group": 4},
              {"name": "Cyclone", "group": 5, "disabled": True}]
    assert named_main_groups(build, skills) == [3]
    assert named_mains(SimpleNamespace(main_skill="Spark")) == ["Spark"]  # (an old request object)
    build.ctx.request = SimpleNamespace(main_skills=["Sandblast"], main_skill="Sandblast")
    assert named_main_groups(build, skills) == []  # (its one required skill sits in the main group)
    # (MAINRULE2) ONE required skill outside the central skill's group counts too (the search chose another centre)
    build.ctx.request = SimpleNamespace(require=SimpleNamespace(skills=["Cyclone"]))
    assert named_main_groups(build, skills) == [3]
