"""(SEEDS1) A Timeless jewel scores with what its SEED makes of each notable. The bridge's draw (Lua) against
builder/timeless_draw.py (which test_timeless_draw.py holds to published in-game readings), then a pasted build passive by
passive, with made-up seeds in three sockets far apart. Boots one engine."""

from __future__ import annotations

import faulthandler
import random

import pytest

from builder import rules10
from builder import timeless_draw as draw

HOME, FAR, FARTHER = 60735, 51396, 47055
HIDDEN = 20785  # a socket with a notable in reach that another passive unlocks (55483)


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    if not rules10.on():
        pytest.skip("the 1.0 tree")
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("POE2_TREE", "1.0")
        yield PobEngine()
    if enabled:
        faulthandler.enable()


def jewel(version: int, seed: int, *becomes: str) -> str:
    """The jewel's text (Medved / Kulemak) with this seed, and its "becomes X" lines."""
    from builder.data import GameData
    from builder.search.jewels import SEED_RANGE
    from builder.search.radius import compact

    raw = next(u["raw"] for u in GameData().uniques if u["name"] == draw.pool(version)["name"])
    text, count = SEED_RANGE.subn(lambda m: f"{seed}{m.group(3)}", compact(raw, (2,)))
    assert count == 1
    return "\n".join([text.rstrip(), *(f"One Conquered Notable Passive Skill becomes {x}" for x in becomes)])


def pasted(engine, version: int, seed: int, socket: int, *becomes: str) -> dict:
    """A build with this jewel in this socket, saved as a code and pasted again; what the bridge says of the jewel."""
    from builder.pob import codes

    engine.call("newBuild")
    engine.call("setLevel", level=92)
    engine.call("setClass", className="Monk", ascendancy="Invoker")
    engine.call("allocate", add=[socket], fields=[])
    engine.call("equip", slot=f"Jewel {socket}", fields=[], raw=jewel(version, seed, *becomes))
    code = codes.encode(engine.call("exportXml")["xml"])
    engine.call("newBuild")
    engine.call("loadXml", xml=codes.decode(code))
    return engine.call("setTimeless")


