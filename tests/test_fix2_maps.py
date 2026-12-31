"""FIX2, group B: three readings of a mapping request that took something else than the map. U346: the kills a second left out
the build's own Chains. U342: "Been Hit Recently" and "Blocked Recently" (and every other gain from hits among the states)
came at the pinnacle boss's pace. U338: a map's Rare counted 0 seconds in your Presence. Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import boss_hits, bosses, conditions, objective, packs, recovery

MAPPING = {recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"}
CLEAR = {"CombinedDPS": 2e5, "AreaOfEffectRadius": 0, "Speed": 2.0, "ProjectileCount": 1, "ChainMax": 0,
         "EffectiveMovementSpeedMod": 1.3}
SEEN = {"enemySkillTime": 0.51, "EvadeChance": 20.0, "EffectiveBlockChance": 50.0}


class Build:
    """A build that answers one `stats` call with its clear, as PoB would."""

    def __init__(self, mapping: bool = True, clear: dict | None = None, **more):
        self.boss_stats = dict(MAPPING) if mapping else {"_boss": bosses.DEFAULT}
        self.clear = {**CLEAR, **(clear or {})}
        self.__dict__.update(more)

    def call(self, name, fields=None, **_kw):
        assert name == "stats"
        return {f: self.clear[f] for f in fields if f in self.clear}


# --- U346

def test_the_kills_a_second_count_the_chains_pob_leaves_out():
    plain, bleeding, stealthy = Build(), Build(bleed_chains=2.0), Build(cond_chains=2.0)
    base, more, same = (packs.kill_stats(b, None, fresh=True) for b in (plain, bleeding, stealthy))
    assert more["_map_targets"] > base["_map_targets"] >= 1
    assert more[bosses.KILLS_STAT] > base[bosses.KILLS_STAT] > 0
    assert same[bosses.KILLS_STAT] == pytest.approx(more[bosses.KILLS_STAT])  # (either kind of Chain reaches the same)
    # the same as the score's own estimate with the same Chains
    fields = {**plain.clear, **packs.own_chains(bleeding)}
    assert more["_map_targets"] == pytest.approx(min(objective.clear_estimate(fields, 1.0)["targets"], more["_map_size"]))
    # a part that reaches more than a use does: fewer
    assert packs.own_chains(Build(cond_chains=-1.0)) and packs.own_chains(plain) == {}
    chained = Build(clear={"ChainMax": 2}, cond_chains=-1.0)
    assert (packs.kill_stats(chained, None, fresh=True)["_map_targets"]
            < packs.kill_stats(Build(clear={"ChainMax": 2}), None, fresh=True)["_map_targets"])


def test_the_hits_on_you_come_at_the_clear_with_the_chains():
    slow = packs.taken_view(Build(), dict(SEEN))
    fast = packs.taken_view(Build(bleed_chains=3.0), dict(SEEN))
    assert fast[packs.APPLIED]["targets"] > slow[packs.APPLIED]["targets"]


