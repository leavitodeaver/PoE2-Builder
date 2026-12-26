"""R10 MAP4 (the manager 12 Dec 18:17 (1); THE USER 12 Dec: "if a build requires you to dodge roll you're going to do it
more often"): the seven dodge-timed readers read the BUILD's rolls (assumptions.roll_rate): the fight's on a boss as
before, one a pack on a mapping request at the build's own clear, and a roll-reliant build's own pace (THE USER's 2 s
default, or a faster pace the search picks, charged as time away from the main skill). Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, bosses, boss_hits, models, packs, recovery

MAPPING = {recovery.MAPPING_KEY: 80.0, packs.JUICE_KEY: "t15_3_tablets"}


def fake_build(boss_stats, gems=(), lines=(), pace=None, every=None):
    objective = SimpleNamespace(**{assumptions.ROLL_PACE: pace})
    stats = {"enemySkillTime": every} if every else {}

    def call(name, **kw):
        if name == "stats":
            return dict(stats)
        if name == "sourceLines":
            return {"lines": [{"text": t} for t in lines]}
        raise KeyError(name)
    return SimpleNamespace(boss_stats=dict(boss_stats), objective=objective, call=call,
                           groups=lambda: [{"gems": [{"name": g} for g in gems]}],
                           ctx=SimpleNamespace(request=SimpleNamespace(boss=boss_stats.get("_boss")), gems={}))


def boss_rate(monkeypatch, every=4.0):
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: every)
    return boss_hits.ON_YOU_DODGE / every


def test_a_boss_fight_keeps_the_dodge_share_for_a_build_that_does_not_roll_for_anything(monkeypatch):
    want = boss_rate(monkeypatch)
    build = fake_build({"_boss": bosses.DEFAULT})
    got = assumptions.roll_rate(build, [])
    assert got["rolls"] == pytest.approx(want) and not got["reliant"] and got["pace"] is None
    assert got["share"] / got["every"] == pytest.approx(got["rolls"])
    assert not getattr(build, assumptions.ROLL_PACE_OFFERED, False)


def test_a_roll_reliant_build_rolls_every_two_seconds_on_a_boss(monkeypatch):
    boss_rate(monkeypatch, every=4.0)  # (2 in 3 of one use each 4 s: 0.167 a second, slower than 1 a 2 s)
    for build in (fake_build({"_boss": bosses.DEFAULT}, gems=["Cast on Dodge"]),
                  fake_build({"_boss": bosses.DEFAULT}, lines=["Gain Onslaught when you Dodge Roll"])):
        got = assumptions.roll_rate(build, [t["text"] for t in build.call("sourceLines")["lines"]])
        assert got["reliant"] and got["rolls"] == pytest.approx(1 / models.DODGE_EVERY)
        assert got["share"] / got["every"] == pytest.approx(got["rolls"]) and "on purpose" in got["how"]
        assert getattr(build, assumptions.ROLL_PACE_OFFERED)
    # (a reader whose effect rolls feed counts as reliant: Vivid Stampede, Corpsewade, Volcanic Steps)
    assert assumptions.roll_rate(fake_build({"_boss": bosses.DEFAULT}), [], feeds=True)["rolls"] == pytest.approx(0.5)


def test_the_fight_wins_where_it_rolls_more_often_than_the_pace(monkeypatch):
    want = boss_rate(monkeypatch, every=0.5)  # (1.33 rolls a second from the fight, faster than 1 a 2 s)
    got = assumptions.roll_rate(fake_build({"_boss": bosses.DEFAULT}), [], feeds=True)
    assert got["rolls"] == pytest.approx(want) and got["pace"] is None and "already roll more often" in got["how"]


def test_a_mapping_request_rolls_once_a_pack_at_the_builds_clear_not_the_pinnacles_pace(monkeypatch):
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats, stand=True: pytest.fail("a map reads no pinnacle pace"))
    monkeypatch.setattr(packs, "kill_stats", lambda build: {bosses.KILLS_STAT: 1.2, "_map_size": 6.0,
                                                            "_map_kills_how": "test clear"})
    build = fake_build(MAPPING)
    assert packs.is_mapping_build(build)
    got = assumptions.roll_rate(build, [])
    assert got["rolls"] == pytest.approx(0.2) and got["share"] == 1.0 and got["every"] == pytest.approx(5.0)
    assert "map pack" in got["how"]
    # (a roll-reliant build on a map rolls on purpose, more often than one a pack)
    got = assumptions.roll_rate(fake_build(MAPPING, gems=["Cast on Dodge"]), [])
    assert got["rolls"] == pytest.approx(1 / models.DODGE_EVERY) and got["pace"] == models.DODGE_EVERY
    # (no clear read: no rolls, said; never a guess)
    monkeypatch.setattr(packs, "kill_stats", lambda build: {bosses.KILLS_STAT: 0.0, "_map_size": 6.0})
    assert assumptions.roll_rate(fake_build(MAPPING), [])["rolls"] == 0.0


def test_the_searchs_faster_pace_is_read_and_charged_past_the_default(monkeypatch):
    boss_rate(monkeypatch, every=4.0)
    build = fake_build({"_boss": bosses.DEFAULT}, gems=["Cast on Dodge"], pace=1.0)
    got = assumptions.roll_rate(build, [])
    assert got["rolls"] == pytest.approx(1.0) and got["pace"] == 1.0 and "search's play" in got["how"]
    main = SimpleNamespace(name="Lightning Arrow")
    mods, notes = assumptions.roll_pace_charge(build, main)
    extra = 1.0 - boss_hits.ON_YOU_DODGE / 4.0  # (AUDIT92 A67-260: every roll on purpose past the fight's own dodges)
    busy = extra * models.DODGE_ROLL_SECONDS
    assert mods[0]["scale"] == pytest.approx(-100 * busy, abs=1e-3)
    assert notes[0]["label"].startswith("Time spent dodge rolling")  # (Search.rolling_share reads it)
    # (the default pace is charged too: no free 2 s rolls, A67-260; a build whose headline rolls don't feed: nothing)
    default = assumptions.roll_pace_charge(fake_build({"_boss": bosses.DEFAULT}, gems=["Cast on Dodge"]), main)[0]
    assert -default[0]["scale"] / 100 == pytest.approx((0.5 - boss_hits.ON_YOU_DODGE / 4.0) * models.DODGE_ROLL_SECONDS,
                                                        abs=1e-3)
    assert assumptions.roll_pace_charge(fake_build({"_boss": bosses.DEFAULT}), main) == ([], [])
    # (rolls other models already charge aren't charged twice)
    assert assumptions.roll_pace_charge(build, main, charged=1.0) == ([], [])


def test_channel_windup_reads_the_rolls_handed_in():
    main = models.Skill(name="Fury of the Mountain", group=1, attack=True)
    slow = models.channel_windup_model(main, 2.0, 4.0, 4.0, boss_hits.ON_YOU_DODGE, frozenset(), "the fight")
    fast = models.channel_windup_model(main, 2.0, 1.0, 4.0, 1.0, frozenset(), "a roll every 1 s on purpose")
    assert fast[0][0]["value"] < slow[0][0]["value"] <= 0  # (more rolls, more restarts: a bigger cut)
    assert "1.000 a second" in fast[1][0]["basis"] and "on purpose" in fast[1][0]["basis"]


def test_a67_246_a_capped_build_clears_at_its_paid_uses(monkeypatch):
    """AUDIT91 A67-246: the pack clear reads the CAPPED build. Its damage is PoB's CombinedDPS under the cap's "DPS" MORE
    line (installed, read a pass behind as every model reads PoB); its time a use now reads the bridge's LedgerUseShare
    too (PoB's Speed stays uncut): half the uses paid, a longer pack fight, fewer kills a second."""
    base = {**MAPPING, "CombinedDPS": 20_000.0, "Speed": 2.0, "AreaOfEffectRadius": 20.0,
            "EffectiveMovementSpeedMod": 1.0}
    free = packs.clear_cycle(base)
    capped = packs.clear_cycle({**base, "CombinedDPS": 10_000.0, packs.USE_SHARE: 0.5})
    assert free and capped and capped["damage"] == pytest.approx(10_000.0)
    assert capped["fight"] > free["fight"] and capped["kills"] < free["kills"]
    life_part = capped["size"] / capped["targets"] * capped["life"] / 10_000.0
    assert capped["fight"] == pytest.approx(life_part + capped["size"] / capped["targets"] / (2.0 * 0.5))
    # (none read: 1, as before; a minion main isn't capped)
    assert packs.use_share(base) == 1.0
    assert packs.use_share({**base, packs.USE_SHARE: 0.5, "Minion.CombinedDPS": 50_000.0}) == 1.0


def test_the_search_may_roll_down_to_the_rolls_own_duration():
    """The manager 18:38 (2): any pace down to the roll's own duration (DodgeRollPlayer 0.75 s, game files), no 1 s floor."""
    paces = assumptions.roll_paces(fake_build({"_boss": bosses.DEFAULT}))
    assert paces == sorted(paces, reverse=True) and paces[-1] == pytest.approx(models.DODGE_ROLL_SECONDS)
    assert 1.0 in paces and all(models.DODGE_ROLL_SECONDS - 1e-9 <= p < models.DODGE_EVERY for p in paces)
    # (rolling back to back: every second of the fight past the default's rolls is charged, never over the whole fight)
    build = fake_build({"_boss": bosses.DEFAULT}, gems=["Cast on Dodge"], pace=models.DODGE_ROLL_SECONDS)
    mods, _ = assumptions.roll_pace_charge(build, SimpleNamespace(name="Spark"))
    busy = (1 / models.DODGE_ROLL_SECONDS - assumptions.fight_rolls(build)[0]) * models.DODGE_ROLL_SECONDS
    assert -mods[0]["scale"] / 100 == pytest.approx(busy, abs=1e-3) and busy <= 1 + 1e-9


MAP_CLEAR = {bosses.KILLS_STAT: 1.2, "_map_size": 6.0, "_map_fight": 3.0, "_map_travel": 2.0, "_map_walk": 7.4,
             "_map_kills_how": "test clear"}


def test_walking_between_packs_feeds_the_movement_readers_on_maps(monkeypatch):
    """The manager 18:38: the walk between map packs feeds Vivid Stampede / Corpsewade / Volcanic Steps (metres
    travelled), from the clear pace; rolls made while travelling are part of the walk, not on top of it."""
    monkeypatch.setattr(packs, "kill_stats", lambda build: dict(MAP_CLEAR))
    fed = assumptions.roll_rate(fake_build(MAPPING), [], feeds=True)
    metres = 7.4 / 5.0
    covered = (1 / models.DODGE_EVERY) * (2.0 / 5.0) * models.DODGE_ROLL_METRES
    want = 1 / models.DODGE_EVERY + (metres - covered) / models.DODGE_ROLL_METRES
    assert fed["rolls"] == pytest.approx(want) and fed["share"] / fed["every"] == pytest.approx(want)
    assert "walked between packs" in fed["how"]
    # (a reader rolls COST, not feed: no walk; a boss request: no walk)
    assert assumptions.roll_rate(fake_build(MAPPING), [])["rolls"] == pytest.approx(0.2)
    assert assumptions.map_walk(fake_build({"_boss": bosses.DEFAULT})) is None


def test_the_clear_walks_at_the_base_run_speed_and_a_nil_use_share_reads_one():
    from builder.search import usage

    base = {**MAPPING, "CombinedDPS": 20_000.0, "Speed": 2.0, "AreaOfEffectRadius": 20.0,
            "EffectiveMovementSpeedMod": 1.3}
    cycle = packs.clear_cycle(base)
    assert cycle["walk"] == pytest.approx(cycle["travel"] * usage.BASE_RUN * 1.3)
    assert packs.use_share({**base, packs.USE_SHARE: None}) == 1.0  # (the bridge leaves it nil with no cut)
    from builder.search import objective
    assert packs.USE_SHARE in objective.CLEAR_FIELDS  # (build.stats carry it: with_map_packs' clear reads it too)


# --- AUDIT92 A67-258 (the HOLD, an OVERCOUNT): a map monster's Heavy Stun ends at its death
STUN = {"HeavyStunBuildupAvg": 2.0, "Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "PhysicalHitAverage": 100.0}


def test_a67_258_a_heavy_stun_just_before_death_counts_only_the_time_left():
    from builder.search import fight_ramp

    long_life = models.heavy_stun_reading({**STUN, **MAPPING, packs.ALIVE_KEY: 1000.0})[2]
    first, d = long_life["first"], long_life["d"]
    assert 0 < first < 1000 and d > 0
    alive = first + 0.01  # (it dies 0.01 s into its first stun)
    seen = {**STUN, **MAPPING, packs.ALIVE_KEY: alive}
    rate, _, life = models.heavy_stun_reading(seen)
    assert rate > 0 and life["n"] == 1.0
    share, how = models.heavy_stunned_share(seen)
    assert share == pytest.approx(0.01 / alive) and "cut at the monster's death" in how
    assert share < min(1.0, d * rate) / 100  # (the old d x rate reading, the overcount: 6.4% here against 0.03%)
    assert fight_ramp.cycle_box_share("conditionEnemyHeavyStunned", seen, 0.0, 60.0) == pytest.approx(share)
    both, both_how = models.stunned_or_primed_share(seen)
    assert share <= both <= 1.0 and "cut at its death" in both_how
    # (a long-lived monster: its stuns' whole length, as before the cut, d x n / alive)
    held = models.map_stun_held(long_life)
    assert held == pytest.approx(min(long_life["n"] * d, 1000.0 - first) / 1000.0)
    # (a boss request: no per-monster life, the old d x rate reading unchanged)
    assert models.heavy_stun_reading(dict(STUN))[2] is None and models.map_stun_held(None) is None


def test_a67_258_ruptures_window_is_cut_at_the_monsters_death():
    long_life = models.heavy_stun_reading({**STUN, **MAPPING, packs.ALIVE_KEY: 1000.0})[2]
    alive = long_life["first"] + 0.01
    rows = models.aggravate_cycles({models.RUPTURE}, {**STUN, **MAPPING, packs.ALIVE_KEY: alive})
    name, period, window, *_ = rows[0]
    assert name == models.RUPTURE and window == pytest.approx(0.01, abs=1e-6)


def test_a67_259_the_mapping_score_reads_the_caps_share_of_uses():
    """AUDIT92 A67-259: objective.clear_estimate (the mapping score's own reader) cuts PoB's Speed by LedgerUseShare,
    once (packs.clear_cycle reads it through clear_estimate, no second cut)."""
    from builder.search import objective

    base = {"CombinedDPS": 20_000.0, "Speed": 2.0, "AreaOfEffectRadius": 20.0, "EffectiveMovementSpeedMod": 1.0}
    free = objective.clear_estimate(base, 20_000.0)
    capped = objective.clear_estimate({**base, objective.USE_SHARE: 0.5}, 20_000.0)
    assert capped["uses_per_second"] == pytest.approx(1.0) and free["uses_per_second"] == pytest.approx(2.0)
    assert capped["score"] < free["score"]
    assert objective.use_share({objective.USE_SHARE: 0.5}, "Minion.") == 1.0  # (a minion main isn't capped)
    cycle = packs.clear_cycle({**MAPPING, **base, objective.USE_SHARE: 0.5})
    assert cycle["fight"] == pytest.approx(cycle["size"] / cycle["targets"] * (cycle["life"] / 20_000.0 + 1 / 1.0))


def test_a67_261_the_map_rares_credit_reaches_the_clear_damage():
    from builder.search import objective

    fake = SimpleNamespace(full=False, whole_scales={packs.RARE_CREDIT_KEY: 1.2, "some boss scale": 3.0},
                           main_entry_scale=lambda: 1.0)
    fake.map_rares = lambda: objective.Objective.map_rares(fake)
    stats = {"CombinedDPS": 10_000.0}
    assert objective.Objective.clear_damage(fake, stats) == pytest.approx(12_000.0)  # (the Rares' entry only)
    fake.whole_scales = {}
    assert objective.Objective.clear_damage(fake, stats) == pytest.approx(10_000.0)


def test_a67_260_rolls_on_the_walk_between_packs_are_free(monkeypatch):
    """The manager's A67-260 ruling: a roll on purpose costs its time, except one that doubles as the walk between packs
    (map_walk's travel share) or dodges a hit the fight needs dodged (fight_rolls)."""
    monkeypatch.setattr(packs, "kill_stats", lambda build: dict(MAP_CLEAR))
    build = fake_build(MAPPING, gems=["Cast on Dodge"])
    mods, notes = assumptions.roll_pace_charge(build, SimpleNamespace(name="Spark"))
    fight = 0.2  # (one a pack: 1.2 kills/s over 6 a pack)
    want = (1 / models.DODGE_EVERY - fight) * (1 - 2.0 / 5.0) * models.DODGE_ROLL_SECONDS
    assert -mods[0]["scale"] / 100 == pytest.approx(want, abs=1e-3) and "the walk itself: free" in notes[0]["basis"]
    # (Corpsewade / Volcanic Steps are rows only: their reader offers no pace)
    row = fake_build(MAPPING)
    assumptions.roll_rate(row, [], feeds=True, offer=False)
    assert not getattr(row, assumptions.ROLL_PACE_OFFERED, False)


def test_each_roll_pace_is_read_at_its_own_fixed_point_not_the_last_tried(monkeypatch):
    """(R10 MAP4 pass 16, probes POE2T24527 / 24528) A settle runs one models pass read under the last pass's mods, so a
    pace read after one settle still carries the pace tried before it. choose_roll_pace settles each until it holds."""
    from builder.search import inner

    target = {None: 12.0, 1.5: 11.0, 1.0: 9.0,  # (each pace's own fixed-point score)
              assumptions.ROLL_PACE_NONE: 10.0}  # (MECHR43: not rolling on purpose is tried too)
    objective = SimpleNamespace(dps=lambda stats: build.score)
    build = SimpleNamespace(objective=objective, score=13.4, stats={})
    setattr(build, assumptions.ROLL_PACE_OFFERED, True)
    search = inner.Search.__new__(inner.Search)
    search.build, search.play_notes = build, {}

    def lagging_settle():  # (half way from the last reading to the pace's own each pass)
        want = target[getattr(objective, assumptions.ROLL_PACE, None)]
        build.score = want if abs(build.score - want) < 1e-6 else (build.score + want) / 2
        return True

    monkeypatch.setattr(search, "settle", lagging_settle, raising=False)
    monkeypatch.setattr(assumptions, "roll_paces", lambda b: (1.5, 1.0))
    monkeypatch.setattr(inner, "ROLL_PACE_SETTLES", 30)
    search.choose_roll_pace()
    assert getattr(objective, assumptions.ROLL_PACE) is None
    assert build.score == pytest.approx(12.0)  # (the kept default at its own reading, not 1.0 s's carried over)
    note = search.play_notes[assumptions.ROLL_PACE]["basis"]
    assert "every 1.5 s: 11 DPS" in note and "every 1 s: 9 DPS" in note
    assert "no rolls on purpose (only the fight's own): 10 DPS" in note
