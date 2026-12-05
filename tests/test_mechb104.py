"""MECHB104: a side group on a stat set that deals no damage is scored on its damaging set (Assumptions.damage_sets;
models.SIDE_DAMAGE_SET; TIME8's proposal on c050647a8a's side Rolling Slam)."""
from builder.search import models
from builder.search.assumptions import Assumptions


class FakeBuild:
    def __init__(self, groups, rates):
        self._groups, self.rates, self.sets = groups, rates, []

    def groups(self):
        return self._groups

    def call(self, name, **kw):
        assert name == "setRates"
        return {"sets": self.rates[kw["index"]]}

    def set_group(self, **kw):
        self.sets.append(kw)


def _slam(index=2, set_now=1, main=False, spirit=0, enabled=True):
    return {"index": index, "main": main, "enabled": enabled, "mainActiveSkill": None,
            "skills": [{"name": "Rolling Slam", "statSets": ["Rolling Slam", "First Slam", "Second Slam"],
                        "noDamageSets": [1], "statSet": set_now, "spiritReserved": spirit}]}


RATES = {2: [{"label": "Rolling Slam", "TotalDPS": 900.0}, {"label": "First Slam", "TotalDPS": 300.0},
             {"label": "Second Slam", "TotalDPS": 600.0}]}


def _assumptions(build):
    a = Assumptions.__new__(Assumptions)
    a.build, a.extra_groups, a.damage_set_notes = build, {}, []
    return a


def test_side_group_moves_to_its_best_damaging_set(monkeypatch):
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", True)
    build = FakeBuild([_slam()], RATES)
    a = _assumptions(build)
    assert a.damage_sets() is True
    # the no-damage set's own PoB number (900) is never a choice: the Second Slam has the most damage of the two slams
    assert build.sets == [{"index": 2, "statSet": 3}]
    assert a.damage_set_notes[0]["value"] == "Second Slam" and "effect-only" in a.damage_set_notes[0]["basis"]


def test_left_alone_main_spirit_extra_damaging_and_switch_off(monkeypatch):
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", True)
    for group in (_slam(main=True), _slam(spirit=30), _slam(set_now=2), _slam(enabled=False)):
        build = FakeBuild([group], RATES)
        assert _assumptions(build).damage_sets() is False and build.sets == []
    build = FakeBuild([_slam()], RATES)
    a = _assumptions(build)
    a.extra_groups = {2: None}
    assert a.damage_sets() is False and build.sets == []
    all_none = _slam()
    all_none["skills"][0]["noDamageSets"] = [1, 2, 3]
    build = FakeBuild([all_none], RATES)
    assert _assumptions(build).damage_sets() is False
    monkeypatch.setattr(models, "SIDE_DAMAGE_SET", False)
    build = FakeBuild([_slam()], RATES)
    a = _assumptions(build)
    assert a.damage_sets() is False and build.sets == [] and a.damage_set_notes == []
