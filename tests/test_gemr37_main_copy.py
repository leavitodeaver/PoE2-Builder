"""(GEMR37, MECHR46) r10_gemr1's by-name readers of the main (Kinetic Overload's per-5 stat, the Pact's level) read the
main group's own copy, not the first by name: r10_gemr1.main_copy (mech-r1's models.main_copy where present)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import models
from builder.search import r10_gemr1 as g

ROWS = [{"name": "Dark Pact", "group": 3, "levelStats": {"a": 1}},
        {"name": "Dark Pact", "group": 5, "levelStats": {"a": 2}},
        {"name": "Dark Pact", "group": 7, "disabled": True, "levelStats": {"a": 3}}]


@pytest.mark.parametrize("with_models", [False, True])
def test_the_main_groups_copy_comes_first_else_the_first_by_name(monkeypatch, with_models):
    seen = []
    if with_models:  # (mech-r1's reader, as after the train merges d83f5d291)
        monkeypatch.setattr(models, "main_copy", lambda rows, name, group: seen.append(group) or _rule(rows, name, group),
                            raising=False)
    else:
        monkeypatch.delattr(models, "main_copy", raising=False)
    assert g.main_copy(ROWS, SimpleNamespace(name="Dark Pact", group=5))["group"] == 5
    assert g.main_copy(ROWS, SimpleNamespace(name="Dark Pact", group=None))["group"] == 3
    assert g.main_copy(ROWS, SimpleNamespace(name="Dark Pact", group=7))["group"] == 3  # (disabled: not the main)
    assert g.main_copy(ROWS, SimpleNamespace(name="Fireball", group=5)) == {}
    assert bool(seen) == with_models  # (mech-r1's reader used when the branch has it)


def _rule(rows, name, group):
    named = [r for r in rows if r.get("name") == name and not r.get("disabled")]
    return next((r for r in named if group is not None and r.get("group") == group), named[0] if named else {})


class _Build:
    groups = staticmethod(lambda: [{"index": 1, "enabled": True}, {"index": 2, "enabled": True}])

    def call(self, name, **kw):
        stat = g.PACTS["Dark Pact"][1]
        if name == "activeSkills":  # (a side copy in group 2 first, at a lower level; the main in group 1)
            return {"skills": [{"name": "Dark Pact", "group": 2, "levelStats": {stat: 5.0}},
                               {"name": "Dark Pact", "group": 1, "levelStats": {stat: 13.0}}]}
        if name == "stats":
            return {"Life": 5000.0}
        raise AssertionError(name)


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules off")
def test_the_pact_reads_its_own_groups_level():
    main = SimpleNamespace(name="Dark Pact", group=1)
    group = {"index": 1, "gems": [{"name": "Dark Pact", "level": 20}]}
    mods, notes = g.pact_for(SimpleNamespace(build=_Build()), main, group, {"Life": 5000.0, "Speed": 1.4},
                             minions=[("Raise Zombie", 8000.0, 12.0, 7.5, 0.0, 0.0)])
    by = {(m["name"], m["type"]): m["value"] for m in mods if m.get("kind") != "Derived"}
    assert by[("ChaosMin", "BASE")] == pytest.approx(0.13 * 8000.0)  # (group 2's 5% would give 400)
