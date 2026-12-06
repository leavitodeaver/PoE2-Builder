"""SYNERGY1 (THE USER, 2 Dec ~19:50: "leap slam to prime an enemy for stun, boneshatter uses the primed stun"): the complement
step's relevance table (builder/search/complements.py: the states a main skill reads, the skills that build them, from the
game data) and its place in SEARCH56's side presses step (inner.Search.side_press_round's second ranking, OFF unless
POE2_SEARCH_COMPLEMENTS=1). Pure: the game tables and PoB's gems.json, no PoB engine."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search import complements, inner


def _fake(**kw):
    """A Search stand-in; its _rescore is Search's own (SEARCH61: the trials and re-applies call it) on the stand-in's
    settle and objective, unless the test gives one."""
    ns = SimpleNamespace(**kw)
    if "_rescore" not in kw:
        ns._rescore = lambda: inner.Search._rescore(ns)
    return ns


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def gems() -> dict[str, dict]:
    path = next((ROOT / "data").glob("pob-*/gems.json"), None)
    if path is None or complements._tables() is None:
        pytest.skip("no PoB export / extracted game tables in this checkout (data/)")
    return {g["name"]: g for g in json.loads(path.read_text(encoding="utf-8"))["gems"] if not g.get("legacy")}


def test_boneshatter_reads_heavy_stun_and_leap_slam_builds_it(gems):
    reads = complements.main_reads([gems["Boneshatter"]])
    assert "Heavy Stun" in reads and "crushing_blow" in reads["Heavy Stun"]
    built = complements.builds(gems["Leap Slam"], set(reads))
    assert built["Heavy Stun"][0] == complements.EXPLICIT  # (its hit_damage_stun_multiplier stat)
    # (POE2T11110) a Crushing Blow spends the Primed state: Seismic Cry / Syzygy are readers, never Heavy Stun builders
    assert "Heavy Stun" not in complements.builds(gems["Seismic Cry"], set(reads))
    assert "Heavy Stun" not in complements.builds(gems["Syzygy"], set(reads))


def test_a_cold_spell_builds_freeze_and_no_heavy_stun(gems):
    assert "Freeze" in complements.main_reads([gems["Glacial Cascade"]])
    got = complements.builds(gems["Ice Nova"], {"Freeze", "Heavy Stun"})
    assert "Freeze" in got and "Heavy Stun" not in got  # (its freeze multiplier / Cold hits; Cold builds no Heavy Stun:
    # models.stun_uncold)


def test_a_skill_that_cannot_build_a_state_is_not_its_builder(gems):
    # Leap Slam consumes Fully Broken Armour and carries cannot_break_armour
    assert "Armour Break" in complements.main_reads([gems["Leap Slam"]])
    assert "Armour Break" not in complements.builds(gems["Leap Slam"], {"Armour Break"})
    assert "Armour Break" in complements.builds(gems["Armour Breaker"], {"Armour Break"})


def test_the_main_reads_a_state_from_the_builds_own_lines(gems):
    reads = complements.main_reads([gems["Ice Nova"]], ["40% more Damage against Heavy Stunned enemies"])
    assert "the build's line" in reads["Heavy Stun"]


def test_a_full_state_needs_no_builder(gems):
    reads = complements.main_reads([gems["Boneshatter"]])
    pool = {n: gems[n] for n in ("Leap Slam", "Furious Slam")}
    assert {r.name for r in complements.relevance(pool, reads)} == {"Leap Slam", "Furious Slam"}
    assert complements.relevance(pool, reads, {"Heavy Stun": 1.0}) == []
    build = SimpleNamespace(enemy_shares={"HeavyStunned": 0.999}, ailment_uptimes={"Frozen": 0.2},
                            full_break_up=(0.5, "why"))
    assert complements.filled(build) == {"Heavy Stun": 0.999, "Freeze": 0.2, "Armour Break": 0.5}


def test_no_tables_reads_types_and_descriptions_only(monkeypatch):
    assert complements.effect_stat_ids(None) == frozenset()
    gem = {"name": "X", "skillTypes": ["ConsumesFullyBrokenArmour"], "description": "", "grantedEffectId": None}
    assert "Armour Break" in complements.main_reads([gem])


def test_off_by_default_and_the_side_step_stays_as_it_was(monkeypatch):
    """COMPLEMENTS off: SEARCH56's step runs as before (no complement ranking is asked for)."""
    monkeypatch.delenv("POE2_SEARCH_COMPLEMENTS", raising=False)
    assert inner.os.environ.get("POE2_SEARCH_COMPLEMENTS", "0") != "1"
    monkeypatch.setattr(inner, "SIDE_PRESS", False)
    monkeypatch.setattr(inner, "COMPLEMENTS", False)

    class _Boom:
        def __getattr__(self, name):
            raise AssertionError(f"the step touched the build ({name}) while switched off")

    fake = _fake(build=_Boom(), gems=_Boom(), ctx=_Boom())
    assert inner.Search.side_press_round(fake, float("inf")) is False


def test_complement_trials_join_the_own_damage_ones_from_one_snapshot(monkeypatch):
    """Both rankings: the own-damage candidates first, then the complement ones it didn't name, each tried from the same
    snapshot under its own label; the best that beats the start is kept."""
    monkeypatch.setattr(inner, "SIDE_PRESS", True)
    monkeypatch.setattr(inner, "COMPLEMENTS", True)
    calls, asked = [], {}

    class _Build:
        score = 1.0
        stats = {}

        def main_group(self):
            return {"index": 1}

        def snapshot(self):
            return {"score": self.score}

        def restore(self, snap):
            calls.append("restore")
            self.score = snap["score"]

        def set_group(self, **kw):
            calls.append((kw["gems"][0]["name"], kw["label"]))
            return {"index": 9}

        def groups(self):
            return []

    build = _Build()
    build.objective = SimpleNamespace(score=lambda stats: build.score, dps=lambda stats: 0.0)
    gains = {"Sunder": 1.5, "Leap Slam": 3.0, "Seismic Cry": 2.0}
    current = {}

    def press_round(deadline, only=None):
        build.score = gains[next(iter(only))]

    def complement_candidates(deadline, skip=frozenset()):
        asked["skip"] = set(skip)
        return ["Sunder", "Leap Slam", "Seismic Cry"]

    fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 side_press_candidates=lambda: ["Sunder"], complement_candidates=complement_candidates,
                 settle=lambda: None, press_round=press_round, _side_use=lambda n, i: (0.5, "chosen"),
                 _complement_group=lambda n, lv, st: build.set_group(gems=[{"name": n}],
                                                                    label=inner.COMPLEMENT_LABEL),
                 _pressed_for_supports=lambda n, i: False, _complement_supports=lambda index, deadline: (0, None),
                 _unmodelled_in=lambda names, held=None: {},
                 _press_from=lambda name, pre: None)
    assert inner.Search.side_press_round(fake, float("inf")) is True
    assert fake.side_press_drift == 0.0  # (the start re-settled once before anything is read)
    assert asked["skip"] == {"Sunder"}
    assert calls[:4] == [("Sunder", inner.SIDE_PRESS_LABEL), "restore", ("Leap Slam", inner.COMPLEMENT_LABEL), "restore"]
    assert calls[-1] == ("Leap Slam", inner.COMPLEMENT_LABEL) and build.score == 3.0
    assert [r["name"] for r in fake.side_press_rows] == ["Sunder", "Leap Slam", "Seismic Cry"]  # (no name twice)
    assert [r["ranking"] for r in fake.side_press_rows] == [inner.SIDE_PRESS_LABEL] + [inner.COMPLEMENT_LABEL] * 2
    assert {r["uses"] for r in fake.side_press_rows} == {0.5}  # (the models' use rate, not press_choices alone)


def test_an_unused_side_press_is_never_kept(monkeypatch):
    """(POE2T11107) With COMPLEMENTS on, a trial whose skill the models use 0 times a second isn't kept, whatever its score."""
    monkeypatch.setattr(inner, "SIDE_PRESS", False)
    monkeypatch.setattr(inner, "COMPLEMENTS", True)

    class _Build:
        score = 1.0
        stats = {}

        def main_group(self):
            return {"index": 1}

        def snapshot(self):
            return {"score": self.score}

        def restore(self, snap):
            self.score = snap["score"]

        def set_group(self, **kw):
            return {"index": 9}

    build = _Build()
    build.objective = SimpleNamespace(score=lambda stats: build.score, dps=lambda stats: 0.0)

    def press_round(deadline, only=None):
        build.score = 2.0

    fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 complement_candidates=lambda deadline, skip=frozenset(): ["Cull The Weak"],
                 settle=lambda: None, press_round=press_round, _side_use=lambda n, i: (0.0, "0 times"),
                 _complement_group=lambda n, lv, st: build.set_group(gems=[{"name": n}]),
                 _pressed_for_supports=lambda n, i: False, _complement_supports=lambda index, deadline: (0, None),
                 _unmodelled_in=lambda names, held=None: {},
                 _press_from=lambda name, pre: None)
    assert inner.Search.side_press_round(fake, float("inf")) is False and build.score == 1.0


