"""GEMR24 row 2 (GEMR23's FOR SEARCH): a starved main whose resource only a TWO-skill chain makes (Eviscerate's Frenzy:
Engage grants it only on hitting a Parried enemy, so it needs a Parry maker) now gets SYNERGY4's chain round inside the
starved step (inner.STARVED_CHAINS), run only when no single feeder rose. And complements' Parried row no longer counts
Engage / Disengage (consume_parry_debuff_..., base_cannot_apply_parried) as Parried MAKERS, which hid the chain.
Pure: game tables + stand-ins, no PoB engine."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import complements, inner
from tests.test_synergy1_complements import _fake, _step_build

@pytest.fixture(scope="module")
def gems() -> dict[str, dict]:
    """The 1.0 gems as the search reads them (Context.any_gems: 1.0's Engage / Disengage aren't in the 0.5 export)."""
    if complements._tables() is None:
        pytest.skip("no extracted game tables in this checkout (data/)")
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    return Context(make_payload(BuildRequest(main_skill="Eviscerate"))).any_gems


def test_parried_makers_are_the_skills_that_apply_parry(gems):
    states = {"Parried", "Frenzy Charges"}
    for name in ("Engage", "Disengage"):
        if name in gems:
            assert "Parried" not in complements.builds(gems[name], states)
            assert "Parried" in complements.main_reads([gems[name]])
    assert "Parried" in complements.builds(gems["Parry"], states)


def test_engage_chains_with_a_parry_maker(gems):
    if "Engage" not in gems:
        pytest.skip("no Engage in this gems.json")
    pool = {n: gems[n] for n in ("Parry", "Fireball", "Engage") if n in gems}
    build = SimpleNamespace(enemy_shares={}, ailment_uptimes={})
    fake = _fake(build=build, ctx=SimpleNamespace(any_gems=gems), _side_pool=lambda: (pool, []),
                 _own_full_dps=lambda names: {n: 0.0 for n in names})
    pairs = inner.Search.chain_candidates(fake, float("inf"),
                                          [("Engage", inner.COMPLEMENT_LABEL, {"Frenzy Charges": (2, "frenzy")})])
    assert [p["second"] for p in pairs] == ["Parry"] and "Parried" in pairs[0]["open"]


@pytest.mark.parametrize("on", [True, False])
def test_the_starved_rankings_turn_the_chain_on_with_the_switch_and_put_it_back(monkeypatch, on):
    monkeypatch.setattr(inner, "STARVED_CHAINS", on)
    monkeypatch.setattr(inner, "SETUP_CHAIN", False)
    with inner._starved_rankings():
        assert inner.SETUP_CHAIN is on and inner._CHAIN_ONLY_IF_NO_SINGLE is True and inner.SIDE_PRESS is False
    assert inner.SETUP_CHAIN is False and inner._CHAIN_ONLY_IF_NO_SINGLE is False


def _fake_step(build, single, chain_calls):
    def press_round(deadline, only=None):
        build.score = single

    def chain_round(deadline, before, snap, bar):
        chain_calls.append(bar)
        build.score = 3.0
        return True

    return _fake(build=build, ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None)),
                 gems=SimpleNamespace(usable_level=lambda n: 20, buttons=lambda: []),
                 complement_candidates=lambda deadline, skip=frozenset(): ["Engage"],
                 settle=lambda: None, press_round=press_round, _side_use=lambda n, i: (0.5, "chosen"),
                 _complement_group=lambda n, lv, st: build.set_group(gems=[{"name": n}], label=inner.COMPLEMENT_LABEL),
                 _pressed_for_supports=lambda n, i: False, _complement_supports=lambda index, deadline: (0, None),
                 _unmodelled_in=lambda names, held=None: {}, _press_from=lambda name, pre: None,
                 _chain_round=chain_round)


@pytest.mark.parametrize("single, chained", [(1.0, True), (2.0, False)])
def test_in_the_starved_step_the_chain_runs_only_when_no_single_feeder_rose(monkeypatch, single, chained):
    monkeypatch.setattr(inner, "STARVED_CHAINS", True)
    calls, chain_calls = [], []
    build = _step_build(calls)
    fake = _fake_step(build, single, chain_calls)
    with inner._starved_rankings():
        inner.Search._side_press_trials(fake, float("inf"))
    assert bool(chain_calls) is chained
    assert build.score == (3.0 if chained else 2.0)


def test_in_the_starved_step_a_first_step_chains_only_through_what_its_maker_stat_reads(gems, monkeypatch):
    """(POE2T31373) Rending Dash reads Bleed, but its Frenzy doesn't wait on it: no chain through Bleed in the starved
    step; Engage's Frenzy stat reads Parried: a Parry maker. Outside the starved step both still chain (SYNERGY4)."""
    if "Engage" not in gems or "Rending Dash" not in gems:
        pytest.skip("no Engage / Rending Dash in these gems")
    pool = {n: gems[n] for n in ("Parry", "Perforate", "Engage", "Rending Dash") if n in gems}
    build = SimpleNamespace(enemy_shares={}, ailment_uptimes={})
    fake = _fake(build=build, ctx=SimpleNamespace(any_gems=gems), _side_pool=lambda: (pool, []),
                 _own_full_dps=lambda names: {n: 0.0 for n in names})
    want = {"Frenzy Charges"}
    firsts = [(n, inner.COMPLEMENT_LABEL, complements.builds(gems[n], want)) for n in ("Rending Dash", "Engage")]
    monkeypatch.setattr(inner, "_CHAIN_ONLY_IF_NO_SINGLE", True)
    pairs = inner.Search.chain_candidates(fake, float("inf"), firsts)
    assert {(p["first"], p["second"]) for p in pairs} == {("Engage", "Parry")}
    monkeypatch.setattr(inner, "_CHAIN_ONLY_IF_NO_SINGLE", False)
    pairs = inner.Search.chain_candidates(fake, float("inf"), firsts)
    assert {p["first"] for p in pairs} == {"Rending Dash", "Engage"}


def test_the_screen_gives_the_chain_its_own_box(monkeypatch):
    seen = []
    search = SimpleNamespace(starved_finish=lambda deadline: seen.append(deadline - inner.clock.now()),
                             starved_row={}, build=SimpleNamespace(groups=lambda: []))
    monkeypatch.setattr(inner.Search, "starved_reads", lambda self: {"Frenzy Charges": "x"})
    for on in (True, False):
        monkeypatch.setattr(inner, "STARVED_CHAINS", on)
        inner.screen_feeder(search)
    assert seen[0] == pytest.approx(inner.FREE_MAIN_FEEDER_SECONDS + inner.STARVED_CHAIN_SECONDS, abs=1.0)
    assert seen[1] == pytest.approx(inner.FREE_MAIN_FEEDER_SECONDS, abs=1.0)
