"""SEARCHD4 (THE USER, 28 Nov ~16:45: "when you import a build without naming its main skill, the search keeps whatever
skill the build was saved on - thats an issue, it should find whatever skill(s) does the most damage based on the rest of
the defined prerequisites if it,s given free reign"). An import whose request names no main skill also starts, seeded
with the import, from its other damaging groups and the skill screen's shortlist; a NAMED main skill is always kept; the
result says when the main changed, with both numbers."""

from __future__ import annotations

import faulthandler

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.run import main_change_note
from builder.search.skeletons import (FREE_MAIN_FROM_PASTE, free_main_skills, paste_main_candidates, seed_skeleton)

FREE = dict(level=95, class_name="Sorceress", ascendancies=["Stormweaver"], main_skill=None, weapon_swap="may")


def ctx_for(**fields) -> Context:
    return Context(make_payload(BuildRequest(**{**FREE, **fields})))


def facts(*skills: str, saved: str = "Spark") -> dict:
    groups = [{"enabled": True, "main": name == saved, "fromItem": False, "set1": True,
               "gems": [{"name": name, "support": False, "enabled": True},
                        {"name": "Controlled Destruction", "support": True, "enabled": True}]}
              for name in (saved, *skills)]
    return {"ascendClassName": "Stormweaver", "className": "Sorceress", "passives": [], "skillGroups": groups,
            "mainSocketGroup": 1,
            "items": [{"slot": "Weapon 1", "type": "Wand", "base": "Volatile Wand", "rarity": "RARE", "name": "Rare"},
                      {"slot": "Weapon 2", "type": "Focus", "base": "Twig Focus", "rarity": "RARE", "name": "Rare"}]}


def test_the_pastes_other_groups_and_the_shortlist_become_seeded_starts():
    ctx = ctx_for()
    code = facts("Frostbolt", "Ice Nova")
    saved, _ = seed_skeleton(ctx, code)
    assert saved.main_skill == "Spark" and saved.seeded
    assert paste_main_candidates(code, "Spark") == ["Frostbolt", "Ice Nova"]
    starts, notes = free_main_skills(ctx, code, saved, {"Frostbolt": 10.0, "Ice Nova": 500.0}, ["Arc", "Spark"])
    print([s.label for s in starts], notes)
    assert [s.main_skill for s in starts] == ["Ice Nova", "Frostbolt", "Arc"]  # (PoB's reading orders the paste's)
    assert all(s.seeded and (s.weapon, s.offhand) == ("Wand", "Focus") for s in starts)  # (the import's own weapons)
    assert any("no main skill was named" in n and "saved on Spark" in n for n in notes)


def test_an_old_named_main_is_required_not_central_and_a_banned_skill_is_never_offered():
    """(MAINRULE3, rewritten to THE USER's 19 Dec ruling: no main-skill category) an old request's main_skill folds into
    the required skills: it stays in the build, and the import's other starts are still tried as the central skill (was
    test_a_named_main_skill_is_kept_and_a_banned_skill_is_never_offered: no free starts for a named main)."""
    named = ctx_for(main_skill="Spark")
    assert named.request.main_skill is None and named.request.require.skills == ["Spark"]
    code = facts("Frostbolt")
    saved, _ = seed_skeleton(named, code)
    starts, _ = free_main_skills(named, code, saved, {"Frostbolt": 1.0}, ["Arc"])
    assert [s.main_skill for s in starts] == ["Frostbolt", "Arc"]
    banned = ctx_for(forbid={"skills": ["Frostbolt"]})
    saved, _ = seed_skeleton(banned, code)
    starts, _ = free_main_skills(banned, code, saved, {"Frostbolt": 1.0}, [])
    assert "Frostbolt" not in [s.main_skill for s in starts]