def test_a_complement_comes_with_the_supports_that_build_its_state(gems):
    """(POE2T11108: a bare Leap Slam lowered a Boneshatter build at every rate; with Stun II among its supports it raised
    Full DPS 13.7%) The candidate's group gets the offered supports whose stats build its states, nothing else."""
    calls = []

    class _Build:
        def set_group(self, **kw):
            calls.append(kw)
            return {"index": 7, "gems": kw["gems"]}

        def groups(self):
            return []

    fake = _fake(build=_Build(), ctx=SimpleNamespace(gems=gems),
                 gems=SimpleNamespace(candidates=lambda index, groups: ["Heft", "Stun I", "Stun II",
                                                                         "Rapid Attacks II", "Brink I",
                                                                         "Brink II"],
                                      usable_level=lambda n: 20,
                                      families=lambda n: set(gems[n].get("families") or [])))
    group = inner.Search._complement_group(fake, "Leap Slam", 20, {"Heavy Stun": (2, "its stun multiplier")})
    # (one support per category, the highest tier: POE2T11109 had Stun I + II and Brink I + II together)
    assert [g["name"] for g in group["gems"]] == ["Leap Slam", "Stun II", "Brink II"]
    assert all(kw["label"] == inner.COMPLEMENT_LABEL and kw["fullDPS"] for kw in calls)
    bare = inner.Search._complement_group(fake, "Leap Slam", 20, {})
    assert [g["name"] for g in bare["gems"]] == ["Leap Slam"]


def test_the_model_slots_go_round_the_states_core_first():
    """(POE2T11108) A two-state generic builder doesn't push a core state's explicit builder out of the model's slots."""
    R = complements.Relevance
    E, G = complements.EXPLICIT, complements.GENERIC
    rels = [R("Ball Lightning", 3, {"Heavy Stun": (G, ""), "Shock": (E, "")}),
            R("Arc", 3, {"Heavy Stun": (G, ""), "Shock": (E, "")}),
            R("Oil Grenade", 3, {"Heavy Stun": (G, ""), "Exposure": (E, "")}),
            R("Leap Slam", 2, {"Heavy Stun": (E, "")}),
            R("Furious Slam", 2, {"Heavy Stun": (E, "")})]
    own = {"Ball Lightning": 9.0, "Arc": 8.0, "Oil Grenade": 7.0, "Leap Slam": 5.0, "Furious Slam": 6.0}
    order = [r.name for r in complements.model_order(rels, own, {"Heavy Stun"}, 4)]
    assert order[0] == "Furious Slam" and "Leap Slam" in order  # (the core state first, explicit builders first)
    assert order == ["Furious Slam", "Ball Lightning", "Oil Grenade", "Leap Slam"]
    assert len({*order}) == len(order)


def _step_build(calls):
    class _Build:
        score = 1.0
        stats = {}

        def main_group(self):
            return {"index": 1}

        def snapshot(self):
            return {"score": self.score}

        def restore(self, snap):
            calls.append("restore")
            self.score = snap["score"]

        def set_group(self, **kw):
            calls.append(([g["name"] for g in kw["gems"]], kw.get("label")))
            return {"index": 9, "gems": kw["gems"]}

        def groups(self):
            return []

    build = _Build()
    build.objective = SimpleNamespace(score=lambda stats: build.score, dps=lambda stats: 0.0)
    return build


def test_a_complement_trial_gets_its_supports_by_score_and_keeps_them(monkeypatch):
    """(SYNERGY2; POE2T11108: Leap Slam with Heft / Rapid Attacks beside its Stun support read +0.143, the builders alone
    +0.102) A complement trial's supports round runs after its rate is chosen, the rate is chosen again, and the kept
    skill comes back with the group its supports round left."""
    monkeypatch.setattr(inner, "SIDE_PRESS", False)
    monkeypatch.setattr(inner, "COMPLEMENTS", True)
    calls, presses = [], []
    build = _step_build(calls)

    def press_round(deadline, only=None):
        presses.append(next(iter(only)))
        build.score = 2.0 + 0.5 * (len(presses) == 2)  # (the second press, after the supports round, reads higher)

    def supports(index, deadline):
        calls.append(("supports", index))
        build.score = 2.4
        return 2, [{"name": "Leap Slam", "level": 20}, {"name": "Stun II"}, {"name": "Heft"}]

    fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 complement_candidates=lambda deadline, skip=frozenset(): ["Leap Slam"],
                 settle=lambda: None, press_round=press_round, _side_use=lambda n, i: (0.5, "chosen"),
                 _complement_group=lambda n, lv, st: build.set_group(gems=[{"name": n}, {"name": "Stun II"}],
                                                                    label=inner.COMPLEMENT_LABEL),
                 _pressed_for_supports=lambda n, i: False, _complement_supports=supports, _unmodelled_in=lambda names, held=None: {},
                 _press_from=lambda name, pre: None)
    assert inner.Search.side_press_round(fake, float("inf")) is True
    assert calls[:3] == [(["Leap Slam", "Stun II"], inner.COMPLEMENT_LABEL), ("supports", 9), "restore"]
    assert presses[:2] == ["Leap Slam", "Leap Slam"]  # (the rate chosen again after the supports changed)
    assert calls[3] == (["Leap Slam", "Stun II", "Heft"], inner.COMPLEMENT_LABEL)  # (the trial's group, not the builders')
    assert fake.side_press_rows[0]["gems"] == ["Leap Slam", "Stun II", "Heft"]
    assert fake.side_press_rows[0]["support_changes"] == 2


def test_own_damage_trials_compare_with_the_start_settled_once_more(monkeypatch):
    """(SYNERGY2; SYNERGY1's POE2T11102) SEARCH56's own-damage trials (SIDE_PRESS alone) are read against the start
    settled once more, as the complement ones are: a skill whose 'gain' is the start's own settle isn't kept."""
    monkeypatch.setattr(inner, "SIDE_PRESS", True)
    monkeypatch.setattr(inner, "COMPLEMENTS", False)
    calls = []
    build = _step_build(calls)

    def settle():
        build.score = 1.5 if build.score == 1.0 else build.score  # (the start moves 1.0 -> 1.5 by one more settle)

    def press_round(deadline, only=None):
        build.score = 1.5  # (the trial reads exactly the settled start: no gain of its own)

    fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 side_press_candidates=lambda: ["Falling Thunder"], settle=settle, press_round=press_round)
    assert inner.Search.side_press_round(fake, float("inf")) is False
    assert fake.side_press_drift == 0.5


def test_the_trial_groups_supports_round_forgets_its_index():
    """(SYNERGY2) _complement_supports: a full sweep first, then weakest-slot rounds, at most COMPLEMENT_SUPPORT_ROUNDS
    changes; the supports round's memory for the trial's index is cleared before and after."""
    sweeps = []

    def supports_round(full_sweep=False, meta=False, granted=None):
        sweeps.append((full_sweep, granted))
        g.granted_shortlists[granted] = ["Heft"]
        g.failed[granted] = ((), {})
        return True

    g = SimpleNamespace(granted_shortlists={9: ["stale"]}, failed={9: ("stale",)}, lost={9: "stale"},
                        supports_round=supports_round)
    group = {"index": 9, "gems": [{"name": "Leap Slam", "level": 20, "quality": 20, "support": False},
                                  {"name": "Heft", "level": 20, "quality": 0, "support": True}]}
    fake = _fake(gems=g, build=SimpleNamespace(groups=lambda: [group]))
    changes, got = inner.Search._complement_supports(fake, 9, float("inf"))
    assert changes == inner.COMPLEMENT_SUPPORT_ROUNDS
    assert sweeps == [(True, 9)] + [(False, 9)] * (inner.COMPLEMENT_SUPPORT_ROUNDS - 1)
    assert 9 not in g.granted_shortlists and 9 not in g.failed and 9 not in g.lost
    assert got == [{"name": "Leap Slam", "level": 20, "quality": 20}, {"name": "Heft", "level": 20, "quality": 0}]
    assert inner.Search._complement_supports(fake, None, float("inf")) == (0, None)


def test_a_setup_main_finds_the_payoffs_that_read_its_state(gems):
    """(SYNERGY2, PHASE 2; THE USER, 2 Dec ~20:10: Armour Breaker as the main, a side skill consuming Fully Broken Armour)
    The states the main BUILDS, and the candidates that READ or CONSUME one: game data only."""
    built = complements.main_builds([gems["Armour Breaker"]])
    assert built["Armour Break"][0] == complements.EXPLICIT and "Heavy Stun" in built
    pool = {n: gems[n] for n in ("Sunder", "Leap Slam", "Boneshatter", "Ice Nova", "Fireball")}
    names = [r.name for r in complements.payoff_relevance(pool, built)]
    assert {"Sunder", "Leap Slam", "Boneshatter"} <= set(names) and "Ice Nova" not in names
    assert "Armour Break" not in complements.main_builds([gems["Leap Slam"]])  # (cannot_break_armour)


def test_the_unmodelled_consumes_are_named_by_stat(gems, monkeypatch):
    """(SYNERGY2) Exploit Weakness and Leap Slam consume Fully Broken Armour (game stats; patch 0.2.0). (SYNERGY4) Since
    TRAIN 166 the Armour Broken cycle ends the Full Break for both (MECH131: conditions.FBA_CONSUME_*, ON): modelled, so
    they no longer block a keep; with that model switched off they are named again. Battershout's is always modelled."""
    from builder.search import conditions
    ids = lambda n: complements.effect_stat_ids(gems[n]["grantedEffectId"])
    monkeypatch.setattr(conditions, "FBA_CONSUME_ON", True)
    assert complements.unmodelled_consumes(ids("Exploit Weakness")) == {}
    assert complements.unmodelled_consumes(ids("Leap Slam")) == {}
    monkeypatch.setattr(conditions, "FBA_CONSUME_ON", False)
    assert set(complements.unmodelled_consumes(ids("Exploit Weakness")).values()) == {"Armour Break"}
    assert set(complements.unmodelled_consumes(ids("Leap Slam")).values()) == {"Armour Break"}
    assert complements.unmodelled_consumes(ids("Battershout")) == {}


