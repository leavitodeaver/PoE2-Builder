"""THE USER, 14 Dec 2026: "I can't choose tear through reality in the optimizer. this is a bad oversight, if any
item-granted skill can't be selected as a main or secondary skill". Every skill an obtainable unique, passive or weapon
base grants is offered by the form (not in /api/options' unobtainable list), even when its free gem copy is gone, and
the search still never sockets it as an ordinary gem: it brings its source."""
from __future__ import annotations

from builder.request.schema import BuildRequest


def test_every_granted_skill_is_selectable_in_the_form():
    from builder.web import app as web

    shown = web.form_data()
    hidden = web.unobtainable_names(shown)["skills"]
    granted = web.granted_skill_names(shown)
    stuck = sorted(name for name in hidden if name in granted)
    assert not stuck, f"granted skills the form hides: {stuck}"
    # Solar Orb's free gem copy is gone (a Pyrophyte Staff's own skill), but the staff grants it: offered
    if "Solar Orb" in web.data.active_skills:
        assert "Solar Orb" not in hidden


def test_a_granted_main_is_never_socketed_and_comes_with_its_source():
    from builder.search.context import Context, make_payload
    from builder.web import app as web

    if "Tear Through Reality" not in web.data.active_skills:  # (the 1.0 overlay / preview data not in use here)
        return
    request = BuildRequest(class_name="Monk", main_skill="Tear Through Reality", level=95,
                           require={"uniques": ["Benevolence"]})
    ctx = Context(make_payload(request))
    assert "Tear Through Reality" not in ctx.gems  # never an ordinary socketed gem
    assert ctx.skill_source("Tear Through Reality") == ("unique", "Benevolence", None)
