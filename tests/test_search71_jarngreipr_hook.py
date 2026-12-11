"""(SEARCH71; COV81) Jarngreipr's Dexterity line reaches Build.req_overrides each pass (Assumptions.dex_req_overrides)."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import assumptions as amod
from builder.search.assumptions import Assumptions

LINE = "Dexterity can satisfy other Attribute Requirements of Melee Weapons and Melee Skills"


def make(stats):
    build = SimpleNamespace(call=lambda name, fields=None: dict(stats), ctx=SimpleNamespace(data=SimpleNamespace(gems=[])))
    return SimpleNamespace(build=build)


def test_the_line_lowers_a_melee_strength_need(monkeypatch):
    monkeypatch.setattr(amod, "dex_requirement_sources", lambda build, gems: [
        ({"Str": 150, "Dex": 0, "Int": 0}, True, "Two Hand Mace"), ({"Str": 40, "Dex": 0, "Int": 0}, False, "Belt")])
    out = Assumptions.dex_req_overrides(make({"Dex": 200, "ReqStr": 150, "ReqInt": 0}), [LINE])
    assert out == {"ReqStr": (150.0, 40.0)}


def test_without_the_line_nothing(monkeypatch):
    called = []
    monkeypatch.setattr(amod, "dex_requirement_sources", lambda build, gems: called.append(1) or [])
    assert Assumptions.dex_req_overrides(make({}), ["+10 to Strength"]) == {} and not called