def test_a_chain_pairs_a_setup_with_the_builder_of_the_state_it_reads(gems):
    """(SYNERGY4; MECH132: Leap Slam's stun bonus needs Fully Broken Armour and it can't break armour) A first-step
    candidate that reads an open state gets that state's builders as its second step, explicit ones first; a state the
    build already holds all fight gets none; a first step that reads nothing open gets none."""
    pool = {n: gems[n] for n in ("Armour Breaker", "Sunder", "Fireball", "Leap Slam", "Boneshatter")}
    build = SimpleNamespace(enemy_shares={"HeavyStunned": 0.0}, full_break_up=(0.0, ""))
    fake = _fake(build=build, ctx=SimpleNamespace(any_gems=gems), _side_pool=lambda: (pool, []),
                 _own_full_dps=lambda names: {n: 0.0 for n in names})
    firsts = [("Leap Slam", inner.COMPLEMENT_LABEL, {"Heavy Stun": (2, "stun")}),
              ("Boneshatter", inner.PAYOFF_LABEL, {"Heavy Stun": (2, "crushing_blow")})]
    pairs = inner.Search.chain_candidates(fake, float("inf"), firsts)
    leap = [p["second"] for p in pairs if p["first"] == "Leap Slam"]
    assert "Armour Breaker" in leap and "Fireball" not in leap and "Leap Slam" not in leap
    assert all("Armour Break" in p["open"] for p in pairs if p["first"] == "Leap Slam")
    bone = [p["second"] for p in pairs if p["first"] == "Boneshatter"]
    assert "Leap Slam" in bone  # (Boneshatter reads Heavy Stun; Leap Slam builds it explicitly)
    build.full_break_up = (0.999, "")
    pairs = inner.Search.chain_candidates(fake, float("inf"), firsts[:1])
    assert pairs == []  # (Fully Broken all fight: nothing to add for Leap Slam)


def _chain_fake(build, trials, bar_rows=()):
    """A Search stand-in for _chain_round: chain_candidates gives the pairs, _chain_trial scores them from `trials`."""
    added = []

    def chain_trial(pair, deadline, snap):
        got = trials[pair["second"]]
        row = {"first": pair["first"], "second": pair["second"], **({"skipped": got} if isinstance(got, str) else
                                                                     {"score": got})}
        return row, (None if isinstance(got, str) else (got, pair, [{"name": pair["first"]}], [{"name": pair["second"]}]))

    def chain_press(names, deadline):
        build.score = trials[added[-1]]

    def chain_add(pair, gems_first=None, gems_second=None):
        added.append(pair["second"])
        return 1, 2

    pairs = [{"first": "Leap Slam", "first_label": inner.COMPLEMENT_LABEL, "first_states": {}, "open": {},
              "second": n, "second_states": {}, "relevance": 2} for n in trials]
    return _fake(build=build, complement_rows=list(bar_rows), complement_states={},
                 chain_candidates=lambda deadline, firsts: pairs, _chain_trial=chain_trial,
                 _chain_add=chain_add, _chain_press=chain_press), added


def test_the_chain_round_keeps_the_best_pair_only_above_the_bar(monkeypatch):
    """(SYNERGY4) Pairs trialled from one snapshot, CHAIN_TRIALS of the usable ones; the best kept only above the bar (the
    start or the best single trial) and still above it re-applied; a skipped pair takes no trial."""
    monkeypatch.setattr(inner, "COMPLEMENTS", True)
    monkeypatch.setattr(inner, "SETUP_PAYOFF", False)
    calls = []
    build = _step_build(calls)
    fake, added = _chain_fake(build, {"Sunder": "over the request's button cap (3)", "Armour Breaker": 2.5,
                                      "Fireball": 1.2})
    assert inner.Search._chain_round(fake, float("inf"), 1.0, {"score": 1.0}, 2.0) is True
    assert [r["second"] for r in fake.chain_rows] == ["Sunder", "Armour Breaker", "Fireball"]
    assert added[-1] == "Armour Breaker" and build.score == 2.5 and fake.chain_kept["second"] == "Armour Breaker"
    # below the best single trial: nothing kept, the build back at the snapshot
    fake, added = _chain_fake(build, {"Armour Breaker": 1.8})
    build.score = 1.0
    assert inner.Search._chain_round(fake, float("inf"), 1.0, {"score": 1.0}, 2.0) is None and build.score == 1.0


def test_the_chain_trials_go_round_the_first_steps(monkeypatch):
    """(SYNERGY4) With two first steps, each one's best builder is trialled before either one's second builder."""
    monkeypatch.setattr(inner, "COMPLEMENTS", True)
    monkeypatch.setattr(inner, "SETUP_PAYOFF", False)
    build = _step_build([])
    seen = []
    pairs = [{"first": f, "first_label": inner.COMPLEMENT_LABEL, "first_states": {}, "open": {}, "second": n,
              "second_states": {}, "relevance": 2} for f, n in (("A", "a1"), ("A", "a2"), ("B", "b1"))]

    def chain_trial(pair, deadline, snap):
        seen.append(pair["second"])
        return {"first": pair["first"], "second": pair["second"], "score": 0.5}, None

    fake = _fake(build=build, complement_states={},
                 complement_rows=[{"name": "A", "ranked_score": 2.0}, {"name": "B", "ranked_score": 1.0}],
                 chain_candidates=lambda deadline, firsts: [dict(p) for p in pairs], _chain_trial=chain_trial)
    assert inner.Search._chain_round(fake, float("inf"), 1.0, {"score": 1.0}, 1.0) is None
    assert seen == ["a1", "b1"]  # (CHAIN_TRIALS 2: A's best, then B's best; A's second never)


def test_a_pair_needs_two_free_skill_groups(monkeypatch):
    """(SYNERGY4, POE2T11166: a pair added to a build with one slot left read the over-limit penalty) Skipped, untouched."""
    monkeypatch.setattr(inner, "gem_group_limit", lambda build: 9)
    build = _step_build([])
    build.evals = 0
    build.groups = lambda: [{"fromItem": False}] * 8
    fake = _fake(build=build, gems=SimpleNamespace(usable_level=lambda n: 20),
                 _chain_add=lambda pair: (_ for _ in ()).throw(AssertionError("added")))
    pair = {"first": "Leap Slam", "first_label": inner.COMPLEMENT_LABEL, "first_states": {}, "open": {},
            "second": "Armour Breaker", "second_states": {}, "relevance": 2}
    row, got = inner.Search._chain_trial(fake, pair, float("inf"), {"score": 1.0})
    assert got is None and row["skipped"].startswith("no room for two skill groups (8 of 9")


def test_a_pair_is_also_pressed_from_a_joint_start(monkeypatch):
    """(SYNERGY4, POE2T11166 / 11171: the press round walked Armour Breaker's rates from the state its last trial left and
    settled into 0 presses beside Leap Slam) The pair's rates come from the plain press round AND a joint grid read directly
    from the trial's start; the higher score is kept, with its rates."""
    monkeypatch.setattr(inner, "CHAIN_JOINT", True)
    monkeypatch.setattr(inner, "CHAIN_GRID", (0.5, 1.0))  # (a smaller grid for the test)
    build = _step_build([])
    choices = {}
    monkeypatch.setattr(inner, "press_choices", lambda b: choices)
    monkeypatch.setattr(inner, "PRESS_CHOICES", "_choices")
    build.objective = SimpleNamespace(score=lambda stats: (3.0 if choices.get("Armour Breaker", 0) >= 1.0
                                                           and choices.get("Leap Slam", 0) > 0 else 1.0),
                                      dps=lambda stats: 0.0)
    build.snapshot = lambda: {"score": build.score, "choices": dict(choices)}

    def restore(snap):
        build.score = snap["score"]
        choices.clear()
        choices.update(snap["choices"])
    build.restore = restore

    def press_round(deadline, only=None):  # (the walk: the breaker stays at 0)
        choices.pop("Armour Breaker", None)
        choices["Leap Slam"] = 1.0
        build.score = 1.0

    def press_pair_from(names, pre):
        kept = dict(choices)
        restore(pre)
        choices.update(kept)
        build.score = 1.0
    fake = _fake(build=build, settle=lambda: None, press_round=press_round, _press_pair_from=press_pair_from,
                 press_candidates=lambda: {"Armour Breaker": {}, "Leap Slam": {}}, press_rows={},
                 upkeep_round=lambda: None, ranked_rates={"Leap Slam": 0.25}, _keep_rows=lambda names: None)
    inner.Search._chain_press(fake, {"Armour Breaker", "Leap Slam"}, float("inf"))
    how = fake.chain_press_how
    assert how["plain"] == 1.0 and how["kept"] == "joint" and build.score == 3.0
    assert how["rates"]["Armour Breaker"] == 1.0 and choices["Armour Breaker"] == 1.0
    assert len(how["joint"]) == 2 * 3  # (the breaker's 0.5 / 1; Leap Slam's 0.25 (its ranking) / 0.5 / 1)


