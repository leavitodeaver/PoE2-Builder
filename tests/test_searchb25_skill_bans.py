"""(SEARCHB25; the manager 10 Dec 08:27) skill-type bans on worn items (builder/search/skill_bans.py): the gem search picks
and keeps no skill of a type a worn item bans; the gear search offers no item banning the main or a required skill's type.
Pure."""

from __future__ import annotations

import types

import pytest

from builder.search import skill_bans
from builder.search.context import ItemOption
from builder.search.gear import Gear, SlotSpec
from builder.search.gems import Gems

ROAR = "Rarity: UNIQUE\nThe Empty Roar\nCultist Greathammer\nAll Attacks count as Empowered Attacks\nCannot use Warcries"
GRIP = "Rarity: UNIQUE\nTyranny's Grip\nIronhead Spear\n{variant:1}Knocks Back Enemies on Hit\nCannot use Projectile Attacks"
HALBERD = "Rarity: Rare\nDoom Edge\nCeremonial Halberd\nImplicits: 1\nCannot use Projectile Attacks\n+50 to Strength"
WALL = "Rarity: UNIQUE\nThe Wailing Wall\nEffigial Tower Shield\nCannot use Shield Skills"
PLAIN = "Rarity: Normal\nCultist Greathammer"

GEMS = {
    "Infernal Cry": {"skillTypes": ["Warcry", "Area"], "support": False},
    "Spear Throw": {"skillTypes": ["Attack", "Projectile", "RangedAttack"], "support": False},
    "Rake": {"skillTypes": ["Attack", "Melee"], "support": False},
    "Spark": {"skillTypes": ["Spell", "Projectile"], "support": False},
    "Shield Charge": {"skillTypes": ["Attack", "RequiresShield", "Travel"], "support": False},
}


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.delenv(skill_bans.SWITCH, raising=False)


def test_the_lines_and_their_types():
    assert skill_bans.item_bans(ROAR) == {frozenset({"Warcry"})}
    assert skill_bans.item_bans(GRIP) == {frozenset({"Attack", "Projectile"})}  # (PoB's {variant} tags stripped)
    assert skill_bans.item_bans(HALBERD) == {frozenset({"Attack", "Projectile"})}  # the base's implicit, any rarity
    assert skill_bans.item_bans(WALL) == {frozenset({"RequiresShield"})}
    assert skill_bans.item_bans(PLAIN) == frozenset()


def test_a_ban_needs_every_type():
    grip = skill_bans.item_bans(GRIP)
    assert skill_bans.banned(GEMS["Spear Throw"]["skillTypes"], grip)
    assert not skill_bans.banned(GEMS["Rake"]["skillTypes"], grip)  # an attack, not a projectile one
    assert not skill_bans.banned(GEMS["Spark"]["skillTypes"], grip)  # a projectile spell, not an attack
    assert skill_bans.banned(GEMS["Shield Charge"]["skillTypes"], skill_bans.item_bans(WALL))


class FakeGemBuild:
    def __init__(self, lines, groups):
        self.lines, self._groups, self.commits = list(lines), groups, 0

    def _build_texts(self):
        return self.lines

    def groups(self):
        return [dict(g, index=i + 1) for i, g in enumerate(self._groups)]

    def main_group(self):
        return self.groups()[0]

    def remove_group(self, index):
        del self._groups[index - 1]
        self.commits += 1


def group(name, from_item=False):
    return {"gems": [{"name": name, "support": False}], "fromItem": from_item, "label": ""}


def gems_for(lines, groups):
    build = FakeGemBuild(lines, groups)
    g = Gems.__new__(Gems)
    g.build, g.resolve, g.usage = build, None, None
    g.ctx = types.SimpleNamespace(gems=GEMS, allowed_gem=lambda n: n in GEMS)
    return g, build


def test_the_gem_search_picks_no_banned_type_while_the_item_is_worn():
    g, build = gems_for(["Cannot use Warcries"], [group("Rake")])
    assert not g.allowed("Infernal Cry") and g.allowed("Spear Throw") and g.allowed("Rake")
    build.lines, build.commits = [], build.commits + 1  # the item came off
    assert g.allowed("Infernal Cry")


def test_a_held_banned_group_comes_out_but_not_the_main_skill():
    g, build = gems_for(["Cannot use Projectile Attacks"],
                        [group("Spear Throw"), group("Infernal Cry"), group("Spear Throw"), group("Rake")])
    assert g.drop_unusable()  # (usage None: the ban drop alone)
    assert [x["gems"][0]["name"] for x in build.groups()] == ["Spear Throw", "Infernal Cry", "Rake"]
    assert not g.drop_unusable()


def test_item_granted_groups_stay():
    g, build = gems_for(["Cannot use Warcries"], [group("Rake"), group("Infernal Cry", from_item=True)])
    assert not g.drop_banned() and len(build.groups()) == 2


def test_switch_off_is_the_old_reading(monkeypatch):
    monkeypatch.setenv(skill_bans.SWITCH, "0")
    g, build = gems_for(["Cannot use Warcries"], [group("Rake"), group("Infernal Cry")])
    assert g.allowed("Infernal Cry") and not g.drop_unusable()


# Gear side ----------------------------------------------------------------------------------------------------------

def item(name, raw, item_type):
    return ItemOption(name=name, base="Base", type=item_type, sub_type=None, raw=raw, unique="UNIQUE" in raw,
                      price=1.0, confidence="found", level=1, rare="Rare" in raw.split("\n", 1)[0])


class FakeGearBuild:
    def __init__(self, main):
        self.main, self.commits, self.equipped, self.locked_slots = main, 0, {}, set()

    def _build_texts(self):
        return []

    def main_group(self):
        return {"gems": [{"name": self.main, "support": False}]}


def gear_for(main, required=()):
    build = FakeGearBuild(main)
    g = Gear.__new__(Gear)
    g.build, g.resolve = build, None
    g.ctx = types.SimpleNamespace(gems=GEMS, budget=float("inf"),
                                  request=types.SimpleNamespace(require=types.SimpleNamespace(skills=list(required))))
    g.slots = {"Weapon 1": SlotSpec("Two Hand Mace")}
    g._options = {"Weapon 1": [item("The Empty Roar", ROAR, "Two Hand Mace"), item("Cultist", PLAIN, "Two Hand Mace"),
                               item("Tyranny's Grip", GRIP, "Spear"), item("Doom Edge", HALBERD, "Two Hand Axe")]}
    g.rares = {}
    return g, build


def names(options):
    return [o.name for o in options]


def test_the_gear_search_offers_no_ban_on_the_main_skill():
    g, _ = gear_for("Spear Throw")
    assert names(g.options("Weapon 1")) == ["The Empty Roar", "Cultist"]
    assert not g.allowed("Weapon 1", g._options["Weapon 1"][2]) and g.allowed("Weapon 1", g._options["Weapon 1"][0])


def test_nor_on_a_required_skill():
    g, _ = gear_for("Rake", required=["Infernal Cry"])
    assert names(g.options("Weapon 1")) == ["Cultist", "Tyranny's Grip", "Doom Edge"]


def test_an_unrelated_ban_is_offered():
    g, _ = gear_for("Rake")
    assert names(g.options("Weapon 1")) == ["The Empty Roar", "Cultist", "Tyranny's Grip", "Doom Edge"]


def test_gear_switch_off(monkeypatch):
    monkeypatch.setenv(skill_bans.SWITCH, "0")
    g, _ = gear_for("Spear Throw", required=["Infernal Cry"])
    assert len(g.options("Weapon 1")) == 4
