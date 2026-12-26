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
    with pytest.raises(ValidationError, match="banned from Arc, which isn't a required skill"):  # (MAINRULE5, FIX FOR TRAIN188 (f): MAINRULE2's one list, THE USER 19 Dec: no main skill to name)
        BuildRequest(skill_banned_supports=[{"skill": "Arc", "supports": ["Chain"]}])
    with pytest.raises(ValidationError, match="both pinned to Arc and banned from it"):
        BuildRequest(main_skill="Arc", skill_supports=[{"skill": "Arc", "supports": ["Chain"]}],
                     skill_banned_supports=[{"skill": "Arc", "supports": ["Chain"]}])
    # (MAINRULE5, FIX FOR TRAIN188 (f)) no main skill since MAINRULE2 (THE USER 19 Dec: one list): the search picks the
    # central skill whose group takes the required supports, so a support required AND banned from one required skill is
    # no contradiction the request can see; the search keeps it out of Arc's group (pins.banned_in in Gems.candidates,
    # pins.guard), and the setup names the ban when that skill is the central one (pins.required_support_problems)
    accepted = BuildRequest(main_skill="Arc", require={"supports": ["Chain"]},
                            skill_banned_supports=[{"skill": "Arc", "supports": ["Chain"]}])
    assert accepted.main_skill is None and accepted.require.skills == ["Arc"]
    # pinned to one skill, banned from another: fine
    BuildRequest(main_skill="Arc", require={"skills": ["Spark"]}, skill_supports=[{"skill": "Spark", "supports": ["Chain"]}],
                 skill_banned_supports=[{"skill": "Arc", "supports": ["Chain"]}])



