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
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats: every)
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
    monkeypatch.setattr(bosses, "benefit_skill_time", lambda stats: pytest.fail("a map reads no pinnacle pace"))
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
    extra = 1.0 - 1 / models.DODGE_EVERY  # (the rolls past the default's 0.5 a second)
    busy = extra * models.DODGE_ROLL_SECONDS
    assert mods[0]["scale"] == pytest.approx(-100 * busy, abs=1e-3)
    assert notes[0]["label"].startswith("Time spent dodge rolling")  # (Search.rolling_share reads it)
    # (the default pace charges nothing: THE USER's own default, as before)
    assert assumptions.roll_pace_charge(fake_build({"_boss": bosses.DEFAULT}, gems=["Cast on Dodge"]), main) == ([], [])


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
    busy = (1 / models.DODGE_ROLL_SECONDS - 1 / models.DODGE_EVERY) * models.DODGE_ROLL_SECONDS
    assert -mods[0]["scale"] / 100 == pytest.approx(busy, abs=1e-3) and busy + models.DODGE_ROLL_SECONDS / 2 <= 1 + 1e-9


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
