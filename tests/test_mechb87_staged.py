"""MECHB87 items 2 and 4 (pure): an Infused Ball Lightning slows; side readers read the press model's rated row."""
import math

import pytest

from builder.search import assumptions, models


def test_an_infused_ball_slows_and_stays_longer_in_reach():
    # (4 m/s, a 2.1 m reach around a boss 5 m away, 2 s life: plain 1.05 s in reach; infused loses 25% of its speed a
    # second: x(t) = 4 (t - t^2 / 8), it enters at 2.9 m and is still inside (6 m) when its life ends)
    plain = models.ball_reach_seconds(2.1, 4.0, 5.0, 2.0)
    slowed = models.ball_reach_seconds(2.1, 4.0, 5.0, 2.0, models.BALL_LIGHTNING_INFUSED_SLOW)
    assert plain == pytest.approx(1.05)
    enter = 4 - math.sqrt(16 - 2 * 2.9)  # (0.5 t^2 - 4 t + 2.9 = 0 with v 4, s 0.25)
    assert slowed == pytest.approx(2.0 - enter, abs=1e-9) and slowed > plain
    assert models.ball_position(10.0, 4.0, 0.25) == pytest.approx(8.0)  # (stops at 4 s, 8 m)
    # (a ball that stops short of the boss never reaches it)
    assert models.ball_reach_seconds(0.5, 4.0, 9.0, 3.0, 0.25) == 0.0


def test_ball_lightning_model_weights_the_infused_share_with_a_row():
    main = models.Skill(models.BALL_LIGHTNING, group=1, spell=True)
    stats = {"Speed": 2.0, "AreaOfEffectRadius": 18, "ProjectileSpeedMod": 1.0}
    plain_mods, plain_notes = models.ball_lightning_model(main, stats, 0.3, "0.3 m boss", 5.0)
    mods, notes = models.ball_lightning_model(main, stats, 0.3, "0.3 m boss", 5.0, (0.5, "half the casts"))
    assert mods[0]["value"] < plain_mods[0]["value"]  # (more balls on the boss: a shorter hit time)
    assert "half the casts" in notes[0]["basis"] and "no slowing" in notes[0]["basis"]
    assert models.ball_lightning_model(main, stats, 0.3, "b", 5.0, (0.0, ""))[0] == plain_mods


class _Build:
    def __init__(self, rated):
        self.press_actives = rated
        self.calls = []

    def call(self, what, **kw):
        self.calls.append((what, kw))
        if what == "groups":
            return {"groups": [{"index": 2, "mainActiveSkill": 1}, {"index": 3, "mainActiveSkill": 1}]}
        acts = kw.get("actives") or [1] * len(kw["indices"])
        names = {(2, 1): "Fragment Self", (2, 2): "Spark", (3, 1): "Frost Bomb"}
        return {"rates": [{"index": i, "active": a, "name": names[(i, a)]} for i, a in zip(kw["indices"], acts)]}


def test_side_rows_use_the_active_the_press_model_rated():
    build = _Build({2: 2})
    rows = assumptions.rated_rows(build, [2, 3])
    assert [r["name"] for r in rows] == ["Spark", "Frost Bomb"]
    assert build.calls[-1][1]["actives"] == [2, 1]
    plain = _Build({})
    assert [r["name"] for r in assumptions.rated_rows(plain, [2, 3])] == ["Fragment Self", "Frost Bomb"]
    assert "actives" not in plain.calls[-1][1] and assumptions.rated_rows(plain, []) == []


def test_lifelong_friend_holds_while_no_temporary_non_companion_is_out():
    bear = models.Skill(name="Summon Companion", group=1, summon={"limit": 1, "reviveSpeed": 1.0, "persistent": True})
    line = ["Minions Revive 35% faster if all your Minions are Companions"]
    raw = [{"name": "Summon Companion", "minions": True, "companion": True, "disabled": False},
           {"name": "Summon Wolf", "minions": True, "disabled": False, "summon": {"duration": 4.0}}]
    out, notes = models.lifelong_friend([bear], line, raw, {"Summon Wolf": 0.1})
    share = math.exp(-0.4)
    assert out[0].summon["reviveSpeed"] == pytest.approx(1 + 0.35 * share)
    assert notes[0]["confidence"] == "LOW" and "Summon Wolf 0.100 a second" in notes[0]["basis"]
    # (no uses read: never out, the whole line)
    assert models.lifelong_friend([bear], line, raw)[0][0].summon["reviveSpeed"] == pytest.approx(1.35)
    # (a Persistent non-Companion: always out, off)
    raw2 = raw + [{"name": "Summon Skeletal Warriors", "minions": True, "disabled": False,
                   "summon": {"persistent": True}}]
    assert models.lifelong_friend([bear], line, raw2, {"Summon Wolf": 0.1})[1][0]["value"] == "off"


def test_pressed_groups_sharing_a_skill_name_share_a_damage_weighted_scale():
    """c4d2a585af: three Spark groups pressed once per Duration multiplied into x0.0009 on every Spark entry; now the
    shared key is the mean of their ratios weighted by each group's TotalDPS (PoB's entry dps for that group)."""
    main = {"index": 9, "name": "Comet", "speed": 1.0}

    def spark(i, dps, lasts):
        return {"index": i, "name": "Spark", "speed": 4.0, "castTime": 0.1, "time": 0.25, "repeats": 1,
                "totalDPS": dps, "duration": lasts}
    one = models.press_model([main, spark(1, 300.0, 2.8)], 9, {1})[0]["Spark"]
    two = models.press_model([main, spark(2, 100.0, 1.4)], 9, {2})[0]["Spark"]
    both = models.press_model([main, spark(1, 300.0, 2.8), spark(2, 100.0, 1.4)], 9, {1, 2})[0]["Spark"]
    assert one < 1 and two < 1 and one != two
    assert both == pytest.approx((one * 300 + two * 100) / 400)
    assert both > one * two  # (not the product any more)
    plain = [{k: v for k, v in r.items() if k != "totalDPS"} for r in (spark(1, 0, 2.8), spark(2, 0, 1.4))]
    assert models.press_model([main, *plain], 9, {1, 2})[0]["Spark"] == pytest.approx((one + two) / 2)
