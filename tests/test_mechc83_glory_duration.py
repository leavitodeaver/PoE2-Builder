"""MECHC83: Glory skills whose instance is their own Skill Effect Duration read the build's duration in glory_plan's
no-Glory wait and in the uptime readers (models.GLORY_INSTANCE's note). Pure."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models


def test_glory_instance_reads_the_builds_duration_only_where_it_is_the_instance():
    stats = {"_glory_instances": {"Walking Calamity": 21.61, "Spear of Solaris": 20.0}}
    assert models.glory_instance("Walking Calamity", stats) == pytest.approx(21.61)
    assert models.glory_instance("Spear of Solaris", stats) == 4.0  # (its 4 s is the pulses', not its duration)
    assert models.glory_instance("Walking Calamity") == 10.0
    assert models.glory_instance("Archon of Chayula", stats) == 10.0


def test_a_longer_instance_waits_longer_between_uses():
    line = ["Skills which require Glory generate 5 Glory every 2 seconds"]
    base = {"Speed": 0.0}
    plain, _ = models.glory_plan(["Walking Calamity"], base, None, [], line)
    longer, how = models.glory_plan(["Walking Calamity"], {**base, "_glory_instances": {"Walking Calamity": 20.0}}, None,
                                    [], line)
    a, b = plain["Walking Calamity"][0], longer["Walking Calamity"][0]
    assert a > 0 and 1 / b - 1 / a == pytest.approx(10.0, rel=1e-6) and "20 s instance" in how


class _Build:
    def __init__(self, groups, skills, rows):
        self._groups, self._skills, self._rows = groups, skills, rows

    def groups(self):
        return self._groups

    def call(self, what, **kw):
        if what == "activeSkills":
            assert set(kw["levelStats"]) == set(models.GLORY_OWN_DURATION)  # (MECHC85: skill names, not a stat name)
            return {"skills": self._skills}
        if what == "useRates":
            return {"rates": [self._rows[kw["indices"][0]]]}
        raise KeyError(what)


def test_glory_instances_checks_the_base_before_taking_the_row():
    groups = [{"index": 1, "skills": [{"name": "Walking Calamity"}]}, {"index": 2, "skills": [{"name": "Spear of Solaris"}]}]
    skills = [{"name": "Walking Calamity", "group": 1, "levelStats": {"base_skill_effect_duration": 10000}},
              {"name": "Spear of Solaris", "group": 2, "levelStats": {"base_skill_effect_duration": 10000}}]
    me = SimpleNamespace(build=_Build(groups, skills, {1: {"duration": 21.61}, 2: {"duration": 12.0}}))
    me.skill_spot = lambda index, name: (index, 1)
    out = assumptions.Assumptions.glory_instances(me)
    assert out == {"Walking Calamity": pytest.approx(21.61)} and me.build.glory_instances == out
    none = SimpleNamespace(build=_Build([{"index": 1, "skills": [{"name": "Boneshatter"}]}], [], {}))
    assert assumptions.Assumptions.glory_instances(none) == {}
