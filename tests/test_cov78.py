"""COV78 (coverage list A, bottom up): pure tests, no PoB."""
from builder.ledger import coverage
from builder.search import models
from builder.search.models import Skill


def test_ledger_names_reach_a_hidden_skill_by_its_id():
    names = coverage.ledger_names({"name": "", "id": "SkelemancerSkelenado"}, [])
    assert "SkelemancerSkelenado" in names
    found = coverage.gem_stat_pattern_entry("spark_min_time_between_target_clearing_ms", "SkelemancerSkelenado")
    assert found is not None and found.id == "gem-mech141-spectre-misc-flags"
    # a named gem's skill keeps its name first
    assert coverage.ledger_names({"name": "Spark", "id": "SparkPlayer"}, ["Spark"])[0] == "Spark"


def test_bonebreaker_crushing_blows_from_the_brutes_cooldown():
    brute = Skill(name="Skeletal Brute", summon={"limit": 2, "persistent": True, "duration": 0})
    rate, how = models.bonebreaker_crush_rate([brute], None, {})
    # no Skeleton deaths read from an empty stats dict: both Brutes up, one Crushing Blow each 4 s
    assert abs(rate - 2 / models.BONEBREAKER_COOLDOWN) < 1e-9
    assert "Bonebreaker" in how


def test_bonebreaker_zero_without_brutes():
    rate, how = models.bonebreaker_crush_rate([Skill(name="Skeletal Warrior", summon={"limit": 3})], None, {})
    assert rate == 0 and "no Skeletal Brutes" in how
    rate, _ = models.bonebreaker_crush_rate([Skill(name="Skeletal Brute", summon={"limit": 0})], None, {})
    assert rate == 0


def test_bonebreaker_feeds_the_side_crushing_rate():
    primed = models.add_primed_stun((0.5, "Boneshatter 0.500 uses/s"), 0.25, "Brutes")
    assert abs(primed[0] - 0.75) < 1e-9
