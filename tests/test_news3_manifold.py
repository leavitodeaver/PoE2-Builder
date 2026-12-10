"""(R10 NEWS3, the manager 10 Dec 14:27, THE USER's find) Manifold Master on the Master at Arms: its free Weapon
Masteries (one per Weapon Set, only the main skill's set's applies to it), its third Weapon Set (PoB 0.5 holds two: a
named gap), its "6 Passive Skill Points become Weapon Set Skill Points" and its "20% reduced Attribute Requirements"."""
from __future__ import annotations

from types import SimpleNamespace

from builder.preview import master_at_arms as maa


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