def test_a_kept_chain_wins_the_step_over_the_best_single(monkeypatch):
    """(SYNERGY4) With SETUP_CHAIN on, the step's single trials run first and the chain round gets their best as its bar;
    a pair kept there ends the step (no single re-applied)."""
    monkeypatch.setattr(inner, "SIDE_PRESS", False)
    monkeypatch.setattr(inner, "COMPLEMENTS", True)
    monkeypatch.setattr(inner, "SETUP_PAYOFF", False)
    monkeypatch.setattr(inner, "SETUP_CHAIN", True)
    calls, bars = [], []
    build = _step_build(calls)

    def press_round(deadline, only=None):
        build.score = 2.0

    def chain_round(deadline, before, snap, bar):
        bars.append((before, bar))
        build.score = 3.0
        return True

    fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 complement_candidates=lambda deadline, skip=frozenset(): ["Leap Slam"],
                 settle=lambda: None, press_round=press_round, _side_use=lambda n, i: (0.5, "chosen"),
                 _complement_group=lambda n, lv, st: build.set_group(gems=[{"name": n}],
                                                                    label=inner.COMPLEMENT_LABEL),
                 _pressed_for_supports=lambda n, i: False, _complement_supports=lambda index, deadline: (0, None),
                 _unmodelled_in=lambda names, held=None: {}, _press_from=lambda name, pre: None,
                 _chain_round=chain_round)
    assert inner.Search.side_press_round(fake, float("inf")) is True
    assert bars == [(1.0, 2.0)] and build.score == 3.0
    monkeypatch.setattr(inner, "SETUP_CHAIN", False)  # (off: the single is kept, no chain round)
    bars.clear()
    build.score = 1.0
    assert inner.Search.side_press_round(fake, float("inf")) is True and bars == [] and build.score == 2.0


def test_a_payoff_resting_on_an_unmodelled_consume_is_never_kept(monkeypatch):
    """(SYNERGY2, PHASE 2) A payoff trial is tried with its supports by score; one whose group consumes a state the
    models never end, while the build holds that state, isn't kept whatever its score (an OVERCOUNT); the next is."""
    monkeypatch.setattr(inner, "SIDE_PRESS", False)
    monkeypatch.setattr(inner, "COMPLEMENTS", False)
    monkeypatch.setattr(inner, "SETUP_PAYOFF", True)
    calls = []
    build = _step_build(calls)
    gains = {"Sunder": 3.0, "Boneshatter": 2.0}

    def press_round(deadline, only=None):
        build.score = gains[next(iter(only))]

    fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 payoff_candidates=lambda deadline, skip=frozenset(): ["Sunder", "Boneshatter"],
                 settle=lambda: None, press_round=press_round, _side_use=lambda n, i: (0.5, "chosen"),
                 _pressed_for_supports=lambda n, i: False, _complement_supports=lambda index, deadline: (1, [{"name": calls[-1][0][0]},
                                                                  {"name": "Exploit Weakness"}]),
                 _unmodelled_in=lambda names, held=None: (
                     {"support_gem_consume_enemy_fully_broken_armour_to_gain_damage_+%_final": "Armour Break"}
                     if names[0] == "Sunder" else {}),
                 _press_from=lambda name, pre: None)
    assert inner.Search.side_press_round(fake, float("inf")) is True
    rows = {r["name"]: r for r in fake.side_press_rows}
    assert rows["Sunder"]["unmodelled"] and rows["Sunder"]["ranking"] == inner.PAYOFF_LABEL
    assert calls[-1][0][0] == "Boneshatter" and calls[-1][1] == inner.PAYOFF_LABEL and build.score == 2.0


def test_a_description_that_makes_a_state_does_not_read_it(gems):
    """(SYNERGY2, probe POE2T11132: Lightning Warp was a Ground / Shock / Infusion 'payoff' from "the explosion also creates
    Shocked Ground" and "Creates a Lightning Infusion") A clause that MAKES something isn't a read; a real one still is."""
    assert complements.payoff_reads(gems["Lightning Warp"]) == {}
    assert "Freeze" in complements.payoff_reads(gems["Icestorm"])
    assert complements.payoff_reads(gems["Sunder"])["Armour Break"][0] == complements.EXPLICIT


def test_a_candidate_the_models_never_use_is_not_trialled(monkeypatch):
    """(SYNERGY2, probe POE2T11132: attacks the build's weapon can't use read 0 uses at every rate, and one took a trial)"""
    monkeypatch.setattr(inner, "COMPLEMENT_RANK_RATES", (0.25, 1.0))

    class _Build:
        score = 1.0

        def snapshot(self):
            return {}

        def restore(self, snap):
            pass

    uses = {"Fangs of Frost": 0.0, "Icestorm": 0.5}
    scores = {"Fangs of Frost": 5.0, "Icestorm": 2.0}
    fake = _fake(build=_Build(), press_rows={}, press_candidates=lambda: {},
                 gems=SimpleNamespace(usable_level=lambda n: 20),
                 _complement_group=lambda n, lv, st: {"index": 9, "gems": [{"name": n}]},
                 _usable_group=lambda index: True)
    fake._press = lambda n, rate: (scores[n], 0.0)
    fake._side_use = lambda n, i: (uses[n], "")
    rels = [complements.Relevance("Fangs of Frost", 4, {"Chill": (2, "")}), complements.Relevance("Icestorm", 6, {"Freeze": (2, "")})]
    rows = []
    order = inner.Search._read_ranked(fake, rels, {}, float("inf"), rows, {}, state_supports=False)
    assert order == ["Icestorm", "Fangs of Frost"] and len(rows) == 2  # (its higher score never puts it first)


def test_the_chosen_rate_is_read_from_the_trials_start(monkeypatch):
    """(SYNERGY2, probe POE2T11134: Sunder at 0.5/s read Fully Broken 88% from below, 0% re-pressed from the press round's
    2/s trial) _press_from restores the state before the press round and presses the chosen rate from there."""
    calls = []
    build = SimpleNamespace(objective=SimpleNamespace(), restore=lambda snap: calls.append(("restore", snap)))
    monkeypatch.setattr(inner, "press_choices", lambda b: {"Sunder": 0.5})
    fake = _fake(build=build, _press=lambda n, r: calls.append(("press", n, r)),
                 upkeep_round=lambda: calls.append("upkeep"), _keep_rows=lambda names: calls.append(("rows", list(names))))
    inner.Search._press_from(fake, "Sunder", {"pre": 1})
    assert calls == [("restore", {"pre": 1}), ("rows", ["Sunder"]), ("press", "Sunder", 0.5), "upkeep"]


def test_the_rankings_rate_is_read_too_and_the_higher_kept(monkeypatch):
    """(SYNERGY4, probe POE2T11167: the press round chose 0 presses for Armour Breaker where its ranking read +27% Full
    DPS at 1/s) _press_from also presses the ranking's rate from the same start; kept only if it scores higher."""
    monkeypatch.setattr(inner, "RANKED_REPLAY", True)
    state = {"rate": 0.0}
    monkeypatch.setattr(inner, "press_choices", lambda b: {"Armour Breaker": state["rate"]})
    build = SimpleNamespace(objective=SimpleNamespace(), score=1.0)
    build.snapshot = lambda: {"score": build.score, "rate": state["rate"]}

    def restore(snap):
        build.score = snap.get("score", 1.0)
        state["rate"] = snap.get("rate", 0.0)
    build.restore = restore
    scores = {0.0: 1.0, 1.0: 1.25}

    def press(name, rate):
        state["rate"], build.score = rate, scores[rate]
    fake = _fake(build=build, _press=press, upkeep_round=lambda: None, ranked_rates={"Armour Breaker": 1.0},
                 _keep_rows=lambda names: None)
    inner.Search._press_from(fake, "Armour Breaker", {"score": 1.0, "rate": 0.0})
    assert state["rate"] == 1.0 and build.score == 1.25
    assert fake.ranked_replays["Armour Breaker"]["press_round"] == 0.0
    scores[1.0] = 0.9  # (the ranking's rate reads lower from this start: the press round's pick stays)
    state["rate"] = 0.0  # (the press round chose 0 again)
    inner.Search._press_from(fake, "Armour Breaker", {"score": 1.0, "rate": 0.0})
    assert state["rate"] == 0.0 and build.score == 1.0


def test_a_candidate_the_build_cannot_use_gives_its_slot_to_the_next(monkeypatch):
    """(SYNERGY2, probes POE2T11132 / 11138: Staff attacks beside a staff-less Ice Nova took four of six slots) A candidate
    PoB gives no use speed is skipped before any settle, and the next one is read in its slot."""
    monkeypatch.setattr(inner, "COMPLEMENT_RANK", 2)
    monkeypatch.setattr(inner, "COMPLEMENT_RANK_RATES", (0.25,))

    class _Build:
        score = 1.0

        def snapshot(self):
            return {}

        def restore(self, snap):
            pass

    group = {"Frozen Locus": 1, "Icestorm": 2, "Arctic Howl": 3, "Frost Darts": 4}
    pressed = []
    fake = _fake(build=_Build(), press_rows={}, press_candidates=lambda: {},
                 gems=SimpleNamespace(usable_level=lambda n: 20),
                 _complement_group=lambda n, lv, st: {"index": group[n], "gems": [{"name": n}]},
                 _usable_group=lambda index: index != 1, _side_use=lambda n, i: (0.5, ""))
    fake._press = lambda n, rate: (pressed.append(n), (2.0, 0.0))[1]
    rels = [complements.Relevance(n, 3, {"Freeze": (2, "")}) for n in group]
    rows = []
    order = inner.Search._read_ranked(fake, rels, {}, float("inf"), rows, {}, state_supports=False)
    assert pressed == ["Icestorm", "Arctic Howl"] and set(order) == {"Icestorm", "Arctic Howl"}
    assert rows[0]["name"] == "Frozen Locus" and "skipped" in rows[0]


