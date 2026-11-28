"""SEARCHD4: a pasted build whose main hand a required item takes keeps that main-hand item in the off hand where the game
allows it, as a second seeded start beside the one that keeps the code's off hand; the run's probes choose by score.
THE USER's run2 (data/results/20261127-134254-run2.json): the required Liminal Coil (a Wand) took the main hand from the
code's Sylvan's Effigy (a Sceptre), and the re-plan kept the code's Focus, so Sylvan's Effigy (Discipline, Azmerian Wolf)
went out; Wand + Sceptre would have kept it."""

from __future__ import annotations

import faulthandler

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons, seed_skeleton, seed_skeletons

THEIRS = dict(level=95, class_name="Ranger", ascendancies=["Pathfinder"], main_skill="Detonate Living",
              require={"uniques": ["Shankgonne", "Crown of Eyes", "Liminal Coil"]}, weapon_swap="may")


def ctx_for(**fields) -> Context:
    return Context(make_payload(BuildRequest(**{**THEIRS, **fields})))


def seed_facts(weapon: str, base: str, offhand: str = "Focus", offbase: str = "Runeforged Elegant Focus") -> dict:
    return {"ascendClassName": "Pathfinder", "className": "Ranger", "passives": [],
            "skillGroups": [{"enabled": True, "main": True, "fromItem": False, "set1": True,
                             "gems": [{"name": "Detonate Living", "support": False}]}],
            "items": [{"slot": "Weapon 1", "type": weapon, "base": base, "rarity": "RARE", "name": "Rare"}]
            + ([{"slot": "Weapon 2", "type": offhand, "base": offbase, "rarity": "RARE", "name": "Rare"}] if offhand else [])}


def test_the_codes_sceptre_gets_a_seeded_start_in_the_off_hand():
    ctx = ctx_for()
    found, notes = seed_skeletons(ctx, seed_facts("Sceptre", "Stoic Sceptre"))
    print([s.label for s in found], notes)
    assert [(s.weapon, s.offhand, s.seeded) for s in found] == [("Wand", "Focus", True), ("Wand", "Sceptre", True)]
    assert any("Wand + Focus instead" in n for n in notes)
    assert any("also starts from Wand + Sceptre" in n and "Sceptre kept in the off hand" in n for n in notes)
    # seed_skeleton alone is unchanged (the first start)
    first, _ = seed_skeleton(ctx_for(), seed_facts("Sceptre", "Stoic Sceptre"))
    assert (first.weapon, first.offhand) == ("Wand", "Focus")


def test_no_second_start_when_nothing_moved_or_the_main_hand_cant_be_an_off_hand():
    found, notes = seed_skeletons(ctx_for(require={"uniques": ["Shankgonne"]}), seed_facts("Sceptre", "Stoic Sceptre"))
    assert [(s.weapon, s.offhand) for s in found] == [("Sceptre", "Focus")] and not notes  # (the code's own)
    found, notes = seed_skeletons(ctx_for(), seed_facts("Staff", "Ashen Staff", offhand=None, offbase=None))
    print([s.label for s in found], notes)
    assert found and all(s.offhand != "Staff" for s in found)  # (a Staff is two-handed: no off-hand start)
    assert len(found) == 1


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


def test_the_seeded_wand_and_sceptre_start_keeps_sylvans_effigy_in_the_off_hand(engine):
    from builder.pob import codes
    from builder.search.inner import Search

    first = BuildRequest(**{**THEIRS, "require": {"uniques": []}, "weapon_unique": "Sylvan's Effigy"})
    ctx = Context(make_payload(first))
    skeleton = next(s for s in enumerate_skeletons(ctx, ["Detonate Living"])[0] if s.offhand == "Focus")
    made = Search(engine, None, make_payload(first), skeleton.as_dict(), 0)
    made.setup(quests=False)
    assert made.build.equipped["Weapon 1"].name == "Sylvan's Effigy"
    code = codes.encode(made.build.call("exportXml")["xml"])

    seeded = BuildRequest(**{**THEIRS, "seed_code": code})
    payload = make_payload(seeded)
    found, notes = seed_skeletons(Context(payload), made.build.call("facts", fields=[]))
    alt = next(s for s in found if s.offhand == "Sceptre")
    search = Search(engine, None, payload, alt.as_dict(), 0)
    search.setup_seed(quests=False)
    held = {o.name: slot for slot, o in search.build.equipped.items() if o is not None}
    print(alt.label, held, search.seed_notes, search.problems)
    assert held.get("Sylvan's Effigy") == "Weapon 2" and held.get("Liminal Coil") == "Weapon 1"
    assert any("moved Sylvan's Effigy from Weapon 1 to Weapon 2" in n for n in search.seed_notes)
    facts = search.build.call("facts", fields=[])
    assert any(i["name"] == "Sylvan's Effigy" and i["slot"] == "Weapon 2" for i in facts["items"])  # (PoB holds it)
