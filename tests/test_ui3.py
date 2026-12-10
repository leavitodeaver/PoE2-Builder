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
