"""PERF28: Assumptions.companions measures each Companion group's Full DPS share (2 PoB recalculations a group) only
when the share can change a number: a type repeats, the groups pass the limit, or Idol of Greust reads the kept order.
Engine-free."""
from builder.search import models
from builder.search.assumptions import companion_shares_needed


def test_the_shares_are_skipped_only_when_every_group_is_kept_and_no_greust_line():
    assert not companion_shares_needed(5, 5, 5, False)  # THE USER's Spirit Walker: five types, Sylvan's Effigy
    assert not companion_shares_needed(2, 2, 3, False)
    assert companion_shares_needed(3, 2, 5, False)  # a type repeats: one is dropped, the higher share kept
    assert companion_shares_needed(3, 3, 2, False)  # past the limit: the lower share dropped
    assert companion_shares_needed(2, 2, 2, True)  # Idol of Greust lists the kept types in share order


def test_when_skipped_companion_plan_keeps_every_group_whatever_the_shares():
    import itertools

    groups = [(1, "Companion: A", 0.0, False), (2, "Companion: B", 0.0, True), (3, "Companion: C", 0.0, False)]
    for shares in itertools.product((0.0, 5.0, 1e9), repeat=3):
        rows = [(i, k, s, m) for (i, k, _, m), s in zip(groups, shares)]
        kept, dropped = models.companion_plan(rows, 3)
        assert sorted(kept) == [1, 2, 3] and dropped == []


def _companions(ids, lines):
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    groups = [{"index": i, "enabled": True, "fullDPS": True,
               "skills": [{"id": "SummonBeastPlayer", "name": "Companion: Starlit Harvester", "minion": mid}]}
              for i, mid in enumerate(ids, 1)]
    calls = []

    def call(name, **kw):
        calls.append(name)
        return {"stats": {"FullDPS": 100.0}} if name == "setGroup" else {"FullDPS": 300.0}
    a = Assumptions.__new__(Assumptions)
    a.build = SimpleNamespace(groups=lambda: groups, call=call)
    skills = [{"name": "Companion: Starlit Harvester", "group": i, "companion": True, "disabled": False}
              for i in range(1, len(ids) + 1)]
    mods, notes = a.companions(skills, lines, None)
    return calls, mods, notes, a.companion_dropped


def test_different_types_within_the_limit_make_no_recalculation_and_keep_every_group():
    quadrilla, rhoa = "Metadata/Monsters/Quadrilla/Quadrilla", "Metadata/Monsters/StonebackRhoa/BrambleRhoa"
    unlimited = ["You can have any number of Companions of different types"]
    calls, mods, notes, dropped = _companions([quadrilla, rhoa], unlimited)
    assert "setGroup" not in calls and dropped == set()
    assert any(n["label"] == "Companions within the limit" and n["value"] == 2 for n in notes)
    calls, _, _, dropped = _companions([quadrilla, rhoa, quadrilla], unlimited)  # a type repeats: measured, one dropped
    assert calls.count("setGroup") == 6 and len(dropped) == 1


def test_the_main_skills_group_sorts_first_whatever_its_share_so_it_is_not_measured():
    import itertools

    for main_share, other in itertools.product((0.0, 3.0, 1e9), (0.0, 5.0)):
        rows = [(1, "A", other, False), (2, "B", main_share, True), (3, "A", 1.0, False)]
        assert models.companion_plan(rows, float("inf")) == models.companion_plan(
            [(1, "A", other, False), (2, "B", 0.0, True), (3, "A", 1.0, False)], float("inf"))
        kept, dropped = models.companion_plan(rows, 1)
        assert kept == [2] and sorted(dropped) == [1, 3]
