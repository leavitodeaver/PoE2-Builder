"""MAINRULE3 row 3: the manager's decisions on MAINRULE2's three questions (19 Dec; THE USER may overrule,
OPEN_QUESTIONS.md). Pure tests.
- Q1: a required skill the screen won't try as the central skill stays a side skill, and its variant line says why
  ("Not tried as the central skill: <reason>"), never a bare "No variant"; a known overcount comes first.
- Q2: a required skill with no damage of its own is still flagged: "deals no damage in this build", with what it
  enables (its involvement rows).
- Q3: a Continue run may change its central skill, and the result says so plainly with both numbers."""
from __future__ import annotations

from types import SimpleNamespace

from builder.request.schema import BuildRequest
from builder.search import involvement, run, skeletons


def _ctx(gems=None, all_gems=None):
    return SimpleNamespace(gems=gems or {}, all_gems=all_gems or {}, data=SimpleNamespace(gems=[]))


def test_q1_the_hold_reason_puts_a_known_overcount_first(monkeypatch):
    monkeypatch.setitem(skeletons.SCREEN_HELD, "Shroud", "isn't offered as the main skill for now: Hotfix 4")
    assert skeletons.central_hold(_ctx(), "Shroud") == "Shroud isn't offered as the main skill for now: Hotfix 4"
    assert skeletons.central_hold(_ctx(), "Living Bomb").startswith("Living Bomb isn't offered as the main skill yet")
    meta = {"Cast on Critical": {"skillTypes": ["Meta"], "support": False}}
    assert "meta skill" in skeletons.central_hold(_ctx(gems=meta), "Cast on Critical")


def test_q1_an_untriggered_granted_skill_says_its_rate_would_be_a_guess(monkeypatch):
    gem = {"name": "Ancestral Spirits", "skillTypes": ["Triggered"], "grantedEffectId": "X", "support": False}
    ctx = SimpleNamespace(gems={}, all_gems={"Ancestral Spirits": gem}, data=SimpleNamespace(gems=[gem]))
    assert "nothing models that trigger yet" in skeletons.central_hold(ctx, "Ancestral Spirits")


def _inv(rows, required, per=None):
    return {**involvement.report(rows, required), "skills": involvement.skill_table(rows, required), "per": per or {}}


def test_q1_a_flagged_skill_never_tried_says_why_not_no_variant():
    rows = [{"name": "Ancestral Spirits", "dps": 10.0, "weight": 1.0, "why": "its own"},
            {"name": "Cyclone", "dps": 900.0, "weight": 0.0, "why": "on its own"}]
    why = "something else triggers Ancestral Spirits, and nothing models that trigger yet"
    out = run.required_skills_view(["Ancestral Spirits"], _inv(rows, ["Ancestral Spirits"]), None, {"dps": 910.0},
                                   {"Ancestral Spirits": why})
    variant = out["view"]["variants"]["Ancestral Spirits"]
    assert variant["found"] is False and variant["tried"] is False
    assert f"Not tried as the central skill: {why}." in out["lines"][0] and "No variant" not in out["lines"][0]
    # tried in the screen (no hold): the old "No variant" line stays
    plain = run.required_skills_view(["Ancestral Spirits"], _inv(rows, ["Ancestral Spirits"]), None, {"dps": 910.0})
    assert "No variant" in plain["lines"][0]


def test_q2_a_required_skill_with_no_damage_is_flagged_with_what_it_enables():
    """THE USER holds Gladiator's Prowess for Ready Stance (memory skill-roles-not-utility): the flag shows it."""
    rows = [{"name": "Gladiator's Prowess", "dps": 0.0, "weight": 1.0, "why": ""},
            {"name": "Cyclone", "dps": 900.0, "weight": 0.0, "why": "on its own"}]
    per = {"Gladiator's Prowess": {"weights": {
        "Gladiator's Prowess": [1.0, "the main skill's own damage"],
        "Ready Stance": [1.0, "in Gladiator's Prowess's own group (a skill its group triggers or grants)"],
        "Cyclone": [0.0, "deals its damage on its own"]}}}
    inv = _inv(rows, ["Gladiator's Prowess"], per)
    assert involvement.enables(inv, "Gladiator's Prowess") == [
        ("Ready Stance", "in Gladiator's Prowess's own group (a skill its group triggers or grants)")]
    out = run.required_skills_view(["Gladiator's Prowess"], inv, None, {"dps": 900.0})
    assert out["view"]["flagged"] == ["Gladiator's Prowess"]
    line = out["lines"][0]
    assert "deals no damage in this build" in line and "Ready Stance" in line
    assert "doesn't yet model what you use it for" in line
    nothing = run.required_skills_view(["Gladiator's Prowess"], _inv(rows, ["Gladiator's Prowess"]), None, {"dps": 900.0})
    assert "Nothing in this build reads it as triggering, granting or priming another skill" in nothing["lines"][0]


