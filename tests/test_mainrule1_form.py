"""(MAINRULE1's form tests, REWRITTEN by MAINRULE2; THE USER 19 Dec 2026, the later ruling: "a user-required skill is
something the build must include ... it doesn't seem like we need separate categories for skills") The request form has
ONE skill list, the Skills row's required skills (pickerItems("skills"): item- and passive-granted skills included,
memory item-granted-skills-selectable): no Main skill box, no "More main skills". An older request's main_skill /
main_skills load as required skills. Source checks of builder/web/static, and the request a Continue run rebuilds."""
from __future__ import annotations

from pathlib import Path

from builder.request.schema import BuildRequest

STATIC = Path(__file__).resolve().parents[1] / "builder" / "web" / "static"
JS = (STATIC / "app.js").read_text(encoding="utf-8")
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
SHELL = (STATIC / "shell.js").read_text(encoding="utf-8")


def test_the_form_sends_no_main_skill():
    """(was test_the_form_sends_every_named_main)"""
    assert 'id="main_skill"' not in HTML and '$("main_skill")' not in JS and '$("main_skill")' not in SHELL
    assert "main_skills: namedMains()," not in JS and 'main_skill: text("main_skill"),' not in JS
    assert "function pinnedSkills() {\n  return [...new Set(choices.require.skills)];" in JS


def test_no_more_main_skills_picker_and_old_mains_reload_as_required():
    """(was test_more_main_skills_uses_the_same_skill_list_and_reloads)"""
    assert "function renderExtraMains()" not in JS and "extraMains" not in JS
    assert ("if (mode === \"require\") choices.require.skills = [...new Set([...legacyMains(request), "
            "...choices.require.skills])];") in JS
    assert "[request.main_skill, ...(request.main_skills || [])]" in JS
    # the Skills row's picker is the one skill list (granted skills included)
    assert "items: () => pickerItems(key)" in JS


def test_no_skill_card_is_a_main_card():
    """(was test_every_named_main_gets_a_main_card_and_its_pins)"""
    assert "holder.replaceChildren(...skills.map((name) => skillCard(name, false)));" in JS


def test_a_form_request_with_old_mains_round_trips():
    """(was test_a_form_request_with_several_mains_round_trips)"""
    sent = {"main_skill": "Sandblast", "main_skills": ["Sandblast", "Cyclone"], "require": {"skills": ["Cyclone"]},
            "skill_supports": [{"skill": "Cyclone", "supports": ["Rage"]}]}
    r = BuildRequest.model_validate(sent)
    assert r.main_skills == [] and r.main_skill is None and r.require.skills == ["Sandblast", "Cyclone"]
    back = BuildRequest.model_validate(r.model_dump(mode="json"))  # (a saved request reloaded, a Continue run)
    assert back.require.skills == ["Sandblast", "Cyclone"] and back.main_skill is None


def test_the_results_page_draws_the_share_table_flags_and_variants():
    start = JS.index("function requiredSkillsView(view)")
    body = JS[start: JS.index("function alternativeAdvice(a)")]
    assert "view.flagged" in body and "view.variants" in body and '"Damage by skill"' in body
    assert "a flag, not a failure" in body


def test_a_continue_run_keeps_its_central_skill_not_as_a_requirement():
    from builder.web.app import continued_request

    result = {"code": "x", "request": {"name": "R", "require": {"skills": ["Herald of Ash"]}},
              "skeleton": {"main_skill": "Spark"}, "dps": {"full": 10.0}}
    r = continued_request(result, "r.json", 5, None)
    assert r.origin.central_skill == "Spark" and r.require.skills == ["Herald of Ash"] and r.main_skill is None
