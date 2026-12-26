"""MISSING13 on real Path of Building, on the live tree: Time-Lost jewels asked about one after another (U247), and two whose
circles overlap (U248)."""
from __future__ import annotations

import faulthandler

import pytest

from builder import rules10
from builder.data import GameData

SOCKETS = (31683, 33989)  # (two sockets whose small circles share passives: E2's list, POE2T39007)


def jewel(*lines, base="Time-Lost Ruby"):
    return "\n".join(["Rarity: Rare", "Probe Jewel", base, "Item Level: 80", "Radius: Small", "Implicits: 0", *lines])


LIFE = jewel("Small Passive Skills in Radius also grant +8 to maximum Life")
MORE = jewel("Small Passive Skills in Radius also grant +50 to maximum Life")
MANA = jewel("Small Passive Skills in Radius also grant +30 to maximum Mana")


@pytest.fixture(scope="module")
def engine():
    if not rules10.on():
        pytest.skip("the 1.0 tree")
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


@pytest.fixture(scope="module")
def circles(engine):
    """A build that holds both sockets and passives in their circles: (the slot names, the small passives in each circle)."""
    engine.call("newBuild")
    engine.call("setLevel", level=100)
    engine.call("setClass", className="Mercenary", ascendancy="Witchhunter")
    assert engine.call("allocate", add=list(SOCKETS), fields=[]) is not None
    nodes = {n["id"]: n for n in GameData().tree["nodes"]}
    small = {i for i, n in nodes.items() if n.get("type") == "Normal" and not n.get("isAttribute")
             and not (n.get("ascendancy") or n.get("ascendancyName"))}

    def inside(socket):  # (Radius: Small is 1,000 units, Data.lua jewelRadius; just inside it)
        at = nodes[socket]
        return {i for i in small if (nodes[i]["x"] - at["x"]) ** 2 + (nodes[i]["y"] - at["y"]) ** 2 <= 990 ** 2}

    a, b = (inside(s) for s in SOCKETS)
    engine.call("allocate", add=sorted(a & b)[:3] + sorted(a - b)[:3], fields=[])
    slots, near = [f"Jewel {s}" for s in SOCKETS], []
    for slot in slots:
        engine.call("equip", slot=slot, raw=LIFE, fields=[])
    for found in sorted(engine.call("radiusJewels")["jewels"], key=lambda j: SOCKETS.index(j["socket"])):
        near.append({i for i in found["affected"] if i in small})
    for slot in slots:
        engine.call("equip", slot=slot, raw=None, fields=[])
    print("PROBE circles", near)
    assert near[0] & near[1] and near[0] - near[1], near  # (radiusJewels lists the taken passives a jewel reaches)
    return slots, near


def stat(engine, name):
    return engine.call("stats", fields=[name])[name]


def asked(engine, slot, name, *raws):
    found = engine.call("itemDeltas", cases=[{"slot": slot, "raw": raw} for raw in raws], fields=[name])["results"]
    return [row[name] for row in found]


def worn(engine, name, jewels):
    """The stat with these jewels really in their sockets; the sockets are emptied again."""
    for slot, raw in jewels.items():
        engine.call("equip", slot=slot, raw=raw, fields=[])
    out = stat(engine, name)
    for slot in jewels:
        engine.call("equip", slot=slot, raw=None, fields=[])
    return out


def test_u247_jewels_asked_in_a_row_read_as_the_jewel_put_in(engine, circles):
    slot = circles[0][0]
    little, much, none = worn(engine, "Life", {slot: LIFE}), worn(engine, "Life", {slot: MORE}), stat(engine, "Life")
    assert none < little < much
    order = [LIFE, MORE, MANA, MORE, LIFE, LIFE, MANA, LIFE]
    truth = {LIFE: little, MORE: much, MANA: none}
    assert asked(engine, slot, "Life", *order) == [truth[raw] for raw in order]
    # the same with a jewel in the socket already
    engine.call("equip", slot=slot, raw=MORE, fields=[])
    try:
        assert asked(engine, slot, "Life", *order) == [truth[raw] for raw in order]
        assert stat(engine, "Life") == much
    finally:
        engine.call("equip", slot=slot, raw=None, fields=[])


