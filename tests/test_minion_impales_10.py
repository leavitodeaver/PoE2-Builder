"""U750: under 1.0 the Impales your Minions make (Bone Offering's explosion, a tamed beast "of Impaling") are Extracted by your Attack Hits."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import assumptions, models

EXPLODES = [{"name": "Skeletal Warrior", "count": 4, "rate": 0.05, "level": 40, "melee": True, "range": 0}]
ATTACK = {"AverageHit": 100.0, "TotalDPS": 300.0, "LedgerImpaleExtract": 1.0, "LedgerImpaleChance": 0.0}  # (3 Extractions a second)


@pytest.fixture(autouse=True)
def new_rules(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


def test_each_explosion_leaves_three_impales_for_your_attack_hits():
    (name, lands, row), = models.bone_explosion_impales(EXPLODES, 0.0, 0.0)
    hit = models.bone_explosion_hit(40)
    assert lands == pytest.approx(0.2) and "Skeletal Warrior" in name
    part = models.impale_parts(row)
    assert part["inflict"] == 3 and part["extract"] == 0 and part["magnitude"] == pytest.approx(0.3 * hit)
    extra, how = models.impale_others(ATTACK, [(name, lands, row)])
    assert extra == pytest.approx(0.2 * 3 * 0.3 * hit) and "Impales 0.60/s" in how
    # no Attack of yours: nothing Extracts them
    assert models.impale_others(None, [(name, lands, row)])[0] == 0
    # fewer Extractions than Impales: as many as your hits take
    slow = {**ATTACK, "TotalDPS": 10.0}
    assert models.impale_others(slow, [(name, lands, row)])[0] == pytest.approx(0.1 * 0.3 * hit)


def test_an_explosion_that_misses_the_boss_impales_nothing(monkeypatch):
    far = [{**EXPLODES[0], "melee": False, "range": 6.0}]
    assert models.bone_explosion_impales(far, 0.0, 0.0) == []
    assert models.bone_explosion_impales([{**EXPLODES[0], "rate": 0.0}], 0.0, 0.0) == []
    armoured = models.bone_explosion_impales(EXPLODES, 10000.0, 20.0)[0][2]["PhysicalHitAverage"]
    hit = models.bone_explosion_hit(40)
    assert armoured == pytest.approx(hit * (1 - 10000 / (10000 + 10 * hit)) * 0.8)
    monkeypatch.setattr(models, "MINION_IMPALES_10", False)
    assert models.bone_explosion_impales(EXPLODES, 0.0, 0.0) == []
    monkeypatch.setattr(models, "MINION_IMPALES_10", True)
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert models.bone_explosion_impales(EXPLODES, 0.0, 0.0) == []


def test_the_note_says_where_the_impales_go(monkeypatch):
    note = models.bone_offering_explosion_model(EXPLODES, 0.0, 0.0)[2][0]
    assert "3 Impales are for your own Attack Hits" in note["basis"] and "Area modifiers on its radius" in note["basis"]
    monkeypatch.setattr(models, "MINION_IMPALES_10", False)
    assert "Not read (an UNDERCOUNT): its 3 Impales" in models.bone_offering_explosion_model(EXPLODES, 0.0, 0.0)[2][0]["basis"]


TWIN = {"mods": {"MonsterImpaleChance1": {"twin_stats": {"cannot_extract_impale": 1, "inflict_impale_X_times_on_hit": 1}},
                 "MonsterExtraArmour1": {"twin_stats": {"armour_+%": 50}}}}


def test_a_beasts_impale_modifier_gives_one_a_hit():
    stats = models.beast_impale_stats(("MonsterExtraArmour1", "MonsterImpaleChance1"), TWIN)
    assert stats == {"inflict_impale_X_times_on_hit": 1, "cannot_extract_impale": 1}
    assert models.beast_impale_stats(("MonsterExtraArmour1",), TWIN) == {} and models.beast_impale_stats(None, TWIN) == {}
    hit = {"AverageHit": 1000.0, "Speed": 2.0, "HitChance": 90.0, "PhysicalHitAverage": 800.0, "ImpaleEffectMore": 1.0}
    _, lands, row = models.minion_impale_row("Companion", stats, hit, 0.5)
    assert lands == pytest.approx(0.9)
    part = models.impale_parts(row)
    assert part["inflict"] == 1 and part["extract"] == 0 and part["magnitude"] == pytest.approx(240)


class Held:
    """A build with one tamed beast and, where asked, Bone Offering's explosions."""
    minion_alive = None
    monster_skill_index: dict = {}

    def __init__(self, **kept):
        self.__dict__.update(kept)

    def groups(self):
        return [{"index": 2, "enabled": True, "skills": [{"name": "Companion: X", "id": "SummonBeastPlayer", "minion": "Metadata/Beast"}]}]

    def call(self, method, **_):
        assert method == "minionSkillHit"
        return {"AverageHit": 1000.0, "Speed": 1.0, "HitChance": 100, "PhysicalHitAverage": 1000.0}


def test_both_sources_reach_the_pool(monkeypatch):
    monkeypatch.setattr(assumptions, "pob_disabled", lambda _build: set())
    monkeypatch.setattr(models, "monster_innate_stats", lambda: {})
    monkeypatch.setattr(models, "beast_catalog", lambda: TWIN)
    monkeypatch.setattr(models, "counted_minion_skill", lambda *_: ("Melee", ""))
    assert assumptions.minion_impale_sources(Held()) == []
    assert assumptions.minion_impale_sources(Held(beast_mods_kept={2: ("MonsterExtraArmour1",)})) == []
    (name, lands, row), = assumptions.minion_impale_sources(Held(beast_mods_kept={2: ("MonsterImpaleChance1",)}))
    assert name.startswith("Companion: X") and lands == 1 and row["LedgerImpaleCount"] == 1
    bone = models.bone_explosion_impales(EXPLODES, 0.0, 0.0)
    assert assumptions.minion_impale_sources(Held(bone_impales=bone)) == bone
    assert assumptions.minion_impale_sources(SimpleNamespace(bone_impales=bone)) == bone  # (a build without groups)