def test_the_bridge_draws_as_the_module_does(engine):
    rng, cases, wanted = random.Random(5), [], []
    sockets, names = draw.data()["sockets"], list(draw.data()["overrides"])
    for _ in range(400):
        version = rng.choice((6, 7))
        low, high = draw.pool(version)["seeds"]
        socket = int(rng.choice(list(sockets)))
        seed, near = rng.randint(low, high), sockets[str(socket)]["notables"]
        passives = rng.sample(near, min(3, len(near)))
        case = [version, seed, socket, passives]
        said = draw.conquered(version, seed, socket, passives)
        places = []
        if version == 7:
            lines = rng.sample(names, rng.choice((1, 2)))
            unseen = rng.sample(near, len(near) // 4) if "parts" in sockets[str(socket)] else []
            case += [lines, unseen]
            places = sorted(draw.overridden(seed, socket, lines, set(unseen)) or [])
        cases.append(case)
        wanted.append(([said[p] for p in passives], places))
    got = engine.call("timelessDraw", cases=cases)["cases"]
    assert [(list(g["ids"]), [(p["name"], p["passive"]) for p in g["places"]]) for g in got] == wanted
    nothing = engine.call("timelessDraw", cases=[[6, 99, HOME, [5410]], [6, 8001, HOME, [5410]], [7, 12321, 43398, [5410]]])
    assert [g.get("number") for g in nothing["cases"]] == [None, None, None]


@pytest.mark.parametrize("version, seed, socket", [
    (6, 4242, HOME), (6, 777, HOME), (7, 12321, HOME), (6, 4242, FAR), (7, 12321, FARTHER)])
def test_a_pasted_build_has_the_seeds_notables_passive_by_passive(engine, version, seed, socket):
    info = pasted(engine, version, seed, socket)
    got = {n["id"]: n["name"] for n in info["nodes"]}
    assert got and {n["mode"] for n in info["nodes"]} == {"known"}
    pool = draw.pool(version)
    said = draw.conquered(version, seed, socket, got)
    print(socket, seed, {n["was"]: n["name"] for n in info["nodes"]})
    assert got == {p: pool["names"][pool["ids"].index(i)] for p, i in said.items()}
    assert set(got) <= set(draw.data()["sockets"][str(socket)]["notables"])
    assert all(n["lines"] for n in info["nodes"])


def test_the_build_counts_the_seeds_own_stats(engine):
    """Scorched Earth gives 15 Intelligence, War Tactics none: the same passives, two seeds."""
    near = draw.data()["sockets"][str(HOME)]["notables"]
    seeds = {}
    for seed in range(100, 8001):
        said = draw.conquered(6, seed, HOME, near[:1])[near[0]]
        seeds.setdefault(said, seed)
        if {"kalguur_notable1", "kalguur_notable2"} <= set(seeds):
            break
    value = {}
    for notable in ("kalguur_notable1", "kalguur_notable2"):
        pasted(engine, 6, seeds[notable], HOME)
        engine.call("allocate", add=[near[0]], fields=[])
        value[notable] = engine.call("stats", fields=["Int"])["Int"]
        lines = next(n["lines"] for n in engine.call("conqueredNodes")["nodes"] if n["id"] == near[0])
        assert ("+15 to Intelligence" in lines) == (notable == "kalguur_notable1")
    assert value["kalguur_notable1"] - value["kalguur_notable2"] == pytest.approx(15, abs=1)


def test_a_listed_notable_takes_its_place_and_the_other_reading_stands_beside_it(engine):
    lines = ("Kingslayer", "Twice Bled")
    info = pasted(engine, 7, 12321, HIDDEN, *lines)
    places = {p: x for x, p in draw.overridden(12321, HIDDEN, list(lines))}
    assert {n["id"]: n["becomes"] for n in info["nodes"] if n.get("becomes")} == places
    assert all(n["name"] == n["becomes"] for n in info["nodes"] if n.get("becomes"))
    assert {n["mode"] for n in info["nodes"]} == {"known"}
    row = engine.call("timelessRange", field="Life")
    other = {p: x for x, p in draw.overridden(12321, HIDDEN, list(lines), {55483})}
    assert other != places  # (this seed is one where the readings differ)
    assert len(row["others"]) == 1 and {p["id"]: p["name"] for p in row["others"][0]["there"]} == other
    assert {n["id"]: n["name"] for n in engine.call("setTimeless")["nodes"]} == {n["id"]: n["name"] for n in info["nodes"]}


def test_where_the_seed_cant_say_the_average_stays(engine):
    info = pasted(engine, 6, 99, HOME)  # no Heroic Tragedy has this seed
    assert info["nodes"] and {n["mode"] for n in info["nodes"]} == {"expected"}
    info = pasted(engine, 7, 12321, HOME, "Kingslayer", "No Such Notable")  # a line this data doesn't know
    assert info["nodes"] and {n["mode"] for n in info["nodes"]} == {"expected"}
    pasted(engine, 6, 4242, HOME)
    assert {n["mode"] for n in engine.call("setTimeless", seeds=False)["nodes"]} == {"expected"}
    assert {n["mode"] for n in engine.call("setTimeless", seeds=True)["nodes"]} == {"known"}


def _tribute(engine, seed: int, *lines: str) -> dict:
    """An Undying Hate at FARTHER with its first notable taken: {on: stats} with PoB's own Tribute reading and with ours."""
    info = pasted(engine, 7, seed, FARTHER, *lines)
    engine.call("allocate", add=[draw.data()["sockets"][str(FARTHER)]["notables"][0]], fields=[])
    engine.call("setConfig", vars={"customMods": "+100 to Tribute"})
    try:
        out = {}
        for on in (False, True):
            info = engine.call("setTimeless", tribute=on)
            out[on] = engine.call("stats", fields=["Tribute", "Str", "CharmLimit"])
        return {**out, "names": [n["name"] for n in info["nodes"] if n["allocated"]]}
    finally:
        engine.call("setTimeless", tribute=True)
        engine.call("setConfig", vars={"customMods": ""})


def test_tribute_counts_whole_and_before_the_attributes(engine):
    """(U262) PoB sums the flat Tribute alone, and after the attributes and the charm limit: "+2 to Strength per 25 Tribute"
    and "+1 Charm Slot if you have at least 100 Tribute" read 0, "20% increased Tribute" gave none."""
    seen = _tribute(engine, 102)
    assert "Cruel Strength" in seen["names"]
    tribute = seen[True]["Tribute"]
    assert tribute == seen[False]["Tribute"] > 100 and "Disciple of Darkness" not in seen["names"]
    assert seen[True]["Str"] - seen[False]["Str"] == 2 * (tribute // 25) * seen["names"].count("Cruel Strength")
    seen = _tribute(engine, 117)
    assert seen["names"].count("Disciple of Darkness") == 1
    assert seen[True]["Tribute"] == pytest.approx(1.2 * seen[False]["Tribute"])


def test_a_charm_slot_from_tribute_counts(engine):
    first = draw.data()["sockets"][str(FARTHER)]["notables"][0]
    seed = next(s for s in range(79, 3000) if draw.overridden(s, FARTHER, ["Stratified Wards"]) == [("Stratified Wards", first)])
    seen = _tribute(engine, seed, "Stratified Wards")
    assert "Stratified Wards" in seen["names"]
    assert seen[True]["CharmLimit"] - seen[False]["CharmLimit"] == 1


FIELDS = ["Str", "Dex", "Int", "Life", "Mana", "Spirit", "EnergyShield", "Armour", "Evasion", "FireResist", "ColdResist",
          "LightningResist", "ChaosResist", "Tribute", "TotalEHP", "LifeRegenRecovery", "ManaRegenRecovery", "CombinedDPS"]


@pytest.mark.parametrize("version", [6, 7])
def test_a_seeds_what_if_is_the_jewel_really_socketed(engine, version):
    """(Part C) bridge.timelessDeltas: held notables, one walked to, one left."""
    slot = f"Jewel {FARTHER}"
    low, high = draw.pool(version)["seeds"]
    pasted(engine, version, low, FARTHER)
    near = draw.data()["sockets"][str(FARTHER)]["notables"]
    engine.call("allocate", add=near[:4], fields=[])

    def become(seed: int) -> dict[str, str]:
        return {str(p): i for p, i in draw.conquered(version, seed, FARTHER, near).items()}

    circle = engine.call("timelessCircle", reach=30)["nodes"]
    assert {n["id"] for n in circle if n["type"] == "Notable"} == set(near)
    held = {n["id"]: set(n["depends"]) for n in circle if n["allocated"]}
    free = {n["id"]: n["path"] for n in circle if not n["allocated"] and n.get("path")}
    assert set(near[:4]) <= set(held) and free
    seeds = random.Random(version).sample(range(low, high + 1), 5)
    cases = [{"nodes": become(seed)} for seed in seeds]
    before = engine.call("stats", fields=FIELDS)
    guessed = engine.call("timelessDeltas", cases=cases, fields=FIELDS)["results"]
    assert engine.call("stats", fields=FIELDS) == before  # (all put back)
    assert {str(n["id"]): n["name"] for n in engine.call("setTimeless")["nodes"]} == {
        p: draw.pool(version)["names"][draw.pool(version)["ids"].index(i)] for p, i in become(low).items()}
    for seed, guess in zip(seeds, guessed):
        engine.call("equip", slot=slot, fields=[], raw=jewel(version, seed))
        real = engine.call("stats", fields=FIELDS)
        assert {k: guess.get(k) for k in real} == pytest.approx(real), seed
    # a seed with a free notable walked to and a held one left (the build now wears seeds[-1])
    walk = min(free, key=lambda p: (len(free[p]), p))
    leave = next(p for p in near[:4] if FARTHER not in held[p] and not held[p] & set(free[walk]))
    case = {"nodes": become(seeds[0]), "add": [walk], "addPaths": True, "attribute": 1, "remove": sorted(held[leave])}
    guess = engine.call("timelessDeltas", cases=[case], fields=FIELDS)["results"][0]
    engine.call("equip", slot=slot, fields=[], raw=jewel(version, seeds[0]))
    engine.call("allocate", add=[walk], attribute=1, fields=[])
    engine.call("allocate", remove=sorted(held[leave]), fields=[])
    real = engine.call("stats", fields=FIELDS)
    assert {k: guess.get(k) for k in real} == pytest.approx(real)


def test_a_conquered_notables_mark_line_reaches_the_mark(engine):
    """(E6C's find, 30 Dec) Targeted Strike's "20% increased Effect of your Mark Skills" was read as a flask's own effect and gave
    nothing. Sniper's Mark gives extra crit damage: there it shows, as a what-if and with the jewel really socketed."""
    near = draw.data()["sockets"][str(FARTHER)]["notables"]
    low, high = draw.pool(6)["seeds"]
    strike = draw.pool(6)["ids"][draw.pool(6)["names"].index("Targeted Strike")]
    seed = next(s for s in range(low, high + 1) if draw.conquered(6, s, FARTHER, near[:1])[near[0]] == strike)
    pasted(engine, 6, seed, FARTHER)
    engine.call("allocate", add=near[:1], fields=[])
    engine.call("setGroup", gems=[{"name": "Spark", "level": 20, "quality": 0}], fields=[])
    engine.call("setGroup", gems=[{"name": "Sniper's Mark", "level": 20, "quality": 0}], fields=[])
    cases = [{"nodes": {str(near[0]): become}} for become in ("", strike)]
    nothing, marked = (r["CritMultiplier"] for r in engine.call("timelessDeltas", cases=cases, fields=["CritMultiplier"])["results"])
    assert nothing > 2.1, "the Mark's own extra crit damage"
    assert marked - nothing == pytest.approx(0.2 * (nothing - 2.0), rel=0.05)  # (a fifth more of what the Mark gives)
    assert engine.call("stats", fields=["CritMultiplier"])["CritMultiplier"] == pytest.approx(marked)


def test_a_conquerors_keystone_as_a_what_if(engine):
    """A held keystone in the circle becomes the conqueror's: the what-if of Vorana's on Medved's jewel is Vorana's jewel."""
    from builder.search import timeless

    legions = {int(k): row["id"] for k, row in timeless.jewel(6)["keystones"].items()}
    for socket in sorted(int(s) for s in draw.data()["sockets"]):
        pasted(engine, 6, 4242, socket)
        keystone = next((n for n in engine.call("timelessCircle", reach=60)["nodes"] if n["type"] == "Keystone"), None)
        if keystone and (keystone["allocated"] or keystone.get("path")):
            break
    else:
        pytest.skip("no keystone in any circle a Monk can reach")
    engine.call("allocate", add=[keystone["id"]], fields=[])
    now = next(n for n in engine.call("timelessCircle", reach=0)["nodes"] if n["id"] == keystone["id"])
    assert now["allocated"] and now["name"] == keystone["name"]  # (the original's name, whatever it is now)
    guess = engine.call("timelessDeltas", cases=[{"nodes": {str(keystone["id"]): legions[1]}}, {"nodes": {}}], fields=FIELDS)["results"]
    medved = engine.call("stats", fields=FIELDS)
    raw = jewel(6, 4242)
    assert "by the line of Medved" in raw
    engine.call("equip", slot=f"Jewel {socket}", fields=[], raw=raw.replace("Medved", "Vorana"))
    vorana = engine.call("stats", fields=FIELDS)
    lines = next(n["lines"] for n in engine.call("conqueredNodes")["nodes"] if n["id"] == keystone["id"])
    print(socket, keystone["name"], lines)
    assert {k: guess[0].get(k) for k in vorana} == pytest.approx(vorana)
    assert {k: guess[1].get(k) for k in medved} == pytest.approx(medved)


def test_a_wrong_what_if_leaves_nothing_behind(engine):
    pasted(engine, 6, 4242, FARTHER)
    near = draw.data()["sockets"][str(FARTHER)]["notables"]
    before = engine.call("setTimeless")["nodes"]
    with pytest.raises(Exception, match="no such notable"):
        engine.call("timelessDeltas", cases=[{"nodes": {str(near[0]): "kalguur_notable3", str(near[1]): "nothing_like_it"}}], fields=[])
    assert engine.call("setTimeless")["nodes"] == before


def searching(engine, seconds: float, **request):
    """A search for Ice Shot, set up and its tree grown for so long."""
    from builder import clock
    from builder.data.prices import PriceFeed
    from builder.request.schema import BuildRequest
    from builder.search import timeless_seeds
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    try:
        table = PriceFeed().table(refresh=False)
    except Exception as error:  # no cached prices: nothing to buy
        pytest.skip(f"no price data ({error})")
    payload = make_payload(BuildRequest(main_skill="Ice Shot", budget={"gear_tier": "endgame"}, **request), table)
    ctx = Context(payload)
    if not set(timeless_seeds.VERSIONS) <= {o.name for o in ctx.item_options.get("Jewel", [])}:
        pytest.skip("the two jewels aren't priced")
    search = Search(engine, None, payload, enumerate_skeletons(ctx, ["Ice Shot"])[0][0].as_dict(), 0)
    search.setup(quests=False)
    search.tree.grow(clock.now() + seconds)
    return search


def test_the_jewel_the_request_names_is_the_one_worn(engine):
    """(Part D) A required jewel given with its seed and conqueror: that very one, free as an owned one is, in the socket where it does
    most, its lock moved with it; and the list shows what other seeds would do there."""
    from builder import clock
    from builder.search import timeless_seeds, unfinished

    search = searching(engine, 10, require={"uniques": ["Heroic Tragedy"]}, owned_uniques=["Heroic Tragedy"],
                       timeless_seeds=[{"name": "Heroic Tragedy", "seed": 4242, "conqueror": "Medved"}])
    build, jewels = search.build, search.jewels
    ((first, mine),) = jewels.seeds().held().items()
    assert timeless_seeds.given(mine) == 4242 and "by the line of Medved" in mine.raw and mine.price == 0.0
    assert first in build.locked_slots
    assert [row["part"] for row in unfinished.rows(build)].count(timeless_seeds.SOCKET_PART) == 1  # (no other socket was tried yet)
    before = build.score
    better = jewels.timeless_trial(clock.now() + 120)
    ((slot, worn),) = jewels.seeds().held().items()
    print(better, first, "->", slot, round(before, 4), round(build.score, 4), jewels.seeds().record)
    record = jewels.seeds().record
    assert worn.raw == mine.raw and worn.price == 0.0 and record["glance"]
    assert timeless_seeds.SOCKET_PART not in [row["part"] for row in unfinished.rows(build)]
    assert {row[2] for row in record["study"]} <= {4242} and (build.score > before if better else build.score == pytest.approx(before))
    assert {s for s in build.locked_slots if s.startswith("Jewel ")} == {slot} and int(slot.split()[-1]) in search.tree.required
    assert slot == first or int(first.split()[-1]) not in search.tree.required
    assert not search.ensure_required_items(after_search=True)  # (nothing had to go back)
    now, (found,) = build.score, jewels.seed_lists()
    assert found["worn"] == 4242 and found["jewel"] == "Heroic Tragedy" and len(found["rows"]) == 20
    assert found["rows"][0]["gain"] > -1e-6 and build.score == pytest.approx(now)
    assert build.call("treeCheck")["ok"] and search.tree.points_left() >= 0


def test_the_search_picks_jewel_seed_and_socket(engine):
    """(Part C, whole) An Ice Shot search with its tree grown for a short while: timeless_trial leaves it better and legal, or as it was."""
    from builder import clock
    from builder.search import timeless_seeds

    search = searching(engine, 20)
    build, jewels = search.build, search.jewels
    before, worn = build.score, dict(build.equipped)
    better = jewels.timeless_trial(clock.now() + 240)
    found = jewels.seed_search
    print(better, round(before, 4), round(build.score, 4), found.record)
    assert found.record["glance"] and found.record["study"]
    held = found.held()
    if better:
        assert build.score > before and len(held) == 1  # (Limited to: 1 Historic)
        option = next(iter(held.values()))
        assert "if you find it" in option.price_note
        now, wears = build.score, dict(build.equipped)
        began, lists = clock.now(), found.lists(20)
        print(round(clock.now() - began, 1), "s", [(x["jewel"], x["socket"], x["worn"], x["instead_of"], x["conquerors"], x["rows"][:2]) for x in lists])
        assert [x["jewel"] for x in lists][0] == option.name and lists[0]["worn"] == timeless_seeds.given(option)
        assert all(x["instead_of"] and option.name in x["instead_of"] for x in lists[1:])  # (Limited to: 1 Historic)
        assert lists[0]["rows"][0]["gain"] < 0.01  # (the worn one is the best there is, or as good as)
        assert 0.0 < found.ranking and found.listing(20.0) <= 20.0
        for row in lists:
            gains = [r["gain"] for r in row["rows"]]
            assert len(gains) == 20 and gains == sorted(gains, reverse=True) and row["conquerors"] and row["price"] is not None
            assert all(r["changes"].keys() == row["notables"].keys() and r["dps"] > 0 for r in row["rows"])
        assert build.score == pytest.approx(now) and build.equipped == wears  # (the lists leave the build as it was)
    else:
        assert build.score == pytest.approx(before) and build.equipped == worn
    assert build.call("treeCheck")["ok"] and search.tree.points_left() >= 0
    evals = build.evals
    assert not jewels.timeless_trial(clock.now() + 240) and build.evals == evals  # (nothing changed: nothing looked at again)