def test_a_paste_group_pob_reads_zero_still_gets_a_start_while_there_is_room():
    ctx = ctx_for()
    code = facts("Frostbolt")
    saved, _ = seed_skeleton(ctx, code)
    starts, _ = free_main_skills(ctx, code, saved, {"Frostbolt": 0.0}, [])
    assert [s.main_skill for s in starts] == ["Frostbolt"]  # (our models may count what PoB doesn't)
    many = facts("Frostbolt", "Ice Nova", "Arc", "Firebolt", "Flame Wall")
    saved, _ = seed_skeleton(ctx, many)
    starts, _ = free_main_skills(ctx, many, saved, {}, [])
    assert len(starts) <= FREE_MAIN_FROM_PASTE  # (a search budget: each start is a probe)


def test_a_skill_the_code_lacks_can_be_a_seeded_start():
    ctx = ctx_for()
    code = facts()
    found, _ = seed_skeleton(ctx, code, "Arc")
    assert found is not None and found.main_skill == "Arc" and found.seeded
    missing, notes = seed_skeleton(ctx, code)  # (the saved main itself must be in the code)
    assert missing is not None and missing.main_skill == "Spark"


def test_the_result_says_when_the_main_skill_changed_with_both_numbers():
    seed = {"skeleton": {"main_skill": "Detonate Dead"}, "dps": 832_704.0}
    final = {"skeleton": {"main_skill": "Entangle"}, "dps": 2_385_969.0}
    note = main_change_note(BuildRequest(**FREE), seed, final)
    print(note)
    assert "Central skill (the one the build is set up around): Entangle instead of the saved Detonate Dead" in note
    assert "2,385,969" in note and "832,704" in note and "+187%" in note
    assert "Require Detonate Dead to keep it in the build" in note
    # (MAINRULE3: an old main_skill folds into the required skills; the central skill may still change, and the note
    # says the required one stays, THE USER 19 Dec: no main-skill category)
    kept = main_change_note(BuildRequest(**{**FREE, "main_skill": "Detonate Dead"}), seed, final)
    assert "Detonate Dead is a required skill, so it stays in the build beside Entangle" in kept
    assert main_change_note(BuildRequest(**FREE), seed, {**final, "skeleton": {"main_skill": "Detonate Dead"}}) is None


def test_a_main_change_at_lower_dps_says_the_code_missed_a_requirement():
    """(SEARCHD6; SEARCHD5's b15, POE2T6145: the note said "the one that does the most damage" beside -99%)"""
    seed = {"skeleton": {"main_skill": "Cast on Elemental Ailment"}, "dps": 32_807_641.0,
            "deficits": [{"label": "Skill costs: not enough Mana", "hard": True, "amount": 1.0}]}
    final = {"skeleton": {"main_skill": "Ember Fusillade"}, "dps": 210_810.0, "deficits": []}
    note = main_change_note(BuildRequest(**FREE), seed, final)
    print(note)
    assert "-99%" in note and "most damage" not in note
    assert "misses the request's requirements (Skill costs: not enough Mana (a game limit))" in note
    assert "Require Cast on Elemental Ailment to keep it in the build" in note
    note = main_change_note(BuildRequest(**FREE), {**seed, "deficits": []}, final)
    assert "ranks lower on the request's requirements and goal together" in note and "most damage" not in note


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_an_import_with_no_main_skill_starts_from_the_shortlist_too_and_the_lacking_gem_goes_in(engine):
    from builder.pob import codes
    from builder.search.inner import Search, seed_task
    from builder.search.skeletons import enumerate_skeletons

    first = BuildRequest(**{**FREE, "main_skill": "Spark"})
    ctx = Context(make_payload(first))
    skeleton = enumerate_skeletons(ctx, ["Spark"])[0][0]
    made = Search(engine, None, make_payload(first), skeleton.as_dict(), 0)
    made.setup(quests=False)
    code = codes.encode(made.build.call("exportXml")["xml"])

    payload = make_payload(BuildRequest(**{**FREE, "seed_code": code}))
    payload["screen_shortlist"] = ["Arc"]
    found = seed_task(engine, None, payload)
    print(found["skeleton"]["main_skill"], [s["main_skill"] for s in found["others"]], found["notes"])
    assert found["skeleton"]["main_skill"] == "Spark"  # (the saved main stays the first start: the floor)
    arc = next(s for s in found["others"] if s["main_skill"] == "Arc")
    search = Search(engine, None, payload, arc, 0)
    search.setup_seed(quests=False)
    main = next(g for g in search.build.groups() if g.get("main"))
    print(main["gems"], search.seed_notes)
    assert main["gems"][0]["name"] == "Arc"
    assert any("added Arc as the main skill" in n for n in search.seed_notes)
    # (MAINRULE5, FIX FOR TRAIN188 (b)) an old named main folds into the required skills (THE USER 19 Dec: one list, no
    # main category); an import is a seed, not a cage (import-free-main-skill), so the free starts stay and the code's
    # saved Spark is still the first start (test_an_old_named_main_is_required_not_central_..., MAINRULE3, the same)
    named = make_payload(BuildRequest(**{**FREE, "main_skill": "Spark", "seed_code": code}))
    named["screen_shortlist"] = ["Arc"]
    again = seed_task(engine, None, named)
    assert again["skeleton"]["main_skill"] == "Spark"
    assert "Arc" in [s["main_skill"] for s in again["others"]]


