"""(SEEDS1, part D) A Timeless jewel by its seed: the links to the trade site, the request's own field and the shopping list.
No Path of Building and no request to the site: the seeds here are made up."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from builder import timeless_draw
from builder.data import trade_links
from builder.request.schema import BuildRequest

DATA = Path(__file__).resolve().parents[1] / "data" / "trade"
PLAIN = {
    "Heroic Tragedy": "Rarity: UNIQUE\nHeroic Tragedy\nTimeless Jewel\nLimited to: 1 Historic\nVariant: Vorana\nVariant: Medved\n"
                      "Variant: Olroth\nSelected Variant: 1\nRadius: Very Large\nImplicits: 0\n"
                      "{variant:1}Remembrancing (100-8000) songworthy deeds by the line of Vorana\n"
                      "{variant:2}Remembrancing (100-8000) songworthy deeds by the line of Medved\n"
                      "{variant:3}Remembrancing (100-8000) songworthy deeds by the line of Olroth\n"
                      "Passives in radius are Conquered by the Kalguur\nHistoric",
}


def query_of(link: str) -> dict:
    return trade_links.unpacked(link.rstrip("/").split("/")[-1])


def test_a_link_holds_its_search():
    query = trade_links.seed_query("Heroic Tragedy", [4242, 777], ["Medved", "Olroth"])
    link = trade_links.search_link("Some League", query)
    assert query_of(link) == query and "Some%20League" in link and "=" not in link.split("/")[-1]
    assert query["name"] == "Heroic Tragedy" and query["type"] == "Timeless Jewel"
    (group,) = query["stats"]
    assert group["type"] == "count" and group["value"] == {"min": 1} and len(group["filters"]) == 4  # (any of them)
    assert group["filters"][0] == {"id": "explicit.stat_3418580811|22", "value": {"min": 4242, "max": 4242}}


def test_the_site_names_its_searches_that_way():
    """Each answer the site gave us holds what was asked in its name."""
    checked = 0
    for path in sorted((DATA / "searches").glob("*.json"))[:40]:
        saved = json.loads(path.read_text(encoding="utf-8"))
        name = saved.get("id") or (saved.get("answer") or {}).get("id")
        if isinstance(name, str) and name.startswith("H4sI"):
            query = trade_links.unpacked(name)
            assert "status" in query or "stats" in query or "filters" in query
            assert trade_links.unpacked(trade_links.packed(query)) == query
            checked += 1
    if not checked:
        pytest.skip("no saved searches here")


def test_the_seed_filters_are_the_sites_own():
    path = DATA / "stats.json"
    if not path.exists():
        pytest.skip("the site's filter list isn't saved here")
    rows = json.loads(path.read_text(encoding="utf-8"))["entries"]
    for name, option in trade_links.OPTIONS.items():
        said = rows[f"{trade_links.SEED_LINE}|{option}"]["text"]
        assert name in said and "#" in said.split(name)[0]
    assert set(trade_links.OPTIONS) == {name for names in timeless_draw.CONQUERORS.values() for name in names}


def test_each_row_gets_its_link_and_each_conqueror_one_for_all():
    lists = [{"jewel": "Undying Hate", "conquerors": ["Kurgal", "Tecrod"], "rows": [{"seed": 12321}, {"seed": 777}]}]
    (found,) = trade_links.with_links(lists, "Some League")
    assert [len(query_of(r["link"])["stats"][0]["filters"]) for r in found["rows"]] == [2, 2]
    assert [x["conqueror"] for x in found["links"]] == ["Kurgal", "Tecrod"]
    whole = query_of(found["links"][1]["link"])["stats"][0]["filters"]
    assert {f["id"] for f in whole} == {"explicit.stat_3418580811|27"} and [f["value"]["min"] for f in whole] == [12321, 777]
    assert trade_links.with_links(lists, None) == lists  # (no league known: the seeds without links)


# The request's field --------------------------------------------------------------------------------------------------


def request(**seed):
    asked = {"name": "Heroic Tragedy", "seed": 4242, "conqueror": "Medved", **seed}
    return BuildRequest(require={"skills": ["Ice Shot"], "uniques": ["Heroic Tragedy"]}, timeless_seeds=[asked])


def test_a_seed_in_the_request():
    assert request().timeless_seeds[0].seed == 4242
    for wrong, said in [({"seed": 99}, "from 100 to 8000"), ({"conqueror": "Kurgal"}, "Vorana, Medved or Olroth, not Kurgal"),
                        ({"conqueror": ""}, "choose the name on yours"), ({"name": "The Adorned"}, "has no seed"),
                        ({"name": "Undying Hate", "conqueror": "Kurgal"}, "isn't a required unique")]:
        with pytest.raises(ValidationError, match=said):
            request(**wrong)
    with pytest.raises(ValidationError, match="given twice"):
        BuildRequest(require={"skills": ["Ice Shot"], "uniques": ["Heroic Tragedy"]},
                     timeless_seeds=[{"name": "Heroic Tragedy", "seed": s, "conqueror": "Medved"} for s in (4242, 777)])


def test_the_check_asks_for_the_number_of_an_owned_one():
    from test_ui5 import _rules

    def said(**extra):
        return [rule for rule in _rules(require={"uniques": ["Heroic Tragedy"]}, **extra)[0] if rule[0] == "timeless_seed"]

    own = {"owned_uniques": ["Heroic Tragedy"]}
    assert said(**own) == [("timeless_seed", "warning")] and not said()
    assert not said(**own, timeless_seeds=[{"name": "Heroic Tragedy", "seed": 4242, "conqueror": "Medved"}])


def jewel():
    from builder.search.context import ItemOption

    return ItemOption("Heroic Tragedy", "Timeless Jewel", "Jewel", None, PLAIN["Heroic Tragedy"], True, 1.5, "high", 1)


def test_the_asked_jewel_is_that_very_one():
    from builder.search import timeless_seeds

    found = timeless_seeds.as_asked(request(), jewel())
    assert "Remembrancing 4242 songworthy deeds by the line of Medved" in found.raw
    assert "Vorana" not in found.raw and "(100-8000)" not in found.raw
    assert timeless_seeds.given(found) == 4242 and found.variants == ("Medved",) and "not known" in found.price_note
    assert found.describe()["seed"] == 4242
    other = jewel()
    assert timeless_seeds.as_asked(SimpleNamespace(timeless_seeds=[]), other) is other and "seed" not in other.describe()


def test_a_required_jewels_lock_goes_with_it():
    from builder.search.timeless_seeds import SeedSearch

    build = SimpleNamespace(locked_slots={"Helmet", "Jewel 5"}, equipped={"Jewel 5": jewel()})
    tree = SimpleNamespace(required={5, 60})
    search = SeedSearch(SimpleNamespace(build=build, tree=tree, gear=None, slot=lambda n: f"Jewel {n}"))
    assert search.home() == 5
    search.move_lock(5, 7)
    assert build.locked_slots == {"Helmet", "Jewel 7"} and tree.required == {7, 60}
    search.move_lock(None, 9)
    assert build.locked_slots == {"Helmet", "Jewel 7"} and tree.required == {7, 60}  # (not a required one: nothing locked)


def test_a_socket_not_compared_is_said():
    from builder.search import timeless_seeds, unfinished
    from builder.search.jewels import Jewels

    asked = [{"name": "Heroic Tragedy", "seed": 4242, "conqueror": "Medved"}]
    for seeds, told in ((asked, 1), ([], 0)):  # (no number and the switch off: any copy, counted as the average wherever it stands)
        jewels = object.__new__(Jewels)
        jewels.build = SimpleNamespace(equipped={})
        jewels.ctx = SimpleNamespace(request=SimpleNamespace(timeless_seeds=seeds))
        jewels.seed_search = timeless_seeds.SeedSearch(SimpleNamespace(build=jewels.build, tree=None, gear=None))
        jewels.seed_socket_open("The Adorned")
        assert not unfinished.rows(jewels.build)
        jewels.seed_socket_open("Heroic Tragedy")
        rows = unfinished.rows(jewels.build)
        assert len(rows) == told
    jewels.ctx.request.timeless_seeds = asked
    jewels.seed_socket_open("Heroic Tragedy")
    (row,) = unfinished.rows(jewels.build)
    text, page = unfinished.describe(row), (Path(__file__).resolve().parents[1] / "builder/web/static/app.js").read_text("utf-8")
    assert "Your Heroic Tragedy stands in the first socket" in text
    for words in ("Keep working on this build", "One more jewel round", "Optimize this part only"):  # (the page's own words)
        assert words in text and words in page


def test_how_many_copies_of_one_number_are_listed():
    from builder.search.timeless_seeds import SeedSearch

    ctx = SimpleNamespace(unique_prices={"Heroic Tragedy": [0.4, 7901 * 3], "Undying Hate": [1.0, None]})
    search = SeedSearch(SimpleNamespace(build=None, tree=None, gear=None, ctx=ctx))
    assert search.expected("Heroic Tragedy", 1) == pytest.approx(1.0) and search.expected("Heroic Tragedy", 3) == pytest.approx(3.0)
    assert search.expected("Undying Hate", 5) is None
    assert search.listing(20.0) == 20.0  # (nothing ranked yet on this build)
    search.ranking = 1.5
    assert search.listing(20.0) == 6.0 and search.listing(5.0) == 5.0


def test_an_owned_jewel_without_its_seed_gets_none_chosen():
    from builder.search import timeless_seeds

    def choices(**asked):
        own = SimpleNamespace(timeless_seeds=[], owned_uniques=asked.get("owned", []), require=SimpleNamespace(uniques=[]))
        option = timeless_seeds.as_asked(asked.get("request", own), jewel())
        ctx = SimpleNamespace(request=own, item_options={"Jewel": [option]}, compiled=SimpleNamespace(request=own))
        build = SimpleNamespace(equipped={}, locked_slots=set())
        search = timeless_seeds.SeedSearch(SimpleNamespace(build=build, tree=None, gear=None, ctx=ctx))
        return search.options(), search.choices()

    assert [len(x) for x in choices()] == [1, 1]
    assert [len(x) for x in choices(owned=["Heroic Tragedy"])] == [1, 0]  # (which one it is isn't known)
    assert [len(x) for x in choices(owned=["Heroic Tragedy"], request=request())] == [1, 1]


def test_the_shopping_list_searches_for_the_seed():
    from builder.report import shopping

    gear = {"name": "Heroic Tragedy", "variants": ["Medved"], "seed": 4242}
    entry = {"kind": "unique", "name": "Heroic Tragedy", "base": "Timeless Jewel", "price": 1.5}
    data = SimpleNamespace(uniques=[{"name": "Heroic Tragedy", "raw": PLAIN["Heroic Tragedy"]}])
    shopping.version_entry(entry, gear, data, None, {})
    assert entry["seed"] == 4242 and "seed 4242 by Medved" in entry["note"] and "any seed" in entry["note"]
    ((label, query), *_) = shopping.unique_ladder(entry)
    assert {"id": "explicit.stat_3418580811|22", "value": {"min": 4242, "max": 4242}} in query["query"]["stats"][0]["filters"]


def test_the_finish_chooses_the_seed_once_more_only_where_the_search_runs(monkeypatch):
    from builder import clock
    from builder.pob.pool import Cancelled
    from builder.search import inner

    asked, trace = [], []

    def search(by_seed, held):
        seeds = SimpleNamespace(held=lambda: held, choices=lambda: {6: "it"}, reseed=lambda *args: asked.append(args) or True)
        return SimpleNamespace(jewels=SimpleNamespace(by_seed=by_seed, seeds=lambda: seeds), build=SimpleNamespace(score=1.0),
                               weigh_uptimes="as the finish weighs")

    monkeypatch.setattr(inner, "_bounded", lambda found, end, phase, fn, *args: fn(*args))
    inner.last_seed(search(False, {"Jewel 5": "it"}), float("inf"), trace)
    inner.last_seed(search(True, {}), float("inf"), trace)
    assert not asked and not trace
    now = clock.now()
    inner.last_seed(search(True, {"Jewel 5": "it"}), now + 3.0, trace)
    ((options, end, weigh),) = asked
    assert options == {6: "it"} and end <= now + 3.0 and weigh == "as the finish weighs" and trace == [["last seed (another one)", 1.0]]

    def cancelled(*args):
        raise Cancelled

    monkeypatch.setattr(inner, "_bounded", cancelled)
    inner.last_seed(search(True, {"Jewel 5": "it"}), now + 3.0, trace)
    assert len(trace) == 1  # (a run that is cancelled here goes on to its end with what it has)


def test_the_worn_jewels_list_comes_whatever_the_time(monkeypatch):
    from builder import clock
    from builder.search import inner

    cuts, trace, said, given, ended = [], [], [], [], []
    one, other = {"jewel": "one"}, {"jewel": "other"}

    def lists(worn, late, rows, fails=False, ends=False):
        def made(deadline, found):
            found.extend(rows)
            if fails:
                raise ValueError("no such notable")

        now = clock.now()
        seeds = SimpleNamespace(held=lambda: {"Jewel 5": "it"} if worn else {}, listing=lambda most: most,
                                options=lambda: {6: SimpleNamespace(name="one"), 7: SimpleNamespace(name="other")})
        ended.append(ends)
        hard = SimpleNamespace(before=lambda owe: now + (-50.0 if late else 50.0) - owe, cut=lambda *args: cuts.append(args[2]))
        search = SimpleNamespace(build=SimpleNamespace(score=1.0), jewels=SimpleNamespace(seeds=lambda: seeds, seed_lists=made))
        return inner.seed_lists(search, hard, 5.0, said, trace)

    monkeypatch.setattr(inner, "_bounded", lambda search, end, phase, fn: given.append(end - clock.now()) or fn() or ended[-1])
    assert lists(True, True, [one]) == [one] and trace == [["seed lists", 1.0]]  # (past the end, but it is worn)
    assert cuts.pop() == "no time was left to list the best other seeds for this build"
    assert lists(False, True, [other]) == [] and not cuts  # (nobody waits for it)
    assert lists(False, False, [other]) == [other] and lists(True, False, [one, other]) == [one, other] and not cuts
    assert lists(True, False, [one]) == [one] and not cuts  # (no socket for the other one: nothing was cut)
    assert lists(True, False, [], ends=None) == [] and "best one and other seeds" in cuts.pop()  # (stopped at its end: said)
    assert not said and lists(True, False, [one], fails=True) == [one] and "no such notable" in said[0]["basis"]  # (what was done stays)
    assert [round(seconds, -1) for seconds in given] == [20, 20, 40, 40, 40, 40]  # (two lists where there is time for the second)
