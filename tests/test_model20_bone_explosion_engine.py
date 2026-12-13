"""R10 MODEL20 on real PoB: a Skeletal Warrior build with Bone Offering carries models.bone_offering_explosion_model's
note (its shields exploding on the boss, an added source) after a settle. Needs the game-data dump."""
from __future__ import annotations

import faulthandler

import pytest

from builder.search import models


def test_a_bone_offering_build_scores_its_shield_explosions():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    try:
        skill = "Skeletal Warrior"
        payload = make_payload(BuildRequest(main_skill=skill, level=90))
        skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
        search = Search(engine, None, payload, skeleton.as_dict(), 0)
        search.setup(quests=False)
        engine.call("addSkillGroup", text=f"{models.BONE_OFFERING} 20/0 1", main=False)
        search.settle()
        explosions = getattr(search.build, "bone_explosions", None)
        _, notes = search.assumptions.wanted()
        found = [n for n in notes if n.get("entry") == models.BONE_EXPLOSION_ENTRY]
        print("PROBE bone", explosions, [(n["value"], n["basis"][:700]) for n in found])
        assert explosions and found and found[0]["value"].startswith("+")
        # (R10 MODEL21) the spike casts it: its minion level is 2 x Bone Offering's gem level 20, and the bridge reads
        # your minion modifiers on its hit
        assert all(e["level"] == 40 for e in explosions)
        assert all(isinstance(e["more"], (int, float)) and e["more"] > 0 for e in explosions)
    finally:
        engine.close()
        if enabled:
            faulthandler.enable()
