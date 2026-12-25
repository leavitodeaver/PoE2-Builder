"""SEARCHB49 (SEARCHB48's leftover: "an item with a choice, taken with the wrong one"): the version of a unique that grants the skill asked for. Pure."""
from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

from builder.search import required_items
from builder.search.inner import Search

PALM = "\n".join(["Guiding Palm", "Shrine Sceptre", "Variant: Fire (Pre 0.2.1 )", "Variant: Cold (Pre 0.2.1 )", "Variant: Lightning (Pre 0.2.1 )", "Variant: Fire",
                  "Variant: Cold", "Variant: Lightning", "Implicits: 3", "{variant:1,4}Grants Skill: Level (1-20) Purity of Fire", "{variant:2,5}Grants Skill: Level (1-20) Purity of Ice",
                  "{variant:3,6}Grants Skill: Level (1-20) Purity of Lightning", "{variant:4}Allies deal Fire", "{variant:5}Allies deal Cold", "{variant:6}Allies deal Lightning"])
LICH = "\n".join(["The Unborn Lich", "Ravenous Staff", "Has Alt Variant: true", "Selected Variant: 3", "Selected Alt Variant: 4", "Variant: His Dark Horizon", "Variant: His Grave Command",
                  "Variant: Elemental Damage", "Variant: Spirit", "Implicits: 3", "Grants Skill: Level (1-20) Feast of Flesh", "{variant:1}Grants Skill: Level (1-20) His Dark Horizon",
                  "{variant:2}Grants Skill: Level (1-20) His Grave Command", "{variant:3}{desecrated}100% increased Elemental Damage", "{variant:4}{desecrated}+50 to Spirit"])


def selected(raw):
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"^(Selected \D*Variant[^:]*): (\d+)$", raw, re.M)}


@pytest.mark.parametrize("skill, version", [("Purity of Fire", 4), ("Purity of Ice", 5)])
def test_the_version_that_grants_the_skill_is_chosen(skill, version):
    got = required_items.granting_version(PALM, [skill])
    assert selected(got) == {"Selected Variant": version}  # (never the item as it was before patch 0.2.1)
    assert [x for x in got.split("\n") if not x.startswith("Selected")] == PALM.split("\n")


def test_nothing_changes_when_nothing_has_to_be_chosen():
    assert required_items.granting_version(PALM, ["Purity of Lightning"]) == PALM  # (PoB takes the last version: Lightning)
    assert required_items.granting_version(PALM, ["Fireball"]) == required_items.granting_version(PALM, []) == PALM
    assert required_items.granting_version(LICH, ["Feast of Flesh"]) == LICH  # (every version grants it)
    plain = "Ashcaller\nWand\nImplicits: 1\nGrants Skill: Level (1-20) Burning Effigy"
    assert required_items.granting_version(plain, ["Burning Effigy"]) == plain


def test_an_item_with_several_selections_gives_one_of_them_to_the_skill():
    got = required_items.granting_version(LICH, ["Feast of Flesh", "His Grave Command", "His Dark Horizon"])
    assert selected(got) == {"Selected Variant": 2, "Selected Alt Variant": 4}  # (the first skill asked for that needs a choice)
    assert required_items.granting_version(got, ["His Grave Command"]) == got


def test_a_setups_main_skill_from_a_unique_counts_as_asked_for():
    s = Search.__new__(Search)
    s.skeleton = SimpleNamespace(main_skill="His Dark Horizon", granted_by="unique:The Unborn Lich")
    assert s.item_grants() == ("His Dark Horizon",)
    for by in (None, "bases:Wand", "passive:Tempest Caller"):
        s.skeleton.granted_by = by
        assert s.item_grants() == ()
