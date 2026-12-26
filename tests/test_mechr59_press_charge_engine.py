"""MECHR59 for TRAIN190 on real PoB (boots an engine): a skill whose own model charges its presses reads the same whether it
is required (its group in Full DPS) or only added, its time and Mana charged once (builder/search/press_charge.py)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
from builder.search import assumptions, models, press_charge
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

MANA = "+20000 to maximum Mana\nRegenerate 5000 Mana per second"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    try:
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()


def settled(engine, main: str, ascendancy: str | None, name: str, required: bool, mods: str = MANA, passives=frozenset()) -> Search:
    request = BuildRequest(main_skill=main, ascendancies=[ascendancy] if ascendancy else [],
                           **({} if ascendancy else {"level": 90}),
                           **({"require": Choices(skills=[name])} if required else {}))
    payload = make_payload(request)
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    if missing := sorted(set(passives) - allocated(search)):
        search.build.call("allocate", add=missing, remove=[], attribute=1, fields=[])
    if not any(x["name"] == name for g in search.build.groups() for x in g.get("gems") or []):
        search.build.call("addSkillGroup", text=f"{name} 20/0 1")
    search.build.call("setConfig", vars={"customMods": mods}, fields=[])
    for _ in range(10):
        if not search.settle():
            break
    return search


def allocated(search: Search) -> set[int]:
    """Every passive the build holds, the ascendancy's too (the bridge's allocatedNodes leaves those out)."""
    return {n["id"] for n in search.build.call("facts", fields=[])["passives"]}


def dps(search: Search) -> float:
    return search.build.objective.dps(search.build.stats)


@pytest.mark.parametrize("main, ascendancy, name", [
    ("Lightning Arrow", "Deadeye", "Barrage"), ("Rampage", None, "Ferocious Roar"),
    # (MECHR61 row 5: on the ascendancies whose passives grant them, Inevitability and Against the Anvil; a request that
    # requires them on a Stormweaver or a Titan is refused now)
    ("Spark", "Chronomancer", "Inevitable Agony"), ("Boneshatter", "Smith of Kitava", "Temper Weapon")])
def test_a_skill_its_own_model_charges_reads_the_same_required_or_not(engine, main, ascendancy, name):
    # (TRAIN195; MISSING11's U193) A required skill's passives are taken from the start, and the small one on the way gives damage of its own
    # (Smith of Kitava's "20% increased Melee Damage"): the added build gets the same ones, without the one that grants the skill
    grants = {n["id"] for n in GameData().tree["nodes"] if any(s.startswith("Grants Skill") for s in n.get("stats") or ())}
    seen, passives = {}, set()
    for required in (True, False):
        search = settled(engine, main, ascendancy, name, required, passives=passives)
        assert allocated(search) - grants == passives or required, "the added build holds the required build's passives"
        passives = allocated(search) - grants
        own = press_charge.own(search.build, name)
        spent, how = assumptions.side_mana_spend(search.build)
        seen[required] = dps(search)
        print(name, "required" if required else "added", seen[required], own, spent, how,
              getattr(search.build.objective, "press_scales", None))
        assert own is not None
        if required and own.uses > 0:  # (press_model counts those presses and takes none of the main's time for them)
            shares = next(n["shares"] for n in search.assumptions.active if n.get("shares"))
            assert [v for k, v in shares["presses"].items() if k.startswith(name)] == [pytest.approx(0.0, abs=1e-9)]
    assert seen[True] == pytest.approx(seen[False], rel=0.01)


def test_infusions_cost_the_seeds_that_make_them(engine):
    """(A67-513) Fireball's Firebolts on Living Bomb's Infusions, the seed outside Full DPS: before, x2.000 for no time."""
    search = settled(engine, "Fireball", "Stormweaver", "Living Bomb", False, MANA + "\n300000% increased Spell Damage")
    build, a = search.build, search.assumptions
    part = build.remnant_part.get("Living Bomb")
    charged = [m for m in a.mods if m.get(models.PLAYER_TIME_KEY) == "Remnant presses"]
    print("dps", dps(search), "part", part, "charged", charged,
          [(n["label"], n["value"], n["basis"][:400]) for n in a.active if "Firebolts" in n["label"] or "Remnant skills" in n["label"]])
    assert part is not None and bool(charged) == (part > 0)


def test_a_pounce_beside_another_mark_takes_its_time(engine):
    request = BuildRequest(main_skill="Shred", ascendancies=[], level=90, require=Choices(skills=["Pounce", "Sniper's Mark"]))
    payload = make_payload(request)
    search = Search(engine, None, payload, enumerate_skeletons(Context(payload), ["Shred"])[0][0].as_dict(), 0)
    search.setup(quests=False)
    for _ in range(10):
        if not search.settle():
            break
    shares = next(n["shares"] for n in search.assumptions.active if n.get("shares"))
    print("dps", dps(search), shares)
    assert sum(v for k, v in shares["presses"].items() if k.startswith("Pounce")) > 0.1