def test_each_required_damage_skill_gets_its_own_seeded_start(monkeypatch):
    """(MAINRULE5; the manager's 21 Dec 06:26 decision, THE USER may overrule) an import gives each REQUIRED skill that
    deals damage (PoB's paste reading above 0, or the screen's) its own seeded start, past the paste / screen caps; a
    required utility skill (read 0) gets none; one neither read says so. Before, a required skill got one only inside
    the caps (FREE_MAIN_FROM_PASTE best paste readings, FREE_MAIN_FROM_SCREEN of the shortlist)."""
    from builder.search import skeletons

    paste = ["Frostbolt", "Ice Nova", "Arc", "Flame Wall", "Lightning Warp"]
    code = facts(*paste)
    readings = {"Frostbolt": 50.0, "Ice Nova": 40.0, "Arc": 30.0, "Flame Wall": 1.0, "Lightning Warp": 0.0}
    ctx = ctx_for(require={"skills": ["Flame Wall", "Lightning Warp", "Fireball"]})
    saved, _ = seed_skeleton(ctx, code)
    assert saved.main_skill == "Spark"
    starts, notes = free_main_skills(ctx, code, saved, readings, ["Comet"], screened_required=["Fireball"])
    names = [s.main_skill for s in starts]
    print(names, notes)
    # Flame Wall (paste reading 1 > 0) and Fireball (the screen read it) first, then the caps' own picks as before
    assert names[:2] == ["Flame Wall", "Fireball"]
    assert names[2:] == ["Frostbolt", "Ice Nova", "Arc", "Comet"][:len(names) - 2]
    assert "Lightning Warp" not in names  # (a required utility skill: PoB reads it 0, the screen didn't)
    assert any("own start" in n and "Flame Wall, Fireball" in n for n in notes)
    # a required skill neither the paste nor the screen read: no start, said
    unread_ctx = ctx_for(require={"skills": ["Comet"]})
    starts, notes = free_main_skills(unread_ctx, code, saved, readings, [], screened_required=[])
    assert "Comet" not in [s.main_skill for s in starts] and any("Comet (required)" in n for n in notes)
    # the switch off: as before (inside the caps only)
    monkeypatch.setattr(skeletons, "SEED_REQUIRED_STARTS", False)
    starts, _ = free_main_skills(ctx, code, saved, readings, ["Comet"], screened_required=["Fireball"])
    assert [s.main_skill for s in starts][:3] == ["Frostbolt", "Ice Nova", "Arc"] and "Fireball" not in [
        s.main_skill for s in starts]
