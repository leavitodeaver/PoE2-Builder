"""MECHB76: a support's buff seconds kept off every skill's duration (AUDIT42 A42-39: PoB put Ice Bite I / II's and
Innervate's buff duration on every skill's base Duration); Guided Meteoric Shrine's meteors x the chance the boss is still
inside the circle when they land (A42-40)."""
import pytest

from builder.request.schema import BuildRequest
from builder.search import bosses, models
from builder.search.context import Context, make_payload


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    engine = PobEngine()
    yield engine
    engine.close()
    if enabled:
        faulthandler.enable()


def _bow_build(engine):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    return search.build


def test_a_supports_buff_seconds_stay_off_another_skills_duration(engine):
    """Ice Bite II's 6 s buff (while you've Frozen an enemy recently) used to land on EVERY skill's base Duration in PoB;
    now a skill it doesn't support keeps its own duration, and the supported skill reads the buff's seconds only as
    buffDuration."""
    build = _bow_build(engine)
    # (Ice Shot, no duration of its own; Bow Shot is the bow's item-granted skill and its setGroup answer's index
    # isn't where a second new group lands: both groups found by name)
    build.set_group(gems=[{"name": "Ice Shot", "support": False, "level": 20, "quality": 0, "enabled": True},
                          {"name": "Ice Bite II", "support": True, "level": 1, "quality": 0, "enabled": True}])
    build.set_group(gems=[{"name": "Voltaic Mark", "support": False, "level": 20, "quality": 0, "enabled": True}])
    groups = build.groups()
    bite = next(g["index"] for g in groups if any(s["name"] == "Ice Shot" for s in g["skills"])
                and any(x["name"] == "Ice Bite II" for x in g["gems"]))
    mark = next(g["index"] for g in groups if any(s["name"] == "Voltaic Mark" for s in g["skills"]))
    assert bite != mark

    def rows(frozen):
        build.call("setConfig", vars={"conditionFrozenEnemyRecently": frozen}, fields=[])
        got = {r["index"]: r for r in build.call("useRates", indices=[bite, mark])["rates"]}
        return got[bite], got[mark]

    bite_off, mark_off = rows(False)
    bite_on, mark_on = rows(True)
    assert mark_off.get("duration") and mark_on.get("duration") == pytest.approx(mark_off["duration"]), (mark_off, mark_on)
    assert mark_on.get("buffDuration") is None, mark_on
    assert bite_on.get("duration") is None and bite_on.get("buffDurationFrom") == "Ice Bite II", bite_on
    assert bite_on["buffDuration"] == pytest.approx(6.0 * (bite_on.get("durationMod") or 1.0), rel=1e-3), bite_on
    assert bite_off.get("buffDuration") is None, bite_off


def test_no_support_mod_puts_a_global_buff_on_duration_after_the_bridge_loads(engine):
    """installSupportBuffDurations leaves no support statMap mod Duration / PrimaryDuration BASE with a GlobalEffect Buff
    tag (found by meaning), and renames the three PoB 0.23 has."""
    (text,) = engine.lua.run(r'''
local left, moved = 0, { }
for id, skill in pairs(data.skills) do
  if skill.support then
    for _, set in pairs(skill.statSets or { }) do
      for _, entry in pairs(set.statMap or { }) do
        for _, m in ipairs(type(entry) == "table" and entry or { }) do
          if type(m) == "table" and m.type == "BASE" then
            local global = false
            for _, tag in ipairs(m) do
              if type(tag) == "table" and tag.type == "GlobalEffect" then global = true end
            end
            if global and (m.name == "Duration" or m.name == "PrimaryDuration") then left = left + 1 end
            if m.name == "SupportBuffDuration" then moved[id] = true end
          end
        end
      end
    end
  end
end
local ids = { }
for id in pairs(moved) do ids[#ids + 1] = id end
table.sort(ids)
return left .. ":" .. table.concat(ids, ",")
''', "mechb76_scan")
    left, ids = (text.decode() if isinstance(text, bytes) else text).split(":")
    assert left == "0"
    assert {"SupportIceBitePlayer", "SupportIceBitePlayerTwo"} <= set(ids.split(",")), ids
    assert any("Innervate" in i for i in ids.split(",")), ids


def test_guided_meteors_land_with_the_chance_the_boss_is_still_inside():
    """A42-40: the meteor's DPS x bosses.still_there(1.5 m, 3 s); None keeps every meteor."""
    texts = ["Grants effect of Guided Meteoric Shrine"]
    full = models.added_total(models.guided_meteor_model(texts, 90, 30.0)[0])
    stats = {"_boss": bosses.DEFAULT}
    p, how = bosses.still_there(stats, models.METEOR_RADIUS, models.METEOR_DELAY)
    fixed = bosses.still_there(stats, models.METEOR_RADIUS, models.METEOR_DELAY, moves="fixed")[0]
    mods, notes = models.guided_meteor_model(texts, 90, 30.0, (p, fixed, how))
    assert 0 < p <= 1
    assert models.added_total(mods) == pytest.approx(full * p, rel=1e-4)
    assert f"x{p:.3f}" in notes[0]["basis"] and "fixed-length" in notes[0]["basis"]
    assert models.added_total(models.guided_meteor_model(texts, 90, 30.0, (0.0, 0.0, "gone"))[0]) == 0


