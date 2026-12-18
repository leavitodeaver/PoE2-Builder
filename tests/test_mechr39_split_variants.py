"""MECHR39 sweep 2: 1.0's split supports list a Spell and an Attack variant under one name; readers pick the one
matching the supported skill (probes POE2T33180-33183: Static Shocks' Attack pulse 99.9 vs the Spell row's 44.7)."""
from types import SimpleNamespace

from builder.search import assumptions, models

SS = models.STATIC_SHOCKS
GROUP = [{"name": "Lightning Arrow", "id": "LightningArrowPlayer"},
         {"name": SS, "id": "TriggeredStaticShocksPlayer"},
         {"name": SS, "id": "TriggeredStaticShocksAttackPlayer"}]
BUILD = SimpleNamespace(ctx=SimpleNamespace(gems={"Lightning Arrow": {"skillTypes": ["Attack", "Projectile"]},
                                                  "Spark": {"skillTypes": ["Spell", "Projectile"]}}))


def test_attack_picks_the_attack_variant():
    assert models.split_variant(GROUP, SS, True) == 3
    assert models.split_variant(GROUP, SS, False) == 2


def test_fan_the_flames_attack_id_has_no_attack_word():
    ftf = [{"name": "X", "id": "a"}, {"name": models.FAN_THE_FLAMES, "id": "TriggeredFanTheFlamesSpellPlayer"},
           {"name": models.FAN_THE_FLAMES, "id": "TriggeredFanTheFlamesPlayer"}]
    assert models.split_variant(ftf, models.FAN_THE_FLAMES, True) == 3
    assert models.split_variant(ftf, models.FAN_THE_FLAMES, False) == 2


def test_one_entry_or_none():
    one = [{"name": "Spark", "id": "SparkPlayer"}, {"name": SS, "id": None}]  # (0.5: one entry, no split id)
    assert models.split_variant(one, SS, True) == 2
    assert models.split_variant(one, SS, False) == 2
    assert models.split_variant(one, "Nope", True) == 0


def test_group_attack_reads_the_supported_skill():
    assert assumptions._group_attack(BUILD, {"index": 4, "skills": GROUP, "mainActiveSkill": 1}, SS) is True
    # the chosen main is the trigger itself: the first other skill decides
    assert assumptions._group_attack(BUILD, {"index": 4, "skills": GROUP, "mainActiveSkill": 3}, SS) is True
    spark = [{"name": "Spark", "id": "SparkPlayer"}] + GROUP[1:]
    assert assumptions._group_attack(BUILD, {"index": 4, "skills": spark, "mainActiveSkill": 1}, SS) is False
    # a support-granted skill is skipped
    assert assumptions._group_attack(BUILD, {"index": 4, "skills": GROUP, "mainActiveSkill": 1}, SS,
                                     {(4, "Lightning Arrow")}) is False