def test_q3_a_continue_run_that_changes_its_central_skill_says_so_with_both_numbers():
    # (a stand-in: a real Continue request also carries the continued build's code)
    request = SimpleNamespace(origin=SimpleNamespace(central_skill="Spark"), require=SimpleNamespace(skills=[]))
    seed = {"skeleton": {"main_skill": "Spark"}, "dps": 10_000.0}
    final = {"skeleton": {"main_skill": "Frost Bomb"}, "dps": 12_500.0}
    note = run.main_change_note(request, seed, final)
    assert note.startswith("Central skill (the one the build is set up around): Frost Bomb instead of the continued "
                           "build's Spark (12,500 DPS against 10,000 for the continued build on Spark, scored here, +25%).")
    assert "A Continue run starts from Spark but may change the central skill" in note
    required = SimpleNamespace(origin=request.origin, require=SimpleNamespace(skills=["Spark"]))
    assert "Spark is a required skill, so it stays in the build beside Frost Bomb" in run.main_change_note(
        required, seed, final)
    assert run.main_change_note(request, seed, {**final, "skeleton": {"main_skill": "Spark"}}) is None


def test_row4_a_gate_reference_is_scored_around_its_own_main(monkeypatch):
    """(MAINRULE3 row 4) gate4.reference_request's main_skill folds into the required skills (MAINRULE2), so
    reference_skeleton read None: the import path took the code's SAVED main (a SEARCH46 reference whose saved main deals
    nothing lost its damaging group) and the fallback enumerated [None]. The reference's own main is now the hint."""
    import importlib.util
    import types

    from builder import ROOT
    from builder.search import inner, skeletons as sk

    spec = importlib.util.spec_from_file_location("gate4", ROOT / "benchmarks" / "gate4.py")
    gate4 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate4)
    request = BuildRequest(main_skill="Ice Nova", require={"passives": []})
    assert request.main_skill is None and gate4.reference_central(request) == "Ice Nova"
    seen = []
    monkeypatch.setattr("builder.search.context.context_for",
                        lambda payload: types.SimpleNamespace(request=types.SimpleNamespace(main_skill=None)))
    monkeypatch.setattr(gate4, "Context", lambda payload: None)
    monkeypatch.setattr(inner, "code_skeleton", lambda engine, ctx, xml, central=None: seen.append(central) or (None, ["ruled out"]))
    monkeypatch.setattr(sk, "enumerate_skeletons", lambda ctx, names: (seen.append(names) or ["enumerated"], []))
    assert gate4.reference_skeleton(None, {}, "<xml/>", "Ice Nova") == "enumerated"
    assert seen == ["Ice Nova", ["Ice Nova"]]


def _screen_run(monkeypatch, answer):
    """A Run over a Stormweaver request requiring Spark, its screen answered by `answer(skeletons) -> entries or None`."""
    from builder.search import run as run_module

    request = BuildRequest(name="spark", level=90, class_name="Sorceress", ascendancies=["Stormweaver"],
                           require={"skills": ["Spark"]})
    r = run_module.Run(request, seconds=60.0, workers=1)
    seen: list[list[dict]] = []

    class Pool:
        def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
            out = []
            for _, args in tasks:
                seen.append(args["skeletons"])
                out.append(answer(args["skeletons"]))
            return out

    monkeypatch.setattr(r, "warm_workers", lambda pool, purpose="": None)
    return r, r.skeletons(Pool()), seen


def _entries(skeletons, ranks):
    return [{"skeleton": s, "dps": ranks.get(s["main_skill"], 0.0), "rank": ranks.get(s["main_skill"], 0.0)}
            for s in skeletons]


def test_the_required_skills_setups_are_screened_first(monkeypatch):
    """POE2T35273 (bt03): 9 of 683 setups screened in 480 s never reached the required Skeletal Warrior."""
    r, _, seen = _screen_run(monkeypatch, lambda sks: _entries(sks, {"Spark": 5.0, "Arc": 900.0}))
    assert seen[0][0]["main_skill"] == "Spark"
    first = [s["main_skill"] for chunk in seen for s in chunk]
    assert first.index("Spark") < min(i for i, n in enumerate(first) if n != "Spark")
    assert all(n == "Spark" for n in first[:first.count("Spark")])


def test_a_required_skill_the_screen_never_reached_says_so(monkeypatch):
    r, _, _ = _screen_run(monkeypatch, lambda sks: None if any(s["main_skill"] == "Spark" for s in sks)
                          else _entries(sks, {"Arc": 900.0}))
    assert "the skill screen's time ran out before it reached Spark" in r.not_central["Spark"]


def test_the_best_screened_required_skill_joins_the_shortlist(monkeypatch):
    from builder.search import run as run_module

    monkeypatch.setattr(run_module, "SHORTLIST_SKILLS", 1)
    r, _, _ = _screen_run(monkeypatch, lambda sks: _entries(sks, {"Spark": 5.0, "Arc": 900.0}))
    assert r.payload["screen_shortlist"] == ["Arc", "Spark"]
    assert any(n.startswith("Spark (required) is also searched as the central skill") for n in r.notes)
