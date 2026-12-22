"""MECHR61 row 2 (an OVERCOUNT): every reader of a Snap's, Frost Bomb's or Living Bomb's Remnants outside Full DPS pays for
the presses that make them, once, and the search chooses how often to press them by the full score."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions as A
from builder.search import conditions, press_charge
from builder.search.inner import Search

FROST, BOMB, SNAP = "Frost Bomb", "Living Bomb", "Snap"


def test_which_presses_make_an_infusion():
    names = {FROST, BOMB, SNAP, "Orb of Storms", "Arc"}
    assert A.infusion_makers(names, [], {"Cold"}) == {FROST, SNAP}
    assert A.infusion_makers(names, [], {"Fire"}) == {BOMB, SNAP}
    assert A.infusion_makers({FROST}, [], {"Lightning"}) == set()
    assert A.infusion_makers({FROST, BOMB}, []) == {FROST, BOMB}  # (any Infusion)
    # Elemental Equilibrium: Fire to Lightning, Lightning to Cold, Cold to Fire
    shifted = ["Create Lightning Infusion Remnants instead of Fire"]
    assert A.infusion_makers({FROST, BOMB}, shifted, {"Lightning"}) == {BOMB}
    other = ["25% chance when collecting an Elemental Infusion to gain another different Elemental Infusion"]
    assert A.OTHER_INFUSION.search(other[0]) and A.infusion_makers({FROST}, other, {"Lightning"}) == {FROST}


def build_of(groups=(), **more):
    main = {"index": 1, "gems": [{"name": "Arc", "enabled": True}], "enabled": True}
    side = [{"index": i, "enabled": True, "fullDPS": False, "gems": [{"name": n, "enabled": True}], **extra}
            for i, (n, extra) in enumerate(groups, start=2)]
    return SimpleNamespace(groups=lambda: [main, *side], main_group=lambda: main, objective=SimpleNamespace(**more),
                           ctx=SimpleNamespace(gems={}, all_gems={}), call=lambda what, **kw: {"lines": []}, remnant_part={})


def assume(build, monkeypatch, seconds=0.5):
    a = A.Assumptions.__new__(A.Assumptions)
    a.build, a.infused, a.press_busy, a.remnants_fed = build, None, 0.0, False
    a.main_skill = lambda: "Arc"
    monkeypatch.setattr(A, "press_seconds_of", lambda b, s: seconds)
    monkeypatch.setattr(A, "living_bomb_of", lambda b, s: (0.2, "seeds"))
    monkeypatch.setattr(A, "snap_stats", lambda b: {})
    monkeypatch.setattr(A, "snap_found", lambda stats, rate: (1.0, ""))
    monkeypatch.setattr(A, "pressed_group", lambda g, gems, all_gems=None: bool(g.get("fullDPS")))
    return a


def rows(*names):
    return [{"name": n, "group": i, "disabled": False} for i, n in enumerate(names, start=2)]


def charged(a, skills):
    """One pass's charge: {source: presses a second} and the main skill's time."""
    wanted = a.remnants_wanted()
    mods, notes = a.remnants_charge(skills, "Arc", wanted) if wanted else ([], [])
    return dict(getattr(a.build, A.REMNANT_PRESS_OFFERED)), notes[0]["value"] if notes else 0.0


def test_a_source_nothing_reads_is_not_charged(monkeypatch):
    a = assume(build_of([(FROST, {})]), monkeypatch)
    a.remnants_start(rows(FROST))
    assert a.remnants_wanted() == set() and charged(a, rows(FROST)) == ({}, 0.0)


def test_the_source_read_is_charged_and_no_other(monkeypatch):
    skills = rows(FROST, BOMB)
    a = assume(build_of([(FROST, {}), (BOMB, {})]), monkeypatch)
    a.remnants_start(skills)
    A.remnants_read(a.build, {BOMB, "Orb of Storms"})
    offered, busy = charged(a, skills)
    assert offered == {BOMB: 0.2} and busy == pytest.approx(0.2 * 0.5)
    assert press_charge.own(a.build, BOMB).uses == 0.2 and press_charge.own(a.build, FROST) is None


def test_the_conditions_readers_pay_a_pass_later_and_only_while_they_read(monkeypatch):
    skills = rows(BOMB)
    a = assume(build_of([(BOMB, {})]), monkeypatch)
    a.remnants_start(skills)
    assert charged(a, skills)[1] == 0.0
    A.remnants_read(a.build, {BOMB})  # (the resolver, after the models pass)
    a.remnants_start(skills)
    assert charged(a, skills)[1] > 0  # (nothing in the pass itself read it)
    a.remnants_start(skills)  # (and no reader since: its line or skill is gone)
    assert charged(a, skills)[1] == 0.0


def test_the_presses_chosen_are_the_presses_charged(monkeypatch):
    skills = rows(BOMB)
    a = assume(build_of([(BOMB, {})], **{A.REMNANT_PRESS: {BOMB: 0.25}}), monkeypatch)
    a.remnants_start(skills)
    A.remnants_read(a.build, {BOMB})
    assert a.build.remnant_part == {BOMB: 0.25} and A.source_fit(a.build, BOMB) == 0.25
    assert charged(a, skills)[1] == pytest.approx(0.25 * 0.2 * 0.5)


def test_one_in_full_dps_is_press_models(monkeypatch):
    skills = rows(BOMB)
    a = assume(build_of([(BOMB, {"fullDPS": True})], **{A.REMNANT_PRESS: {BOMB: 0.25}}), monkeypatch)
    a.remnants_start(skills)
    A.remnants_read(a.build, {BOMB})
    assert a.build.remnant_part == {} and charged(a, skills) == ({}, 0.0) and press_charge.own(a.build, BOMB) is None


def test_a_chosen_infused_sets_sources_stay_pressed_and_are_not_offered(monkeypatch):
    skills = rows(FROST, BOMB)
    a = assume(build_of([(FROST, {}), (BOMB, {})]), monkeypatch)
    a.infused = {"label": "Fire-Infused", "factor": 1.0, "share": 0.5}
    a.remnants_start(skills)
    offered, busy = charged(a, skills)
    assert offered == {} and busy == pytest.approx(0.2 * 0.5)  # (the Living Bomb's time, not the Frost Bomb's)


def test_the_conditions_supply_says_what_it_read(monkeypatch):
    build = build_of([(BOMB, {})])
    a = assume(build, monkeypatch)
    a.remnants_start(rows(BOMB))
    build.call = lambda what, **kw: {"skills": rows(BOMB, FROST)} if what == "activeSkills" else {"input": {}, "lines": []}
    monkeypatch.setattr(A, "infusion_supply", lambda *x, **k: ({"Fire": 0.2}, []))
    monkeypatch.setattr(A, "still_far", lambda *x, **k: False)
    monkeypatch.setattr(A.models, "remnant_delays", lambda b: {})
    monkeypatch.setattr(conditions, "selfless_skills", lambda groups: set())
    from builder.search import r10_models10
    monkeypatch.setattr(r10_models10, "mana_flask_infusions", lambda b, lines: (0.0, ""))
    c = conditions.Conditions.__new__(conditions.Conditions)
    c.build, c.found_uptimes = build, {}
    c._infusion_supply([], bomb=True, elements={"Fire"})
    assert build.remnant_reads["now"] == {BOMB}
    c._infusion_supply([], bomb=True, elements={"Cold"})
    assert build.remnant_reads["now"] == {BOMB, FROST}


def search_of(score_at, start=None):
    """A Search whose score is `score_at`(the Living Bomb's part), offered it."""
    objective = SimpleNamespace(**({A.REMNANT_PRESS: start} if start else {}), dps=lambda stats: stats["d"])
    build = SimpleNamespace(objective=objective, **{A.REMNANT_PRESS_OFFERED: {BOMB: 0.2}})
    s = Search.__new__(Search)
    s.build, s.play_notes, s.settles = build, {}, 0

    def settle():
        part = (getattr(objective, A.REMNANT_PRESS, None) or {}).get(BOMB, 1.0)
        build.score, build.stats = score_at(part), {"d": score_at(part)}
        s.settles += 1
    s.settle = settle
    s._guarded_rest = lambda label="", passes=None: (settle(), (build.score, build.stats["d"]))[1]
    settle()
    return s


@pytest.mark.parametrize("score_at, kept", [
    (lambda p: 100 - 10 * p, {BOMB: 0.0}),  # (worth nothing: never pressed)
    (lambda p: 100.0, {BOMB: 0.0}),  # (a tie: the fewer presses)
    (lambda p: 100 + 50 * p, {}),  # (worth every press: the default, no choice kept)
    (lambda p: 100 + 40 * min(p, 0.25) - 10 * p, {BOMB: 0.25}),  # (enough at a quarter of them)
])
def test_the_search_presses_as_often_as_pays(score_at, kept):
    s = search_of(score_at)
    s.choose_remnant_press()
    assert getattr(s.build.objective, A.REMNANT_PRESS) == kept
    assert s.build.score == pytest.approx(score_at(kept.get(BOMB, 1.0)))
    assert "never pressed 100 DPS" in s.play_notes[A.REMNANT_PRESS]["basis"]


def test_a_rate_too_low_rises():
    s = search_of(lambda p: 100 + 50 * p, start={BOMB: 0.1})
    assert s.choose_remnant_press() and s.build.objective.remnant_press == {}


def test_a_choice_for_a_source_nothing_offers_goes():
    s = search_of(lambda p: 100.0, start={BOMB: 0.1})
    setattr(s.build, A.REMNANT_PRESS_OFFERED, {})
    assert s.choose_remnant_press() and s.build.objective.remnant_press == {} and not s.play_notes


def test_a_models_pass_with_no_conditions_pass_before_it_still_charges_what_they_read(monkeypatch):
    """(MECHR62, AUDIT108 A67-534: Arc + Snap, settled 483,430, read 550,366 after one apply() and was delivered so)"""
    a = assume(build_of([(BOMB, {})]), monkeypatch)
    build, skills = a.build, rows(BOMB)
    with A.condition_reads(build):  # (Conditions.resolve, before the first pass: no register yet)
        A.remnants_read(build, {BOMB})
    for _ in range(4):  # (the uptime weighing, the guide, the finish's rest: passes one after another)
        a.remnants_start(skills)
        assert charged(a, skills) == ({BOMB: pytest.approx(0.2)}, pytest.approx(0.1))
    with A.condition_reads(build):  # (the next resolve reads it no more)
        pass
    a.remnants_start(skills)
    assert charged(a, skills) == ({}, 0.0)


def test_a_resolve_leaves_what_the_models_read_alone(monkeypatch):
    a = assume(build_of([(BOMB, {}), (FROST, {})]), monkeypatch)
    a.remnants_start(rows(BOMB, FROST))
    A.remnants_read(a.build, {BOMB})
    with A.condition_reads(a.build):
        A.remnants_read(a.build, {FROST})
    assert (a.build.remnant_reads["now"], a.build.remnant_reads["conditions"]) == ({BOMB}, {FROST})
    with pytest.raises(ZeroDivisionError), A.condition_reads(a.build):  # (evidence that fails: the last reading stays)
        1 / 0
    assert (a.build.remnant_reads["now"], a.build.remnant_reads["conditions"]) == ({BOMB}, {FROST})
    a.remnants_start(rows(BOMB, FROST))
    assert a.remnants_wanted() == {BOMB, FROST}


def test_conditions_resolve_reads_its_evidence_as_the_conditions(monkeypatch):
    build = SimpleNamespace()
    c = conditions.Conditions.__new__(conditions.Conditions)
    c.build = build

    def evidence():
        A.remnants_read(build, {BOMB})
        raise StopIteration
    c.evidence = evidence
    monkeypatch.setattr(A, "condition_reads", lambda b, real=A.condition_reads: seen.append(b) or real(b))
    seen = []
    with pytest.raises(StopIteration):
        c.resolve()
    assert seen == [build]
