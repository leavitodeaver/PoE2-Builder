"""MECH149 for TRAIN172's fix round (AUDIT66 A66-58, an OVERCOUNT at the merge): the per-hit readers other lanes added
after MECH148's models.hit_fraction sweep read their hits through it, so a skill whose damage is all "as though
dealing" (LedgerNoHit) makes no hits: Parry's retaliation sweep (COV78), Shockchain Arrow's rods (COV77), Mana Flare's
standing rate (MECHBB4)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models


def test_mana_flare_standing_counts_no_crits_from_a_no_hit_spell():
    row = {"spell": True, "name": "Incinerate", "speed": 2.0, "hitChanceUse": 100.0, "critChance": 50.0}
    assert models.mana_flare_standing([row]) == pytest.approx(1.0)  # (2 x 0.5 = 1, the cooldown's 1 a second)
    assert models.mana_flare_standing([{**row, "speed": 1.0}]) == pytest.approx(0.5)
    assert models.mana_flare_standing([{**row, "speed": 1.0, "LedgerNoHit": 1}]) == 0.0
    assert models.mana_flare_standing([{**row, "speed": 1.0, "hitChanceUse": 80.0}]) == pytest.approx(0.4)


class _ParryBuild:
    def __init__(self, row):
        self.row = row

    def groups(self):
        return [{"index": 2, "enabled": True, "skills": [{"name": "Parry"}]}]

    def call(self, what, **_):
        return {"rates": [self.row]} if what == "useRates" else {"SkillDPS": []}


def test_parry_retaliation_reads_its_row_through_hit_fraction(monkeypatch):
    monkeypatch.setattr(models, "parry_plan", lambda *a, **k: SimpleNamespace(parries=0.5))
    main = SimpleNamespace(attack=True)
    hit, _ = assumptions.parry_retaliation(_ParryBuild({"AverageHit": 1000.0, "HitChance": 90.0}), [], main, {},
                                           False, (), (), 0.0, 0.0)
    assert hit == pytest.approx(models.parry_retaliation(0.5, 1000.0, 90.0)[0]) and hit > 0
    none, _ = assumptions.parry_retaliation(_ParryBuild({"AverageHit": 1000.0, "HitChance": 90.0, "LedgerNoHit": 1}),
                                            [], main, {}, False, (), (), 0.0, 0.0)
    assert none == 0.0


def test_shockchain_rods_take_no_hits_from_a_no_hit_use(monkeypatch):
    seen = []
    monkeypatch.setattr(models, "shockchain_rod_model", lambda main, hits, *a, **k: (seen.append(hits), ([], []))[1])
    for no_hit in (0, 1):
        class Build:
            ctx = None

            def call(self, what, **_):
                if what == "stats":
                    return {"Speed": 2.0, "HitChance": 50.0, **({"LedgerNoHit": 1} if no_hit else {})}
                return {"skills": []}
        holder = assumptions.Assumptions.__new__(assumptions.Assumptions)
        holder.build = Build()
        name = next(iter(models.SHOCK_SETS))
        holder.shockchain_rods(models.Skill(name, 1), [], 0.5, "test")
    assert seen == [pytest.approx(2.0 * 0.5 * 0.5), 0.0]
