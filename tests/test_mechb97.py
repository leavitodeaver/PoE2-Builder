"""MECHB97: Assumptions.minion_counts scales each minion copy on its own (name, group) (AUDIT54 A54-25: every copy,
in Full DPS or not, multiplied its count scale into ONE name-keyed entry scale; THE USER's Spirit Walker x71.59)."""
import pytest

from builder.search import assumptions, models


class _Objective:
    def __init__(self):
        self.entry_scales = {}


class _Build:
    def __init__(self, entries, groups, types):
        self.objective = _Objective()
        self._entries, self._groups, self._types = entries, groups, types

    def groups(self):
        return self._groups

    def call(self, what, **kw):
        if what == "stats":
            return {"SkillDPS": self._entries}
        if what == "minionTypes":
            return {"types": self._types.get(kw["index"], [])}
        raise AssertionError(what)


def _companions(group, limit=9.0):
    return models.Skill(name="Cackling Companions", group=group,
                        summon={"limit": limit, "persistent": True, "duration": 0})


def _assume(build):
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = build
    a.minion_cache = None
    return a


def test_a_copy_outside_full_dps_scales_nothing():
    # group 7 in Full DPS (one type read: hits 4,000 of 4,312.78), group 17 not in Full DPS (no single type read)
    build = _Build([{"name": "Cackling Companions", "dps": 4312.78, "count": 1}],
                   [{"index": 7, "enabled": True, "fullDPS": True}, {"index": 17, "enabled": True, "fullDPS": False}],
                   {7: [{"TotalDPS": 4000.0, "CombinedDPS": 4312.78}]})
    notes = _assume(build).minion_counts([_companions(7), _companions(17)])
    want = models.minion_count_scale(9.0, 4000.0, 4312.78)
    assert build.objective.entry_scales["Cackling Companions"] == pytest.approx(want)
    assert want < 9.0  # (before: want x 9 = the overcount)
    outside = next(n for n in notes if "group 17" in n["label"])
    assert "not in Full DPS" in outside["label"] and outside["value"] == "x1 (no entry)"


def test_two_full_dps_copies_are_weighted_not_multiplied():
    # two copies, both in Full DPS: two entries under one name; no hit rows: weighted by count (9 and 3)
    build = _Build([{"name": "Cackling Companions", "dps": 1000.0, "count": 1},
                    {"name": "Cackling Companions", "dps": 1000.0, "count": 1}],
                   [{"index": 2, "enabled": True, "fullDPS": True}, {"index": 5, "enabled": True, "fullDPS": True}],
                   {})
    notes = _assume(build).minion_counts([_companions(2, 9.0), _companions(5, 3.0)])
    want = (9.0 * 9.0 + 3.0 * 3.0) / 12.0
    assert build.objective.entry_scales["Cackling Companions"] == pytest.approx(want)
    assert any("2 copies in Full DPS" in n["label"] for n in notes)


def test_one_copy_keeps_its_scale_and_a_repeated_copy_counts_once():
    build = _Build([{"name": "Cackling Companions", "dps": 500.0, "count": 1}],
                   [{"index": 3, "enabled": True, "fullDPS": True}], {})
    _assume(build).minion_counts([_companions(3, 4.0), _companions(3, 4.0)])
    assert build.objective.entry_scales["Cackling Companions"] == pytest.approx(4.0)
