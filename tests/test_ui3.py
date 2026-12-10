"""UI3 (THE USER's 10 Dec notes on the request form): the Require / Ban switch's request fields (banned ascendancies),
the 'owned' boxes (owned gems and augments priced at 0) and the form's options."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from builder.request.schema import BuildRequest


def test_owned_and_banned_validation():
    ok = BuildRequest(main_skill="Arc", require={"skills": ["Spark"], "augments": ["Iron Rune"]},
                      skill_supports=[{"skill": "Arc", "supports": ["Rakiata's Flow"]}],
                      owned_gems=["Rakiata's Flow", "Spark", "Arc"], owned_augments=["Iron Rune"],
                      ascendancies=["Stormweaver"], banned_ascendancies=["Chronomancer"])
    assert ok.owned_gems == ["Rakiata's Flow", "Spark", "Arc"] and ok.banned_ascendancies == ["Chronomancer"]
    for bad, words in (({"owned_gems": ["Rakiata's Flow"]}, "isn't a required skill or support"),
                       ({"owned_augments": ["Iron Rune"]}, "isn't a required augment"),
                       ({"ascendancies": ["Titan"], "banned_ascendancies": ["Titan"]}, "both required and banned")):
        with pytest.raises(ValidationError, match=words):
            BuildRequest(**bad)
    # a request saved before UI3 has none of the fields: unchanged
    assert BuildRequest().owned_gems == [] and BuildRequest().owned_augments == [] and BuildRequest().banned_ascendancies == []


def test_owned_gem_is_priced_at_zero():
    from builder.search.context import Context

    def ctx(owned):
        return SimpleNamespace(gems={"Rakiata's Flow": {"lineage": True}, "Chain I": {}}, ssf=False, price_cap=100.0,
                               gem_prices={"Rakiata's Flow": 40.0},
                               request=SimpleNamespace(owned_gems=owned, budget=SimpleNamespace(gear_tier="endgame")))
    assert Context.gem_price(ctx([]), "Rakiata's Flow") == (40.0, "exchange")
    assert Context.gem_price(ctx(["Rakiata's Flow"]), "Rakiata's Flow") == (0.0, "owned")
    assert Context.gem_price(ctx(["Rakiata's Flow"]), "Chain I") == (0.0, "found")
    assert Context.gem_price(ctx(["Rakiata's Flow"]), "Not A Gem") is None
    solo = ctx(["Rakiata's Flow"])
    solo.ssf = True
    assert Context.gem_price(solo, "Rakiata's Flow") == (0.0, "owned")  # owned beats "not buyable in solo self-found"


def test_owned_augment_is_priced_at_zero(monkeypatch):
    from builder.search import context

    monkeypatch.setattr(context, "preview_data", lambda request: None)
    monkeypatch.setattr(context.rare_prices, "use", lambda model: None)
    payload_prices = {"Iron Rune": 0.5, "Soul Core of Tacati": 30.0}
    request = BuildRequest(require={"augments": ["Soul Core of Tacati"]}, owned_augments=["Soul Core of Tacati"])
    c = context.Context({"request": request.model_dump(), "augment_prices": payload_prices})
    assert c.augment_prices == {"Iron Rune": 0.5, "Soul Core of Tacati": 0.0}
    assert payload_prices["Soul Core of Tacati"] == 30.0  # the payload's own table is left as it was


def test_banned_ascendancies_leave_the_allowed_set():
    from builder.data import GameData
    from builder.request.constraints import compile_request

    data = GameData()
    sorc = next(c for c, ascs in data.classes.items() if "Stormweaver" in ascs)
    others = [a for a in data.classes[sorc] if a != "Stormweaver"]
    compiled = compile_request(BuildRequest(class_name=sorc, banned_ascendancies=["Stormweaver"]), data)
    assert "Stormweaver" not in compiled.filters.ascendancies and set(others) <= set(compiled.filters.ascendancies)
    assert not compiled.errors
    check = compiled.check  # the Ascendancy row is checked with a ban alone
    assert any(c.label == "Ascendancy" for c in check({"className": sorc, "ascendClassName": "Stormweaver", "skillGroups": [],
                                                       "passives": [], "items": [], "stats": {}, "warnings": []})
               if hasattr(c, "label"))
    every = compile_request(BuildRequest(class_name=sorc, banned_ascendancies=list(data.classes[sorc])), data)
    assert any("Every ascendancy" in i.message for i in every.errors)
    unknown = compile_request(BuildRequest(banned_ascendancies=["Nope"]), data)
    assert any("Unknown ascendancy 'Nope'" in i.message for i in unknown.errors)


def test_options_name_the_priced_gems():
    from builder.web import app as web

    names = web.options()["priced_gems"]
    assert names and all(isinstance(n, str) for n in names)
    lineage = {g["name"] for g in web.data.gems if g.get("lineage")}
    assert set(names) == lineage


# (UI3) builder/request/legal.py: requests no build can meet ---------------------------------------------------------


def _rules(**fields):
    from builder.data import GameData
    from builder.request.constraints import compile_request

    issues = compile_request(BuildRequest(**fields), _rules.data).issues
    return {(i.field.removeprefix("rules."), i.level) for i in issues if i.field.startswith("rules.")}, issues


def setup_module():
    from builder.data import GameData

    _rules.data = GameData()


def test_slots_amulets_rings_and_the_extra_ring():
    from builder.request.constraints import passive_rules

    data = _rules.data
    amulets = [u["name"] for u in data.uniques if u.get("type") == "Amulet"][:2]
    rings = sorted({u["name"] for u in data.uniques if u.get("type") == "Ring"})[:4]
    found, _ = _rules(require={"uniques": amulets})
    assert ("slots", "error") in found
    assert not _rules(require={"uniques": amulets[:1]})[0]
    assert not _rules(require={"uniques": rings[:2]})[0]
    home = passive_rules(data)["Unfurled Finger"]["ascendancies"][0]  # Ritualist
    cls = next(c for c, ascs in data.classes.items() if home in ascs)
    other = next(a for a in data.classes[cls] if a != home)
    assert ("slots", "warning") in _rules(require={"uniques": rings[:3]})[0]  # Ritualist allowed (any ascendancy)
    assert ("slots", "error") in _rules(require={"uniques": rings[:3]}, class_name=cls, ascendancies=[other])[0]
    assert ("slots", "error") in _rules(require={"uniques": rings[:3]}, forbid={"passives": ["Unfurled Finger"]})[0]
    assert ("slots", "error") in _rules(require={"uniques": rings[:4]})[0]


def test_hands_and_two_handers():
    data = _rules.data
    shields = [u["name"] for u in data.uniques if u.get("type") == "Shield"][:3]
    staff = next(u["name"] for u in data.uniques if u.get("type") == "Staff")
    maces = [u["name"] for u in data.uniques if u.get("type") == "One Hand Mace"][:2]
    # 5 hand items: an error for a class Master at Arms can't be (UI5: with the class open, a third set = a warning)
    sorc = next(c for c, ascs in data.classes.items() if "Stormweaver" in ascs)
    assert ("hands", "error") in _rules(require={"uniques": shields + maces}, class_name=sorc, level=100)[0]
    assert ("hands", "error") in _rules(require={"uniques": shields}, weapon_swap="never", level=100)[0]
    assert not {f for f in _rules(require={"uniques": shields[:2]}, weapon_swap="never", level=100)[0] if f[0] == "hands"}
    focus = next(u["name"] for u in data.uniques if u.get("type") == "Focus")  # (UI6: a Shield beside a Staff has no exception: an error, test_ui6)
    found, _ = _rules(require={"uniques": [staff, focus]}, weapon_swap="never", level=100)
    assert ("two_handed", "warning") in found and ("hands", "error") not in found


def test_life_and_mana_floors():
    assert ("ci_life", "error") in _rules(require={"passives": ["Chaos Inoculation"]}, floors={"life": 2000})[0]
    assert not {f for f in _rules(require={"passives": ["Chaos Inoculation"]}, floors={"life_es": 5000})[0] if f[0] == "ci_life"}
    assert ("no_mana", "error") in _rules(require={"passives": ["Blood Magic"]}, floors={"mana": 100})[0]
    assert ("no_mana", "error") in _rules(require={"uniques": ["Mask of the Sanguimancer"]}, floors={"mana": 100}, level=100)[0]
    found, _ = _rules(require={"uniques": ["Blood Price"]}, floors={"mana": 100}, level=100)
    assert ("blood_price", "warning") in found and ("no_mana", "error") not in found
    assert ("iron_reflexes", "warning") in _rules(require={"passives": ["Iron Reflexes"]}, floors={"evade": 30})[0]


def test_two_ascendancies_level_and_banned_class():
    from builder.request.constraints import passive_rules

    data = _rules.data
    rules = passive_rules(data)
    by_asc = {}
    for name, rule in rules.items():
        if rule["ascendancies"] and len(rule["ascendancies"]) == 1:
            by_asc.setdefault(rule["ascendancies"][0], name)
    a, b = by_asc["Stormweaver"], by_asc["Titan"]
    assert ("two_ascendancies", "error") in _rules(require={"passives": [a, b]})[0]
    s2 = next(n for n, r in rules.items() if r["ascendancies"] == ["Stormweaver"] and n != a)
    assert not {f for f in _rules(require={"passives": [a, s2]})[0] if f[0] == "two_ascendancies"}
    from builder import rules10  # (UI7; A67-102) a warning under the 1.0 rules until the 1.0 item data is in

    assert ("unique_level", "warning" if rules10.on() else "error") in _rules(require={"uniques": ["Rathpith Globe"]}, level=70)[0]
    assert not {f for f in _rules(require={"uniques": ["Rathpith Globe"]}, level=80)[0] if f[0] == "unique_level"}
    amulet = next(u["name"] for u in data.uniques if u.get("type") == "Amulet")
    assert ("banned_class", "error") in _rules(require={"uniques": [amulet]}, forbid={"item_classes": ["Amulet"]}, level=100)[0]


def test_rule_table_names_its_evidence():
    from builder.request import legal

    for rule in legal.table():
        assert rule["level"] in ("error", "warning") and rule["evidence"] and rule["exceptions"], rule
