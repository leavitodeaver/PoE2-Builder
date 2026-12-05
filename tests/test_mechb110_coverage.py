"""MECHB110: MECH-B coverage models (engine-free)."""
import pytest

from builder.search import assumptions, models
from builder.search.models import Skill


def test_the_cleric_immunity_share_is_the_clerics_revives_over_the_skeletons_deaths_at_most_one():
    assert models.cleric_immune_share(0.2, 0.4) == pytest.approx(0.5)
    assert models.cleric_immune_share(1.0, 0.4) == 1.0
    assert models.cleric_immune_share(0.0, 0.4) == 0.0 and models.cleric_immune_share(0.2, 0.0) == 0.0


def test_a_revived_skeleton_immune_for_t_seconds_lives_t_longer_on_the_revived_share():
    rate, how = models.cleric_immune_rate(0.1, "base", 3.0, 1.0)
    assert rate == pytest.approx(0.1 / 1.3) and "immune to damage for 3 s" in how and how.startswith("base")
    assert models.cleric_immune_rate(0.1, "base", 3.0, 0.5)[0] == pytest.approx(0.1 / 1.15)
    assert models.cleric_immune_rate(0.1, "base", 0.0, 1.0) == (0.1, "base")
    assert models.cleric_immune_rate(0.0, "base", 3.0, 1.0) == (0.0, "base")


class _Build:
    def __init__(self, stats):
        self.stats = stats

    def call(self, what, **kw):
        assert what == "activeSkills"
        return {"skills": [{"name": n, "levelStats": self.stats} for n in kw["levelStats"]]}


def _army():
    return [Skill("Skeletal Cleric", group=1, summon={"limit": 2, "persistent": True, "skeleton": True}),
            Skill("Skeletal Warriors", group=2, summon={"limit": 4, "persistent": True, "skeleton": True}),
            Skill("Raise Spectre", group=3, summon={"limit": 1, "persistent": True, "skeleton": False})]


def test_the_clerics_immunity_reaches_only_their_other_skeletons_with_a_pobs_row():
    out = {("Skeletal Warriors", 2): (0.1, "w", {0.0: 0.0, 1.0: 0.2}),
           ("Skeletal Cleric", 1): (0.1, "c", {}), ("Raise Spectre", 3): (0.1, "s", {})}
    got = assumptions.cleric_immunity(_Build({models.CLERIC_IMMUNE_STAT: 3000}), _army(), dict(out))
    # (2 Clerics: 0.4 revives/s; the Warriors' deaths 4 x 0.1 = 0.4/s: every death revived)
    rate, how, at = got[("Skeletal Warriors", 2)]
    assert rate == pytest.approx(0.1 / 1.3) and "Skeletal Clerics" in how
    assert at[models.MINION_NO_IMMUNE] == 0.1 and at[1.0] == pytest.approx(0.2 / 1.6) and at[0.0] == 0.0
    assert got[("Skeletal Cleric", 1)] == out[("Skeletal Cleric", 1)]
    assert got[("Raise Spectre", 3)] == out[("Raise Spectre", 3)]


def test_no_cleric_quality_means_no_change():
    out = {("Skeletal Warriors", 2): (0.1, "w", {})}
    assert assumptions.cleric_immunity(_Build({}), _army(), dict(out)) == out
    assert assumptions.cleric_immunity(_Build({models.CLERIC_IMMUNE_STAT: 3000}), _army()[1:], dict(out)) == out


def test_tear_doubles_on_kill_effects_on_the_bleeding_share_and_killjoy_on_all():
    e, how = models.on_kill_twice([], 50, 40)
    assert e == pytest.approx(0.2) and "Tear" in how
    assert models.on_kill_twice([], 50, 0)[0] == 0.0
    assert models.on_kill_twice([], 0, 100) == (0.0, "")
    assert models.on_kill_twice(["On-Kill Effects happen twice"], 0, 0)[0] == 1.0
    assert models.on_kill_twice([], 50, 250)[0] == pytest.approx(0.5)  # (a chance over 100% caps)


def test_on_kill_effects_scale_the_kills_only_with_the_stat():
    assert models.on_kill_effects({}, 0.5) == (0.5, "")
    kills, how = models.on_kill_effects({models.ON_KILL_TWICE_STAT: (0.2, "Tear")}, 0.5)
    assert kills == pytest.approx(0.6) and "x1.2" in how


def test_the_melee_kill_energy_feed_counts_the_doubled_on_kill_effects():
    stats = {models.ADD_KILLS_STAT: 0.5}
    base = models.melee_kill_feed(stats, [{"name": "Boneshatter", "melee": True, "uses": 1.0}], True)[0]
    more = models.melee_kill_feed({**stats, models.ON_KILL_TWICE_STAT: (1.0, "Killjoy")},
                                  [{"name": "Boneshatter", "melee": True, "uses": 1.0}], True)[0]
    assert base > 0 and more == pytest.approx(2 * base)


def test_kalguur_on_kill_remnants_count_the_doubled_effects():
    level = {assumptions.KALGUUR_KILL_STAT: 50}
    kills = (0.4, 0.4, "adds")
    assert assumptions.kalguur_kill_rate(0.0, "", level, kills)[0] == pytest.approx(0.2)
    rate, how = assumptions.kalguur_kill_rate(0.0, "", level, kills, (0.5, "Tear"))
    assert rate == pytest.approx(0.3) and "x1.5" in how


def test_the_mist_ravens_mirror_breaker_counts_as_a_command_use():
    raven = Skill("Mist Raven", group=4, summon={"limit": 1, "persistent": True})
    uses, parts = models.command_uses([raven])
    assert uses == pytest.approx(1 / 12.0) and parts == ["Mirror Breaker every 12 s"]
    fast = Skill("Mist Raven", group=4, cooldown_recovery=2.0, summon={"limit": 1, "persistent": True})
    assert models.command_uses([fast])[0] == pytest.approx(1 / 6.0)


def test_vivid_stampede_landings_reach_the_boss_by_r92_8s_formula():
    """R92-8 (the manager's ruling 5 Dec 16:47): |k L - d| <= 2 m + r, L 2 m (row 1 m); no distance: all 4."""
    assert models.vivid_landings(8.0, 0.5) == [3, 4]
    assert models.vivid_landings(10.0, 0.5) == [4]
    assert models.vivid_landings(12.0, 0.5) == []
    assert models.vivid_landings(2.0, 0.5) == [1, 2]
    assert models.vivid_landings(8.0, 2.0) == [2, 3, 4]
    assert models.vivid_landings(None, 0.5) == [1, 2, 3, 4]
    assert models.vivid_landings(4.0, 0.5, models.VIVID_LEAP_ROW) == [2, 3, 4]


def test_vivid_stampede_counts_only_the_landings_that_reach():
    main = Skill("Twister", 1, attack=True)
    vs = Skill(models.VIVID_STAMPEDE, 2)
    near = models.vivid_stampede_model(main, vs, [], 0.3, 2.0)
    far = models.vivid_stampede_model(main, vs, [], 0.3, 2.0, distance=10.0, radius=0.5)
    rate = lambda m: next(x["value"] for x in m[0] if x.get("key") == "triggerRate")
    assert rate(far) == pytest.approx(rate(near) / 4)
    assert "1 reach the boss 10 m away" in far[1][0]["basis"]
    none = models.vivid_stampede_model(main, vs, [], 0.3, 2.0, distance=12.0, radius=0.5)
    assert none[0] == [] and "none reach" in none[1][0]["label"]
