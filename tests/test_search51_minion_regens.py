"""SEARCH51 (MECHB82's 20749e8f, the manager 30 Nov 15:03): the meta ranking's stats carry the minions' regeneration
between casts beside their Life, as Assumptions.models does, so Minion Pact's kill count reads it there too.
(SEARCH57: since SEARCH56 the ranking's stats come from gems.minion_rank_stats; the test checks that meta_round takes
its stats there, and that those stats carry the build's own regeneration and Life tables, by value.)"""
import inspect
from types import SimpleNamespace

from builder.search import gems
from builder.search.gems import Gems


def test_the_meta_ranking_reads_the_minions_regeneration():
    source = inspect.getsource(Gems.meta_round)
    assert "stats = minion_rank_stats(build)" in source
    regens = {"Summon Skeletal Warriors": 12.5}
    lives = {"Summon Skeletal Warriors": 800.0}
    build = SimpleNamespace(call=lambda method, **kw: {}, minion_lives=lives, minion_regens=regens,
                            minion_deathless=None, minion_boss_kills=None)
    stats = gems.minion_rank_stats(build)
    assert stats["_minion_regens"] is regens
    assert stats["_minion_lives"] is lives
    # (a build the models gave no table reads empty, as Assumptions.models does)
    bare = gems.minion_rank_stats(SimpleNamespace(call=lambda method, **kw: {}))
    assert bare["_minion_regens"] == {} and bare["_minion_lives"] == {}
