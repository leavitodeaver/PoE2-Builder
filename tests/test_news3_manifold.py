"""(R10 NEWS3, the manager 10 Dec 14:27, THE USER's find) Manifold Master on the Master at Arms: its free Weapon
Masteries (one per Weapon Set, only the main skill's set's applies to it), its third Weapon Set (PoB 0.5 holds two: a
named gap), its "6 Passive Skill Points become Weapon Set Skill Points" and its "20% reduced Attribute Requirements"."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import master_at_arms as maa

pytestmark = pytest.mark.usefixtures("old_tree_file")  # (the Master at Arms' Manifold Method as a preview: the old tree alone has them so)


def bare(**kw) -> dict:
    return {"formative": maa.FORMATIVE[0], "tradition": None, "defence": None, "lessons": None, "fan": [],
            "manifold": False, "mastery": "Conviction", **kw}


def test_taking_manifold_master_is_offered_with_each_mastery():
    options = maa.options(bare())
    taken = {o["mastery"] for o in options if o["manifold"]}
    assert taken == set(maa.MASTERIES)  # (not only the leftover Conviction)
    assert all(maa.points(o) <= maa.POINTS for o in options)


def test_only_the_main_sets_mastery_applies_and_only_on_its_weapon():
    alloc = bare(manifold=True, mastery="Bombardment")
    on_bow = [n for n, _t, _p in maa.lines_of(alloc, ["Bow"]) if n.startswith("Weapon Mastery")]
    on_spear = [n for n, _t, _p in maa.lines_of(alloc, ["Spear"]) if n.startswith("Weapon Mastery")]
    assert on_bow == ["Weapon Mastery: Bombardment"] * len(maa.MASTERY_LINES["Bombardment"])
    assert on_spear == []  # (the other sets' masteries never reach the main skill)


def test_choose_takes_manifold_master_with_the_mastery_of_the_main_weapon():
    """A build holding a Bow, starting without Manifold Master and a leftover Conviction (a Spear mastery): the ascent
    must reach Manifold Master + Bombardment in one step (before, Manifold + Conviction scored below the start and the
    right mastery was a second change)."""
    build = SimpleNamespace(virtual_ascendancy=maa.ASCENDANCY, maa_alloc=bare(), score=0.0)
    build.call = lambda method, **kw: {"mainSkill": "Lightning Arrow"}
    build.refresh = lambda: None

    def resolve():
        a = build.maa_alloc
        fits = a["manifold"] and maa.mastery_applies(a["mastery"], ["Bow"])
        build.score = 100.0 + (5.0 if fits else 0.0) - (1.0 if a["manifold"] and not fits else 0.0)
    tree = SimpleNamespace(build=build, resolve=resolve)
    assert maa.choose(tree)
    assert build.maa_alloc["manifold"] and build.maa_alloc["mastery"] == "Bombardment"


def model(monkeypatch, alloc: dict):
    from builder.search import bosses

    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (0.4, ""))
    gems = {"Boneshatter": {"tags": ["attack", "slam", "melee"]}}
    weapon = SimpleNamespace(raw="Rarity: Normal\nX\n", type="Spear")
    build = SimpleNamespace(ctx=SimpleNamespace(gems=gems), equipped={"Weapon 1": weapon})
    maa.before_call(build, "setClass", {"className": "Duelist"})
    build.maa_alloc = alloc
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 1.0,
             "AreaOfEffectRadius": 20.0, "LifeCost": 0.0}
    return maa.maa_model(build, SimpleNamespace(name="Boneshatter"), stats)


def test_reduced_weapon_requirements_go_as_pobs_weapon_multiplier(monkeypatch):
    """PoB 0.5 can't parse "Weapons have N% reduced Attribute Requirements" (probe POE2T15147): it goes as
    GlobalWeaponAttributeRequirements INC -N, which PoB's CalcPerform applies to weapons only (the probe: 52 -> 41 Str
    at -20, a helmet unchanged). Manifold Master 20, Vaal Artefacts 30: both taken, 50% in all (INC adds)."""
    def req(mods):
        return sorted(m["value"] for m in mods if m.get("name") == "GlobalWeaponAttributeRequirements")
    assert req(model(monkeypatch, bare(manifold=True))[0]) == [-20.0]
    assert req(model(monkeypatch, bare(manifold=True, tradition="Vaal"))[0]) == [-30.0, -20.0]
    assert req(model(monkeypatch, bare())[0]) == []
    # (R10 NEWD5, AUDIT75 A67-122) GGG's tree export 73854d1 wording, "Martial Weapons have ...", read the same
    for text in ("Martial Weapons have 20% reduced Attribute Requirements",
                 "Martial Weapons have 30% reduced Attribute Requirements"):
        m = maa.WEAPON_REQUIREMENT.match(text)
        assert m and float(m.group(1)) in (20.0, 30.0)
    assert not maa.WEAPON_REQUIREMENT.match("Armour has 20% reduced Attribute Requirements")


def test_the_weapon_set_points_go_to_pob_and_leave_the_main_set_as_it_is(monkeypatch):
    """"6 Passive Skill Points become Weapon Set Skill Points": PoB parses it (POE2T15147: PassivePointsToWeaponSetPoints
    BASE 6), so it goes as a line (each set's allowance, bridge.pointsOver); the main set's DPS row reads x1.000 with
    both readings and the per-set gap named."""
    mods, notes, _ = model(monkeypatch, bare(manifold=True))
    assert any(m.get("line") == "6 Passive Skill Points become Weapon Set Skill Points" for m in mods)
    row = next(n for n in notes if n["label"].startswith("Manifold Master: 6 Weapon Set Skill Points"))
    assert row["value"] == "x1.000" and "UNVERIFIED" in row["basis"] and "UNDERCOUNT" in row["basis"]
    assert ("Manifold Master", "6 Passive Skill Points become Weapon Set Skill Points", True) in maa.lines_of(bare(manifold=True))


def test_the_third_weapon_set_is_a_named_gap_in_the_result_and_the_play_guide(monkeypatch):
    _, notes, _ = model(monkeypatch, bare(manifold=True))
    gap = next(n for n in notes if n["label"].startswith("Manifold Master: a third Weapon Set"))
    assert gap["value"] == 0 and "PoB 0.5 holds two Weapon Sets" in gap["basis"] and "RE-CHECK" in gap["basis"]
    assert "third Weapon Set" in gap["play"]
    _, notes, _ = model(monkeypatch, bare())  # (not taken: no rows)
    assert not any(n["label"].startswith("Manifold Master:") for n in notes)
