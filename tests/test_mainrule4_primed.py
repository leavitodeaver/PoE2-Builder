"""(MAINRULE4) The share table's primed ailment uptime (row 1), an added source under the skill that deals it (row 2) and
a published prime (row 3's hook): involvement.flammability_prime / primed_uptimes / primed_weight / entry_rows,
conditions.flammability_live_parts. No PoB."""
from types import SimpleNamespace

import pytest

from builder.search import conditions, involvement

TTR, ARCHON, WILL, CYCLONE, PROWESS = ("Tear Through Reality", "Archon of Chayula", "Chayula's Will", "Cyclone",
                                       "Gladiator's Prowess")


def _objective():
    return SimpleNamespace(full=True, entry_scales={}, press_scales={}, on_death=set())


def _stats():
    return {"FullDPS": 200.0, "SkillDPS": [
        {"name": "Best Ignite DPS", "source": TTR, "dps": 100.0, "count": 1},
        {"name": TTR, "source": TTR, "dps": 20.0, "count": 1},
        {"name": WILL, "source": WILL, "dps": 50.0, "count": 1},
        {"name": CYCLONE, "source": CYCLONE, "dps": 30.0, "count": 1}]}


WEIGHTS = {
    TTR: {TTR: (1.0, "the main skill's own damage"), WILL: (0.0, "deals its damage on its own"),
          CYCLONE: (0.0, "deals its damage on its own")},
    ARCHON: {ARCHON: (1.0, "the main skill's own damage"), WILL: (1.0, "in Archon of Chayula's own group"),
             TTR: (0.0, "deals its damage on its own"), CYCLONE: (0.0, "deals its damage on its own")},
    CYCLONE: {CYCLONE: (1.0, "the main skill's own damage"), TTR: (0.0, "x"), WILL: (0.0, "x")},
}


def _prime(lift=3.49):
    return involvement.flammability_prime((lift, "Flammability stacks ..."), {TTR: 0.15, WILL: 0.80, CYCLONE: 0.05},
                                          TTR)


def _rows(required, primed, added=None, owners=None):
    per = {m: involvement.entry_rows(_objective(), _stats(), added or {}, m, WEIGHTS[m], (), owners=owners,
                                     primed=primed) for m in required}
    return involvement.combine(per)


def test_flammability_prime_excess_and_parts():
    p = _prime()
    assert p["entry"] == "Best Ignite DPS" and p["source"] == TTR
    assert p["excess"] == pytest.approx(1 - 1 / 3.49)
    assert sum(p["parts"].values()) == pytest.approx(1.0)
    assert involvement.flammability_prime((1.0, "x"), {TTR: 1.0}, TTR) is None  # (no lift)
    assert involvement.flammability_prime((3.0, ""), {TTR: 1.0}, TTR) is None  # (no reading)
    assert involvement.flammability_prime((3.0, "x"), {}, TTR) is None  # (no split)


def test_the_tornadoes_get_their_part_of_the_ignite():
    required = [TTR, ARCHON, CYCLONE]
    rows = _rows(required, [_prime()])
    table = involvement.skill_table(rows, required)
    got = {r["skill"]: r["dps"] for r in table["rows"]}
    excess = 1 - 1 / 3.49
    assert got[ARCHON] == pytest.approx(50 + 100 * excess * 0.80, abs=0.1)
    assert got[TTR] == pytest.approx(120, abs=0.1)  # (the payoff's own skill keeps its whole Ignite)
    assert got[CYCLONE] == pytest.approx(30 + 100 * excess * 0.05, abs=0.1)
    ignite = next(r for r in rows if r["name"].startswith("Best Ignite"))
    assert "primes" in ignite["whys"][ARCHON] and "LABELLED" in ignite["whys"][ARCHON]
    assert table["total"] == pytest.approx(200.0)  # (the rows' total is still the boss DPS: no row added)


def test_without_a_prime_as_before():
    required = [TTR, ARCHON]
    table = involvement.skill_table(_rows(required, []), required)
    got = {r["skill"]: r["dps"] for r in table["rows"]}
    assert got[ARCHON] == pytest.approx(50.0)


def test_prime_on_another_source_doesnt_apply():
    p = {**_prime(), "source": "Sandblast"}
    table = involvement.skill_table(_rows([TTR, ARCHON], [p]), [TTR, ARCHON])
    assert {r["skill"]: r["dps"] for r in table["rows"]}[ARCHON] == pytest.approx(50.0)


def test_event_triggers_count_under_their_groups_skill():
    required = [TTR, CYCLONE]
    added = {"Event Triggers": 40.0}
    owners = {"Event Triggers": {CYCLONE: 40.0}}
    table = involvement.skill_table(_rows(required, [], added, owners), required)
    names = [r["skill"] for r in table["rows"]]
    assert "Event Triggers" not in names
    assert {r["skill"]: r["dps"] for r in table["rows"]}[CYCLONE] == pytest.approx(70.0)
    assert table["bar_skill"] == WILL  # (the bar is a real skill the search added, not "Event Triggers")


def test_event_triggers_from_an_added_skill_show_under_it():
    added = {"Event Triggers": 40.0}
    owners = {"Event Triggers": {CYCLONE: 40.0}}
    table = involvement.skill_table(_rows([TTR], [], added, owners), [TTR])
    got = {r["skill"]: r["dps"] for r in table["rows"]}
    assert got[CYCLONE] == pytest.approx(70.0) and "Event Triggers" not in got