def test_a_trial_whose_supports_changed_is_read_as_it_would_be_kept(monkeypatch):
    """(SYNERGY3, probe POE2T11153) A trial whose supports round changed its group is read again from the step's
    snapshot with that final group added whole (as the kept skill is re-applied): POE2T11151's Snap read +0.4327 on its
    supports round's path but +0.2404 added whole. Its row carries the re-read score, and a trial that wins only on its
    path's reading isn't kept."""
    monkeypatch.setattr(inner, "SIDE_PRESS", False)
    monkeypatch.setattr(inner, "COMPLEMENTS", True)
    monkeypatch.setattr(inner, "COMPLEMENT_REREAD", True)
    calls = []
    build = _step_build(calls)
    whole = ["Snap", "Spell Echo", "Ambush"]

    def press_round(deadline, only=None):
        build.score = 0.9 if (whole, inner.COMPLEMENT_LABEL) in calls else max(build.score, 1.2)

    def supports(index, deadline):
        calls.append(("supports", index))
        build.score = 3.0  # (the path's reading)
        return 2, [{"name": n} for n in whole]

    fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 complement_candidates=lambda deadline, skip=frozenset(): ["Snap"],
                 settle=lambda: None, press_round=press_round, _side_use=lambda n, i: (0.5, "cooldown"),
                 _complement_group=lambda n, lv, st: build.set_group(gems=[{"name": n}],
                                                                    label=inner.COMPLEMENT_LABEL),
                 _pressed_for_supports=lambda n, i: False, _complement_supports=supports, _unmodelled_in=lambda names, held=None: {},
                 _press_from=lambda name, pre: None)
    assert inner.Search.side_press_round(fake, float("inf")) is False
    at = calls.index(("supports", 9))
    assert calls[at + 1:at + 3] == ["restore", (whole, inner.COMPLEMENT_LABEL)]  # (re-read from the snapshot, whole)
    assert fake.side_press_rows[0]["score"] == 0.9 and fake.side_press_rows[0]["gems"] == whole


def test_a_candidate_set_one_cannot_use_is_trialled_from_weapon_set_two(monkeypatch):
    """(SYNERGY3, SWAP_COMPLEMENTS; THE USER, 3 Dec ~17:15) A complement the ranking skipped because weapon set 1 can't use
    it is trialled from weapon set 2: set 2's slots opened with its hands, the group put on set 2 alone and set 2's hands
    filled by the gear search, then read as any trial; kept, the skeleton gets set 2 (_swap_kept); not kept, set 2's slots
    are closed again."""
    monkeypatch.setattr(inner, "SIDE_PRESS", False)
    monkeypatch.setattr(inner, "COMPLEMENTS", True)
    monkeypatch.setattr(inner, "COMPLEMENT_SUPPORTS", False)
    for gain, kept in ((0.5, True), (-0.5, False), (0.029, False), (0.03, True)):  # (SYNERGY6: THE USER's +3% bar)
        calls = []
        build = _step_build(calls)
        build.objective.dps = lambda stats: 100.0 * build.score  # (SYNERGY6: the set-2 bar reads Full DPS: +50% here)

        def candidates(deadline, skip=frozenset()):
            fake.swap_pool.append(("Armour Breaker", inner.COMPLEMENT_LABEL, {"Armour Break": (2, "x")}, ("One Hand Mace", None, "Shield")))
            return []

        def seed(index):
            calls.append(("fill", index))
            return {"Weapon 1 Swap": SimpleNamespace(name="Rusted Mace")}

        def upgrade(deadline):
            calls.append("upgrade")
            build.score = 1.0 + gain
            return {"Weapon 1 Swap": SimpleNamespace(name="Mace")}

        def press_round(deadline, only=None):
            build.score = 1.0 + gain

        fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                     gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                     complement_candidates=candidates, settle=lambda: None, press_round=press_round,
                     _side_use=lambda n, i: (0.3, "chosen"),
                     _complement_group=lambda n, lv, st: build.set_group(gems=[{"name": n}],
                                                                        label=inner.COMPLEMENT_LABEL),
                     _pressed_for_supports=lambda n, i: False, _complement_supports=lambda index, deadline: (0, None),
                     _unmodelled_in=lambda names, held=None: {}, _press_from=lambda name, pre: None,
                     _swap_open=lambda hands: calls.append(("open", hands)),
                     _swap_close=lambda: calls.append("close"), _swap_seed=seed,
                     _swap_upgrade=upgrade,
                     _swap_put=lambda index, items: calls.append(("put", index, sorted(items))),
                     _swap_kept=lambda name, hands, items: calls.append(("kept", name)))
        assert inner.Search.side_press_round(fake, float("inf")) is kept
        assert calls[:4] == [("open", ("One Hand Mace", None, "Shield")), (["Armour Breaker"], inner.COMPLEMENT_LABEL),
                             ("fill", 9), "upgrade"]  # (the cheapest set-2 hands, the rate chosen, then the gear search)
        assert fake.side_press_rows[0]["weapon_set_2"] == {"hands": "One Hand Mace/Shield",
                                                           "items": {"Weapon 1 Swap": "Mace"}}
        if kept:
            assert ("put", 9, ["Weapon 1 Swap"]) in calls and calls[-1] == ("kept", "Armour Breaker")
        else:
            assert "close" in calls and not any(c[0] == "kept" for c in calls if isinstance(c, tuple))


def test_set_two_hands_only_where_set_one_cannot_use_the_skill(monkeypatch):
    """(SYNERGY3) _swap_hands: None while SWAP_COMPLEMENTS is off, when the skeleton already has set 2, when the request
    forbids swapping, or when no set-2 setup other than set 1's own can use the skill (its reason kept); else the first
    such setup (the caller asks only for skills PoB gives no use speed with set 1)."""
    monkeypatch.setattr(inner, "usable_with", lambda gem, weapon, held=(): weapon == gem["weaponTypes"][0])
    monkeypatch.setattr(inner, "offhand_types", lambda ctx, weapon, offhand: (offhand,) if offhand else ())
    monkeypatch.setattr(inner, "weapon_archetypes", lambda ctx, name, swap=False: (
        [("Bow", None, "Quiver"), ("One Hand Mace", None, None)], []))
    ctx = SimpleNamespace(gems={"Armour Breaker": {"weaponTypes": ["One Hand Mace"]}, "Spark": {"weaponTypes": ["Wand"]}},
                          request=SimpleNamespace(weapon_swap="may"))
    fake = _fake(ctx=ctx, skeleton=SimpleNamespace(swap=False, weapon="Wand", weapon_sub=None, offhand=None))
    monkeypatch.setattr(inner, "SWAP_COMPLEMENTS", False)
    assert inner.Search._swap_hands(fake, "Armour Breaker") is None
    monkeypatch.setattr(inner, "SWAP_COMPLEMENTS", True)
    assert inner.Search._swap_hands(fake, "Armour Breaker") == ("One Hand Mace", None, None)
    assert inner.Search._swap_hands(fake, "Spark") is None and "no set-2 weapon setup" in fake.swap_why["Spark"]
    fake.skeleton.weapon, fake.skeleton.weapon_sub = "One Hand Mace", None  # (set 1's own setup is never set 2's)
    assert inner.Search._swap_hands(fake, "Armour Breaker") is None
    fake.skeleton.weapon = "Wand"
    fake.skeleton.swap = True
    assert inner.Search._swap_hands(fake, "Armour Breaker") is None
    fake.skeleton.swap = False
    ctx.request.weapon_swap = "never"
    assert inner.Search._swap_hands(fake, "Armour Breaker") is None


def test_a_debuff_group_is_named_by_its_kind(monkeypatch):
    """(SYNERGY3, swap boost) _debuff_kind: a cast curse, a Mark, an explicit Exposure builder; never a persistent skill
    (a Blasphemy aura on set 2 alone is off while set 1 is held), the main, or an item's group."""
    gems = {"Flammability": {"skillTypes": ["Spell", "AppliesCurse"]}, "Sniper's Mark": {"skillTypes": ["Mark"]},
            "Blasphemy": {"skillTypes": ["Persistent", "AppliesCurse"]}, "Fireball": {"skillTypes": ["Spell"]}}
    monkeypatch.setattr(inner.complements, "builds", lambda gem, states: {})
    fake = _fake(ctx=SimpleNamespace(gems=gems))
    kind = lambda name, **kw: inner.Search._debuff_kind(fake, {"gems": [{"name": name}], "enabled": True, **kw})
    assert kind("Flammability") == "Curse" and kind("Sniper's Mark") == "Mark"
    assert kind("Blasphemy") is None and kind("Fireball") is None and kind("Flammability", main=True) is None


