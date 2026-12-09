"""R10 MECHBB1 (MECH-B2): the 1.0 rules of the MECHB2 queue's rows, each with its 0.5 path (POE2_RULES=0.5)."""
from __future__ import annotations

import pytest

from builder.search import models


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


def _impale_row(chance=100.0, crit_chance=None, critc=0.0, extract=1.0, hits=2.0):
    return {"LedgerImpaleChance": chance, "LedgerImpaleChanceCrit": chance if crit_chance is None else crit_chance,
            "LedgerImpaleEffect": 1.0, "LedgerImpaleCount": 1.0, "LedgerImpaleExtract": extract,
            "AverageHit": 100.0, "TotalDPS": 100.0 * hits, "CritChance": critc, "PhysicalHitAverage": 1000.0,
            "PhysicalCritAverage": 2000.0, "speed": hits, "HitChance": 100.0}


# ---- 1.0.0 line 565: hits that can inflict Impale can't Extract it (OVERCOUNT before) ----

def test_565_a_skill_that_impales_every_hit_no_longer_extracts_its_own(rules10):
    dps, how = models.impale_model(_impale_row())
    assert dps == 0 and "can't Extract" in how and "1.0" in how


def test_565_the_05_path_keeps_self_extraction(rules05):
    assert models.impale_model(_impale_row())[0] == pytest.approx(2.0 * 0.3 * 1000.0)


def test_565_crit_only_impales_leave_the_non_crits_to_extract(rules10):
    # Dreadfist's crit line: 25% crits Impale, the 75% non-crits Extract (the old "cannot Extract" line now automatic)
    row = _impale_row(chance=0.0, crit_chance=100.0, critc=25.0, extract=1.0)
    assert models.impale_parts(row)["extract"] == pytest.approx(0.75)
    assert models.impale_model(row)[0] == pytest.approx(2.0 * 0.25 * 0.3 * 2000.0)


def test_565_a_small_chance_still_stops_extraction_the_lower_reading(rules10):
    assert models.impale_parts(_impale_row(chance=6.0))["extract"] == 0


def test_565_an_attack_beside_a_spell_still_extracts_its_impales(rules10):
    spell = _impale_row(extract=0.0)
    attack = _impale_row(chance=0.0, extract=1.0, hits=1.0)
    extra, _ = models.impale_others(spell, [("Attack", 1.0, attack)])
    assert extra == pytest.approx(1.0 * 0.3 * 1000.0)
    # an Impaling Attack beside it has no spare Extractions any more
    both = _impale_row(extract=1.0, hits=1.0)
    assert models.impale_others(spell, [("Impaling attack", 1.0, both)])[0] == 0


def test_565_extract_share_is_idempotent_on_the_bridges_capped_field(rules10):
    once = models.impale_extract_share(1.0, 0.0, 1.0, 0.25)
    assert models.impale_extract_share(once, 0.0, 1.0, 0.25) == pytest.approx(once) == pytest.approx(0.75)


# ---- 1.0.0 line 564: Extracting from a Poisoned target explodes for the stored damage again (UNDERCOUNT before) ----

def test_564_the_explosion_doubles_an_extraction_on_a_poisoned_boss(rules10):
    assert models.impale_explosion_factor(1.0) == pytest.approx(2.0)
    assert models.impale_explosion_factor(0.4) == pytest.approx(1.4)
    assert models.impale_explosion_factor(0.0) == pytest.approx(1.0)


def test_564_no_explosion_in_05(rules05):
    assert models.impale_explosion_factor(1.0) == 1.0


def test_564_the_poisoned_share_reads_the_resolvers_published_one_first():
    from types import SimpleNamespace

    from builder.search import assumptions

    build = SimpleNamespace(ailment_uptimes={"Ignited": 0.2, "Poisoned": (0.6, "x")})
    assert assumptions.impale_poisoned_share(build)[0] == pytest.approx(0.6)


def test_564_the_poisoned_share_from_the_main_skills_poison(monkeypatch):
    from types import SimpleNamespace

    from builder.search import assumptions

    class FakeBuild(SimpleNamespace):
        def call(self, what, fields=None):
            return {"Speed": 2.0, "HitChance": 100.0, "PoisonChancePerHit": 0.0, "PoisonDuration": 2.0}

    up, how = assumptions.impale_poisoned_share(FakeBuild(ailment_uptimes={}))
    assert up == 0 and "no Poison" in how


def test_564_a_poisoning_main_skill_keeps_the_boss_poisoned():
    from types import SimpleNamespace

    from builder.search import assumptions

    class FakeBuild(SimpleNamespace):
        def call(self, what, fields=None):
            return {"Speed": 2.0, "HitChance": 100.0, "PoisonChancePerHit": 100.0, "PoisonDuration": 2.0}

    up, how = assumptions.impale_poisoned_share(FakeBuild())
    assert up > 0.9 and "Poisoned" in how
