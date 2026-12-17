"""(FIXUP10; the manager 17 Dec 09:10, from GEMR24) PoB's FindSkillGem calls a name two gem entries share "Ambiguous"
(Rending Dash, Dagger Stab over the 1.0 overlay), so a pasted text group ('Rending Dash 20/0 1') bound nothing and the
skill fell back to Punch. bridge.disambiguatePaste (FIXUP6 / FIXUP7 8947a9b0a) gives such a line PoB's own skillId
prefix. No production path pastes text (the search adds groups with setGroup, which binds the gem data; PoB's save
writes gemId / variantId / skillId, and its load binds by them): this guards the text form and the export round trip.
Real PoB (POE2T31715: both shared names bind by text, and all six round trips came back the same)."""
from __future__ import annotations

import faulthandler

import pytest

SHARED = ["Rending Dash", "Dagger Stab"]


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def bound(engine) -> list[list[str]]:
    return [[g["name"] for g in group["gems"]] + [s["name"] for s in group.get("skills") or []]
            for group in engine.call("groups")["groups"]]


@pytest.mark.parametrize("name", SHARED)
def test_a_shared_name_pasted_as_text_binds_its_own_skill(engine, name):
    engine.call("newBuild")
    if "Ambiguous" not in str(engine.call("findGems", names=[name])[name]):
        pytest.skip(f"{name} isn't shared in this PoB data: the case doesn't arise")
    engine.call("addSkillGroup", text=f"{name} 20/0 1", main=True)
    assert bound(engine) == [[name, name]]


@pytest.mark.parametrize("name", SHARED)
def test_a_set_group_build_reloads_its_gems_from_the_export(engine, name):
    engine.call("newBuild")
    engine.call("setGroup", gems=[{"name": name, "level": 20, "quality": 0}], label="main")
    before = engine.call("groups")["groups"]
    xml = engine.call("exportXml")["xml"]
    engine.call("newBuild")
    engine.call("loadXml", xml=xml)
    after = engine.call("groups")["groups"]
    key = lambda groups: [[(g["name"], g.get("skillId")) for g in grp["gems"]] for grp in groups]
    assert key(after) == key(before) and bound(engine) == [[name, name]]
