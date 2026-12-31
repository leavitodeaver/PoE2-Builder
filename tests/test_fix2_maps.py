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


# --- U342

def test_the_states_read_the_packs_pace_on_a_map():
    build = Build()
    asked = {**SEEN, **MAPPING}  # (what the states' evidence holds: the level, not the build's damage)
    boss_pace = bosses.benefit_skill_time(asked)
    stats = {**asked, **packs.hit_every(build, asked)}
    every = stats[packs.HIT_EVERY]
    assert every == pytest.approx(packs.when_hit_view(build, asked)["enemySkillTime"])
    assert bosses.benefit_skill_time(stats) == pytest.approx(every) and every < boss_pace
    # as every reader with the packs' whole view has it
    whole = packs.when_hit_view(build, asked)
    assert boss_hits.shares(stats) == boss_hits.shares(whole) == (0.0, 0.0)  # (no red flash read on a map monster)
    assert boss_hits.landing_hits(stats) == pytest.approx(boss_hits.landing_hits(whole))
    assert boss_hits.gain_hits(stats)[0] == pytest.approx(boss_hits.gain_hits(whole)[0])
    for share in (conditions.hit_recently_share, conditions.blocked_recently_share):
        assert share(stats) == pytest.approx(share(whole)) and share(stats) > share(asked)
    # PoB's own reading of the enemy's pace stays what it was for who asks for that
    assert stats["enemySkillTime"] == SEEN["enemySkillTime"]


def test_a_boss_request_keeps_the_boss_pace():
    build = Build(mapping=False)
    assert packs.hit_every(build, {**SEEN, "_boss": bosses.DEFAULT}) == {}


def test_no_clear_read_keeps_the_boss_pace():
    assert packs.hit_every(Build(clear={"CombinedDPS": 0.0}), {**SEEN, **MAPPING}) == {}


