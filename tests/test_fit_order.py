"""(U330 J) A skill's setups in the order in which they suit it (POE2_SEARCH_FIT_ORDER, OFF by default). No engine."""

from __future__ import annotations

import types

import pytest

from builder.search import fit_order
from builder.search.skeletons import Skeleton

LINES = {"Aardvark": ["30% increased Life Regeneration rate"],
         "Bowman": ["Bow Attacks have 20% increased Range", "Projectiles Pierce an additional Target"],
         "Slammer": ["Slam Attacks have 30% increased Area of Effect", "Mace Attacks have a Warcry"],
         "Everything": ["Slam Attacks cost less", "Bow Attacks cost less", "Projectiles are faster", "Mace Attacks cost less",
                        *[f"{i}% increased Rarity" for i in range(4)]]}
SKILLS = {"Quake": ["Attack", "Slam", "Melee"], "Volley": ["Attack", "Projectile"]}
WEAPONS = [("One Hand Mace", None, "Shield"), ("One Hand Mace", None, "Focus"), ("Two Hand Mace", None, None)]


def context(lines: dict[str, list[str]] = LINES, alternate: dict[str, tuple[str, list[str]]] | None = None):
    """A game with these ascendancies, one passive each. `alternate`: {name: (the one whose passive it changes, its lines)}."""
    nodes, graph, classes = {}, {}, {}
    for i, (name, texts) in enumerate(lines.items(), 1):
        nodes[i] = {"id": i, "ascendancy": name, "stats": texts}
        graph[name], classes[name] = (i, {i: []}), f"{name}'s class"
    for name, (host, texts) in (alternate or {}).items():
        node = graph[host][0]
        nodes[node]["variants"] = {name: {"stats": texts}}
        graph[name], classes[name] = graph[host], classes[host]
    data = types.SimpleNamespace(tree={"nodes": list(nodes.values()), "classes": []})
    return types.SimpleNamespace(data=data, nodes=nodes, class_of=classes, ascendancies=sorted(graph), gems={},
                                 skill_types=lambda n: SKILLS[n], ascendancy_graph=lambda name: graph[name])


def setups(ctx, skill: str = "Quake", weapons: list = WEAPONS) -> list[Skeleton]:
    return [Skeleton(ctx.class_of[a], a, skill, *kind) for a in ctx.ascendancies for kind in weapons]


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setenv(fit_order.SWITCH, "1")


def test_the_ascendancy_that_suits_the_skill_comes_first_not_the_first_by_name():
    ctx = context()
    assert fit_order.order(ctx, setups(ctx))[0].ascendancy == "Slammer"
    assert fit_order.order(ctx, setups(ctx, "Volley", [("Bow", None, "Quiver")]))[0].ascendancy == "Bowman"
    assert fit_order.screen_ascendancy(ctx, "Quake", ("One Hand Mace", "Shield"), "Aardvark") == "Slammer"


def test_many_lines_are_no_merit():
    """An ascendancy with something for every weapon doesn't lead for each of them."""
    ctx = context()
    worth = fit_order.fits(ctx, "Quake", ("One Hand Mace", "Shield"), ctx.ascendancies)
    assert worth["Slammer"] > worth["Everything"] > worth["Aardvark"]


def test_an_alternate_ascendancy_is_judged_by_its_own_lines():
    ctx = context(alternate={"Aardvark's Twin": ("Aardvark", ["Slam Skills shatter", "Slam Skills echo", "Mace Attacks stun"])})
    worth = fit_order.fits(ctx, "Quake", ("One Hand Mace", None), ctx.ascendancies)
    assert worth["Aardvark's Twin"] > 0 == worth["Aardvark"]


def test_a_list_cut_anywhere_holds_several_ascendancies_and_weapons():
    ctx = context()
    made = fit_order.order(ctx, setups(ctx))
    assert (made[0].ascendancy, made[0].weapon) == ("Slammer", "One Hand Mace")
    assert {(s.ascendancy, s.weapon) for s in made[1:3]} == {("Slammer", "Two Hand Mace"), ("Everything", "One Hand Mace")}
    assert [s.offhand for s in made if s.ascendancy == "Slammer"] == ["Shield", None, "Focus"]  # (another weapon before another off hand)


def test_no_setup_is_lost_or_added_and_each_skill_keeps_its_places():
    ctx = context()
    given = [s for pair in zip(setups(ctx), setups(ctx, "Volley")) for s in pair]
    made = fit_order.order(ctx, given)
    assert sorted(s.label for s in made) == sorted(s.label for s in given)
    assert [s.main_skill for s in made] == [s.main_skill for s in given]


def test_a_pasted_build_stays_first():
    import dataclasses

    ctx = context()
    given = setups(ctx)
    seed = dataclasses.replace(given[0], seeded=True)
    assert fit_order.order(ctx, [seed, *given])[0] is seed


def test_the_screen_gets_two_weapons_not_two_off_hands():
    assert fit_order.apart(WEAPONS)[:2] == [WEAPONS[0], WEAPONS[2]]


def test_a_weapons_words():
    assert fit_order.weapon_words("One Hand Mace", "Shield") == {"mace", "one handed", "shield"}
    assert fit_order.weapon_words("Bow", None) == {"bow"}


def test_off_all_is_as_it_was(monkeypatch):
    monkeypatch.delenv(fit_order.SWITCH)
    ctx = context()
    given = setups(ctx)
    assert fit_order.order(ctx, given) is given and fit_order.apart(WEAPONS) is WEAPONS
    assert fit_order.screen_ascendancy(ctx, "Quake", ("One Hand Mace", None), "Aardvark") == "Aardvark"
