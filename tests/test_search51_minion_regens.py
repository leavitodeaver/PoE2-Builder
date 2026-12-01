"""SEARCH51 (MECHB82's 20749e8f, the manager 30 Nov 15:03): the meta ranking's stats carry the minions' regeneration
between casts beside their Life, as Assumptions.models does, so Minion Pact's kill count reads it there too."""
import inspect

from builder.search.gems import Gems


def test_the_meta_ranking_reads_the_minions_regeneration():
    source = inspect.getsource(Gems.meta_round)
    assert '"_minion_regens": getattr(build, "minion_regens", {})' in source
    assert '"_minion_lives": getattr(build, "minion_lives", {})' in source
