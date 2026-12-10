"""UI5 (THE USER's answers to UI3's two questions, 10 Dec 13:33): a ban in a skill's support slot keeps that support
out of THAT skill only (request.skill_banned_supports, builder/search/pins.py), and an 'owned' entry frees ONE copy
(Context.owned_counts, State.spent, the shopping list). Pure: fake builds, no PoB."""

from __future__ import annotations

from collections import Counter
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from builder.request.schema import BuildRequest
from builder.search import pins
from tests.test_pins import FakeBuild, FakeGems


def banned_request(**bans) -> BuildRequest:
    return BuildRequest(main_skill="Spark", require={"skills": ["Arc"]},
                        skill_banned_supports=[{"skill": s, "supports": v} for s, v in bans.items()])


def test_no_bans_change_nothing():
    build = FakeBuild(BuildRequest(main_skill="Spark"), [["Spark", "Chain"], ["Arc", "Fork"]])
    assert pins.banned(build.ctx) == {}
    assert pins.guard(build, {"index": 1, "gems": [{"name": "Spark"}, {"name": "Pierce"}]})["gems"] == [
        {"name": "Spark"}, {"name": "Pierce"}]


def test_a_skill_ban_keeps_the_support_out_of_that_skill_only():
    build = FakeBuild(banned_request(Spark=["Chain"]), [["Spark", "Fork"], ["Arc", "Fork"]])
    build.set_group(index=1, gems=[{"name": "Spark"}, {"name": "Fork"}, {"name": "Chain"}])
    build.set_group(index=2, gems=[{"name": "Arc"}, {"name": "Fork"}, {"name": "Chain"}])
    assert build._groups == [["Spark", "Fork"], ["Arc", "Fork", "Chain"]]  # Arc may still use it
    groups = build.groups()
    assert pins.banned_in(build.ctx, groups[0]) == {"Chain"} and pins.banned_in(build.ctx, groups[1]) == set()


def test_place_takes_a_banned_support_out_of_a_start_build():
    build = FakeBuild(banned_request(Arc=["Fork"]), [["Spark", "Fork"], ["Arc", "Fork", "Pierce"]])
    assert pins.place(FakeGems(build, {})) == []
    assert build._groups == [["Spark", "Fork"], ["Arc", "Pierce"]]


def test_pins_and_bans_together():
    request = BuildRequest(main_skill="Spark", require={"skills": ["Arc"]},
                           skill_supports=[{"skill": "Arc", "supports": ["Chain"]}],
                           skill_banned_supports=[{"skill": "Spark", "supports": ["Chain"]}])
    build = FakeBuild(request, [["Spark", "Chain"], ["Arc"]])
    assert pins.place(FakeGems(build, {"Arc": {"Chain"}})) == []
    assert build._groups == [["Spark"], ["Arc", "Chain"]]
    build.set_group(index=1, gems=[{"name": "Spark"}, {"name": "Chain"}])
    assert build._groups[0] == ["Spark"]


def test_gems_candidates_leave_out_a_skill_ban():
    from builder.search.gems import Gems

    request = banned_request(Spark=["Chain"])
    ctx = SimpleNamespace(request=request, any_gems={"Spark": {"support": False}, "Chain": {"support": True}},
                          allowed_gem=lambda n: True, gem_price=lambda n: (0.0, "found"))
    groups = [{"index": 1, "gems": [{"name": "Spark", "support": False}]},
              {"index": 2, "gems": [{"name": "Arc", "support": False}]}]
    fake = SimpleNamespace(ctx=ctx, build=SimpleNamespace(call=lambda *a, **k: {"names": ["Chain", "Fork"]}),
                           used_supports=lambda groups, index: set())
    assert Gems.candidates(fake, 1, groups) == ["Fork"]
    assert Gems.candidates(fake, 2, groups) == ["Chain", "Fork"]


def test_request_validation():
    assert BuildRequest().skill_banned_supports == []  # old requests: no field, today's behaviour
    with pytest.raises(ValidationError, match="neither the main skill nor a required skill"):
        BuildRequest(skill_banned_supports=[{"skill": "Arc", "supports": ["Chain"]}])
    with pytest.raises(ValidationError, match="both pinned to Arc and banned from it"):
        BuildRequest(main_skill="Arc", skill_supports=[{"skill": "Arc", "supports": ["Chain"]}],
                     skill_banned_supports=[{"skill": "Arc", "supports": ["Chain"]}])
    with pytest.raises(ValidationError, match="required in the main skill's group and banned"):
        BuildRequest(main_skill="Arc", require={"supports": ["Chain"]},
                     skill_banned_supports=[{"skill": "Arc", "supports": ["Chain"]}])
    # pinned to one skill, banned from another: fine
    BuildRequest(main_skill="Arc", require={"skills": ["Spark"]}, skill_supports=[{"skill": "Spark", "supports": ["Chain"]}],
                 skill_banned_supports=[{"skill": "Arc", "supports": ["Chain"]}])