def test_set_two_weapon_types_are_ranked_by_the_lines_that_boost_the_debuff():
    """(SYNERGY3) _boost_relevance counts the affix groups a type's bases can roll and the item lines naming the debuff."""
    Affix_ = lambda group, line: SimpleNamespace(group=group, lines=(line,))
    pools = {"Wand A": [Affix_("CurseEffect", "20% increased Curse Magnitudes"), Affix_("Life", "+10 to maximum Life")],
             "Bow A": [Affix_("Life", "+10 to maximum Life")]}
    options = {"Wand": [SimpleNamespace(base="Wand A", unique=False, sub_type=None, name="Wand A", raw="Wand A")],
               "Bow": [SimpleNamespace(base="Bow A", unique=False, sub_type=None, name="Bow A", raw="Bow A")]}
    fake = _fake(ctx=SimpleNamespace(item_options=options),
                 gear=SimpleNamespace(pools=SimpleNamespace(pool=lambda base: pools[base])))
    assert inner.Search._boost_relevance(fake, "Curse", ("Wand", None, None))[0] == 1
    assert inner.Search._boost_relevance(fake, "Curse", ("Bow", None, None))[0] == 0


def test_the_boost_round_trials_the_most_relevant_types_and_keeps_only_a_gain(monkeypatch):
    """(SYNERGY3) swap_boost_round: only setups with relevance > 0, at most SWAP_BOOST_TYPES, best first; the trial's
    group goes on set 2 with the gear round's pick; kept only if the score rises, else set 2 is closed."""
    monkeypatch.setattr(inner, "weapon_archetypes", lambda ctx, name, swap=False: (
        [("Wand", None, None), ("Sceptre", None, "Focus"), ("Bow", None, None)], []))
    monkeypatch.setattr(inner, "usable_with", lambda gem, weapon, held=(): True)
    monkeypatch.setattr(inner, "SWAP_BOOST_TYPES", 2)
    relevance = {"Wand": 1, "Sceptre": 3, "Bow": 0}
    for gain, kept in ((0.4, True), (-0.4, False)):
        calls = []
        build = _step_build(calls)
        build.objective.dps = lambda stats: 100.0 * build.score  # (SYNERGY6: the set-2 bar reads Full DPS: +40% here)
        build.evals = 0
        build.groups = lambda: [{"index": 4, "gems": [{"name": "Flammability"}], "enabled": True}]
        fake = _fake(
  build=build, ctx=SimpleNamespace(gems={"Flammability": {}}, request=SimpleNamespace(weapon_swap="may")),
  skeleton=SimpleNamespace(swap=False), settle=lambda: None,
  _debuff_kind=lambda group: "Curse",
  _boost_relevance=lambda kind, hands, types=(): (relevance[hands[0]], []),
  _swap_open=lambda hands: calls.append(("open", hands[0])), _swap_seed=lambda index: calls.append(("seed", index)),
  _swap_upgrade=lambda deadline: (setattr(build, "score", 1.0 + gain), {"Weapon 1 Swap": SimpleNamespace(name="W")})[1],
  _swap_close=lambda: calls.append("close"), _swap_put=lambda index, items: (calls.append(("put", index)), setattr(build, "score", 1.0 + gain)),
  _swap_kept=lambda name, hands, items: calls.append(("kept", name, hands[0])))
        fake.settle = lambda: setattr(build, "score", build.score)
        assert inner.Search.swap_boost_round(fake, float("inf")) is kept
        opened = [c[1] for c in calls if isinstance(c, tuple) and c[0] == "open"]
        assert opened[:2] == ["Sceptre", "Wand"] and "Bow" not in opened  # (most relevant first; 0 relevance never)
        assert [r["hands"] for r in fake.swap_boost_rows] == ["Sceptre/Focus", "Wand"]
        assert all("seconds" in r and "evaluations" in r for r in fake.swap_boost_rows)
        if kept:
            assert calls[-1] == ("kept", "Flammability", "Sceptre")
        else:
            assert calls[-1] == "close"


def test_a_level_line_for_the_debuffs_own_types_counts_as_a_boost():
    """(SYNERGY3, probe POE2T11162) A "+N to Level of all Cold Spell Skills" line boosts a Cold Spell curse (its level,
    so its effect); a line naming a type the skill lacks doesn't."""
    Affix_ = lambda group, line: SimpleNamespace(group=group, lines=(line,))
    pools = {"Wand A": [Affix_("ColdSpellLevel", "+(3-4) to Level of all Cold Spell Skills"),
                        Affix_("MinionLevel", "+(1-2) to Level of all Minion Skills")]}
    options = {"Wand": [SimpleNamespace(base="Wand A", unique=False, sub_type=None, name="Wand A", raw="Wand A")]}
    fake = _fake(ctx=SimpleNamespace(item_options=options),
                 gear=SimpleNamespace(pools=SimpleNamespace(pool=lambda base: pools[base])))
    assert inner.Search._boost_relevance(fake, "Curse", ("Wand", None, None), ["Spell", "Cold", "AppliesCurse"])[0] == 1
    assert inner.Search._boost_relevance(fake, "Curse", ("Wand", None, None), ())[0] == 0


def test_an_unused_trial_skill_gets_its_supports_while_pressed(monkeypatch):
    """(SYNERGY4, POE2T11172: Armour Breaker's supports round at 0 presses dropped Armour Break III for Culling Strike I)
    A trial skill the press round left unused is pressed at its ranking's rate before its supports round; a used one isn't."""
    monkeypatch.setattr(inner, "SUPPORTS_PRESSED", True)
    pressed = []
    fake = _fake(_side_use=lambda n, i: (0.0, "0 times"), _press=lambda n, r: pressed.append((n, r)),
                 ranked_rates={"Armour Breaker": 1.0})
    assert inner.Search._pressed_for_supports(fake, "Armour Breaker", 9) is True
    assert pressed == [("Armour Breaker", 1.0)] and fake.supports_pressed == {"Armour Breaker": 1.0}
    fake._side_use = lambda n, i: (0.5, "chosen")
    assert inner.Search._pressed_for_supports(fake, "Armour Breaker", 9) is False and len(pressed) == 1


def test_a_replay_from_the_trials_start_re_registers_the_press_row(monkeypatch):
    """(SYNERGY4, POE2T11171 / 11173 / 11175: Build.restore puts back press_rows, and a trial's start predates the new
    skill's row, so its replayed rate was dropped: Armour Breaker read the same score at 0.5, 1 and 2 a second) After the
    restore the skill's row is registered again from press_candidates, before the rate is pressed."""
    fake = _fake(press_rows={"Leap Slam": {"row": {"a": 1}, "with": 5.0}},
                 press_candidates=lambda: {"Armour Breaker": {"b": 2}, "Leap Slam": {"a": 1}})
    inner.Search._keep_rows(fake, ["Armour Breaker", "Leap Slam", "Ghost"])
    assert fake.press_rows["Armour Breaker"] == {"row": {"b": 2}}
    assert fake.press_rows["Leap Slam"] == {"row": {"a": 1}, "with": 5.0} and "Ghost" not in fake.press_rows


SYNERGY_TRIALS = ("_press_pair_from", "_chain_press", "swap_boost_round", "_side_press_trials")


@pytest.mark.parametrize("name", SYNERGY_TRIALS)
def test_the_lanes_trials_and_re_applies_read_through_rescore(name):
    """(SEARCH61, 4 Dec 12:33: the +34% / +47% gap on THE USER's chain was these paths settling ONCE while the build they
    keep is read through Search._rescore) No direct settle-and-score pair is left in the lane's trial / re-apply code."""
    import inspect

    src = inspect.getsource(getattr(inner.Search, name))
    assert "self.settle()" not in src and "self._rescore()" in src


def test_with_press_rest_a_side_trial_is_read_at_rest(monkeypatch):
    """(SEARCH61) With POE2_SEARCH_PRESS_REST on, the side step's start, trial and re-apply reads go through the guarded
    rest read (Search._guarded_rest), never one bare settle."""
    monkeypatch.setattr(inner, "SIDE_PRESS", False)
    monkeypatch.setattr(inner, "COMPLEMENTS", True)
    monkeypatch.setattr(inner, "PRESS_REST", True)
    rests = []

    class _Build:
        score = 1.0
        stats = {}

        def main_group(self):
            return {"index": 1}

        def snapshot(self):
            return {"score": self.score}

        def restore(self, snap):
            self.score = snap["score"]

        def set_group(self, **kw):
            return {"index": 9}

    build = _Build()
    build.objective = SimpleNamespace(score=lambda stats: build.score, dps=lambda stats: 0.0)

    def boom():
        raise AssertionError("a bare settle in the side step")

    def rest(label="", passes=None):
        rests.append(label)
        return build.score, 0.0

    def press_round(deadline, only=None):
        build.score = 2.0

    fake = _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 complement_candidates=lambda deadline, skip=frozenset(): ["Leap Slam"],
                 settle=boom, _guarded_rest=rest, press_round=press_round, _side_use=lambda n, i: (0.5, "chosen"),
                 _complement_group=lambda n, lv, st: build.set_group(gems=[{"name": n}]),
                 _pressed_for_supports=lambda n, i: False, _complement_supports=lambda index, deadline: (0, None),
                 _unmodelled_in=lambda names, held=None: {},
                 _press_from=lambda name, pre: None)
    assert inner.Search.side_press_round(fake, float("inf")) is True and build.score == 2.0
    assert len(rests) >= 2  # (the start, and at least the trial's add)