def test_a_required_support_banned_from_the_central_skill_is_named_at_setup():
    """(MAINRULE5; the manager's 21 Dec 06:46 decision) required supports go in the search's CENTRAL skill's group;
    schema can't know that skill, so the setup names a required support the request bans from it (it was a schema check
    on the retired main_skill, never raised since the fold); per-skill pin / ban pairs stay a schema error."""
    from types import SimpleNamespace

    from builder.search import pins

    request = BuildRequest(require={"skills": ["Arc", "Spark"], "supports": ["Chain", "Fork"]},
                           skill_banned_supports=[{"skill": "Arc", "supports": ["Chain"]}])
    ctx = SimpleNamespace(request=request)
    assert pins.required_support_problems(ctx, "Arc", ["Chain", "Fork"]) == [
        "required support Chain is banned from Arc, the central skill whose group takes the required supports",
        "required support Fork can't support Arc"]
    assert pins.required_support_problems(ctx, "Spark", ["Chain"]) == ["required support Chain can't support Spark"]
    with pytest.raises(ValidationError, match="both pinned to Arc and banned from it"):
        BuildRequest(require={"skills": ["Arc"]}, skill_supports=[{"skill": "Arc", "supports": ["Chain"]}],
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

    def spent(owned_augments, owned_gems, runes, gem_groups, character_runes=None):
        ctx = SimpleNamespace(
            owned_counts={"augments": Counter(owned_augments), "gems": Counter(owned_gems), "uniques": Counter()},
            augment_market={"Core": 30.0},
            gem_price=lambda name, owned=True: (0.0, "owned") if owned and name in owned_gems else (40.0, "exchange"))
        build = SimpleNamespace(ctx=ctx, equipped={"Helmet": option(runes[:1]), "Boots": option(runes[1:])},
                                character_runes=character_runes or {}, groups=lambda: [{"gems": [{"name": g, "support": True} for g in grp]}
                                                                     for grp in gem_groups])
        build.owned_extra = lambda copies: Build.owned_extra(build, copies)
        # (TRAIN181: META2's 0f07ba810 Build.spent adds the Squire's weapon copy; no Weapon 1 here, so 0)
        build.squire_weapon_price = lambda groups: Build.squire_weapon_price(build, groups)
        return Build.spent(build)
    assert ItemOption  # (the real option type carries `runes`)
    # items: each option's price already holds its runes as RuneCatalog.price charged them (0 only for owned copies):
    # nothing added for item runes
    assert spent(["Core"], [], ["Core", "Core"], []) == pytest.approx(2.0)
    # character rune slots priced 0 as owned: the copies past the owned count (after the items' copies) at market
    both = {"R1": ("Core", 0.0), "R2": ("Core", 0.0)}
    assert spent(["Core"], [], [], [], both) == pytest.approx(2.0 + 30.0)
    assert spent(["Core"], [], ["Core"], [], {"R1": ("Core", 0.0)}) == pytest.approx(2.0 + 30.0)
    assert spent(["Core", "Core"], [], [], [], both) == pytest.approx(2.0)
    # a lineage gem in two groups, owned once: one copy at 40
    assert spent([], ["Lin"], [], [["Lin"], ["Lin"]]) == pytest.approx(2.0 + 40.0)
    assert spent([], ["Lin"], [], [["Lin"]]) == pytest.approx(2.0)


def test_shopping_list_frees_one_copy_per_owned_entry():
    from builder.data import GameData
    from builder.report.shopping import shopping_list

    data = GameData()
    base = next(b for b in data.bases if b.get("type") == "Helmet")
    rune = "Soul Core of Tacati"
    # (the item's price holds its runes as the search charged them: the owned copy 0, the second copy 30)
    gear = {"name": "H", "base": base["name"], "type": "Helmet", "price": 35.0, "confidence": "high", "rare": True,
            "runes": [rune, rune], "affixes": []}
    result = {"request": {"owned_augments": [rune], "owned_gems": ["Lin"], "budget": {}},
              "gear": {"Helmet": gear},
              "groups": [{"gems": [{"name": "Lin", "support": True}]}, {"gems": [{"name": "Lin", "support": True}]}]}
    out = shopping_list(result, data, {"augments": {rune: 30.0}, "gems": {"Lin": 40.0}})
    helmet = next(i for i in out["items"] if i["slot"] == "Helmet")
    assert [r["price"] for r in helmet["runes"]] == [0.0, 30.0] and helmet["runes"][0]["confidence"] == "owned"
    assert helmet["price"] == 5.0  # the item alone: its runes netted out at their per-copy prices
    lin = next(i for i in out["items"] if i["name"] == "Lin")
    assert lin["price"] == 40.0 and lin["market_price"] == 40.0  # two copies, one owned
    assert out["total"] == pytest.approx(5.0 + 30.0 + 40.0)


def test_rune_catalog_frees_only_the_owned_copies():
    from builder.search.rares import RuneCatalog

    ctx = SimpleNamespace(ssf=False, price_cap=10.0)  # (a cap below the core's market: an owned copy is still free)
    catalog = RuneCatalog(ctx, {"Core": 30.0, "Iron": 0.5})
    worn = {"Helmet": SimpleNamespace(runes=("Core",)), "Boots": SimpleNamespace(runes=("Iron",)), "Belt": None}
    catalog.owned, catalog.worn = {"Core": 1}, lambda: worn
    assert catalog.price("Core", "Helmet") == 0.0  # the Helmet's own copy is the owned one
    assert catalog.price("Core", "Boots") is None  # a second copy at market, here past the cap: not offered
    ctx.price_cap = 100.0
    assert catalog.price("Core", "Boots") == 30.0 and catalog.price("Core") == 30.0  # (no slot: the cautious side)
    worn["Helmet"] = SimpleNamespace(runes=())
    assert catalog.price("Core", "Boots") == 0.0 and catalog.price("Iron", "Boots") == 0.5
    catalog.owned = {"Core": 2}
    worn["Helmet"] = SimpleNamespace(runes=("Core",))
    assert catalog.price("Core", "Boots") == 0.0


# Two copies of a unique; 'Limited to'; Master at Arms' third weapon set (the rule table) ------------------------------

def _rules(**fields):
    from builder.data import GameData
    from builder.request.constraints import compile_request

    data = _rules.__dict__.setdefault("data", GameData())
    issues = compile_request(BuildRequest(**fields), data).issues
    return {(i.field.removeprefix("rules."), i.level) for i in issues if i.field.startswith("rules.")}, data


def test_two_copies_of_a_unique():
    found, data = _rules()
    ring = sorted(u["name"] for u in data.uniques if u.get("type") == "Ring")[0]
    amulet = sorted(u["name"] for u in data.uniques if u.get("type") == "Amulet")[0]
    assert not _rules(require={"uniques": [ring, ring]}, owned_uniques=[ring])[0]  # two ring slots
    assert ("slots", "error") in _rules(require={"uniques": [amulet, amulet]})[0]  # one amulet slot
    assert ("unique_limit", "error") in _rules(require={"uniques": ["Against the Darkness"] * 2})[0]
    assert not {f for f in _rules(require={"uniques": ["Grand Spectrum"] * 3})[0] if f[0] == "unique_limit"}
    assert ("unique_limit", "error") in _rules(require={"uniques": ["Grand Spectrum"] * 4})[0]
    assert ("unique_limit", "error") in _rules(require={"uniques": ["Heroic Tragedy", "Undying Hate"]})[0]  # Historic


def test_required_copies_and_the_end_check():
    from builder.data import GameData
    from builder.request.constraints import compile_request
    from builder.search.gear import owned_counts, required_copies

    request = BuildRequest(require={"uniques": ["Ring A", "Ring A", "Amu"]}, owned_uniques=["Ring A"], weapon_unique="Axe")
    ctx = SimpleNamespace(request=request, compiled=SimpleNamespace(request=request))
    assert required_copies(ctx, ["Belt B"]) == {"Ring A": 2, "Amu": 1, "Belt B": 1, "Axe": 1}
    assert owned_counts(ctx) == {"Ring A": 1}
    data = GameData()
    ring = sorted(u["name"] for u in data.uniques if u.get("type") == "Ring")[0]
    compiled = compile_request(BuildRequest(require={"uniques": [ring, ring]}), data)
    unique = lambda: {"name": ring, "rarity": "UNIQUE"}
    def pick(facts):
        for check in compiled.checks:
            try:
                result = check(facts)
            except (KeyError, TypeError):
                continue
            if result.label == "Required copies":
                return result
        raise AssertionError("no copies check")
    assert pick({"items": [unique(), unique()]}).ok and not pick({"items": [unique()]}).ok


def test_master_at_arms_third_weapon_set():
    from builder.request import legal

    found, data = _rules()
    shields = [u["name"] for u in data.uniques if u.get("type") == "Shield"][:3]
    maces = [u["name"] for u in data.uniques if u.get("type") == "One Hand Mace"][:2]
    five = {"require": {"uniques": shields + maces}, "level": 100}
    sorc = next(c for c, ascs in data.classes.items() if "Stormweaver" in ascs)
    # class open (Master at Arms possible): a warning that says why
    found, _ = _rules(**five)
    assert ("hands", "warning") in found and ("hands", "error") not in found
    # another class, or Master at Arms banned, or swap 'never': the two-set error stays
    assert ("hands", "error") in _rules(**five, class_name=sorc)[0]
    req = BuildRequest(**five, banned_ascendancies=["Master at Arms"])
    # (the live data lists it, so the rule asks the Ascendancies the request allows; PoB 0.5's doesn't, so it asks the request)
    every = [a for ascs in data.classes.values() for a in ascs]
    assert not legal.master_at_arms_possible(req, data, [a for a in every if a != "Master at Arms"])
    assert legal.master_at_arms_possible(BuildRequest(**five), data, every)
    assert legal.master_at_arms_possible(BuildRequest(**five, class_name="Duelist"), data, every)
    assert not legal.master_at_arms_possible(BuildRequest(**five, class_name=sorc), data, data.classes[sorc])
    assert ("hands", "error") in _rules(**five, weapon_swap="never")[0]
    # more than three sets' worth: an error even then
    seven = {"require": {"uniques": shields + maces + [u["name"] for u in data.uniques if u.get("type") == "Wand"][:2]}, "level": 100}
    assert ("hands", "error") in _rules(**seven)[0]
    assert "Manifold Master" in legal.THIRD_SET_NOTE
