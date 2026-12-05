"""MECH135: the consume resolver's results and the grounds' refills published for readers that fetch the main skill's
stats afresh (conditions.consume_stats -> build.consume_stats; MECHB105's Snap reading). Engine-free."""
import inspect

from builder.search import conditions


def _stats(**extra):
    base = {"Speed": 2.0, "HitChance": 100.0, "ShockChancePerHit": 50.0, "ShockDuration": 4.0}
    return {**base, **extra}


def test_consume_stats_keeps_only_the_resolver_and_ground_keys():
    full = _stats(_consumes={"Shock": "Snap"}, _shocked_ground=(0.4, "your Shocked Ground"), _ailment_others={},
                  _side_consumes=None)
    got = conditions.consume_stats(full)
    assert got == {"_consumes": {"Shock": "Snap"}, "_shocked_ground": (0.4, "your Shocked Ground")}
    assert conditions.consume_stats({}) == {}


def test_a_fresh_reader_merging_it_reads_the_same_consumed_shock_with_the_ground_refill():
    full = _stats(_side_consumes={"Shock": (1.5, "Snap (1.50 uses/s, chosen)", "MEDIUM")},
                  _shocked_ground=(0.4, "your Shocked Ground"))
    fresh = _stats()  # (what snap_stats fetches: the main's stats without the evidence keys)
    merged = {**fresh, **conditions.consume_stats(full)}
    assert conditions.shock_share(merged) == conditions.shock_share(full)
    # without the published keys the ground's refill and the consumption are both missed
    assert conditions.shock_share(fresh) != conditions.shock_share(full)


def test_evidence_publishes_it_on_the_build():
    src = inspect.getsource(conditions.Conditions.evidence)
    assert "self.build.consume_stats = consume_stats(stats)" in src
