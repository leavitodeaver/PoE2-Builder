"""(MISSING6, U157) Intimidate: an Empowered attack sends a Shockwave from each of the first enemies it hits: in a map pack, by the
pack's own Power, and beside a boss's adds."""

from types import SimpleNamespace

import pytest

from builder.preview import intimidate
from builder.request.schema import Objective as Goal
from builder.search import bosses, live_stats, missing6, models, objective, packs

MAIN = SimpleNamespace(name="Boneshatter", group=1)


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setattr(missing6.rules10, "on", lambda value=None: True)
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: build.objective.goal == Goal.MAPPING)


class _Build:
    def __init__(self, goal=Goal.BOSS, damage=100_000.0, radius=20.0, speed=2.0):
        self.objective = SimpleNamespace(goal=goal)
        self.ctx = SimpleNamespace(gems={"Boneshatter": {"skillTypes": ["Attack", "Melee"]}, "Fireball": {"skillTypes": ["Spell"]}})
        self.stats, self.boss_stats = {"TotalDPS": damage, "CombinedDPS": damage}, {}
        self.seen = {"TotalDPS": damage, "CombinedDPS": damage, "Speed": speed, "AreaOfEffectRadius": radius,
                     "EffectiveMovementSpeedMod": 1.0}

    def call(self, what, **kw):
        return {"groups": {"groups": [{"index": 1, "gems": [{"name": "Boneshatter"}]},
                                      {"index": 2, "gems": [{"name": "Intimidate", "level": 20}]}]},
                "useRates": {"rates": [{"name": "Intimidate", "cooldown": 8.0, "speed": 1.25}]},
                "activeSkills": {"skills": [{"name": "Intimidate", "gemLevel": 20}]}, "stats": dict(self.seen)}[what]


HIT = {"AverageHit": 50_000.0, "Speed": 2.0, "HitChance": 100.0, "LedgerBaseMultiplier": 1.45, "_boss_power": (20, "")}


def test_the_power_cap_is_no_longer_the_most_shockwaves():
    assert intimidate.power_cap(20) == 50 and [intimidate.empowered(p, 20) for p in (9, 14, 20, 50, 200)] == [0, 1, 2, 5, 5]
    assert intimidate.most_waves(1) == 5
    assert intimidate.most_waves(20) == (7 if live_stats.since_1_0_1() else 5)


def test_a_lone_boss_still_takes_one_an_attack(monkeypatch):
    monkeypatch.setattr(bosses, "adds_near", lambda name, metres: (0.0, 0.0, "no adds"))
    build = _Build()
    _, notes, added = intimidate.intimidate_model(build, MAIN, HIT)
    pct = intimidate.shockwave_pct(20)[0]
    assert build.shockwave_parts["wave"] == pytest.approx(50_000 * pct / 145)
    assert added == pytest.approx(2 * build.shockwave_parts["uses"] * 50_000 * pct / 145)
    assert "1.000 on the boss" in notes[0]["basis"]


def test_adds_in_the_swing_send_the_boss_more(monkeypatch):
    seen = []
    monkeypatch.setattr(bosses, "adds_near", lambda name, metres: seen.append(metres) or (0.5, 1.0, "half a second"))
    monkeypatch.setattr(bosses, "add_life", lambda name: (400_000.0, "", []))
    build = _Build()
    # 0.5 a second, each living 4 s under 100,000 DPS: two stand, one of them in the swing
    assert missing6.waves_on_a_boss(build, HIT, 5)[0] == pytest.approx(2.0)
    assert seen[0] == pytest.approx(missing6.wave_metres() + bosses.hit_radius({"_boss": bosses.DEFAULT})[0])
    assert missing6.waves_on_a_boss(build, HIT, 1)[0] == 1.0  # (the most an attack sends)
    monkeypatch.setattr(bosses, "adds_near", lambda name, metres: (50.0, 1.0, "a crowd"))
    assert missing6.waves_on_a_boss(build, HIT, 5)[0] == 5.0


