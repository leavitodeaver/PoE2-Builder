"""SEARCH56 (MECHB94's find via the manager): meta_round's ranking stats (gems.minion_rank_stats) carry the boss's kills
of Reviving minions (build.minion_boss_kills, MECHB87), as the scorer's do, so Cast on Minion Death is ranked on the
deaths the scored build gets. Pure: a stand-in build and models.minion_deaths."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gems, models


def test_the_ranking_reads_the_boss_kills_the_scorer_reads():
    table = {"Summon Skeletal Warriors": (0.05, "the boss's slam")}
    build = SimpleNamespace(call=lambda method, **kw: {}, minion_lives={}, minion_regens={}, minion_deathless=None,
                            minion_boss_kills=table)
    stats = gems.minion_rank_stats(build)
    assert stats[models.MINION_BOSS_KILLS_STAT] == table
    skeletons = models.Skill("Summon Skeletal Warriors", group=3, summon={"limit": 3, "persistent": True})
    main = models.Skill("Spark", group=1, spell=True)
    before = models.minion_deaths([skeletons, main], main, {k: v for k, v in stats.items()
                                                            if k != models.MINION_BOSS_KILLS_STAT})[0]
    after = models.minion_deaths([skeletons, main], main, stats)[0]
    assert before == 0.0 and after > 0.0  # (3 Skeletons x 0.05 a second, capped by their revival)
