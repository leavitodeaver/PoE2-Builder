"""MECHR63 row 2: where a granted skill comes from. THE USER's request requires Impurity and the boots that grant it
(Duskblight); the search took the list's first unique for it (Palm of the Dreamer, a Sceptre), swapped their off-hand
sword (+22 Dexterity) for a Sceptre, and the build they wear became unusable (Dexterity 72 of 82)."""

from __future__ import annotations

import pytest

from builder.pob import codes
from builder.request.schema import BuildRequest
from builder.search import context as context_module
from builder.search.context import Context, make_payload, worn_uniques
from builder.search.required_items import required_hand_items
from builder.search.skeletons import required_holders, seed_skeletons

SWORDS = dict(level=89, class_name="Monk", ascendancies=["Acolyte of Chayula"], weapon_type="One Hand Sword",
              offhand="weapon")


def ctx_for(uniques: list[str], skills: list[str] = ["Impurity"], **fields) -> Context:
    return Context(make_payload(BuildRequest(**{**SWORDS, "require": {"skills": skills, "uniques": uniques}, **fields})))


def pasted(*names: str, spare: str = "Palm of the Dreamer") -> str:
    """A PoB code wearing these uniques in its active item set, with `spare` in the other set and one loose item."""
    items = "".join(f'<Item id="{i}">\nRarity: UNIQUE\n{n}\nSome Base\n</Item>' for i, n in enumerate((*names, spare), 1))
    slots = "".join(f'<Slot name="S{i}" itemId="{i}"/>' for i in range(1, len(names) + 1))
    return codes.encode(f'<PathOfBuilding2><Items activeItemSet="2">{items}<Item id="99">Rarity: RARE\nX\nY</Item>'
                        f'<ItemSet id="1"><Slot name="Weapon 2" itemId="{len(names) + 1}"/></ItemSet>'
                        f'<ItemSet id="2">{slots}</ItemSet></Items></PathOfBuilding2>')


def test_a_required_unique_that_grants_the_skill_is_its_source():
    ctx = ctx_for(["Benevolence", "Duskblight"])
    assert [s for k, s, _ in ctx.granted_by["Impurity"] if k == "unique"][0] == "Palm of the Dreamer"  # (the list's first)
    assert ctx.skill_source("Impurity") == ("unique", "Duskblight", None)
    assert required_holders(ctx) == [("Impurity", "Duskblight")]
    assert [name for name, _, _ in required_hand_items(ctx)] == ["Benevolence"]


def test_the_players_two_swords_stay_in_their_hands():
    facts = {"ascendClassName": "Acolyte of Chayula", "className": "Monk", "passives": [],
             "skillGroups": [{"enabled": True, "main": True, "fromItem": True, "set1": True,
                              "gems": [{"name": "Tear Through Reality", "support": False}]}],
             "items": [{"slot": "Weapon 1", "type": "One Hand Sword", "base": "Commander Sword", "rarity": "UNIQUE",
                        "name": "Benevolence"},
                       {"slot": "Weapon 2", "type": "One Hand Sword", "base": "Dark Blade", "rarity": "RARE",
                        "name": "Rare"}]}
    ctx = ctx_for(["Benevolence", "Duskblight"], ["Impurity", "Tear Through Reality"])
    found, notes = seed_skeletons(ctx, facts)
    assert [(s.weapon, s.offhand) for s in found] == [("One Hand Sword", "One Hand Sword")] and not notes


def test_a_unique_the_pasted_build_wears_comes_before_the_lists_first():
    ctx = ctx_for([], seed_code=pasted("Benevolence", "Duskblight"))
    assert ctx.pasted_uniques == {"Benevolence", "Duskblight"}  # (not the other item set's Sceptre, not the rare)
    assert ctx.skill_source("Impurity") == ("unique", "Duskblight", None)


def test_nothing_named_keeps_the_lists_order(monkeypatch):
    assert ctx_for([]).skill_source("Impurity") == ("unique", "Palm of the Dreamer", None)
    assert ctx_for([], seed_code=pasted("Benevolence")).skill_source("Impurity")[1] == "Palm of the Dreamer"
    monkeypatch.setattr(context_module, "SOURCE_THE_BUILD_HAS", False)
    assert ctx_for(["Duskblight"]).skill_source("Impurity")[1] == "Palm of the Dreamer"


@pytest.mark.parametrize("uniques, code, source", [
    ([], None, "Sanguimancy"), (["The Covenant"], None, "The Covenant"),
    ([], ("The Covenant",), "Sanguimancy")])  # (a worn unique may be swapped out; the ascendancy's passive can't)
def test_a_passive_gives_way_only_to_a_unique_the_request_names(uniques, code, source):
    ctx = ctx_for(uniques, ["Life Remnants"], class_name="Witch", ascendancies=["Blood Mage"], weapon_type=None,
                  offhand="any", **({"seed_code": pasted(*code)} if code else {}))
    assert ctx.skill_source("Life Remnants", "Blood Mage")[1] == source


def test_an_unreadable_code_wears_nothing():
    assert ctx_for([], seed_code="not a code").pasted_uniques == frozenset()
    assert worn_uniques("<PathOfBuilding2/>") == frozenset()