def test_u248_a_passive_in_two_circles_gets_both_jewels(engine, circles):
    a, b = circles[0]
    none = {name: stat(engine, name) for name in ("Life", "Mana")}
    one, other = worn(engine, "Life", {a: LIFE}) - none["Life"], worn(engine, "Life", {b: MORE}) - none["Life"]
    assert one > 0 and other > 0
    assert worn(engine, "Life", {a: LIFE, b: MORE}) - none["Life"] == pytest.approx(one + other, abs=1.01)
    assert worn(engine, "Mana", {a: LIFE, b: MANA}) == worn(engine, "Mana", {b: MANA}) > none["Mana"]
    # a what-if beside a jewel already in reads the same
    engine.call("equip", slot=a, raw=LIFE, fields=[])
    try:
        assert asked(engine, b, "Life", MORE)[0] - none["Life"] == pytest.approx(one + other, abs=1.01)
    finally:
        engine.call("equip", slot=a, raw=None, fields=[])


def test_u248_two_increased_effects_add_up(engine, circles):
    """24% and 26% increased Effect of Small Passive Skills on a shared passive: 50%, not the last one's alone."""
    a, b = circles[0]
    grown = [jewel("Small Passive Skills in Radius also grant +100 to maximum Life",
                   f"{n}% increased Effect of Small Passive Skills in Radius") for n in (24, 26)]
    plain = jewel("Small Passive Skills in Radius also grant +100 to maximum Life")
    none = stat(engine, "Life")
    here, there = (len(circle) for circle in circles[1])
    shared = len(circles[1][0] & circles[1][1])
    a_line = (worn(engine, "Life", {a: plain}) - none) / here  # (what +100 to maximum Life is worth here)
    # alone in one circle: 1.24 or 1.26 of its own line; shared: both lines at 1.50 (each cut to a whole number)
    expected = a_line * ((here - shared) * 1.24 + (there - shared) * 1.26 + shared * 2 * 1.50)
    got = worn(engine, "Life", {a: grown[0], b: grown[1]}) - none
    print("PROBE effects", here, there, shared, a_line, got, expected)
    assert got == pytest.approx(expected, rel=0.01)


@pytest.fixture(scope="module")
def djinns(engine):
    """Disciple of Varashta with Ruzhan and Kelari: {summon's name: (group, the skill's position in it)}."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setClass", className="Sorceress", ascendancy="Disciple of Varashta")
    engine.call("allocate", add=[34207, 13289], fields=[])  # (Barya of Ruzhan, Barya of Kelari)
    engine.call("stats", fields=["Life"])
    found = {}
    for group in engine.call("groups")["groups"]:
        for at, skill in enumerate(group.get("skills") or [], 1):
            found.setdefault(skill["name"], (group["index"], at))
    return found


@pytest.mark.parametrize("command, second, ratio", [
    ("Ruzhan's Reckoning", 2, 9.36 / 2.72), ("Ruzhan's Trap", 3, 1.52 / 1.22), ("Kelari's Brutality", 2, 1.0),
    ("Kelari's Deception", 2, 1.0)])
def test_u234_a_djinn_commands_second_hit_is_counted_once(engine, djinns, command, second, ratio):
    """(E2's U234, and Kelari's Deception found with it) Path of Building's data gave the later stat set the first set's damage as well:
    twice the game's number. Both sets grow alike, so their hits stand as their effectiveness numbers do (GrantedEffectStatSets of
    27643583); the clone's explosion is the blast's hit again (+ its own 17 to 25 at this level, left out; PoB grew the pair it takes
    over by the clone's own number, 0.30 of the blast at level 90)."""
    from builder.search import models

    row = next(c for c in models.DJINN_COMMANDS if c.name == command)
    index, active = djinns[row.djinn]
    one, two = (engine.call("minionSkillHit", index=index, active=active, skill=row.skill, statSet=n) for n in (1, second))
    print("PROBE", command, one.get("AverageHit"), two.get("AverageHit"), one.get("reason"))
    assert one["AverageHit"] > 0 and two["AverageHit"] / one["AverageHit"] == pytest.approx(ratio, rel=4e-3)  # (whole numbers a hit)