def test_end_check_reads_the_skills_own_group():
    from builder.data import GameData
    from builder.request.constraints import compile_request

    data = GameData()
    skill = data.active_skills[0]
    support = data.supports[0]
    compiled = compile_request(BuildRequest(main_skill=skill, skill_banned_supports=[{"skill": skill, "supports": [support]}]), data)
    assert not compiled.errors
    gem = lambda name, sup: {"name": name, "support": sup, "enabled": True}
    elsewhere = {"skillGroups": [{"enabled": True, "gems": [gem(skill, False)]},
                                 {"enabled": True, "gems": [gem("Other", False), gem(support, True)]}]}
    inside = {"skillGroups": [{"enabled": True, "gems": [gem(skill, False), gem(support, True)]}]}

    def pick(facts: dict):
        for check in compiled.checks:
            try:
                result = check(facts)
            except KeyError:
                continue
            if result.label == f"Supports banned from {skill}":
                return result
        raise AssertionError("no banned-supports check")
    assert pick(elsewhere).ok and not pick(inside).ok


# Owned: one copy per entry -------------------------------------------------------------------------------------------

def test_owned_counts_and_market_prices(monkeypatch):
    from builder.search import context

    monkeypatch.setattr(context, "preview_data", lambda request: None)
    monkeypatch.setattr(context.rare_prices, "use", lambda model: None)
    request = BuildRequest(require={"augments": ["Soul Core of Tacati"]},
                           owned_augments=["Soul Core of Tacati", "Soul Core of Tacati"])
    c = context.Context({"request": request.model_dump(), "augment_prices": {"Soul Core of Tacati": 30.0}})
    assert c.owned_counts["augments"] == Counter({"Soul Core of Tacati": 2})
    assert c.augment_prices["Soul Core of Tacati"] == 0.0 and c.augment_market["Soul Core of Tacati"] == 30.0


def test_spent_charges_the_copies_beyond_the_owned_entries():
    from builder.search.context import ItemOption
    from builder.search.state import Build

    def option(runes):
        return SimpleNamespace(price=1.0, runes=tuple(runes))

    def spent(owned_augments, owned_gems, runes, gem_groups):
        ctx = SimpleNamespace(
            owned_counts={"augments": Counter(owned_augments), "gems": Counter(owned_gems), "uniques": Counter()},
            augment_market={"Core": 30.0},
            gem_price=lambda name, owned=True: (0.0, "owned") if owned and name in owned_gems else (40.0, "exchange"))
        build = SimpleNamespace(ctx=ctx, equipped={"Helmet": option(runes[:1]), "Boots": option(runes[1:])},
                                character_runes={}, groups=lambda: [{"gems": [{"name": g, "support": True} for g in grp]}
                                                                     for grp in gem_groups])
        build.owned_extra = lambda copies: Build.owned_extra(build, copies)
        return Build.spent(build)
    assert ItemOption  # (the real option type carries `runes`)
    # two items (1 each), each with a Core: one owned entry frees one Core; the other costs 30
    assert spent(["Core"], [], ["Core", "Core"], []) == pytest.approx(2.0 + 30.0)
    assert spent(["Core", "Core"], [], ["Core", "Core"], []) == pytest.approx(2.0)
    # a lineage gem in two groups, owned once: one copy at 40
    assert spent([], ["Lin"], [], [["Lin"], ["Lin"]]) == pytest.approx(2.0 + 40.0)
    assert spent([], ["Lin"], [], [["Lin"]]) == pytest.approx(2.0)


def test_shopping_list_frees_one_copy_per_owned_entry():
    from builder.data import GameData
    from builder.report.shopping import shopping_list

    data = GameData()
    base = next(b for b in data.bases if b.get("type") == "Helmet")
    rune = "Soul Core of Tacati"
    gear = {"name": "H", "base": base["name"], "type": "Helmet", "price": 5.0, "confidence": "high", "rare": True,
            "runes": [rune, rune], "affixes": []}
    result = {"request": {"owned_augments": [rune], "owned_gems": ["Lin"], "budget": {}},
              "gear": {"Helmet": gear},
              "groups": [{"gems": [{"name": "Lin", "support": True}]}, {"gems": [{"name": "Lin", "support": True}]}]}
    out = shopping_list(result, data, {"augments": {rune: 30.0}, "gems": {"Lin": 40.0}})
    helmet = next(i for i in out["items"] if i["slot"] == "Helmet")
    assert [r["price"] for r in helmet["runes"]] == [0.0, 30.0] and helmet["runes"][0]["confidence"] == "owned"
    assert helmet["price"] == 5.0  # the search weighed the owned rune at 0 inside the item's price: nothing netted out
    lin = next(i for i in out["items"] if i["name"] == "Lin")
    assert lin["price"] == 40.0 and lin["market_price"] == 40.0  # two copies, one owned
    assert out["total"] == pytest.approx(5.0 + 30.0 + 40.0)
