"""(MAINRULE1; THE USER 19 Dec: several main skills may be named) The request form names several mains: the Main skill
box holds the first, "More main skills" (the same skill list: pickerItems("skills"), item- and passive-granted skills
included, memory item-granted-skills-selectable) the rest, and the request carries main_skills. Source checks of
builder/web/static/app.js, and the request a Continue run rebuilds keeps every named main."""
from __future__ import annotations

from pathlib import Path

from builder.request.schema import BuildRequest

JS = (Path(__file__).resolve().parents[1] / "builder" / "web" / "static" / "app.js").read_text(encoding="utf-8")


def test_the_form_sends_every_named_main():
    assert "main_skills: namedMains()," in JS
    assert 'main_skill: text("main_skill"),' in JS  # (the first main, as before)
    assert 'return [...new Set((main ? [main] : []).concat(extraMains))];' in JS


def test_more_main_skills_uses_the_same_skill_list_and_reloads():
    start = JS.index("function renderExtraMains()")
    body = JS[start: JS.index("function drawExtraMains()")]
    assert 'items: () => pickerItems("skills"), kind: "gem"' in body  # (the Main skill box's list: granted skills too)
    assert "choices.forbid.skills" in body  # (a banned skill can't be a main, as the Main skill box)
    assert "renderExtraMains();" in JS
    assert 'extraMains = (request.main_skills || []).filter((n) => n && n !== request.main_skill);' in JS


def test_every_named_main_gets_a_main_card_and_its_pins():
    assert "const mains = namedMains();\n  holder.replaceChildren(...skills.map((name) => skillCard(name, mains.includes(name))));" in JS
    assert "const required = choices.require.skills.filter((name) => !mains.includes(name));" in JS


def test_a_form_request_with_several_mains_round_trips():
    sent = {"main_skill": "Sandblast", "main_skills": ["Sandblast", "Cyclone"], "require": {"skills": ["Cyclone"]},
            "skill_supports": [{"skill": "Cyclone", "supports": ["Rage"]}]}
    r = BuildRequest.model_validate(sent)
    assert r.main_skills == ["Sandblast", "Cyclone"] and r.require.skills == ["Cyclone", "Sandblast"]
    back = BuildRequest.model_validate(r.model_dump(mode="json"))  # (a saved request reloaded, a Continue run)
    assert back.main_skills == ["Sandblast", "Cyclone"] and back.main_skill == "Sandblast"