def test_a_map_requests_warcry_is_one_a_pack_and_its_shockwaves_are_the_packs_row(monkeypatch):
    monkeypatch.setattr(packs, "kill_stats", lambda build: {"_map_fight": 14.0, "_map_travel": 2.0})
    build = _Build(Goal.MAPPING)
    mods, notes, added = intimidate.intimidate_model(build, MAIN, HIT)
    assert added == 0 and notes[0]["value"] == "in the map pack's row"
    assert mods[0]["value"] == pytest.approx(-100 / 16 * 0.8) and mods[0][models.PLAYER_TIME_KEY]
    more, rows = missing6.waves_on_packs(build, MAIN)
    assert more > 0 and rows[0]["entry"] == missing6.WAVE_ENTRY and "14 Power: 1 Empowered attack)" in rows[0]["basis"]


def test_a_stale_reading_never_lingers():
    build = _Build(Goal.MAPPING)
    build.shockwave_parts = {"wave": 1e9}
    intimidate.intimidate_model(build, SimpleNamespace(name="Fireball"), HIT)
    assert build.shockwave_parts is None and missing6.waves_on_packs(build, MAIN) == (0.0, [])


# --- the pack, use by use -------------------------------------------------------------------------------------------------------------

def test_the_pack_without_shockwaves_takes_its_whole_time():
    assert missing6.wave_packs(100_000, 3, 2, 1, 8, 5, 0.0, 1.4) == 1.0
    assert missing6.wave_packs(100_000, 3, 2, 0, 8, 5, 50_000, 1.4) == 1.0


def test_more_reach_more_shockwaves_more_attacks_and_a_wider_area_are_faster():
    def share(**kw):
        return missing6.wave_packs(**{"damage": 100_000, "targets": 3, "uses": 2, "attacks": 1, "gap": 8, "most": 7, "wave": 50_000,
                                      "metres": 1.4, **kw})
    one = share(most=1)
    assert share() < one < 1
    assert share(attacks=3) < share() and share(metres=2.5) < share() and share(wave=100_000) < share()
    assert share() <= share(once=True) < 1  # (each monster only one of an attack's Shockwaves: the lower reading)


def test_a_shockwave_of_a_whole_life_ends_a_huddled_pack_at_once():
    life = objective.MONSTER_LIFE / (sum(missing6.PACK_LIVES) / len(missing6.PACK_LIVES))
    near = missing6._layouts(objective.PACK_RADIUS / 10)[0]
    # every monster within reach of the one hit, a Shockwave above the Rare's Life: one use
    assert missing6._wave_fight(near, life, 1000.0, 1, 2.0, 1, 8.0, 5, 6 * life, 100.0, False) == 0.5
    # and with no other in reach only the one that was hit takes it, whom the attack kills by itself
    alone = missing6._wave_fight(near, life, 2 * life, 1, 2.0, 1, 1e9, 5, 6 * life, 0.0, False)
    assert alone == missing6._wave_fight(near, life, 2 * life, 1, 2.0, 0, 1e9, 5, 0.0, 0.0, False)


def test_the_credit_makes_the_clear_scores_fight_as_short():
    build = _Build(Goal.BALANCED, damage=40_000.0)
    build.shockwave_parts = {"wave": 60_000.0, "uses": 0.125, "most": 7, "level": 20, "on_boss": 0.0}
    chains, rows = missing6.waves_on_packs(build, MAIN)
    said = float(rows[0]["value"].split(" ")[3])
    got = objective.clear_estimate({**build.seen, "LedgerCondChains": chains}, 40_000 + rows[0].get(objective.CLEAR_ADDED_NOTE, 0))
    fight = objective.PACK_SIZE / got["targets"] * (objective.MONSTER_LIFE / got["damage"] + 1 / got["uses_per_second"])
    assert fight == pytest.approx(said, abs=0.01)
    # a balanced request's boss Shockwaves count already as damage a target: only what is over them is added
    build.shockwave_parts["on_boss"] = 3_000.0
    assert missing6.waves_on_packs(build, MAIN)[0] < chains


def test_not_on_a_boss_request_nor_when_left_out():
    build = _Build(Goal.BOSS)
    build.shockwave_parts = {"wave": 60_000.0, "uses": 0.125, "most": 7, "level": 20, "on_boss": 0.0}
    assert missing6.waves_on_packs(build, MAIN) == (0.0, [])
    build.objective.goal = Goal.MAPPING
    assert missing6.waves_on_packs(build, MAIN, forbidden={missing6.WAVE_ENTRY}) == (0.0, [])
    assert missing6.waves_on_packs(build, MAIN)[0] > 0