def test_ball_lightning_lives_two_seconds_so_a_far_boss_gets_part_of_the_chord():
    """R72-3 (MECHB76): a ball lives 2.0 s (LOW); fired at a boss d m away it is in reach from max(0, d - reach) to
    min(speed x life, d + reach). At the default 5 m the 8 m flight clears the far edge (no cut); at 8 m it is cut; rows
    1.5 / 3.0 s and uncapped in the note."""
    reach, speed = 1.8 + 0.3, 4.0
    assert models.ball_reach_seconds(reach, speed, None, None) == pytest.approx(2 * reach / speed)
    assert models.ball_reach_seconds(reach, speed, 5.0, 2.0) == pytest.approx(2 * reach / speed)
    assert models.ball_reach_seconds(reach, speed, 7.0, 2.0) == pytest.approx((8.0 - 4.9) / 4.0)
    assert models.ball_reach_seconds(reach, speed, 12.0, 2.0) == 0.0
    assert models.ball_reach_seconds(reach, speed, 1.0, 2.0) == pytest.approx((1.0 + reach) / speed)  # (starts inside)
    ball = models.Skill(models.BALL_LIGHTNING, group=2, spell=True)
    stats = {"Speed": 1.5, "AreaOfEffectRadius": 18, "ProjectileSpeedMod": 1.0}
    near = models.ball_lightning_model(ball, stats, 0.3, "the boss's 0.3 m", 5.0)
    free = models.ball_lightning_model(ball, stats, 0.3, "the boss's 0.3 m")
    far = models.ball_lightning_model(ball, stats, 0.3, "the boss's 0.3 m", 7.0)
    assert near[0][0]["value"] == free[0][0]["value"]
    assert far[0][0]["value"] == pytest.approx(0.2 / (1.5 * 3.1 / 4.0), abs=1e-4)  # (fewer balls on it: a longer hit time)
    basis = far[1][0]["basis"]
    assert "R72-3" in basis and "1.5 s x" in basis and "3 s x" in basis and "uncapped x" in basis
    faster = models.ball_lightning_model(ball, {**stats, "ProjectileSpeedMod": 1.5}, 0.3, "r", 7.0)  # (12 m flight)
    assert faster[0][0]["value"] == pytest.approx(0.2 / (1.5 * 2 * reach / 6.0), abs=1e-4)


def test_guided_meteors_wait_two_and_a_half_seconds():
    """R72-2 (MECHB76): the meteor lands 2.5 s after its 1.5 m circle shows (rows 2.0 / 3.0 s)."""
    assert models.METEOR_DELAY == 2.5 and models.METEOR_DELAY_ROWS == (2.0, 3.0) and models.METEOR_RADIUS == 1.5
    stats = {"_boss": bosses.DEFAULT}
    rows = [bosses.still_there(stats, models.METEOR_RADIUS, t)[0] for t in (2.0, 2.5, 3.0)]
    assert rows[0] > rows[1] > rows[2]


def test_finality_cuts_the_combo_skills_own_uses_without_recursing(monkeypatch):
    """MECHB76 (MECHC72's note): "Skills cannot gain Combo while you have Finality", so combo_rate's uses and share fall
    to (1 - F), F from assumptions.finality_share_of, read once per Usage; finality=False gives the raw rates, which
    combo_spends reads (finality_share_of's F = t E0 / (1 + t E0) needs E0 without Finality: the same F everywhere)."""
    from builder.search import assumptions as assumptions_mod
    from builder.search import usage as usage_mod

    seen = []

    def fake_share(build, lines=None):
        seen.append(build)
        return 0.25, "Finality up 25%"

    class Build:
        def call(self, method, **kwargs):
            assert method == "useRates"
            return {"rates": [{"index": 0, "speed": 1.0, "name": "Spender"}, {"index": 1, "speed": 3.0, "name": "B"}]}

    monkeypatch.setattr(assumptions_mod, "finality_share_of", fake_share)
    monkeypatch.setattr(usage_mod.Usage, "combo_builders", lambda self, name: [(1, "B")])
    monkeypatch.setattr(usage_mod.Usage, "combo_groups", lambda self, name: [{"index": 0}])
    monkeypatch.setattr(usage_mod.Usage, "has_passive", lambda self, name: False)
    monkeypatch.setattr(usage_mod.Usage, "combo_chance", lambda self: 0.0)
    monkeypatch.setattr(usage_mod.Usage, "group_combo_chance", lambda self, index: 0.0)
    monkeypatch.setattr(usage_mod.Usage, "combo_slower", lambda self: 1.0)
    monkeypatch.setattr(usage_mod, "combo_decayed", lambda *a: False)
    raw_uses, raw_share = usage_mod.combo_rotation(3, 3.0, 1.0, 1.0)
    u = usage_mod.Usage(Build(), None)
    uses, share, builder = u.combo_rate("Spender", 3)
    assert builder == "B" and uses == pytest.approx(raw_uses * 0.75) and share == pytest.approx(raw_share * 0.75)
    assert u.combo_rate("Spender", 3)[0] == pytest.approx(raw_uses * 0.75) and len(seen) == 1  # (read once)
    assert usage_mod.Usage(Build(), None).combo_rate("Spender", 3, finality=False)[0] == pytest.approx(raw_uses)
    monkeypatch.setattr(assumptions_mod, "finality_share_of", lambda build, lines=None: (0.0, ""))
    assert usage_mod.Usage(Build(), None).combo_rate("Spender", 3)[0] == pytest.approx(raw_uses)  # (no Finality line)
