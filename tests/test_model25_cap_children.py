"""MODEL25, AUDIT92 A67-267 (an OVERCOUNT in MODEL24's FIGHT_SPLIT, 9b4b7381d): the main group's granted / triggered
children happen only as the main is used, so the cost cap counts them WITH the main (Assumptions.main_children_dps);
the other groups' Life costs come off the Life a Life-cost main pays from (Assumptions.press_life, side_mana_spend's
field), as their Mana already did (press_mana)."""
from types import SimpleNamespace

import pytest

from builder.search import flasks, models
from builder.search.assumptions import Assumptions, side_mana_spend


class _Build:
    def __init__(self, stats, groups, rows):
        self.stats, self._groups, self._rows = stats, groups, rows

    def groups(self):
        return self._groups

    def main_group(self):
        return self._groups[0]

    def call(self, method, **kw):
        if method == "useRates":
            if kw.get("actives"):
                return {"rates": [self._rows[(kw["indices"][0], kw["actives"][0])]]}
            return {"rates": [r for (i, a), r in self._rows.items() if i in kw["indices"] and a == 1]}
        return {"lines": [], "skills": []}


def _cap_share(monkeypatch, children: bool) -> float:
    """The main share mana_cap hands mana_cap_row: Full DPS 1,000, the main 600, the rest a child of its group (or, with
    `children` off, another group's skill)."""
    seen = {}

    def row(*args, **kw):
        seen["share"] = args[10] if len(args) > 10 else kw.get("main_share")
        return 1.0, None

    monkeypatch.setattr(models, "mana_cap_row", row)
    monkeypatch.setattr(flasks, "fight_length", lambda *a, **k: (100.0, "test fight"))
    skills = [{"name": "Spark"}] + ([{"name": "Spark's Child"}] if children else [])
    groups = [{"index": 1, "enabled": True, "fullDPS": True, "skills": skills}]
    rows = {(1, 2): {"TotalDPS": 400.0, "name": "Spark's Child"}}
    stats = {"FullDPS": 1000.0, "CombinedDPS": 600.0, "ManaPerSecondCost": 50.0, "ManaRegenRecovery": 0.0,
             "Mana": 100.0, "Life": 1000.0}
    me = SimpleNamespace(build=_Build(stats, groups, rows), mods=[])
    Assumptions.mana_cap(me, models.Skill("Spark", group=1), {})
    return seen["share"]


def test_the_mains_own_child_counts_with_the_main(monkeypatch):
    # (A67-267's test: the only other damage is the main's child, so the main is the whole build: a dry pool reads x0)
    share = _cap_share(monkeypatch, children=True)
    assert share == pytest.approx(1.0)
    assert models.cost_pace(0.0, 10.0, start=2000.0, ratio=0.001, main=share) == 0.0


def test_another_groups_damage_still_ends_the_fight(monkeypatch):
    assert _cap_share(monkeypatch, children=False) == pytest.approx(0.6)  # (MODEL24's reading, unchanged)


def test_side_spend_reads_the_life_cost_field():
    groups = [{"index": 1, "enabled": True, "gems": [{"name": "Spark"}], "skills": [{"name": "Spark"}]},
              {"index": 2, "enabled": True, "gems": [{"name": "Side"}], "skills": [{"name": "Side"}]}]
    rows = {(2, 1): {"index": 2, "name": "Side", "manaCost": 5.0, "lifePerSecond": 30.0, "speed": 3.0}}
    build = _Build({}, groups, rows)
    granted = {models.press_uses_key(2, "Side"): 2.0}
    assert side_mana_spend(build, {}, granted=granted, owned={})[0] == pytest.approx(10.0)
    life, how = side_mana_spend(build, {}, granted=granted, owned={}, field="lifeCost")
    assert life == pytest.approx(20.0) and "10.0 Life x 2/s" in how


def test_a_life_cost_main_pays_less_when_other_skills_spend_life(monkeypatch):
    from builder.search import recovery

    monkeypatch.setattr(recovery, "MOM_HEADLINE_HITS", False)
    stats = {"LifePerSecondCost": 80.0, "LifeCost": 20.0, "LifeRegenRecovery": 100.0, "enemySkillTime": 1.0,
             "PhysicalTakenHit": 0.0, "Life": 1400.0, "Mana": 100.0}
    me = SimpleNamespace(build=SimpleNamespace(stats=stats, call=lambda method, **kw: {"lines": []}))
    main = models.Skill("Spark", group=1)
    assert not Assumptions.mana_cap(me, main, {})[0]  # (100 regenerated pays the 80)
    monkeypatch.setattr(Assumptions, "press_life",  # (ROLES4: press_life also takes rows / uses)
                        lambda self, skip=None, rows=None, uses=None, infos=None: (40.0, "Side 20.0 Life x 2/s"))
    mods, notes = Assumptions.mana_cap(me, main, {})
    assert 1 + mods[0]["value"] / 100 == pytest.approx(60.0 / 80.0, abs=1e-3), (mods, notes)
    assert any("the other skills' Life costs" in str(n) for n in notes), notes