def test_the_users_set_two_bar_keeps_three_percent_and_not_two_point_nine():
    """(THE USER, 4 Dec ~10:14, card: a set-2 change is kept only at "At least +3%" Full DPS) complements.set2_keep: +2.9%
    is not kept and says so with its size; +3.0% is kept; the score must rise too."""
    from builder.search import complements

    assert complements.SET2_KEEP_BAR == 0.03
    keep, why = complements.set2_keep(1.1, 1.0, 102.9, 100.0)
    assert keep is False and why == "not kept (under THE USER's +3% bar: Full DPS +2.9%)"
    keep, why = complements.set2_keep(1.1, 1.0, 103.0, 100.0)
    assert keep is True and why == "kept (Full DPS +3.0%)"
    assert complements.set2_keep(1.1, 1.0, 1.03 * 77_777.7, 77_777.7)[0] is True  # (a float's rounding at the bar)
    assert complements.set2_keep(1.0, 1.0, 110.0, 100.0)[0] is False  # (Full DPS up, score not: floors cost more)
    assert complements.set2_keep(1.1, 1.0, 5.0, 0.0)[0] is True  # (from no damage at all)


@pytest.mark.parametrize("rise, kept", [(0.029, False), (0.030, True)])
def test_the_boost_round_holds_the_users_bar(monkeypatch, rise, kept):
    """(SYNERGY6) swap_boost_round: a set-2 boost whose score rises but whose Full DPS rises under +3% isn't kept, and its
    row says 'not kept (under THE USER's +3% bar)' with the size; at +3.0% it is kept."""
    monkeypatch.setattr(inner, "weapon_archetypes", lambda ctx, name, swap=False: ([("Wand", None, None)], []))
    monkeypatch.setattr(inner, "usable_with", lambda gem, weapon, held=(): True)
    calls = []
    build = _step_build(calls)
    build.evals = 0
    build.objective.dps = lambda stats: 100.0 * (1.0 + rise) if build.score > 1.0 else 100.0
    build.groups = lambda: [{"index": 4, "gems": [{"name": "Flammability"}], "enabled": True}]
    fake = _fake(
        build=build, ctx=SimpleNamespace(gems={"Flammability": {}}, request=SimpleNamespace(weapon_swap="may")),
        skeleton=SimpleNamespace(swap=False), settle=lambda: None, _debuff_kind=lambda group: "Curse",
        _boost_relevance=lambda kind, hands, types=(): (1, []), _swap_open=lambda hands: calls.append("open"),
        _swap_seed=lambda index: None,
        _swap_upgrade=lambda deadline: (setattr(build, "score", 1.2), {"Weapon 1 Swap": SimpleNamespace(name="W")})[1],
        _swap_close=lambda: calls.append("close"),
        _swap_put=lambda index, items: setattr(build, "score", 1.2),
        _swap_kept=lambda name, hands, items: calls.append("kept"))
    assert inner.Search.swap_boost_round(fake, float("inf")) is kept
    assert ("kept" in calls) is kept
    expected = "kept (Full DPS +3.0%)" if kept else "not kept (under THE USER's +3% bar: Full DPS +2.9%)"
    assert fake.swap_boost_rows[0]["keep"] == expected


def test_the_finish_step_is_off_by_default_and_touches_nothing(monkeypatch):
    """(SYNERGY6) Search.complement_finish does nothing unless POE2_SEARCH_COMPLEMENTS_AT_FINISH is on."""
    monkeypatch.setattr(inner, "COMPLEMENTS_AT_FINISH", False)

    class _Boom:
        def __getattr__(self, name):
            raise AssertionError(f"touched {name}")

    fake = _fake(build=_Boom(), gems=_Boom(), ctx=_Boom())
    assert inner.Search.complement_finish(fake, float("inf")) is False and fake.complement_finish_row == {}


def test_the_finish_step_runs_the_three_rankings_once_and_puts_the_switches_back(monkeypatch):
    """(SYNERGY6; the manager 5 Dec 15:43) On the finished build the complement, payoff and chain rankings are ON for the
    one call (whatever the per-round switches say), the module's switches are put back after it (also when it raises),
    and its row says what it read and kept."""
    monkeypatch.setattr(inner, "COMPLEMENTS_AT_FINISH", True)
    monkeypatch.setattr(inner, "COMPLEMENTS", False)
    monkeypatch.setattr(inner, "SETUP_PAYOFF", False)
    monkeypatch.setattr(inner, "SETUP_CHAIN", False)
    seen = []
    build = SimpleNamespace(score=1.0, stats={}, evals=0, main_group=lambda: {"index": 1})
    build.objective = SimpleNamespace(dps=lambda stats: 100.0 * build.score)

    def trials(self, deadline):
        seen.append((inner.COMPLEMENTS, inner.SETUP_PAYOFF, inner.SETUP_CHAIN))
        self.side_press_rows = [{"name": "Stampede", "ranking": inner.COMPLEMENT_LABEL, "dps": 153.5, "rate": 2.0,
                                 "uses": 2.0, "gems": ["Stampede"]}]
        build.score, build.evals = 1.535, 40
        return True

    monkeypatch.setattr(inner.Search, "_side_press_trials", trials)
    fake = _fake(build=build)
    assert inner.Search.complement_finish(fake, float("inf")) is True
    assert seen == [(True, True, True)] and (inner.COMPLEMENTS, inner.SETUP_PAYOFF, inner.SETUP_CHAIN) == (False,) * 3
    row = fake.complement_finish_row
    assert row["kept"] is True and row["evaluations"] == 40 and row["before_dps"] == 100.0 and row["dps"] == 153.5
    assert [t["name"] for t in row["trials"]] == ["Stampede"]
    assert row["phases"] == {} and row["ranked"] == [] and row["ranked_fallback"] is None  # (SYNERGY7)

    def boom(self, deadline):
        raise RuntimeError("cut")

    monkeypatch.setattr(inner.Search, "_side_press_trials", boom)
    with pytest.raises(RuntimeError):
        inner.Search.complement_finish(fake, float("inf"))
    assert (inner.COMPLEMENTS, inner.SETUP_PAYOFF, inner.SETUP_CHAIN) == (False,) * 3


def test_the_finish_step_takes_its_own_share_of_the_run(monkeypatch):
    """(SYNERGY6) run.complement_finish_seconds: none while the switch is off; on, COMPLEMENT_FINISH_SHARE of the run (a
    610 s gate: 122 s), at most COMPLEMENT_FINISH_MAX, none under COMPLEMENT_FINISH_MIN."""
    from builder.search import run

    monkeypatch.setattr(inner, "COMPLEMENTS_AT_FINISH", False)
    assert run.complement_finish_seconds(610) == 0.0
    monkeypatch.setattr(inner, "COMPLEMENTS_AT_FINISH", True)
    assert run.complement_finish_seconds(610) == pytest.approx(122.0)
    assert run.complement_finish_seconds(5000) == run.COMPLEMENT_FINISH_MAX
    assert run.complement_finish_seconds(100) == 0.0  # (20 s: under the minimum)


def test_finalize_takes_the_finish_steps_time():
    """(SYNERGY6) finalize_task takes the complement share as its `complement` argument (run.py passes it only when > 0)."""
    import inspect

    assert inspect.signature(inner.finalize_task).parameters["complement"].default == 0.0


def test_a_mains_damage_types_raise_the_generic_reads():
    """(SYNERGY6) complements.damage_reads: Shock raises every type (hits and damage over time), Exposure Fire / Cold /
    Lightning (hits and Ignite), Withered Chaos (hits and Poison), Fully Broken Armour Physical HITS only; a type under
    GENERIC_SHARE of the main's DPS raises none; no damage, no reads."""
    from builder.search import complements

    slam = {"TotalDPS": 1000.0, "PhysicalHitAverage": 80.0, "FireHitAverage": 20.0, "IgniteDPS": 500.0}
    got = complements.damage_reads(slam)
    assert set(got) == {"Shock", "Exposure", "Armour Break", "Intimidate", "Critical Weakness"}
    assert "Physical" in got["Armour Break"] and "53%" in got["Armour Break"]  # (800 of 1,500)
    assert "47%" in got["Exposure"]  # (Fire hits 200 + Ignite 500)
    bleed = complements.damage_reads({"BleedDPS": 100.0})
    assert set(bleed) == {"Shock", "Intimidate"}  # (armour never reduces a Bleed; Critical Weakness raises hits only)
    chaos_tint = {"TotalDPS": 1000.0, "ColdHitAverage": 98.0, "ChaosHitAverage": 2.0}
    assert "Withered" not in complements.damage_reads(chaos_tint)  # (2% of its DPS: under GENERIC_SHARE)
    assert "Withered" in complements.damage_reads({"PoisonDPS": 50.0})
    assert complements.damage_reads({}) == {} and complements.damage_reads({"TotalDPS": "nan"}) == {}
    # (the main hand's hit when the skill's own field is empty: an attack)
    assert "Armour Break" in complements.damage_reads({"TotalDPS": 10.0, "MainHand.PhysicalHitAverage": 5.0})


