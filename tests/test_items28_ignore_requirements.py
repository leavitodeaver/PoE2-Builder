"""ITEMS28 (the manager 10:52 from MECHPLAN1, an UNDERCOUNT of the builds offered): the attribute-requirement lines PoB 1.0
doesn't read (real PoB POE2T33055) lower Build.req_overrides: Treefingers' main hand Strength, melee Strength,
"Equipment has no Attribute Requirements", Way of the Stonefist's Gloves."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import assumptions as amod
from builder.search import models
from builder.search.assumptions import Assumptions

MAIN = "Ignore Strength Requirements of main hand Weapon"
MELEE = "Ignore Strength Requirements to equip Melee Weapons and Melee Skills"
EQUIPMENT = "Equipment has no Attribute Requirements"
GLOVES = "Ignore Attribute Requirements to equip Gloves"
JARN = "Dexterity can satisfy other Attribute Requirements of Melee Weapons and Melee Skills"

SOURCES = [
    ({"Str": 163, "Dex": 0, "Int": 0}, True, "Aberrant Sledge (Weapon 1)"),
    ({"Str": 0, "Dex": 0, "Int": 80}, False, "Wand (Weapon 2)"),
    ({"Str": 60, "Dex": 0, "Int": 0}, False, "Treefingers (Gloves)"),
    ({"Str": 40, "Dex": 50, "Int": 0}, False, "Helmet (Helmet)"),
    ({"Str": 100, "Dex": 0, "Int": 0}, True, "Boneshatter"),
    ({"Str": 5, "Dex": 0, "Int": 0}, False, "group 1's supports"),
]
STATS = {"ReqStr": 163, "ReqDex": 50, "ReqInt": 80, "Dex": 50}


def test_treefingers_ignores_the_main_hands_strength_only():
    out, how = models.ignored_requirements([MAIN], STATS, SOURCES)
    assert out == {"ReqStr": 100.0}  # (Boneshatter's own 100 still stands; the gloves' 60, the helmet's 40 below it)
    assert "Aberrant Sledge (Weapon 1): 163 Str" in how
    # the lower-case wording of the 1.0 notes reads the same
    assert models.ignored_requirements(["Ignore Strength requirements of main hand Weapon"], STATS, SOURCES)[0] == out


def test_melee_strength_covers_melee_weapons_and_melee_gems():
    out, _ = models.ignored_requirements([MELEE], STATS, SOURCES)
    assert out == {"ReqStr": 60.0}  # (the sledge and Boneshatter: ignored; the gloves' 60 left)


def test_equipment_has_no_requirements_keeps_the_gems():
    out, _ = models.ignored_requirements([EQUIPMENT], STATS, SOURCES)
    assert out == {"ReqStr": 100.0, "ReqDex": 0.0, "ReqInt": 0.0}


def test_stonefist_frees_the_gloves_only():
    sources = [({"Str": 120, "Dex": 0, "Int": 0}, False, "Gauntlets (Gloves)"), ({"Str": 30, "Dex": 0, "Int": 0}, False, "Belt (Belt)")]
    out, _ = models.ignored_requirements([GLOVES], {"ReqStr": 120}, sources)
    assert out == {"ReqStr": 30.0}


def test_pob_s_number_unexplained_or_no_line_changes_nothing():
    assert models.ignored_requirements(["+10 to Strength"], STATS, SOURCES) == ({}, "")
    out, how = models.ignored_requirements([MAIN], {**STATS, "ReqStr": 200}, SOURCES)
    assert out == {} and "PoB's kept" in how


def make(stats):
    build = SimpleNamespace(call=lambda name, fields=None: dict(stats), ctx=SimpleNamespace(data=SimpleNamespace(gems=[])))
    return SimpleNamespace(build=build)


def test_the_hook_lowers_build_req_overrides(monkeypatch):
    monkeypatch.setattr(amod, "dex_requirement_sources", lambda build, gems: list(SOURCES))
    assert Assumptions.dex_req_overrides(make(STATS), [MAIN]) == {"ReqStr": (163.0, 100.0)}


def test_with_jarngreipr_too_the_lower_wins(monkeypatch):
    # Treefingers frees the sledge; Jarngreipr's Dexterity (200) then meets Boneshatter's 100: the gloves' 60 is left
    monkeypatch.setattr(amod, "dex_requirement_sources", lambda build, gems: list(SOURCES))
    out = Assumptions.dex_req_overrides(make({**STATS, "Dex": 200}), [MAIN, JARN])
    assert out == {"ReqStr": (163.0, 60.0)}
