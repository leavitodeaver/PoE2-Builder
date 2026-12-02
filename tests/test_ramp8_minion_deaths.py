"""RAMP8: the boss's kills of your Reviving minions (MECH-B's ec133b96) are boss-decided events in 'a minion died
Recently' (random, from the fight's start), not the build's own gap-fed presses."""
import pytest

from builder.search import conditions, fight_ramp, models


def test_boss_share_of_the_deaths_is_boss_driven():
    stats = {"_minion_deaths": (0.4, "how"), "_minion_death_own_share": (0.25, "the boss 0.3/s")}
    boss, own, words = conditions.minion_recent_events([], stats)
    assert boss[0].rate == pytest.approx(0.3) and not boss[0].periodic
    assert own[0].rate == pytest.approx(0.1) and own[0].periodic
    assert "the boss's hits" in words


def test_no_share_read_keeps_every_death_the_builds_own():
    boss, own, _ = conditions.minion_recent_events([], {"_minion_deaths": (0.3, "Sacrifice")})
    assert boss == [] and own[0].rate == pytest.approx(0.3)


def test_boss_only_deaths_are_not_fed_in_the_gap():
    only_boss = conditions.minion_recent_events([], {"_minion_deaths": (0.5, ""), "_minion_death_own_share": (0.0, "")})
    as_own = conditions.minion_recent_events([], {"_minion_deaths": (0.5, "")})
    m_boss, s_boss = fight_ramp.split_recent_mean(*only_boss[:2], 4.0, 10.0, 2.0)
    m_own, s_own = fight_ramp.split_recent_mean(*as_own[:2], 4.0, 10.0, 2.0)
    assert m_boss < m_own and s_boss <= s_own


def _reviving(limit=4.0):
    return models.Skill.of({"name": "Summon Skeletal Warriors", "summon": {"persistent": True, "limit": limit},
                            "group": 1})


def test_own_share_is_one_without_boss_kills():
    assert conditions.minion_death_own_share([_reviving()], None, {})[0] == 1.0


def test_own_share_reads_the_boss_kills_against_the_builds(monkeypatch):
    calls = []

    def deaths(skills, main, stats, sacrifice_only=False):
        calls.append(stats)
        boss = sum(v[0] for v in (stats.get(models.MINION_BOSS_KILLS_STAT) or {}).values()) * 4
        k = 0.2 + boss  # the build's own 0.2/s plus the boss's, capped by revival (N = 4, T)
        t = models.revive_seconds([_reviving()])[0]
        return 4 * k / (4 + t * k), ""
    monkeypatch.setattr(models, "minion_deaths", deaths)
    share, how = conditions.minion_death_own_share(
        [_reviving()], None, {models.MINION_BOSS_KILLS_STAT: {"Summon Skeletal Warriors": (0.15, "x")}})
    assert share == pytest.approx(0.2 / 0.8) and "boss" in how