def test_added_prime_credits_the_stance_maker():
    objective = SimpleNamespace(involvement={"main": PROWESS, "primed": []})
    prime = {"entry": CYCLONE, "source": CYCLONE, "excess": 1 - 1 / 2.13, "parts": {PROWESS: 2.0},
             "what": "Blood / Sand Stance", "how": "x2.13 of its channel"}
    assert involvement.add_prime(objective, prime, "mechr48:13")
    assert involvement.add_prime(objective, prime, "mechr48:13")  # (the same key replaces)
    primed = objective.involvement["primed"]
    assert len(primed) == 1 and primed[0]["parts"] == {PROWESS: 1.0}
    weights = {PROWESS: (1.0, "the main skill's own damage"), CYCLONE: (0.0, "x")}
    rows = involvement.entry_rows(_objective(), _stats(), {}, PROWESS, weights, (), primed=primed)
    cyc = next(r for r in rows if r["name"] == CYCLONE)
    assert cyc["weight"] == pytest.approx(1 - 1 / 2.13)


def test_add_prime_refuses_without_involvement_or_bad_prime():
    assert not involvement.add_prime(SimpleNamespace(involvement=None), {"entry": CYCLONE, "excess": 0.5,
                                                                         "parts": {PROWESS: 1.0}})
    objective = SimpleNamespace(involvement={"primed": []})
    assert not involvement.add_prime(objective, {"entry": CYCLONE, "excess": 0.0, "parts": {PROWESS: 1.0}})
    assert not involvement.add_prime(objective, {"entry": CYCLONE, "excess": 0.5, "parts": {}})
    assert not involvement.add_prime(objective, {"excess": 0.5, "parts": {PROWESS: 1.0}})
    assert objective.involvement["primed"] == []


def test_primed_uptimes_reads_flammability():
    build = SimpleNamespace(flammability_scale=(2.0, "how"), flammability_parts={TTR: 1.0, WILL: 3.0},
                            flammability_main=TTR)
    primed = involvement.primed_uptimes(build)
    assert len(primed) == 1 and primed[0]["parts"][WILL] == pytest.approx(0.75)


def test_flammability_live_parts_by_applications():
    stats = {"IgniteChancePerHit": 20.0, "Speed": 1.0, "HitChance": 100.0,
             "_ailment_others": {"Ignite": [(WILL, 14.0, 0.2, 4.0), ("Nothing", 0.0, 0.5, 4.0)]}}
    parts = conditions.flammability_live_parts(stats, TTR)
    own = conditions.models.at_main_share(stats)
    mine = float(own.get("Speed")) * 0.2
    assert parts[WILL] == pytest.approx(14 * 0.2 / (14 * 0.2 + mine))
    assert "Nothing" not in parts
    assert conditions.flammability_live_parts({**stats, "IgniteChancePerHit": 0.0}, TTR) == {}


def test_primed_uptimes_needs_the_main_conditions_names():
    """POE2T35853: the Build has no main_skill; Conditions stores flammability_main beside the parts."""
    build = SimpleNamespace(flammability_scale=(2.0, "how"), flammability_parts={TTR: 1.0, WILL: 3.0}, main_skill=TTR)
    assert involvement.primed_uptimes(build) == []


def test_no_chain_of_primes():
    """POE2T35853: Despair primes Gladiator's Prowess (Heavy Stun); it doesn't make Prowess's stance entries."""
    prime = {"entry": CYCLONE, "source": CYCLONE, "excess": 0.5, "parts": {PROWESS: 1.0}}
    weights = {"Despair": (1.0, "the main skill's own damage"),
               PROWESS: (1.0, "a payoff the main skill primes (Heavy Stun)")}
    assert involvement.primed_weight(prime, "Despair", weights)[0] == 0.0


def test_own_column_sums_to_the_total_and_keeps_primes_out():
    """(the manager's 05:00 decision) "own" counts each source once; "dps" (involved in) may overlap."""
    required = [TTR, ARCHON, CYCLONE]
    rows = _rows(required, [_prime()], {"Event Triggers": 40.0}, {"Event Triggers": {CYCLONE: 40.0}})
    table = involvement.skill_table(rows, required)
    by = {r["skill"]: r for r in table["rows"]}
    assert sum(r["own"] for r in table["rows"]) == pytest.approx(table["total"], abs=0.5)
    assert by[TTR]["own"] == pytest.approx(120.0, abs=0.1)  # (its own Ignite whole: the primed part stays its own)
    assert by[ARCHON]["own"] == pytest.approx(50.0, abs=0.1)  # (Chayula's Will, its own group)
    assert by[CYCLONE]["own"] == pytest.approx(70.0, abs=0.1)  # (its hits + its group's Event Triggers)
    assert by[ARCHON]["dps"] > by[ARCHON]["own"]  # (involved in: + its part of TTR's Ignite)
    assert sum(r["own_share"] for r in table["rows"]) == pytest.approx(1.0, abs=0.001)
    assert "Own damage" in table["note"]


def test_own_column_gives_an_added_skill_its_rest_and_spreads_pooled():
    rows = [{"name": TTR, "dps": 60.0, "weight": 1.0, "why": "the main skill's own damage", "skill": TTR},
            {"name": WILL, "dps": 30.0, "weight": 0.0, "why": "deals its damage on its own", "skill": WILL},
            {"name": "Full DoT DPS", "dps": 10.0, "weight": 0.66, "why": "pooled", "skill": None}]
    own = involvement.own_split(rows, [TTR])
    assert own[TTR] == pytest.approx(60 + 10 * 60 / 90)
    assert own[WILL] == pytest.approx(30 + 10 * 30 / 90)