@pytest.mark.parametrize("on", [False, True])
def test_the_generic_reads_join_the_ranking_after_the_mains_own(monkeypatch, on):
    """(SYNERGY6, POE2_SEARCH_COMPLEMENT_GENERIC) With the switch on, complement_candidates reads the main's damage from
    PoB and adds the generic states it gains from to the states ranked, never to the main's own ('core') states; a state
    the main names stays its own; off, nothing changes and PoB's damage isn't read."""
    monkeypatch.setattr(inner, "COMPLEMENT_GENERIC", on)
    seen = {}
    gems = {"Boneshatter": {"name": "Boneshatter"}}
    monkeypatch.setattr(inner.complements, "main_reads", lambda main_gems, texts=(): {"Heavy Stun": "its stats"})
    monkeypatch.setattr(inner.complements, "filled", lambda build: {})

    def relevance(pool, reads, full):
        seen["reads"] = dict(reads)
        return [SimpleNamespace(name="Stormcaller")]

    def model_order(relevant, own, core, limit):
        seen["core"] = set(core)
        return relevant

    monkeypatch.setattr(inner.complements, "relevance", relevance)
    monkeypatch.setattr(inner.complements, "model_order", model_order)

    def call(name, fields=()):
        assert on, "PoB's damage read with the switch off"
        return {"TotalDPS": 100.0, "PhysicalHitAverage": 10.0}

    build = SimpleNamespace(main_group=lambda: {"gems": [{"name": "Boneshatter"}]}, _build_texts=lambda: [], call=call)
    fake = _fake(build=build, ctx=SimpleNamespace(any_gems=gems), _side_pool=lambda: ({"Stormcaller": {}}, []),
                 _own_full_dps=lambda names: {}, _read_ranked=lambda rel, own, d, rows, st: [r.name for r in rel])
    assert inner.Search.complement_candidates(fake, float("inf")) == ["Stormcaller"]
    assert seen["core"] == {"Heavy Stun"}
    if on:
        assert set(seen["reads"]) == {"Heavy Stun", "Shock", "Armour Break", "Intimidate", "Critical Weakness"}
        assert fake.complement_reads["generic"] == ["Armour Break", "Critical Weakness", "Intimidate", "Shock"]
    else:
        assert set(seen["reads"]) == {"Heavy Stun"}


def test_intimidate_and_critical_weakness_builders_by_stat():
    """(SYNERGY6) The two new generic states' builders: any player stat holding 'intimidat' / 'critical_weakness' builds
    them, except the stun-duration line on an Intimidated enemy (a reader)."""
    from builder.search import complements

    state = {s.name: s for s in complements.STATES}
    build = lambda name, ids: complements._match(state[name].build_stats, ids)
    assert build("Intimidate", ["attacks_intimidate_on_hit_%"]) and build("Intimidate", ["nearby_enemies_are_intimidated"])
    assert not build("Intimidate", ["enemies_you_intimidate_have_stun_duration_on_self_+%"])
    assert build("Critical Weakness", ["apply_X_stacks_of_critical_weakness_on_hit"])


def test_a_melee_attack_main_reads_empowerment_from_warcries(monkeypatch):
    """(SYNERGY6; KeywordPopups 'Warcry': "Empower your subsequent Melee Attacks") complements.type_reads: a melee attack
    main reads Empowered unless its group says it can't be empowered by Warcries; a spell doesn't. A Warcry builds it."""
    from builder.search import complements

    profiles = {"Slam": (frozenset(), frozenset({"Attack", "Melee", "Slam"}), ""),
                "Bolt": (frozenset(), frozenset({"Spell", "Lightning"}), ""),
                "Lone": (frozenset({"cannot_be_empowered_by_warcries"}), frozenset({"Support"}), ""),
                "Cry": (frozenset({"warcry_empowers_next_x_melee_attacks"}), frozenset({"Warcry"}), "")}
    monkeypatch.setattr(complements, "gem_profile", lambda gem: profiles[gem["name"]])
    assert set(complements.type_reads([{"name": "Slam"}])) == {"Empowered"}
    assert complements.type_reads([{"name": "Bolt"}]) == {}
    assert complements.type_reads([{"name": "Slam"}, {"name": "Lone"}]) == {}
    assert complements.type_reads([]) == {}
    assert complements.builds({"name": "Cry"}, {"Empowered"})["Empowered"][0] == complements.EXPLICIT


def _fallback_fake(monkeypatch, after: float, rows: list[dict], payoff: list[dict] = ()):
    """(SYNERGY7) A stand-in for Search._ranked_fallback: the build scores `after` once a group is put back."""
    monkeypatch.setattr(inner, "RANKED_FALLBACK", True)
    calls = []
    build = SimpleNamespace(score=1.0, stats={}, evals=0)
    build.restore = lambda snap: (calls.append(("restore", snap)), setattr(build, "score", 1.0))
    build.set_group = lambda **kw: (calls.append(("set_group", kw["gems"][0]["name"], kw["label"])),
                                    {"index": 7, "gems": kw["gems"]})[1]
    fake = _fake(
        build=build, press_rows={"Main": {"row": 1}}, complement_rows=list(rows), payoff_rows=list(payoff),
        complement_states={"Armour Breaker": {"Armour Break": (2, "x")}},
        gems=SimpleNamespace(usable_level=lambda name: 20, buttons=lambda: ["a", "b"]),
        ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
        press_candidates=lambda: {"Armour Breaker": "row-ab", "Boneshatter": "row-bs"},
        _complement_group=lambda name, level, states: (calls.append(("complement", name, sorted(states or {}))),
                                                       {"index": 7, "gems": [{"name": name}, {"name": "Armour Break III"}]})[1],
        _side_use=lambda name, index: (1.0, "1 a second"),
        _unmodelled_in=lambda names, held=None: {})

    def press(name, rate):
        calls.append(("press", name, rate))
        build.score = after
        return after, 100.0 * after
    fake._press = press
    monkeypatch.setattr(complements, "filled", lambda b: {})
    return fake, build, calls


def test_the_ranked_fallback_is_off_by_default(monkeypatch):
    """(SYNERGY7) Without POE2_SEARCH_COMPLEMENT_RANKED_FALLBACK nothing is put back."""
    monkeypatch.setattr(inner, "RANKED_FALLBACK", False)

    class _Boom:
        def __getattr__(self, name):
            raise AssertionError(f"touched {name}")

    fake = _fake(build=_Boom(), gems=_Boom(), ctx=_Boom())
    assert inner.Search._ranked_fallback(fake, set(), {}, {}, 1.0, {}) is False and fake.ranked_fallback is None


def test_a_cut_step_keeps_the_best_ranked_candidate_not_trialled(monkeypatch):
    """(SYNERGY7, POE2T13230) No trial rose (the deadline cut them): the best ranking read that rose, among candidates not
    trialled, not set 2 and used, is put back with its state supports at its ranked rate and kept when it still rises."""
    rows = [{"name": "Leap Slam", "ranked_score": 1.30, "ranked_rate": 0.25, "uses": 0.25},  # (trialled: not again)
            {"name": "Armour Breaker", "ranked_score": 1.28, "ranked_rate": 1.0, "uses": 1.0},
            {"name": "Rolling Slam", "ranked_score": 1.29, "ranked_rate": 0.25, "uses": 0.0},  # (never used)
            {"name": "Detonate Dead", "ranked_score": 0.99, "ranked_rate": 0.25, "uses": 0.25},  # (no rise)
            {"name": "Rake", "skipped": "PoB gives it no use speed"}]
    payoff = [{"name": "Wind Blast", "ranked_score": 1.40, "ranked_rate": 1.0, "uses": 1.0}]  # (a set-2 one)
    fake, build, calls = _fallback_fake(monkeypatch, 1.27, rows, payoff)
    assert inner.Search._ranked_fallback(fake, {"Leap Slam"}, {}, {"Wind Blast": ("Bow",)}, 1.0, "snap") is True
    assert calls == [("complement", "Armour Breaker", ["Armour Break"]), ("press", "Armour Breaker", 1.0)]
    assert fake.press_rows == {"Main": {"row": 1}, "Armour Breaker": {"row": "row-ab"}}
    row = fake.ranked_fallback
    assert row["name"] == "Armour Breaker" and row["kept"] is True and row["score"] == 1.27
    assert row["gems"] == ["Armour Breaker", "Armour Break III"]


def test_a_payoff_is_put_back_bare_and_dropped_when_it_no_longer_rises(monkeypatch):
    """(SYNERGY7) A payoff candidate goes back bare (as its ranking read it); if the build no longer rises it is undone:
    the snapshot back, the press rows back."""
    fake, build, calls = _fallback_fake(monkeypatch, 1.0, [],
                                        [{"name": "Boneshatter", "ranked_score": 1.1, "ranked_rate": 1.0, "uses": 1.0}])
    assert inner.Search._ranked_fallback(fake, set(), {}, {}, 1.0, "snap") is False
    assert calls == [("set_group", "Boneshatter", inner.PAYOFF_LABEL), ("press", "Boneshatter", 1.0),
                     ("restore", "snap")]
    assert fake.press_rows == {"Main": {"row": 1}} and fake.ranked_fallback["kept"] is False


def test_the_ranked_fallback_holds_the_button_cap_and_the_unmodelled_consumes(monkeypatch):
    """(SYNERGY7) Put back over the request's button cap, or holding a consume our models never end: not kept."""
    rows = [{"name": "Armour Breaker", "ranked_score": 1.2, "ranked_rate": 1.0, "uses": 1.0}]
    fake, build, calls = _fallback_fake(monkeypatch, 1.2, rows)
    fake.ctx.request.max_buttons = 1
    assert inner.Search._ranked_fallback(fake, set(), {}, {}, 1.0, "snap") is False
    assert fake.ranked_fallback["fits"] is False and calls[-1] == ("restore", "snap")
    fake, build, calls = _fallback_fake(monkeypatch, 1.2, rows)
    fake._unmodelled_in = lambda names, held=None: {"consume_x": "Armour Break"}
    assert inner.Search._ranked_fallback(fake, set(), {}, {}, 1.0, "snap") is False
    assert fake.ranked_fallback["unmodelled"] == {"consume_x": "Armour Break"}
