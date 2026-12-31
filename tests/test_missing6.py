"""(MISSING6) The open rows of MISSING_LIST.md that pay when something else dies or stands beside the target
(builder/search/missing6.py). Each number read from the game's files is checked on both exports, 27491293 (1.0.0) and 27643583
(1.0.1). No PoB."""
import inspect
import math
from types import SimpleNamespace

import pytest

from builder import ROOT, rules10
from builder.search import live_stats, missing4, missing6 as m6, models, objective, packs

BOTH = pytest.mark.parametrize("game", ["27491293", "27643583"])
WEAK = 40_000.0  # (objective.MONSTER_LIFE / the pack's mean of 1.75)


@pytest.fixture(autouse=True)
def on_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


@pytest.fixture
def export(monkeypatch):
    """Reads one export's own tables (skips where this copy lacks it)."""
    def use(game):
        folder = next((q for q in sorted((ROOT / "data").glob(f"*{game}"))
                       if (q / "tables" / "GrantedEffectStatSets.json").is_file()), None)
        if folder is None:
            pytest.skip(f"no export of game {game} here")
        monkeypatch.setattr(live_stats, "_folder", lambda: str(folder))
    return use


class FakeBuild:
    """Answers the bridge calls these models make."""
    def __init__(self, **kw):
        self.answers, self._groups = kw.pop("answers", {}), kw.pop("groups", [])
        self.stats, self.boss_stats = {}, {}
        self.__dict__.update(kw)

    def call(self, name, **_kw):
        return self.answers[name]

    def groups(self):
        return self._groups


# --- U85: what a death does to the monsters beside it -------------------------------------------------------------------
@BOTH
def test_the_typed_numbers_are_the_exports(export, game):
    export(game)

    def read(stat_set, stat, level=None):
        return live_stats.value(stat_set, stat, -1.0, level)

    assert read(m6.CONTAGION_SET, "contagion_spread_magnitude_+%_final") == m6.SPREAD_EACH
    assert read(m6.CONTAGION_SET, "contagion_maximum_spread_magnitude_+%_final") == m6.SPREAD_MOST
    assert read(m6.CONTAGION_SET, "base_skill_effect_duration") == 1000 * m6.SPREAD_SECONDS
    assert read(m6.CONTAGION_SET, "active_skill_base_area_of_effect_radius") == pytest.approx(10 * m6.SPREAD_RADIUS)
    assert read(m6.CONTAGION_SET, "skill_spreads_each_poison_X_times_across_available_targets_when_spreading_poisons",
                20) == (5.0 if game == "27643583" else -1.0)  # (1.0.0: line 981's one enemy, m6.SPREAD_POISONS)
    assert read(m6.BOIL_SET, "blood_boil_application_interval_ms", 20) == m6.BOIL_EVERY
    assert read(m6.BOIL_SET, "blood_boil_%_health_as_corrupted_blood") == m6.BOIL_LIFE
    assert read(m6.BOIL_SET, "active_skill_base_area_of_effect_radius") == m6.BOIL_RADIUS
    assert read(m6.BOIL_SET, "blood_boil_explosion_area_+%_final_per_boil") == m6.BOIL_AREA
    assert read(m6.BOIL_SET, "blood_boil_phys_damage_per_minute_%_corrupted_blood", 20) == m6.BOIL_SEEP


def contagion(dps, radius=1.7, own=0.0, cast=1.0):
    return (dps, 5.0, radius, 1.0, 3.0, cast, own, 4.0, 0.0, 4.0, 5.0)


def test_a_pack_hit_one_monster_at_a_time_takes_the_scores_own_time():
    """One target a use: each monster its Life / damage + one use, the clear score's fight to the second."""
    for damage in (20e3, 100e3):
        assert m6.pack_seconds(WEAK, 4.0, damage, 1.0, 2.0) == pytest.approx(8 * (70_000 / damage + 0.5), rel=1e-3)


def test_a_spread_shortens_the_pack_and_a_spread_not_worth_its_cast_changes_nothing():
    lone = m6.pack_seconds(WEAK, 4.0, 0.0, 1.0, 1.0, contagion(50e3, radius=0.0))
    near = m6.pack_seconds(WEAK, 4.0, 0.0, 1.0, 1.0, contagion(50e3))
    wide = m6.pack_seconds(WEAK, 4.0, 0.0, 1.0, 1.0, contagion(50e3, radius=9.0))
    assert wide < near < lone
    # the whole pack in reach: cast 1 s, the first dies at x1 (0.8 s), the Normals at x2 (0.4 s), the Magics at x3
    # (0.27 s), the Rare at x4 (0.6 s)
    assert wide == pytest.approx(1 + 0.8 + 0.4 + 40 / 150 + 120 / 200, rel=0.1)
    plain = m6.pack_seconds(WEAK, 4.0, 100e3, 2.5, 2.0)
    assert m6.pack_seconds(WEAK, 4.0, 100e3, 2.5, 2.0, contagion(1.0)) == pytest.approx(plain)


def test_your_own_chaos_debuff_travels_with_it():
    alone = m6.pack_seconds(WEAK, 4.0, 50e3, 1.0, 2.0, contagion(5e3, radius=3.0))
    drain = m6.pack_seconds(WEAK, 4.0, 50e3, 1.0, 2.0, contagion(5e3, radius=3.0, own=40e3))
    assert drain < alone < m6.pack_seconds(WEAK, 4.0, 50e3, 1.0, 2.0)


def test_boils_raise_damage_and_burst():
    plain = m6.pack_seconds(WEAK, 4.0, 20e3, 1.0, 2.0)
    more = m6.pack_seconds(WEAK, 4.0, 20e3, 1.0, 2.0, (), (1.525, 0.15, 0.0, 1.5, 0.2, 0.0))
    burst = m6.pack_seconds(WEAK, 4.0, 20e3, 1.0, 2.0, (), (1.525, 0.15, 0.02, 1.5, 0.2, 0.0033))
    assert plain / 1.15 < more < plain * 0.95  # 15% more on what carries one, none before the first boil
    assert burst < more


def test_the_credit_gives_the_score_back_the_played_seconds():
    size, life = objective.PACK_SIZE, objective.MONSTER_LIFE
    chains, more, got = m6.pack_credit(3.0, 100e3, 2.15, 1.0, True, 2.26)
    assert chains > 0 and more == pytest.approx(0, abs=1)
    assert size / got * (life / 100e3 + 1) == pytest.approx(3.0)
    base = {"AreaOfEffectRadius": 40 * math.sqrt(1.26 / 7), "ProjectileCount": 1, "Speed": 1.0}
    assert objective.clear_estimate(base, 1.0)["targets"] == pytest.approx(2.15, abs=0.02)
    assert objective.clear_estimate({**base, "LedgerCondChains": chains}, 1.0)["targets"] == pytest.approx(got, abs=0.03)
    _, more, got = m6.pack_credit(5.0, 100e3, 2.15, 1.0, False)
    assert got == 2.15 and size / got * (life / (100e3 + more) + 1) == pytest.approx(5.0)
    assert m6.pack_credit(99.0, 100e3, 2.15, 1.0, True, 1.0) == (0.0, 0.0, 2.15)  # never worse


def mapping(monkeypatch, stats, **kw):
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: True)
    return FakeBuild(answers={"stats": stats, "setRates": {"sets": kw.pop("sets")}, "useRates": {"rates": [{}]}}, **kw)


PLAGUE_GROUP = {"index": 1, "enabled": True, "skills": [{"name": "Contagion"}], "gems": [{"name": "Contagion", "level": 20}]}
SPEAR = SimpleNamespace(name="Spear Throw", group=1)


def test_contagion_as_the_main_skill_on_a_map(monkeypatch):
    sets = [{"TotalDot": 50e3, "Duration": 5.0, "Speed": 1.0, "AreaOfEffectRadius": 30.0}]
    build = mapping(monkeypatch, {"CombinedDPS": 50e3, "Speed": 1.0, "TotalDPS": 50e3}, sets=sets, groups=[PLAGUE_GROUP])
    main = SimpleNamespace(name="Contagion", group=1)
    extra, notes = m6.on_packs(build, main, [], {"Contagion"})
    assert extra > 0 and len(notes) == 1 and "Without the spread" in notes[0]["play"]
    assert m6.on_packs(build, main, [], {"Contagion"}, forbidden={m6.CONTAGION_ENTRY}) == (0.0, [])
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: False)
    assert m6.on_packs(build, main, [], {"Contagion"}) == (0.0, [])


def test_blood_boils_line_counts_on_a_map(monkeypatch):
    build = mapping(monkeypatch, {"CombinedDPS": 50e3, "Speed": 2.0, "TotalDPS": 50e3}, sets=[])
    line = "15% more Damage against Enemies affected by Blood Boils"
    extra, notes = m6.on_packs(build, SPEAR, [line], {"Blood Boil"})
    assert extra == 0 and 0.10 * 50e3 < notes[0][objective.CLEAR_ADDED_NOTE] < 0.35 * 50e3
    _, bare = m6.on_packs(build, SPEAR, [], {"Blood Boil"})
    assert bare[0][objective.CLEAR_ADDED_NOTE] < notes[0][objective.CLEAR_ADDED_NOTE]


def test_an_add_dying_beside_the_boss(monkeypatch):
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: False)
    sets = [{"TotalDot": 10e3, "Duration": 5.0, "Speed": 1.0, "AreaOfEffectRadius": 17.0}]
    build = FakeBuild(answers={"setRates": {"sets": sets}, "useRates": {"rates": [{}]}}, groups=[PLAGUE_GROUP])
    build.stats = {"CombinedDPS": 20e3, "TotalDPS": 20e3}
    seen = []

    def near(metres):
        seen.append(metres)
        return 0.05, 1.0, "both beside it"

    main = SimpleNamespace(name="Contagion", group=1)
    mods, _ = m6.beside_a_boss(build, main, {}, {"Contagion"}, near, 1.0, 40e3)
    assert seen == [pytest.approx(2.7)] and models.added_total(mods) == pytest.approx(10e3 * 0.05 * 5)
    side = SimpleNamespace(name="Spark", group=2)  # (another main pays the casts: 0.05 s a second of 20,000 DPS)
    assert models.added_total(m6.beside_a_boss(build, side, {}, {"Contagion"}, near, 1.0, 40e3)[0]) == pytest.approx(1500)
    mods, notes = m6.beside_a_boss(build, side, {}, {"Blood Boil"}, near, 1.0, 40e3)
    assert models.added_total(mods) == pytest.approx(0.05 * (2 / 1.525) * 0.02 * 40e3, rel=1e-3)
    assert "never gets a boil" in notes[0]["basis"]


def test_the_lone_boss_rows_leave_what_is_told_elsewhere():
    rows = models.death_spread_notes([], {"Contagion", "Bursting Plague"}, {"AddKillsPerSecond": 0.1}, frozenset(),
                                     {"Contagion"})
    assert [r["label"].split(":")[0] for r in rows] == ["Bursting Plague"]


def test_a_map_counts_fiery_death_once():
    from tests.test_search import context

    scored = objective.Objective(context(main_skill="Spark"), full=True)
    stats = {"FullDPS": 1000.0, "CombinedDPS": 600.0,
             "SkillDPS": [{"name": "Fiery Death", "dps": 400.0, "count": 1}, {"name": "Spark", "dps": 600.0, "count": 1}]}
    assert scored.clear_damage(stats) == pytest.approx(600)
    assert scored.clear_damage({**stats, objective.ADDED_FIELD: 150.0}) == pytest.approx(750)


def test_a_minion_skill_isnt_an_on_death_effect():
    """Werewolf Pack's text ends "Werewolves explode dealing Cold Damage on death": its wolves fight all the time."""
    from tests.test_search import context

    ctx = context(main_skill="Spark")
    ctx.gems = {**ctx.gems, "Werewolf Pack": {"description": "Werewolves explode dealing Cold Damage on death.",
                                              "skillTypes": ["CreatesMinion", "Companion"]}}
    names = objective.Objective(ctx, full=True).on_death
    assert "Werewolf Pack" not in names and "Fiery Death" in names


# --- O8: Mortar Cannon --------------------------------------------------------------------------------------------------
def grenade(name, cooldown):
    return models.Skill(name, group=1, attack=True, by_totem=True, cooldown=cooldown)


MORTAR = models.Skill("Mortar Cannon", group=1, totem_limit=1.0, cooldown=1.0)
ROW = {"totemPlacementTime": 0.5, "totemDuration": 12.0, "cooldownRecoveryMod": 1.0}
IDLE = {"speed": 0.2, "castRate": 0.5}  # (a grenade held back by its cooldown: 40% of the cannon's time)


@BOTH
def test_the_cannons_own_numbers_are_the_exports(export, game):
    export(game)
    assert live_stats.flag(m6.CANNON_SET, m6.CANNON_ADDS, False) is True
    assert live_stats.value("MetaMortarCannonPlayer", "base_totem_duration", 0) == 12000
    assert live_stats.value("MetaMortarCannonPlayer", "base_number_of_totems_allowed", 0) == 1


def test_a_cannon_stands_as_long_as_its_cooldown_allows():
    assert m6.cannon_up(6, 12) == 1 and m6.cannon_up(16, 12) == pytest.approx(0.75)
    # lost once in 10 s on average: it stands until then, and waits for what is left of its cooldown
    k = 0.1
    stands = (1 - math.exp(-1.2)) / k
    assert m6.cannon_up(16, 12, k) == pytest.approx(stands / 16)
    assert m6.cannon_up(6, 12, k) == pytest.approx(stands / (6 + (math.exp(-0.6) - math.exp(-1.2)) / k))
    assert m6.cannon_up(6, 12, 1e-7) == pytest.approx(1, abs=1e-5)


def test_one_grenade_adds_its_cooldown_and_loses_nothing():
    main = grenade("Explosive Grenade", 5.0)
    mods, notes = m6.cannon(main, [main, MORTAR], MORTAR, ROW, {main.name: IDLE}, 1, 0.0, 0.0)
    assert [(m["name"], m["type"], m["value"], m["skill"]) for m in mods] == [("CooldownRecovery", "BASE", 5.0, "Mortar Cannon")]
    assert notes[0]["value"] == "each 6.0 s: up 100% of the fight"


def test_long_cooldowns_leave_a_gap_and_one_cannon_shares_its_time():
    main, side = grenade("Cluster Grenade", 10.0), grenade("Explosive Grenade", 5.0)
    group = [main, side, MORTAR]
    mods, notes = m6.cannon(main, group, MORTAR, ROW, {main.name: IDLE, side.name: IDLE}, 1, 0.0, 0.0)
    assert mods[0]["value"] == 15.0
    assert {m["skill"]: m["value"] for m in mods[1:]} == {n: pytest.approx(100 * (12 / 16.5 - 1), abs=1e-3)
                                                          for n in (main.name, side.name)}
    busy = {"speed": 0.45, "castRate": 0.5}  # (each alone would take 90% of the cannon's time)
    assert m6.cannon_time([busy, busy]) == pytest.approx(1 / 1.8) and m6.cannon_time([IDLE, IDLE]) == 1
    more = m6.cannon(main, group, MORTAR, ROW, {main.name: busy, side.name: busy}, 1, 0.0, 0.0)
    assert more[0][1]["value"] == pytest.approx(100 * (12 / 16.5 / 1.8 - 1), abs=1e-3)
    assert "shared evenly" in more[1][0]["basis"]


def test_a_cannon_the_boss_leaves_waits_for_its_cooldown():
    main = grenade("Explosive Grenade", 5.0)
    still = m6.cannon(main, [main, MORTAR], MORTAR, ROW, {}, 1, 0.0, 0.0)[0]
    moving = m6.cannon(main, [main, MORTAR], MORTAR, ROW, {}, 1, 0.05, 0.02)
    assert len(still) == 1 and moving[0][1]["value"] == pytest.approx(100 * (m6.cannon_up(6.5, 12, 0.07) - 1), abs=1e-3)
    assert "walks off" in moving[1][0]["basis"] and "destroys it" in moving[1][0]["basis"]


def test_the_cannon_model_leaves_other_totems_and_forbidden_entries():
    main = grenade("Explosive Grenade", 5.0)
    other = models.Skill("Spell Totem", group=1, totem_limit=1.0)
    assert m6.cannon(main, [main, other], other, ROW, {}, 1, 0.0, 0.0) == ([], [])
    assert m6.cannon(main, [main, MORTAR], MORTAR, ROW, {}, 1, 0.0, 0.0, {m6.CANNON_ENTRY}) == ([], [])


def test_a_cannon_isnt_replaced_faster_than_its_cooldown():
    main = grenade("Cluster Grenade", 10.0)
    slow, how = models.totem_deaths([MORTAR], main, {"Mortar Cannon": {"totemDuration": 12.0, "cooldown": 16.0}})
    assert slow == pytest.approx(1 / 16) and "its cooldown" in how
    assert models.totem_deaths([MORTAR], main, {"Mortar Cannon": {"totemDuration": 12.0, "cooldown": 6.0}})[0] == \
        pytest.approx(1 / 12)


def test_the_build_step_reads_the_cannon_and_its_grenades(monkeypatch):
    from builder.search import assumptions, bosses

    monkeypatch.setattr(models, "TOTEM_BOSS_KILLS", False)
    raw = [{"name": n, "group": 1, "cooldown": c, "byTotem": t, "totemLimit": lim, "attack": t}
           for n, c, t, lim in (("Mortar Cannon", 1.0, False, 1), ("Cluster Grenade", 10.0, True, 0),
                                ("Explosive Grenade", 5.0, True, 0))]

    class Build:
        ctx = SimpleNamespace(request=SimpleNamespace(forbid_ledger_entries=[]))
        boss_held = None

        def groups(self):
            return [{"index": 1, "skills": [{"name": r["name"]} for r in raw]}]

        def call(self, name, indices=(), actives=None, **_kw):
            if name == "activeSkills":
                return {"skills": raw}
            if name == "stats":
                return {}
            rates = {1: {**ROW, "name": "Mortar Cannon", "cooldown": 1.0}, 2: IDLE, 3: IDLE}
            return {"rates": [{"index": 1, "active": a, **rates[a]} for a in (actives or [2])]}

    found = [models.Skill.of(r) for r in raw]
    mods, notes, _ = assumptions.totem_reach(Build(), found, found[1], {"_boss": bosses.DEFAULT}, [])
    ours = [m for m in mods if m["name"] == "CooldownRecovery" or m.get("skill") == "Explosive Grenade"]
    assert ours[0]["value"] == 15.0 and ours[1]["value"] < 100 * (12 / 16.5 - 1) + 1e-3
    assert any(n.get("entry") == m6.CANNON_ENTRY for n in notes)


# --- O9: a totem main places its totems pack by pack ---------------------------------------------------------------------
def test_placing_makes_a_pack_take_longer():
    base = objective.clear_score(50_000, 4.0, 1.5, 1.0)
    seconds = objective.MONSTER_LIFE * objective.PACK_SIZE / base
    slower = objective.clear_score(50_000, 4.0, 1.5, 1.0, 0.8)
    assert objective.MONSTER_LIFE * objective.PACK_SIZE / slower == pytest.approx(seconds + 0.8)
    # a cooldown longer than the pack: the next pack waits for it; a shorter one costs the placing alone
    waits = objective.clear_score(50_000, 4.0, 1.5, 1.0, 0.8, seconds + 3)
    assert objective.MONSTER_LIFE * objective.PACK_SIZE / waits == pytest.approx(seconds + 3)
    assert objective.clear_score(50_000, 4.0, 1.5, 1.0, 0.8, 1.0) == pytest.approx(slower)


def test_the_estimate_carries_the_placing_for_a_player_main_only():
    stats = {"Speed": 1.5, "TotalDPS": 100.0, objective.PACK_PLACE: 0.8}
    got = objective.clear_estimate(stats, 50_000)
    assert got["pack_place"] == 0.8 and got["score"] < objective.clear_estimate({"Speed": 1.5}, 50_000)["score"]
    assert "pack_place" not in objective.clear_estimate({"Speed": 1.5}, 50_000)
    half = objective.settled_clear(got, 50.0, 100.0)
    assert half["score"] == pytest.approx(objective.clear_score(25_000, got["targets"], 1.5, 1.0, 0.8))


def test_a_totem_that_reaches_two_packs_is_placed_half_as_often():
    apart = 7.4
    near = m6.totem_packs("Ancestral Warrior Totem", 1, 2.0, 0.6)
    assert near[:2] == (pytest.approx(0.6), 0.0)
    assert m6.totem_packs("Shockwave Totem", 3, 2.0, 0.6)[0] == pytest.approx(1.8)
    assert m6.totem_packs("Mortar Cannon", 1, 2 * apart, 0.6, 6.0)[:2] == (pytest.approx(0.3), pytest.approx(3.3))
    assert m6.totem_packs("Mortar Cannon", 1, 2.0, 0.6, 6.0, {m6.PACKS_ENTRY}) == (0.0, 0.0, [])


def test_on_a_map_the_cannon_waits_pack_by_pack_instead_of_losing_dps():
    main, side = grenade("Cluster Grenade", 10.0), grenade("Explosive Grenade", 5.0)
    mods, _ = m6.cannon(main, [main, side, MORTAR], MORTAR, ROW, {}, 1, None, 0.0)
    assert [m["name"] for m in mods] == ["CooldownRecovery"]


# --- O8: the search tries a Grenade in the cannon --------------------------------------------------------------------------
GEMS = {
    "Mortar Cannon": {"skillTypes": ["Meta", "SummonsTotem"], "weaponTypes": ["Crossbow"]},
    "Explosive Grenade": {"skillTypes": ["Attack", "Grenade", "Cooldown"], "weaponTypes": ["Crossbow"]},
    "Cluster Grenade": {"skillTypes": ["Attack", "Grenade", "Cooldown"], "weaponTypes": ["Crossbow"]},
    "Gas Trap": {"skillTypes": ["Attack", "Grenade", "Triggered"], "weaponTypes": ["Crossbow"]},
    "Galvanic Shards": {"skillTypes": ["Attack", "Totemable"], "weaponTypes": ["Crossbow"]},
}


def test_the_cannon_holds_grenades_only():
    from builder.search.gems import Gems

    g = object.__new__(Gems)
    g.ctx = SimpleNamespace(gems=GEMS)
    assert g.attack_totem_attacks("Mortar Cannon") == ["Cluster Grenade", "Explosive Grenade"]
    assert g.attack_totem_attacks("Ancestral Warrior Totem") == []


def test_a_main_grenade_is_tried_in_the_cannon_then_a_second_one(monkeypatch):
    from builder.search.gems import Gems

    class Build:
        def __init__(self):
            self.gems, self.score = [{"name": "Explosive Grenade", "level": 20, "quality": 0, "support": False}], 1.0

        def main_group(self):
            return {"index": 1, "main": True, "fromItem": False, "gems": self.gems}

        def set_group(self, index, gems):
            self.gems = [{**x, "support": False} for x in gems]
            names = [x["name"] for x in gems]
            self.score = 1.0 + 0.3 * ("Mortar Cannon" in names) + 0.1 * ("Cluster Grenade" in names)

        def gem_deltas(self, cases):
            return [(1.0, None) for _ in cases]

        def snapshot(self):
            return [dict(x) for x in self.gems], self.score

        def restore(self, snap):
            self.gems, self.score = [dict(x) for x in snap[0]], snap[1]

    g = object.__new__(Gems)
    g.build, g.resolve, g.left_out, g.required_supports, g.shortlist = Build(), None, {}, set(), []
    g.ctx = SimpleNamespace(gems=GEMS, allowed_gem=lambda n: True)
    for name, fn in {"budget_left": lambda: 0.0, "usage_stats": lambda: None, "usable_level": lambda n: 20,
                     "_offered": lambda n, left, usage: True, "choose_active_skill": lambda: None}.items():
        monkeypatch.setattr(g, name, fn, raising=False)
    assert g.totem_round(float("inf")) is True
    assert [x["name"] for x in g.build.gems] == ["Mortar Cannon", "Explosive Grenade"]
    assert g.totem_round(float("inf")) is True
    assert [x["name"] for x in g.build.gems] == ["Mortar Cannon", "Cluster Grenade", "Explosive Grenade"]
    assert g.totem_round(float("inf")) is False


# --- U91: a Marked monster that dies -------------------------------------------------------------------------------------
ADDS = {"per_hit": 5000.0, "waves": [(30.0, 3, 1.0, 20e3, "Spawned adds")], "dps": 10_000.0, "deaths": True,
        "entries": {"Blood Explosion": 60_000.0, "Summon Wolf": 800.0}, "blast": (0.05, "half die beside it")}
MAP = {"per_hit": 5000.0, "map": True, "cycle": 5.0, "size": 8.0, "kills": 1.6, "shares": {"Normal": 0.7, "Rare": 0.1},
       "lives": {"Normal": 20e3, "Rare": 100e3}, "poise": {"Normal": 100, "Rare": 300}, "dps": 10_000.0, "deaths": True,
       "entries": {"Blood Explosion": 60_000.0, "Summon Wolf": 800.0}, "blast": (0.0, "")}


@BOTH
def test_the_marks_numbers_are_the_exports(export, game):
    export(game)
    assert live_stats.value("BloodhoundsMarkPlayer", "hunters_mark_%_of_max_threshold_to_trigger_explosion_on_death", 0) == 5
    assert live_stats.value(m6.EXPLOSION_SET, "active_skill_base_area_of_effect_radius", 0) == 10 * m6.EXPLOSION_RADIUS
    assert live_stats.value("WolfPounceSummonWolfPlayer", "skill_cross_slash_triggered_summon_+_wolves_if_unique", 0) == 1


def test_a_marked_add_costs_two_casts_unless_the_mark_can_stay():
    both = m6.marked_deaths(ADDS)
    assert both["rate"] == pytest.approx(1 / 30) and both["casts"] == pytest.approx(2 / 30)
    assert m6.marked_deaths(ADDS, 1)["casts"] == m6.marked_deaths(ADDS, 0, False)["casts"] == pytest.approx(1 / 30)
    assert m6.marked_deaths(MAP)["rate"] == pytest.approx(0.2)
    assert m6.marked_deaths({**ADDS, "waves": []}) is None and m6.marked_deaths({**ADDS, "deaths": False}) is None


def test_the_explosion_counts_only_where_it_pays_and_the_build_bleeds():
    got = m6.blood_on_deaths(ADDS, 0, True, True, 1.0, 0.5)
    assert got["acts"] == pytest.approx(1 / 30) and got["casts"] == pytest.approx(2 / 30)
    assert m6.blood_on_deaths(ADDS, 0, True, False, 1.0, 0.5)["acts"] == 0
    weak = {**ADDS, "entries": {"Blood Explosion": 3000.0}}  # (two casts of 0.5 s at 10,000 DPS cost 10,000)
    assert m6.blood_on_deaths(weak, 0, True, True, 1.0, 0.5)["acts"] == 0
    far = {**ADDS, "blast": (0.0, "none beside it")}
    assert m6.blood_on_deaths(far, 0, True, True, 1.0, 0.5)["acts"] == 0


def test_on_a_map_an_explosion_takes_at_most_the_life_of_those_beside_it():
    """7 others in a 4 m pack, 2.96 of them within 2.6 m; Lives 20,000 (0.7) and 100,000 (0.1): 24,000 a share-weighted monster."""
    near = 7 * (2.6 / 4) ** 2
    got = m6.blood_on_deaths(MAP, 0, True, True, 1.0, 0.5)  # (60,000 an explosion: whole Normal ones, 60% of a Rare)
    part = near / 8 * (0.7 * 20e3 + 0.1 * 60e3) / 24e3
    assert got["acts"] * 60_000 == pytest.approx(10_000 * part / (1 - part)) and got["casts"] == pytest.approx(0.2)
    huge = m6.blood_on_deaths({**MAP, "entries": {"Blood Explosion": 6e9}}, 0, True, True, 1.0, 0.5)
    assert huge["acts"] * 6e9 == pytest.approx(10_000 * (near / 8) / (1 - near / 8))  # (never more than their Life)
    small = m6.blood_on_deaths({**MAP, "entries": {"Blood Explosion": 500.0}}, 0, True, True, 1.0, 0.5)
    assert small["acts"] == small["casts"] == 0 and "not worth" in small["basis"]
    assert m6.blood_on_deaths({**MAP, "entries": {}}, 0, True, True, 1.0, 0.5)["casts"] == 0  # (not in the Full DPS)


def test_the_explosions_ignite_burns_once_a_pack_on_what_it_leaves():
    """(TRAIN193A E, real PoB: PoB's whole Ignite, 43,178, all the time.)"""
    near = 7 * (2.6 / 4) ** 2
    got = m6.blood_on_deaths(MAP, 0, True, True, 1.0, 0.5)  # (a Rare keeps 40% of its Life, a Normal one nothing)
    assert got["burns"] == pytest.approx(near / 8 * 0.1 * 0.4 / 5.0) and got["burns"] < 0.01
    assert m6.blood_on_deaths({**MAP, "entries": {"Blood Explosion": 6e9}}, 0, True, True, 1.0, 0.5)["burns"] == 0.0
    tough = {**MAP, "lives": {"Normal": 20e3, "Rare": 500e3}}  # (the Rare outlives the explosion: something is left to burn)
    note = next(n for n in bloodhound(tough, "Bloodhound's Mark")[1] if m6.AILMENT_USES in n)
    assert 0 < note[m6.AILMENT_USES][models.BLOOD_EXPLOSION] < 0.02
    note = next(n for n in bloodhound(MAP, "Bloodhound's Mark")[1] if m6.AILMENT_USES in n)
    assert note[m6.AILMENT_USES][models.BLOOD_EXPLOSION] == 0  # (every monster it reaches dies: nothing burns)
    assert not [n for n in bloodhound(ADDS, "Bloodhound's Mark")[1] if m6.AILMENT_USES in n]  # (a rate there: its own scale serves)
    assert len([n for n in bloodhound(MAP, "Sniper's Mark", "Bloodhound's Mark")[1] if m6.AILMENT_USES in n]) == 1


def bloodhound(field, *names, **stats):
    skills = [models.Skill("Spear Stab", group=1, attack=True, melee=True)]
    skills += [models.Skill(n, group=2 + i, cast_time=0.5, cooldown=0.5) for i, n in enumerate(names)]
    held = {"Speed": 2.0, "HitChance": 100.0, "BleedDPS": 1000.0, "HeavyStunPerDamage": 0.001, "FreezeBuildupAvg": 1.0,
            missing4.MARK_ADDS_KEY: field, **stats}
    return models.mark_model(skills, held, skills[0])


def explosion(notes):
    return next(n["full_dps"][models.BLOOD_EXPLOSION] for n in notes if models.BLOOD_EXPLOSION in (n.get("full_dps") or {}))


def test_bloodhounds_mark_explodes_once_a_pack_and_beside_the_boss():
    alone, adds, maps = (explosion(bloodhound(f, "Bloodhound's Mark")[1]) for f in ({**ADDS, "waves": []}, ADDS, MAP))
    share = models.blood_loss_share({"Speed": 2.0, "HitChance": 100.0, "BleedDPS": 1000.0, "HeavyStunPerDamage": 0.001})[0]
    assert adds == pytest.approx(alone + (1 + share) / 30, rel=0.02)
    assert maps * 60_000 == pytest.approx(
        m6.blood_on_deaths(MAP, 0, True, True, 1 + share, 0.5)["acts"] * (1 + share) * 60_000, rel=0.02)
    assert 0 < maps < (1 + share) / 5  # (less than one whole explosion a pack on the target)


def test_a_second_bloodhounds_mark_isnt_one_explosion_a_second():
    """PoB keeps its entry at one a second; the boss carries the first Mark."""
    assert explosion(bloodhound({**ADDS, "waves": []}, "Freezing Mark", "Bloodhound's Mark")[1]) == 0
    mods, notes = bloodhound(ADDS, "Freezing Mark", "Bloodhound's Mark")
    assert 0 < explosion(notes) < 0.08
    assert not any(n["label"] == "Marks beyond the first" for n in notes)
    # without the field (an old caller) it is said, not counted
    assert any(n["label"] == "Marks beyond the first" for n in bloodhound(None, "Freezing Mark", "Bloodhound's Mark")[1])


def wolves(field, slashes=0.0):
    pounce = models.Skill("Pounce", group=2, attack=True, melee=True, cast_time=1.0, cooldown=6.0)
    skills = [models.Skill("Shred", group=1, attack=True, melee=True), pounce,
              models.Skill(models.PREDATORS_MARK, group=2),
              models.Skill(models.SUMMON_WOLF, group=2, level_stats={"number_of_wolves_allowed": 6})]
    wolf = {"start": 1.0, "deaths": 0.05, "deaths_how": "its hits", "seconds": 300.0, "slashes": slashes, "slashes_how": "x",
            "pounce_fit": 1.0}
    notes = models.mark_model(skills, {"Speed": 2.0, "HitChance": 100.0, missing4.MARK_ADDS_KEY: field,
                                       models.WOLF_FIELD: wolf}, skills[0], metres=2.0)[1]
    return next(n["full_dps"][models.SUMMON_WOLF] for n in notes if models.SUMMON_WOLF in (n.get("full_dps") or {}))


def test_wolves_come_back_from_marked_deaths():
    alone, adds, maps = wolves({**ADDS, "waves": []}), wolves(ADDS), wolves(MAP)
    assert alone < adds < maps <= 6
    assert maps == pytest.approx(models.wolves_alive(6, 6, 0.05, 5.0, 300.0, each=1), abs=1e-6)
    assert wolves(ADDS, 0.3) >= wolves({**ADDS, "waves": []}, 0.3)
    poor = {**ADDS, "dps": 10_000.0, "entries": {}, "waves": [(2.0, 1, 1.0, 20e3, "adds")]}
    assert m6.wolves_on_deaths(poor, 0, True, 1.0, 50.0) is None


def test_snipers_mark_beside_another_mark_gives_a_charge_an_add():
    from builder.search.conditions import _charge_rate

    text = ("Mark a target. The next Critical Hit the target receives Activates the Mark, Consuming it to deal extra "
            "damage and grant you a Frenzy Charge.")
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 50, "enemySkillTime": 1.0, "_mark_uses": 0.1}
    on_boss = _charge_rate(text, "Frenzy", stats)[0]
    on_adds = _charge_rate(text, "Frenzy", {**stats, "_mark_adds_rate": 1 / 30})[0]
    assert on_boss == pytest.approx(0.3) and on_adds == pytest.approx(1 / 30)  # (3 a consume on a Unique; 1 on an add)
    assert _charge_rate(text, "Frenzy", {**stats, "_mark_adds_rate": 0.0})[0] == 0


def test_the_field_reads_pobs_entries_and_the_adds_near_the_boss(monkeypatch):
    from builder.search import bosses

    boss = next(n for n, b in bosses.PRESETS.items() if b.kills)
    build = FakeBuild(stats={"TotalDPS": 100.0, "Speed": 1.0, "SkillDPS": [{"name": "Blood Explosion", "dps": 50.0, "count": 2}]},
                      objective=None)
    got = m6.mark_field(build, {"_boss": boss}, boss, 1.0)
    assert got["entries"] == {"Blood Explosion": 100.0} and got["deaths"] is True and len(got["blast"]) == 2
    assert m6.mark_field(build, {"_boss": boss}, boss, 1.0, {m6.DEATH_MARK_ENTRY})["deaths"] is False


def test_the_search_tries_a_second_kind_of_mark_where_something_else_can_carry_it(monkeypatch):
    from builder.search import gems as gems_mod
    from builder.search.gems import Gems

    held = [{"index": 1, "enabled": True, "fromItem": False, "gems": [{"name": "Spark", "support": False}]},
            {"index": 2, "enabled": True, "fromItem": False, "gems": [{"name": "Freezing Mark", "support": False}]}]

    class Build(FakeBuild):
        score = 1.0

        def main_group(self):
            return held[0]

        def set_group(self, gems, label=None, index=None):
            self.placed = [x["name"] for x in gems]
            self.score = 1.2

    build = Build(groups=held, answers={"stats": {"CritChance": 5.0, "ElectrocuteBuildupAvg": 1.0, "FreezeBuildupAvg": 1.0}})
    g = object.__new__(Gems)
    g.build, g.resolve, g.left_out = build, None, {}
    g.ctx = SimpleNamespace(request=SimpleNamespace(max_buttons=None))
    tried = []

    def trial(place, cap):
        tried.append([x["name"] for x in place["gems"]])
        return 1.2 if tried[-1] == ["Voltaic Mark"] else 1.0

    for name, fn in {"budget_left": lambda: 0.0, "usage_stats": lambda: None, "usable_level": lambda n: 20,
                     "_offered": lambda n, left, usage: True, "trial_mark": trial}.items():
        monkeypatch.setattr(g, name, fn, raising=False)
    monkeypatch.setattr(gems_mod, "gem_group_limit", lambda b: 9)
    monkeypatch.setattr(m6, "others_to_mark", lambda b: False)
    assert g.mark_round(float("inf")) is False and tried == []
    monkeypatch.setattr(m6, "others_to_mark", lambda b: True)
    assert g.mark_round(float("inf")) is True and build.placed == ["Voltaic Mark"]
    assert ["Freezing Mark"] not in tried and all(len(t) == 1 for t in tried)  # (cast by you, no second meta)
    held.append({"index": 3, "enabled": True, "fromItem": False, "gems": [{"name": "Voltaic Mark", "support": False}]})
    assert g.mark_round(float("inf")) is False


def test_adds_or_a_map_give_something_else_to_mark(monkeypatch):
    from builder.search import bosses

    adds = next(n for n, b in bosses.PRESETS.items() if b.kills)
    alone = next((n for n, b in bosses.PRESETS.items() if not b.kills), None)
    ask = lambda boss: FakeBuild(ctx=SimpleNamespace(request=SimpleNamespace(boss=boss)))  # noqa: E731
    assert m6.others_to_mark(ask(adds)) is True
    if alone:
        assert m6.others_to_mark(ask(alone)) is False
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)
    assert m6.others_to_mark(ask(alone or adds)) is True


# --- U55 + U38: the monsters Dominate raises -----------------------------------------------------------------------------
@BOTH
def test_dominates_numbers_are_the_exports(export, game):
    export(game)
    assert live_stats.value(m6.DOMINATE_SET, "base_dominate_minion_damage_%_to_apply", 0) == m6.DOMINATED_SHARE
    assert live_stats.value(m6.DOMINATE_SET, "base_secondary_skill_effect_duration", 0) == 1000 * m6.DOMINATED_SECONDS
    assert live_stats.value(m6.DOMINATED_SET, "base_number_of_dominated_spectres_allowed", 0) == m6.DOMINATED_MOST
    assert live_stats.value(m6.DOMINATED_SET, "active_skill_hidden_minion_damage_+%_final", 0) == m6.DOMINATED_HIDDEN
    assert live_stats.value(m6.DOMINATE_SET, "active_skill_base_area_of_effect_radius", 0, 20) == 10 * m6.DOMINATE_RADIUS


def test_a_raised_monster_deals_half_an_allys_hit_and_a_quarter_more(monkeypatch):
    monkeypatch.setattr(packs, "_table", lambda path, name: (1000.0,) * 100)
    assert m6.dominated_dps(82, 0, "x") == pytest.approx(625 / packs.MONSTER_HIT_EVERY)
    assert m6.dominated_dps(82, 6250, "x") == pytest.approx(312.5 / packs.MONSTER_HIT_EVERY)


def test_dominate_counts_the_lower_of_its_two_readings():
    """(The manager, 24 Dec 17:25: until a source settles it, half of the monster's OWN damage; half of a Spectre's is a row.)"""
    assert models.pob_minion_level(20) == 40  # (twice the gem's level, not the area's 80 or 82)
    own, ally = (m6.dominated_dps(40, 0.0, t) for t in m6.DOMINATE_OF)
    assert own * packs.MONSTER_HIT_EVERY == pytest.approx(90.0 / 2 * 1.25, rel=0.01) and ally == pytest.approx(own * 2.27, rel=0.01)


def test_at_most_twelve_fight_for_you_and_only_where_the_casts_pay():
    assert m6.dominated(0.1, 800.0, 0.0, 0.7, 50_000.0) == (pytest.approx(1.5), pytest.approx(1200.0), 0.0)
    assert m6.dominated(5.0, 800.0, 0.2, 0.7, 50_000.0) == (12.0, 9600.0, pytest.approx(0.14))
    assert m6.dominated(0.1, 800.0, 0.2, 0.7, 50_000.0) == (0.0, 0.0, 0.0)


def test_dominate_on_a_map_on_adds_and_on_a_lone_boss(monkeypatch):
    from builder.search import bosses, recovery

    monkeypatch.setattr(m6, "dominated_dps", lambda level, armour, damage: 4400.0 if "Ally" in damage else 800.0)
    main = models.Skill("Soulrend", group=1, spell=True)
    adds = next(n for n, b in bosses.PRESETS.items() if m6.raises_fighters(b.kills))
    build = FakeBuild(ctx=SimpleNamespace(request=SimpleNamespace(boss=adds)), stats={"CombinedDPS": 20_000.0, "Speed": 1.0})
    monkeypatch.setattr(bosses, "adds_near", lambda name, metres: (0.1, 0.5, "half of them"))
    mods, note, dps = m6.dominated_for(build, main, {}, True, 0.7)
    assert mods == [] and dps == pytest.approx(1200.0) and "Cursed by the casts you make for the boss" in note["basis"]
    assert "800 DPS each" in note["basis"] and "not counted: 4,400 each" in note["basis"] and "Minion Level 40" in note["basis"]
    build.ctx.level = 70  # (gem level 16: its Curse takes nothing above level 74, and a pinnacle boss's adds are 82)
    assert m6.dominated_for(build, main, {}, True, 0.7)[2] == 0.0
    build.ctx.level = 95
    monkeypatch.setattr(bosses, "adds_near", lambda name, metres: (0.0, 0.0, "no adds"))
    assert m6.dominated_for(build, main, {}, True, 0.7)[1]["value"] == 0
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)
    monkeypatch.setattr(packs, "kill_stats", lambda b: {"_map_fight": 3.0, "_map_travel": 2.0, bosses.KILLS_STAT: 1.6})
    build.boss_stats = {recovery.MAPPING_KEY: 80.0}
    mods, note, dps = m6.dominated_for(build, main, {}, False, 0.7)
    caught = (3.1 / 4) ** 2 * 0.5
    assert dps == pytest.approx(1.6 * caught * 15 * 800) and mods[0]["value"] == pytest.approx(-14.0)
    assert m6.dominated_for(build, main, {}, False, 0.7, {m6.DOMINATE_ENTRY}) == ([], None, 0.0)
    # (A67-604) the clear score takes added DPS times the monsters a use reaches, and a raised monster hits one
    monkeypatch.setattr(packs, "kill_stats", lambda b: {"_map_fight": 3.0, "_map_travel": 2.0, bosses.KILLS_STAT: 1.6,
                                                        "_map_targets": 2.0})
    mods, note, half = m6.dominated_for(build, main, {}, False, 0.2)
    assert half == pytest.approx(dps / 2) and "1/2.0 of it" in note["basis"]
    build.stats = {"CombinedDPS": 30_000.0, "Speed": 1.0}  # (14% of 30,000 on two monsters costs more than it gives)
    assert m6.dominated_for(build, main, {}, False, 0.7)[2] == 0.0


def test_dominate_raises_no_affliction_totem():
    from builder.search import bosses

    king = "The King in the Mists"
    assert bosses.PRESETS[king].kills and m6.raises_fighters(bosses.PRESETS[king].kills) == ()
    build = FakeBuild(ctx=SimpleNamespace(request=SimpleNamespace(boss=king)), stats={"CombinedDPS": 20_000.0, "Speed": 1.0})
    mods, note, dps = m6.dominated_for(build, models.Skill("Soulrend", group=1, spell=True), {}, True, 0.7)
    assert (mods, note["value"], dps) == ([], 0, 0.0) and "stands still" in note["basis"]


# --- U53: Idle Hands' Puppets ---------------------------------------------------------------------------------------------
@BOTH
def test_idle_hands_numbers_are_the_exports(export, game):
    export(game)
    assert live_stats.value(m6.IDLE_SET, models.ALIGN_INTERVAL_STAT, 0, 20) == m6.IDLE_INTERVAL
    assert live_stats.value(m6.IDLE_SET, models.ALIGN_INTERVAL_STAT, 0, 1) == 16000
    assert live_stats.value(m6.IDLE_SET, models.ALIGN_PER_SPELL_STAT, 0) == m6.IDLE_PER_SPELL
    assert live_stats.value(m6.IDLE_SET, m6.IDLE_SPEED_STAT, 0) == m6.IDLE_SPEED
    assert live_stats.value(m6.IDLE_SET, m6.IDLE_WINDOW_STAT, 0) == m6.IDLE_WINDOW


def test_the_spells_a_puppet_picks_repeat():
    assert m6.different_spells(1, 1.7) == pytest.approx(1.0)
    assert m6.different_spells(2, 2.0) == pytest.approx(1.5)
    assert m6.different_spells(4, 0.5) == pytest.approx(0.5, abs=0.04) and m6.different_spells(4, 0.5) <= 0.5
    assert m6.different_spells(0, 3) == 0.0


def test_puppets_cast_your_spells_and_speed_you_up():
    main = models.Skill("Spark", group=1, spell=True)
    level = {models.ALIGN_INTERVAL_STAT: 14_000.0}
    mods, notes = m6.idle_hands(main, ["Arc", "Spark"], level, 2.0, {"Arc": 10_000.0}, 1.5)
    each = 1.4 * 1.5 / 14 / 2  # (20% more often for each of the two Spells, at 50% more Cooldown Recovery)
    assert mods[0]["value"] == pytest.approx(100 * each / 2) and mods[0][models.USES_RAISE] == pytest.approx(1 + each / 2)
    kinds = 2 * (1 - 0.5 ** (20 * 2 * each))
    assert mods[-1]["line"] == "1% increased Skill Speed" and mods[-1]["scale"] == pytest.approx(3 * kinds, rel=1e-3)
    assert len(mods) == 3 and f"{each * 10_000:,.0f} DPS" in notes[0]["value"]


def test_puppets_beside_an_attack_and_with_nothing_to_cast():
    bow = models.Skill("Lightning Arrow", group=1, attack=True)
    mods, _ = m6.idle_hands(bow, ["Arc"], {}, 2.0, {"Arc": 10_000.0})
    assert len(mods) == 2 and "Skill Speed" in mods[1]["line"]  # (the Spell's casts and the speed; no uses of the attack)
    assert m6.idle_hands(bow, [], {}, 2.0, {})[0] == [] and m6.idle_hands(bow, [], {}, 2.0, {})[1][0]["value"] == "0"
    assert m6.idle_hands(bow, ["Arc"], {}, 2.0, {"Arc": 1.0}, 1.0, {m6.IDLE_ENTRY}) == ([], [])


def test_the_copies_cast_only_what_the_text_allows():
    S = models.Skill
    kinds = {"Comet": ["Spell", "Damage", "Cooldown"], "Arc": ["Spell", "Damage"], "Incinerate": ["Spell", "Damage", "Channel"], "Spark": ["Spell", "Damage"]}
    ctx = SimpleNamespace(skill_types=lambda name: kinds.get(name, []), gems={k: {"skillTypes": v} for k, v in kinds.items()})
    found = [S("Spark", group=1, spell=True), S("Arc", group=2, spell=True), S("Comet", group=3, spell=True, cooldown=4.0),
             S("Incinerate", group=4, spell=True), S("Idle Hands", group=5, spell=True, cooldown_recovery=1.3)]

    def call(what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Idle Hands", "levelStats": {models.ALIGN_INTERVAL_STAT: 15_000}}]}
        return {"sets": [{"label": None, "AverageDamage": 700.0}]}
    build = SimpleNamespace(ctx=ctx, call=call)
    search = SimpleNamespace(skill_spot=lambda group, name: (1, 1))
    valid, level, hits, recovery = m6.copies_cast(search, build, found[0], found, "Idle Hands")
    assert valid == ["Arc", "Spark"] and hits == {"Arc": 700.0} and recovery == 1.3
    assert level[models.ALIGN_INTERVAL_STAT] == 15_000


# --- U87: Electromagnetism's Shocking Rift -------------------------------------------------------------------------------
RIFT = (1.0, 0.5, (30e3, 36e3, 42e3, 48e3, 60e3), 2.0, 1.0, 1.0)


@BOTH
def test_the_rifts_numbers_are_the_exports(export, game):
    export(game)

    def read(stat):
        return live_stats.value(m6.RIFT_SET, stat, -1.0)
    assert read("shocking_rift_number_of_pulses") == m6.RIFT_PULSES
    assert read("shocking_rift_pulse_interval_ms") == m6.RIFT_GAP
    assert read("shocking_rift_damage_+%_final_per_pulse_performed") == m6.RIFT_MORE
    assert read("shocking_rift_speed_+%_per_shock_consumed") == m6.RIFT_FASTER
    assert read("active_skill_base_secondary_area_of_effect_radius") == m6.RIFT_PULL
    support = "SupportShockingRiftPlayer"
    assert live_stats.value(support, "consume_shock_or_electrocute_of_X_enemies_to_trigger_shocking_rift", -1.0) == m6.RIFT_NEEDS
    assert live_stats.value(support, "try_consuming_shock_or_electrocute_to_trigger_shocking_rift_in_radius_on_hit", -1.0
                            ) == 10 * m6.RIFT_NEAR


def test_three_shocked_enemies_take_as_many_uses_as_the_chance_says():
    assert m6.uses_to_shock(2, 1.0) == math.inf and m6.uses_to_shock(5, 0.0) == math.inf
    assert m6.uses_to_shock(3, 1.0) == 1 and m6.uses_to_shock(4, 0.5) == 2  # (4 x 0.75 = 3)
    assert m6.uses_to_shock(3, 0.5) > 4  # (all three needed)


def test_a_rift_shortens_a_pack_only_when_one_use_reaches_three():
    slow, wide = 20e3, 4.0
    plain = m6.pack_seconds(WEAK, 4.0, slow, wide, 2.0)
    with_it = m6.pack_seconds(WEAK, 4.0, slow, wide, 2.0, rift=RIFT)
    assert with_it < plain
    assert m6.pack_seconds(WEAK, 4.0, slow, 2.0, 2.0, rift=RIFT) == pytest.approx(m6.pack_seconds(WEAK, 4.0, slow, 2.0, 2.0))
    # a wider rift does more, a pack that dies before the first pulse gets nothing, and the eaten Shock costs
    assert m6.pack_seconds(WEAK, 4.0, slow, wide, 2.0, rift=(*RIFT[:3], 6.0, 1.0, 1.0)) < with_it
    quick = m6.pack_seconds(WEAK, 4.0, 5e6, 8.0, 4.0)
    assert m6.pack_seconds(WEAK, 4.0, 5e6, 8.0, 4.0, rift=RIFT) == pytest.approx(quick)
    assert m6.pack_seconds(WEAK, 4.0, slow, wide, 2.0, rift=(1.0, 0.5, (0.0,), 2.0, 0.8, 1.0)) > plain


def rift_build(**kw):
    sets = {"sets": [{"AverageDamage": 100.0, "AreaOfEffectRadiusSecondary": 30.0}, {"AverageDamage": 226.0}]}
    groups = [{"index": 1, "enabled": True, "skills": [{"name": "Lightning Arrow"}, {"name": "Shocking Rift"}]}]
    return FakeBuild(answers={"setRates": sets, **kw.pop("answers", {})}, groups=groups, **kw)


def test_the_rift_is_read_from_the_main_skills_group():
    got = m6.rift_facts(rift_build(), models.Skill("Lightning Arrow", group=1, attack=True))
    assert got["pulses"] == pytest.approx([100, 120, 140, 160, 1.8 * 226]) and got["radius"] == pytest.approx(3.0)
    assert got["gap"] == pytest.approx(0.85 / 1.75)
    assert m6.rift_facts(rift_build(), models.Skill("Spark", group=2, spell=True)) is None


def test_a_packs_rift_reaches_the_clear_score_and_a_lone_boss_gets_none(monkeypatch):
    from builder.search import bosses

    main = models.Skill("Lightning Arrow", group=1, attack=True)
    facts = {"pulses": [30e3, 36e3, 42e3, 48e3, 60e3], "gap": 0.5, "radius": 2.0}
    monkeypatch.setattr(m6, "rift_facts", lambda b, m: facts)
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)
    stats = {"CombinedDPS": 40e3, "TotalDPS": 40e3, "AverageDamage": 20e3, "Speed": 2.0, "AreaOfEffectRadius": 25.0,
             "ShockChancePerHit": 100.0}
    build = rift_build(answers={"stats": stats})
    _, notes = m6.on_packs(build, main, [], {"Shocking Rift"})
    assert notes[0]["entry"] == m6.RIFT_ENTRY and notes[0]["value"].startswith("a pack in")
    assert notes[0][objective.CLEAR_ADDED_NOTE] > 0
    stats["ShockChancePerHit"] = 0.0
    assert m6.on_packs(build, main, [], {"Shocking Rift"})[1][0]["value"] == "no faster"
    assert m6.on_packs(build, main, [], {"Shocking Rift"}, forbidden={m6.RIFT_ENTRY}) == (0.0, [])
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    for boss in (bosses.DEFAULT, "The King in the Mists"):
        rate = models.shocking_rift_trigger_bound(boss)[0]
        mods, told = m6.beside_a_boss(build, main, {}, {"Shocking Rift"}, None, 1.0, 1e5, boss=boss)
        assert len(mods) == (rate > 0) and told[-1]["value"] == f"{rate * 216e3:,.1f} DPS"


# --- U90: four skills that give something for a kill ------------------------------------------------------------------------
@BOTH
def test_the_four_on_kill_skills_numbers_are_the_exports(export, game):
    export(game)
    read = live_stats.value
    blade, eye, arena = m6.GUILLOTINE_SET, "LightlessStalkerPlayer", m6.ARENA_SET
    assert read(blade, "gain_executioner_buff_chance_%_per_monster_power_on_killing_blow", -1) == m6.GUILLOTINE_CHANCE
    assert read(blade, "skill_unscalable_fall_time_ms", -1) == m6.GUILLOTINE_FALL
    assert read(blade, "active_skill_base_area_of_effect_radius", -1, 20) == m6.GUILLOTINE_RADIUS
    assert read(eye, "phantasmal_eye_spawn_surpassing_chance_on_kill_%_per_monster_power", -1) == 100 * m6.EYE_KILL
    assert read(eye, "phantasmal_eye_spawn_chance_on_hit_%_against_rare_unique", -1) == 100 * m6.EYE_HIT
    assert tuple(read(m6.EVISCERATE_SET, s, -1) for s in m6.EVISCERATE_KILL_STATS) == m6.EVISCERATE_KILLS
    assert read(arena, "skill_grants_leech_%_blood_loss_of_target_on_kill", -1, 20) == m6.ARENA_KILL
    assert read(arena, "skill_grants_leech_life_equal_to_%_blood_loss_consumed", -1, 20) == m6.ARENA_CONSUMED


@pytest.fixture
def on_a_map(monkeypatch):
    from builder.search import bosses, recovery

    kills = {"_map_fight": 5.0, "_map_travel": 3.0, "_map_size": 8.0, "_map_targets": 2.0, bosses.KILLS_STAT: 1.0,
             bosses.ADD_LIFE_STAT: 70e3}
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)
    monkeypatch.setattr(packs, "kill_stats", lambda b, boss=None: kills)
    monkeypatch.setattr(packs, "mix", lambda s=None: ({"Normal": 0.625, "Magic": 0.25, "Rare": 0.125}, 8.0, 1.0))
    return {recovery.MAPPING_KEY: 80.0}


def test_executioner_is_up_by_the_kills_a_second():
    assert m6.executioner_up(0.0, 5.0, 0.05) == 0.0
    assert m6.executioner_up(0.1, 5.0, 0.05) == pytest.approx(1 - math.exp(-0.5))
    assert m6.executioner_up(1.0, 50.0, 0.05) == pytest.approx(1 - math.exp(-20))  # (not a Surpassing chance: at most 100%)


def test_a_guillotine_on_a_pack_gives_executioner_and_low_life_is_weighed(on_a_map):
    main = models.Skill("Sword Slash", group=1, attack=True)
    build = FakeBuild(boss_stats=on_a_map)
    mods, notes = m6.guillotine_executioner(build, main, {}, [], 0.1, "on cooldown", 35e3)
    under = 8 * (2.2 / 4) ** 2 * 0.5  # (half of the fight is over when it lands)
    up = m6.executioner_up(0.1 * under, 1.75, 0.05)
    assert 0 < build.kill_executioner == pytest.approx(up) and [m["value"] for m in mods] == pytest.approx([100 * up] * 2, abs=1e-3)
    assert notes[0]["entry"] == m6.GUILLOTINE_ENTRY
    assert m6.guillotine_executioner(build, main, {}, ["You have Executioner"], 0.1, "", 35e3) == ([], [])  # (held already)
    assert build.kill_executioner == 0.0
    assert m6.guillotine_executioner(build, main, {}, [], 0.0, "", 35e3) == ([], [])


def test_a_lone_bosss_guillotine_gives_nothing():
    from builder.search import bosses

    alone = next((n for n, b in bosses.PRESETS.items() if not b.kills), None)
    if alone is None:
        pytest.skip("every preset has adds")
    build = FakeBuild()
    mods, notes = m6.guillotine_executioner(build, models.Skill("Sword Slash", group=1), {"_boss": alone}, [], 0.1, "", 1e5)
    assert mods == [] and notes[0]["value"] == "up 0%" and build.kill_executioner == 0.0


def test_foul_eyes_come_from_a_maps_kills_and_hits_count_on_rares_only(on_a_map):
    rate, rares, how = m6.eyes_on_kills(FakeBuild(boss_stats=on_a_map), {})
    assert rate == pytest.approx(1.0 * 1.0 * 1.75 * 0.75)  # (all gazed in a 5 s fight, mean Power 1.75)
    assert rares == pytest.approx(0.125 * packs.RARITY_LIFE["Rare"] / (0.625 + 0.25 * packs.RARITY_LIFE["Magic"]
                                                                        + 0.125 * packs.RARITY_LIFE["Rare"]))


def test_foul_eyes_beside_a_boss_come_from_its_adds_that_die(monkeypatch):
    from builder.search import bosses

    monkeypatch.setattr(packs, "kill_stats", lambda b, boss=None: {bosses.KILLS_STAT: 0.1, bosses.ADD_LIFE_STAT: 40e3})
    rate, whole, _ = m6.eyes_on_kills(FakeBuild(stats={"CombinedDPS": 100e3}), {})
    assert whole == 1.0 and rate == pytest.approx(0.1 * 0.75)  # (gazed after 0.4 s)
    monkeypatch.setattr(packs, "kill_stats", lambda b, boss=None: {bosses.KILLS_STAT: 0.0})
    assert m6.eyes_on_kills(FakeBuild(stats={"CombinedDPS": 100e3}), {})[:2] == (0.0, 1.0)


def test_eviscerates_kills_give_more_strikes():
    # one Strike a monster: the first kills a Normal, which gives one back: the five Normals cost nothing
    made, dead = m6.strikes_through_a_pack(9.0, 1e9, 5.0, 40e3)
    assert dead == 8 and made == 9 + 5 * 1 + 2 * 2 + 3
    weak, none = m6.strikes_through_a_pack(9.0, 1.0, 5.0, 40e3)
    assert (weak, none) == (9.0, 0)
    some = m6.strikes_through_a_pack(9.0, 15e3, 5.0, 40e3)
    assert some[0] > 9.0 and some[1] >= 2


def test_eviscerate_on_a_pack_reads_its_own_hit_and_off_a_map_nothing(on_a_map, monkeypatch):
    main = models.Skill("Eviscerate", group=1, attack=True)
    build = FakeBuild(answers={"setRates": {"sets": [{"AverageDamage": 1e9}]}},
                      groups=[{"index": 1, "skills": [{"name": "Eviscerate"}]}])
    times, how = m6.eviscerate_on_packs(build, main, 9.0, 5.0, "x")
    assert times == pytest.approx(21 / 9) and "8 of 8" in how
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    assert m6.eviscerate_on_packs(build, main, 9.0, 5.0, "x") == (1.0, "")


def test_blood_loss_leech_is_a_share_of_the_slains_life_one_at_a_time():
    assert m6.blood_loss_leech(35, 0.2, 70e3, 0.5, 0.5) == pytest.approx(0.35 * 0.2 * 70e3 * 0.5)
    assert m6.blood_loss_leech(35, 0.2, 70e3, 4.0, 0.5) == pytest.approx(0.35 * 0.2 * 70e3 * 0.5)  # (a batch: one recovers)
    assert m6.blood_loss_leech(35, 3.0, 70e3, 9.0, 9.0) == pytest.approx(0.35 * 70e3)


def test_blood_of_the_arena_and_the_spears_line_give_life_on_kills():
    from builder.search import bosses, recovery

    stats = {"TotalDPS": 100e3, "AverageDamage": 50e3, "Speed": 2.0, bosses.KILLS_STAT: 0.5, bosses.ADD_LIFE_STAT: 60e3}
    lone = recovery.Income()
    m6.blood_leech_income(FakeBuild(), lone, {**stats, bosses.KILLS_STAT: 0.0}, [], True, 0.2, 100e3, 1.0)
    assert lone.pool("Life") == 0.0
    got = recovery.Income()
    m6.blood_leech_income(FakeBuild(), got, stats, [], True, 0.2, 100e3, 1.0)
    assert got.pool("Life") == pytest.approx(0.35 * 0.2 * 60e3 * 0.5)
    spear = recovery.Income()
    line = "18% of Blood Loss on enemies Leeched as Life on Killing Blow"
    m6.blood_leech_income(FakeBuild(), spear, {**stats, "BleedDPS": 25e3, "TotalDPS": 75e3}, [line], False, 0.0, 75e3, 1.0)
    assert spear.pool("Life") == pytest.approx(0.18 * 0.25 * 60e3 * 0.5)
    eats = recovery.Income()
    m6.blood_leech_income(FakeBuild(blood_consumed={"Blood Hunt": (40e3, 2.0)}), eats, {**stats, bosses.KILLS_STAT: 0.0}, [],
                          True, 0.2, 100e3, 1.0)
    assert eats.pool("Life") == pytest.approx(0.20 * 40e3 / 2)  # (two uses a second: one Leech at a time)
    none = recovery.Income()
    m6.blood_leech_income(FakeBuild(), none, stats, [], True, 0.2, 100e3, 1.0, {m6.ARENA_ENTRY})
    assert none.pool("Life") == 0.0


# --- U86: damage after a pierce or a fork -----------------------------------------------------------------------------------
@BOTH
def test_the_two_supports_numbers_are_the_exports(export, game):
    export(game)
    fire, cold = m6.AFTER["Innocence's Ambition"], m6.AFTER["Sin's Lament"]
    assert live_stats.value("SupportFlamepiercePlayer", fire["stats"][0], -1.0) == fire["low"]
    assert live_stats.value("SupportFlamepiercePlayer", fire["stats"][0].replace("minimum", "maximum"), -1.0) == fire["high"]
    assert live_stats.value("SupportFreezeforkPlayer", cold["stats"][0], -1.0) == cold["low"]
    assert live_stats.value("SupportFreezeforkPlayer", cold["stats"][0].replace("minimum", "maximum"), -1.0) == cold["high"]
    assert live_stats.value(m6.COURSING_SET, "number_of_chains", -1.0) == m6.COURSING_CHAINS
    assert live_stats.value(m6.STORM_SET, "active_skill_base_area_of_effect_radius", -1.0) == m6.STORM_RADIUS


def test_the_share_of_a_projectiles_hits_after_the_pierce():
    """No pierce of its own, an enemy always Ignited: 1 hit, then half a monster behind it."""
    assert m6.after_share(1.0, 0, 0, 0, False) == pytest.approx((0.5 / 1.5, 0.5))
    assert m6.after_share(0.0, 3, 1, 2, False) == (0.0, 0.0)
    assert m6.after_share(1.0, 0, 0, 0, True) == pytest.approx((0.5, 1.0))
    share, more = m6.after_share(1.0, 0, 1, 0, True)  # (it forks anyway: no further monster, its forked half pays)
    assert share == pytest.approx(0.5) and more == 0.0
    assert m6.after_share(0.5, 0, 0, 0, False)[0] < 0.5 / 1.5


def test_an_add_stands_in_the_way_more_the_more_there_are():
    assert m6.in_the_way(0, 3.0) == 0.0
    assert 0 < m6.in_the_way(1, 4.0) < m6.in_the_way(1, 2.0) < m6.in_the_way(4, 2.0) <= 1.0


def _piercing(support, **kw):
    """A main skill of 1,000 a hit, 2 uses a second, 100 more with the added flat damage."""
    stat = m6.AFTER[support]["stats"][0]
    return FakeBuild(answers={
        "activeSkills": {"skills": [{"name": "Lightning Arrow", "group": 1, "supportStats": {stat: 20}}]},
        "groups": {"mainSocketGroup": 1},
        "setRates": {"chosen": "Arrow", "sets": [{"label": "Arrow", "AverageDamage": 1000.0, "flatAverage": 1100.0,
                                                  "PierceCount": 0, "ForkCountMax": 0, "ChainMax": 0}]}},
        groups=[{"index": 1, "enabled": True, "mainActiveSkill": 1, "skills": [{"name": "Lightning Arrow"}]}],
        objective=SimpleNamespace(press_scales={}), ailment_uptimes={"Ignited": 0.5, "Frozen": 0.5},
        **{"stats": {"TotalDPS": 2000.0, "CombinedDPS": 2000.0}, **kw})


@pytest.fixture
def two_uses(monkeypatch):
    from builder.search import assumptions

    monkeypatch.setattr(models, "pob_data_05", lambda: False)
    monkeypatch.setattr(assumptions, "_skill_hits", lambda *a, **k: (2.0, {"HitChance": 100}))


@pytest.mark.parametrize("support, reached", [("Innocence's Ambition", 0.25), ("Sin's Lament", 0.5)])
def test_on_a_map_the_hits_after_the_pierce_or_the_fork_pay(on_a_map, two_uses, support, reached):
    build = _piercing(support)
    chains, notes = m6.after_on_packs(build)
    share = m6.after_share(0.5, 0, 0, 0, support == "Sin's Lament")[0]
    assert chains == pytest.approx(reached)
    assert notes[0][objective.CLEAR_ADDED_NOTE] == pytest.approx(200 * share) and share > 0
    build.ailment_uptimes = {}
    assert m6.after_on_packs(build)[1][0][objective.CLEAR_ADDED_NOTE] == 0.0
    assert m6.after_on_packs(build, {m6.AFTER_ENTRY}) == (0.0, [])


def test_on_a_boss_only_a_projectile_that_comes_back_or_goes_through_an_add(monkeypatch, two_uses):
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    build, nobody = _piercing("Innocence's Ambition"), lambda metres: (0.0, 0.0, "no adds")
    mods, notes = m6.after_on_a_boss(build, nobody, 1.0, 0.0)
    assert mods == [] and notes[0]["value"] == "0.0 DPS"
    mods, _ = m6.after_on_a_boss(build, nobody, 1.0, 0.0, returns=1.0)
    # (the boss Ignited half the time: a second hit then, 2,000 a second, and 200 more on it)
    assert mods == [models.added_input("AfterAPierce", 0.5 * 2200)]
    adds, _ = m6.after_on_a_boss(build, lambda metres: (0.5, 1.0, "adds"), 1.0, 8000.0)
    line = m6.in_the_way(0.5 * 8000 / 2000, 1.0 + m6.LINE_ROOM)
    assert adds == [models.added_input("AfterAPierce", 200 * 0.5 * line)]
    cold, said = m6.after_on_a_boss(_piercing("Sin's Lament"), nobody, 1.0, 0.0, returns=1.0)
    assert cold == [] and "UNVERIFIED" in said[0]["basis"]


# --- U88: Coursing Current --------------------------------------------------------------------------------------------------
PART = [{"group": "x", "sources": [("Lightning Arrow", 2.0, 0.5)], "hit": 300.0}]


def test_coursing_current_goes_from_a_shocked_add_to_the_drenched_boss(monkeypatch):
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    monkeypatch.setattr(m6, "clears", lambda b: False)
    build = FakeBuild()
    build.stats = {"TotalDPS": 2000.0, "CombinedDPS": 2000.0}
    near = lambda metres: (0.25, 1.0, "adds")  # noqa: E731
    mods, notes = m6.coursing(build, PART, 0.8, "a storm", near, 1.0, 8000.0)
    # (4 s of life at 2 hits a second, half of them Shock: 4 Shocks an add, one add each 4 s)
    assert mods == [models.added_input("CoursingCurrent", 1.0 * 0.8 * 300)]
    assert notes[0][models.AILMENT_USES] == {"Coursing Current": pytest.approx(0.8 * 0.2)}  # (0.8 hits a second of PoB's 5)
    many = m6.coursing(build, PART, 0.8, "a storm", lambda metres: (9.0, 1.0, "adds"), 1.0, 8000.0)[0]
    assert many == [models.added_input("CoursingCurrent", 5.0 * 0.8 * 300)]  # (its cooldown)
    assert m6.coursing(build, PART, 0.8, "a storm", lambda metres: (0.0, 0.0, "none"), 1.0, 0.0)[0] == []
    dry, said = m6.coursing(build, PART, 0.0, "none", near, 1.0, 8000.0)
    assert dry == [] and "Thunderstorm" in said[0]["basis"]


def test_coursing_current_jumps_through_the_drenched_part_of_a_pack(on_a_map):
    assert m6.coursing_hits(3.5, 0.5, 6) == 1.75 and m6.coursing_hits(100, 1, 6) == 7
    build = FakeBuild()
    build.stats = {"TotalDPS": 2000.0, "CombinedDPS": 2000.0, "Speed": 2.0}
    main = models.Skill("Lightning Arrow", group=1, attack=True)
    mods, notes = m6.coursing(build, PART, 1.0, "a storm", None, 1.0, 0.0, main)
    assert mods == [] and len(notes) == 1
    wet = (2.3 / 4) ** 2
    assert notes[0][objective.CLEAR_ADDED_NOTE] == pytest.approx(1.0 * 3.5 * wet * 300)
    assert notes[0][models.AILMENT_USES] == {"Coursing Current": pytest.approx(1.0 * 3.5 * wet * 0.2)}
    assert m6.coursing(build, PART, 0.0, "none", None, 1.0, 0.0, main)[1][0][objective.CLEAR_ADDED_NOTE] == 0.0
    assert m6.coursing(build, PART, 1.0, "x", None, 1.0, 0.0, main, {m6.COURSING_ENTRY}) == ([], [])


# --- U89: a charm used on killing a Rare, and Rite of Passage's Spirit ------------------------------------------------------------
GOLDEN = "Rarity: Unique\nRite of Passage\nGolden Charm\nUsed when you kill a Rare or Unique enemy\nPossessed by Spirit Of The Owl for 20 seconds on use"


@pytest.mark.parametrize("game", ["27491293", "27643583"])
def test_the_spirits_buffs_are_the_games_own(game):
    import json
    import re

    folder = next((q for q in sorted((ROOT / "data").glob(f"*{game}")) if (q / "tables" / "KeywordPopups.json").is_file()), None)
    if folder is None:
        pytest.skip(f"no export of game {game} here")
    rows = {r["Id"]: r["Definition"] for r in json.loads((folder / "tables" / "KeywordPopups.json").read_text(encoding="utf-8"))}
    for name, buffs in m6.SPIRITS.items():
        said = re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", rows[f"SpiritOfThe{name}PossessedPlayer"]).split("\r\n")[0]
        numbers = sorted(float(n) for n in re.findall(r"\d+", said))
        ours = [v for _, v in buffs]
        # (one number can stand for two buffs: the Ox's "60% increased Elemental Ailment Threshold and Armour"; the Wolf's
        # Armour Break is the one number not read)
        assert set(numbers) - {3.0 if name == "Wolf" else None} == set(ours), (name, said)


def test_a_golden_charm_is_used_at_the_rares_killed_and_never_beside_a_boss():
    from builder.search import flasks

    info = {"kind": "Charm", "duration": 1.0, "chargesUsed": 20, "chargesMax": 80}
    lone, on_map = flasks.Charges(charm=100.0), flasks.Charges(charm=100.0, rare_kills=0.25)
    assert flasks.uptime(info, lone, None, GOLDEN) == 0.0 and flasks.uses_per_second(info, lone, GOLDEN, None)[0] == 0.0
    uses, how = flasks.uses_per_second(info, on_map, GOLDEN, None)
    assert uses == pytest.approx(0.25 / 1.25) and "Rare monsters killed" in how
    assert flasks.uptime(info, on_map, None, GOLDEN) == pytest.approx(0.2)
    assert flasks.charm_charges_used([(info, GOLDEN)], lone)[0] == 0.0 < flasks.charm_charges_used([(info, GOLDEN)], on_map)[0]


def test_the_rares_of_a_maps_kills(on_a_map, monkeypatch):
    assert packs.rare_kills(FakeBuild(), 2.0) == pytest.approx(0.25)
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    assert packs.rare_kills(FakeBuild(), 2.0) == 0.0


def test_one_spirit_at_a_time():
    assert m6.spirit_shares([("Owl", 0.4)], False) == {"Owl": 0.4}
    both = m6.spirit_shares([("Owl", 1.0), ("Stag", 1.0)], False)
    assert both == {"Owl": 0.5, "Stag": 0.5}
    always = m6.spirit_shares([], True)
    assert set(always) == set(m6.SPIRITS) and sum(always.values()) == pytest.approx(1.0)
    assert m6.spirit_shares([("Owl", 0.0)], False) == {}


def test_rite_of_passage_gives_its_spirit_on_a_map_and_pragmatism_a_random_one_all_the_time(monkeypatch):
    from builder.search import flasks

    build = FakeBuild(answers={"flaskData": {"results": [{"kind": "Charm"}]}},
                      equipped={"Charm 1": SimpleNamespace(name="Rite of Passage", raw=GOLDEN)})
    monkeypatch.setattr(flasks.Charges, "of", classmethod(lambda cls, b: flasks.Charges()))
    monkeypatch.setattr(flasks, "uses_per_second", lambda info, gain, raw, pool: (0.025, "said"))
    mods, notes = m6.possessed(build, [])
    assert models.line("Gain 1% of Damage as Extra Cold Damage", 10.0) in mods and "Owl 50%" in notes[0]["value"]
    monkeypatch.setattr(flasks, "uses_per_second", lambda info, gain, raw, pool: (0.0, "a lone boss"))
    mods, notes = m6.possessed(build, [])
    assert mods == [] and "never" in notes[0]["value"]
    wild = "You are Possessed by random Azmeri Spirits, changing every 20 seconds"
    mods, notes = m6.possessed(FakeBuild(equipped={}), [wild])
    assert sum(m["scale"] for m in mods if m["line"] == "1% increased Skill Speed") == pytest.approx(3 * 10 / 9, abs=1e-3)
    assert m6.possessed(FakeBuild(equipped={}), []) == ([], [])
    assert m6.possessed(build, ["Possessed by Spirit Of The Boar"]) == ([], [])  # (Edyrn's Tusks' own entry)
    assert m6.possessed(FakeBuild(equipped={}), [wild], {m6.POSSESSED_ENTRY}) == ([], [])


def test_the_oxs_slowing_potency_goes_to_our_own_readers_not_to_pob():
    """(TRAIN193A, real PoB: the bridge stopped every build with Pragmatism and Rite of Passage on this line.)"""
    from builder.search import assumptions, recovery

    wild, build = "You are Possessed by random Azmeri Spirits, changing every 20 seconds", FakeBuild(equipped={})
    mods, notes = m6.possessed(build, [wild])
    assert not [m for m in mods if "Slowing Potency" in m.get("line", "")]
    assert "50% reduced Slowing Potency" in notes[0]["basis"]
    texts, how = assumptions.charm_slow_texts(build, [wild])
    (hit,) = [m for t in texts if (m := recovery.SLOW_POTENCY.match(t))]
    assert float(hit.group(1)) == pytest.approx(50 / 9, abs=0.01) and hit.group(2) == "reduced" and how == ""
    assert assumptions.charm_slow_texts(build, [wild], {m6.POSSESSED_ENTRY})[0] == [wild]
    assert assumptions.charm_slow_texts(build, ["12% increased Damage"]) == (["12% increased Damage"], "")


def test_pob_reads_every_spirit_line_we_hand_it():
    """Each buff's wording in PoB's own cache, at any number: read whole (nothing left over). The Ox's Slowing Potency isn't. Two have
    no row there: PoB's parser takes them as they come (TRAIN193A gave each line to the real engine, 24 Dec: both read)."""
    import re

    from builder.ledger.coverage import POB_SRC

    cache = (POB_SRC / "Data" / "ModCache.lua").read_text(encoding="utf-8")
    unread, no_row = set(), set()
    for text in {t for buffs in m6.SPIRITS.values() for t, _ in buffs}:
        shape = re.escape(text).replace("1%", r"\d+(?:\.\d+)?%", 1)
        rows = re.findall(r'^c\["' + shape + r'"\]=(.*)$', cache, re.M)
        if not rows:
            no_row.add(text)
        elif not any(row.startswith("{{[1]=") and row.endswith(",nil}") for row in rows):
            unread.add(text)
    assert unread == {m6.OX_SLOW}
    assert no_row == {"1% increased Life Regeneration Rate", "1% reduced Damage taken"}


# --- U92: projectiles that miss a lone boss ---------------------------------------------------------------------------------------
CLEAR = {"Speed": 1.0, "ProjectileCount": 2.0, "PierceCount": 1.0, "ChainMax": 0.0, "ForkCountMax": 0.0, "AreaOfEffectRadius": 10.0}


def test_more_projectiles_reach_what_the_clear_score_gives_as_many():
    """Two projectiles and one more a use read as three; three more monsters' worth as that much reach."""
    three = objective.clear_estimate({**CLEAR, "ProjectileCount": 3.0}, 1e4)["targets"]
    chains = m6.extra_chains(CLEAR, 1.0, 0.0)
    assert objective.clear_estimate({**CLEAR, "LedgerCondChains": chains}, 1e4)["targets"] == pytest.approx(three)
    assert m6.extra_chains(CLEAR, 0.0, 0.0) == 0.0
    area = 1 + 7 * (10 / 40) ** 2
    assert m6.extra_chains(CLEAR, 0.0, 3.0) == pytest.approx(3 / (2 * area))


def test_the_notes_extras_come_off_once():
    notes = [{"label": "a", m6.PACK_PROJECTILES: 0.8}, {"label": "b", m6.PACK_TARGETS: 2.0}, {"label": "c"}, "text"]
    assert m6.pop_pack_extras(notes) == (0.8, 2.0) and m6.pop_pack_extras(notes) == (0.0, 0.0)
    assert notes[0] == {"label": "a"}


def test_monsters_in_one_line():
    assert m6.behind_in_line(0) == 1.0
    assert 1 > m6.behind_in_line(1) > m6.behind_in_line(2) > m6.behind_in_line(3) > 0
    assert m6.behind_in_line(1) == pytest.approx(1 - math.exp(-7 * 2 * math.pi / (16 * math.pi)))
    assert m6.in_the_blast(4.0) == 8.0 and m6.in_the_blast(1.0) == 0.5


def test_wildshards_and_primal_bounty_say_what_a_pack_gets():
    spark = models.Skill("Spark", group=1, spell=True)
    note = models.wildshards_note(spark, ["Wildshards I"])[0]
    assert note["value"] == "x1.000" and note[m6.PACK_PROJECTILES] == pytest.approx(0.2 * 8 * m6.NOVA_FACING)
    lines = ["Gain a Primal Owl Feather every 4 seconds, up to a maximum of 3"]
    arrow = models.Skill("Lightning Arrow", group=1, attack=True)
    mods, notes = models.primal_bounty_model(arrow, {"Projectile"}, lines, 1.0, 1)
    assert notes[0][m6.PACK_PROJECTILES] == pytest.approx(0.25 * 2)


def test_drillneck_returns_only_through_a_pack():
    arrow = models.Skill("Lightning Arrow", group=1, attack=True)
    drill = ["Attack Projectiles Return if they Pierced at least 3 times"]
    if not models.PIERCE_TIMES_RETURN.search(drill[0]):
        pytest.skip("Drillneck's line reads otherwise")
    bow = {"Attack", "Projectile"}
    assert models.return_model(drill, {"PierceCount": 3}, arrow, bow, [], {"Bow"})[0] == []
    mods, notes = models.return_model(drill, {"PierceCount": 3}, arrow, bow, [], {"Bow"}, pack=True)
    assert mods[0]["scale"] == pytest.approx(100 * m6.behind_in_line(2), abs=1e-3) and "map" in notes[0]["label"]
    assert models.return_model(drill, {"PierceCount": 2}, arrow, bow, [], {"Bow"}, pack=True)[0] == []


def test_double_visions_blast_behind_a_piercing_bolt_lands_in_the_pack():
    from builder.search import conditions

    texts = ["When you reload, triggers Gemini Surge to alternately", "gain 6 Cold Surges or 6 Fire Surges"]
    gemini, main = models.Skill("Gemini Surge", 3), models.Skill("Galvanic Shards", 1, attack=True)
    stats = {"FiringRate": 2.0, "BoltCount": 4, "ChanceToNotConsumeAmmo": 0, "Speed": 2.0, "PierceCount": 1}

    def rate(**kw):
        mods, _, groups = models.double_vision_model(texts, stats, [gemini, main], main, {"Projectile", "Attack"},
                                                     conditions.surge_rate, **kw)
        return {m["key"]: m["value"] for m in mods}["triggerRate"], groups

    assert rate() == (0, set())
    assert rate(pack=True) == (pytest.approx(2.0 * m6.behind_in_line(1), abs=1e-3), {3})


# --- U93: trap weapons ----------------------------------------------------------------------------------------------------------------
LEAD = ["Trap Rearm time is 4 seconds", "Traps have 100% Surpassing Chance to Rearm"]


def test_a_rearmed_trap_needs_its_target_still_there():
    assert m6.rearm_wait("Fire Trap", LEAD, 0.0, None, 1.0) == (1.0, 1.0, 4.0)
    assert m6.rearm_wait("Fire Trap", LEAD, 0.0, None, 0.0)[0] == 0.5
    assert m6.rearm_wait("Fire Trap", LEAD, 0.35, 135.0, 0.5)[0] == pytest.approx((1 + 1.35 / 2) / 2.35)
    assert m6.rearm_wait("Fire Trap", LEAD[1:], 0.0, None, 0.0) == (1.0, 1.0, 0.0)  # (no rearm time given: as before)


def test_the_rearm_time_in_a_map_pack_and_on_a_boss(on_a_map, monkeypatch):
    from builder.search import bosses

    trap, build = models.Skill("Fire Trap", group=1), FakeBuild(answers={"stats": {"AreaOfEffectRadius": 20}})
    mods, notes = m6.trap_rearm(build, trap, {"ThrowsTrap"}, LEAD, {}, 0.0, None)
    assert mods[0]["value"] == pytest.approx(100 * ((1 + 0.2) / 2 - 1), abs=1e-3)  # (a fight of 5 s: a fifth in time)
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    monkeypatch.setattr(bosses, "still_there", lambda stats, radius, delay: (0.6, f"{radius:g} m, {delay:g} s"))
    mods, notes = m6.trap_rearm(build, trap, {"TriggeredByTrap"}, LEAD, {}, 0.0, None)
    assert mods[0]["value"] == pytest.approx(-20.0) and "2 m, 4 s" in notes[0]["basis"]
    assert m6.trap_rearm(build, models.Skill("Spark", group=1), {"Spell"}, LEAD, {}, 0.0, None) == ([], [])
    assert m6.trap_rearm(build, trap, {"ThrowsTrap"}, [], {}, 0.0, None) == ([], [])


def test_a_snare_trap_beside_a_melee_main(monkeypatch):
    from builder.search import assumptions

    monkeypatch.setattr(assumptions, "_skill_hits", lambda *a, **k: (0.25, {}))
    build = FakeBuild(groups=[{"index": 1, "enabled": True, "skills": [{"name": "Boneshatter"}]},
                              {"index": 2, "enabled": True, "skills": [{"name": "Fire Trap"}]}],
                      equipped={"Weapon 2": SimpleNamespace(raw="Hook Trap\nSnares targets Hit")},
                      ctx=SimpleNamespace(gems={"Fire Trap": {"skillTypes": ["ThrowsTrap"]}}))
    main = models.Skill("Boneshatter", group=1, attack=True, melee=True)
    mods, notes = m6.snared(build, main, [], {"CurrentShock": 25}, {})
    # (TRAIN193A) on the enemy, for Melee Hits: PoB adds it to the Shock, and no Bleed or Ignite is built from it
    assert mods[0]["value"] == pytest.approx(20 * (1 - math.exp(-1)), abs=1e-3)
    assert (mods[0]["name"], mods[0]["type"], mods[0]["enemy"], mods[0]["hitOnly"], mods[0]["modFlags"]) == (
        "DamageTaken", "INC", True, True, ["Melee"]) and "skill" not in mods[0]
    assert notes[0]["value"] == f"{20 * (1 - math.exp(-1)) / 1.25:.1f}% more"
    real = PoBLike({"CurrentShock": 25.0}, groups=build.groups(), equipped=build.equipped, ctx=build.ctx)
    assert m6.snared(real, main, [], {"Speed": 1.0}, {})[0] == mods  # (a caller whose stats hold no Shock: it is asked for)
    assert m6.snared(build, models.Skill("Spark", group=1), [], {"CurrentShock": 0}, {}) == ([], [])
    build.equipped = {}
    assert m6.snared(build, main, [], {}, {}) == ([], [])


def test_a_trap_weapons_spreading_ignites_are_read_on_maps():
    from builder.preview import traps

    (line,) = traps.TRAP_IMPLICITS_10["Brazier Trap"]
    assert models.IGNITE_SPREAD.match(line).group(1) == "you inflict"


# --- U94: Covenant of K'Tash on Kill ----------------------------------------------------------------------------------------------
@BOTH
def test_ktash_feeds_souls_only_where_something_dies(export, game):
    export(game)
    assert m6.ktash_on_kill(20, 0.67, 1.0, 15.0, 10.0, 0.0, 3000.0)[0] == []  # (a lone boss)
    mods, how = m6.ktash_on_kill(20, 10 / 15, 1.0, 15.0, 10.0, 2.0, 3000.0)
    shield = next(m for m in mods if m.get("name") == "EnergyShieldRecovery")
    assert shield["value"] == pytest.approx(0.01 * 3000 * 2.0 * 10 / 15)
    speed = next(m for m in mods if m.get("line") == "Minions have 1% increased Skill Speed")
    assert 30 < speed["scale"] <= 50 and "kills a second" in how


def test_ktash_souls_grow_with_kills_and_with_standing_in_it():
    few, many = m6.ktash_souls(0.5, 1.0, 15.0, 10.0), m6.ktash_souls(4.0, 1.0, 15.0, 10.0)
    assert 0 < few < many <= 50
    assert m6.ktash_souls(4.0, 0.3, 15.0, 10.0) < many
    assert m6.ktash_souls(4.0, 0.0, 15.0, 10.0) == 0.0 == m6.ktash_souls(0.0, 1.0, 15.0, 10.0)
    assert m6.ktash_souls(100.0, 1.0, 10.0, 10.0) == pytest.approx(50, abs=1.0)  # (always on, a horde: the cap)


def test_ktash_reads_no_shield_as_none():
    mods, _ = m6.ktash_on_kill(20, 0.5, 1.0, 20.0, 10.0, 1.0, 0.0)
    assert not [m for m in mods if m.get("name") == "EnergyShieldRecovery"] and mods


def test_energy_shield_on_kill_is_income_where_something_dies():
    from builder.search import recovery

    income = recovery.Income()
    recovery.on_kill(income, {"EnergyShieldOnKill": 20.0}, [], 1.5)
    assert income.rates["EnergyShieldOnEventRecovery"] == pytest.approx(30.0)
    lone = recovery.Income()
    recovery.on_kill(lone, {"EnergyShieldOnKill": 20.0}, [], 0.0)
    assert lone.rates["EnergyShieldOnEventRecovery"] == 0.0


# --- U106: Haemorrhage ruptures other skills' Bleeding ------------------------------------------------------------------------------
def gore_build(row, best=100.0, stats=None):
    groups = [{"index": 1, "gems": [{"name": "Haemorrhage"}]}, {"index": 2, "gems": [{"name": "Rake"}]}]
    seen = {"Speed": 2.0, "HitChance": 100.0, "BleedChancePerHit": 0.0, "MainHand.PhysicalHitAverage": 1000.0, **(stats or {})}
    return FakeBuild(stats={"SkillDPS": [{"name": "Best Bleed DPS", "dps": best, "count": 1}]}, groups=groups, answers={
        "stats": seen, "groups": {"groups": groups}, "useRates": {"rates": [row] if row else []},
        "activeSkills": {"skills": [{"name": "Haemorrhage", "levelStats": {
            "apply_ruptured_bleeding_as_%_of_physical_damage_dealt": 200.0}}]},
        "setRates": {"sets": [{"label": "Normal Strikes", "AverageDamage": 1000.0}, {"label": "Explosion", "AverageDamage": 500.0}]}})


RAKE = {"index": 2, "name": "Rake", "triggered": True, "speed": 0.5, "HitChance": 100.0, "BleedChancePerHit": 100.0, "BleedDPS": 100.0,
        "BleedDuration": 5.0}


def test_haemorrhage_ruptures_another_skills_bleeding():
    from builder.preview import rupture

    main = models.Skill("Haemorrhage", group=1, attack=True)
    mods, notes = rupture.rupture_model(gore_build(RAKE), main)
    # 0.5 Bleeds a second of 5 s and 100 DPS: 1.5 of each 2.5 were lost; each is drained by one Hit (500 of up to 2,667 damage)
    assert notes[0]["entry"] == rupture.RUPTURE_ENTRY and notes[0]["value"] == f"{150 + 0.5 * 500:,.1f} DPS"
    assert len(mods) == 2
    mods, notes = rupture.rupture_model(gore_build(None), main)
    assert mods == [] and notes[0]["value"] == 0 and "can't cause Bleeding" in notes[0]["basis"]
    assert rupture.rupture_model(gore_build(RAKE), models.Skill("Rake", group=2, attack=True)) == ([], [])


def test_haemorrhage_hits_only_in_its_share_of_your_time(monkeypatch):
    """(TRAIN193A C, real PoB: +87,427 beside a pressed Sword Slash, where +28,428 is right.)"""
    from builder.preview import rupture
    from builder.search import assumptions

    main, often = models.Skill("Haemorrhage", group=1, attack=True), {**RAKE, "speed": 20.0}
    full = rupture.rupture_model(gore_build(often), main)[1][0]
    build = gore_build(often)
    build.objective = SimpleNamespace(busy=lambda: 0.0)
    monkeypatch.setattr(assumptions, "main_time_share", lambda b, m, **kw: 0.317)
    shared = rupture.rupture_model(build, main)[1][0]
    assert "2.00 a second" in full["basis"] and "0.63 a second" in shared["basis"]


# --- Ancestral Warrior Totem: 3 Endurance Charges a totem ---------------------------------------------------------------------------
def warriors(**kw):
    return [models.Skill(m6.WARRIOR, group=3, totem_limit=10, totem_limit_own=10, melee=True, **kw),
            models.Skill("Boneshatter", group=3, attack=True, melee=True, by_totem=True)]


def warrior_build(stats=None, **kw):
    groups = [{"index": 3, "gems": [{"name": m6.WARRIOR}, {"name": "Boneshatter"}],
               "skills": [{"name": m6.WARRIOR}, {"name": "Boneshatter"}]}]
    return FakeBuild(groups=groups, ctx=SimpleNamespace(request=SimpleNamespace(boss=None)), answers={
        "stats": {"EnduranceChargesMax": 3.0, **(stats or {})},
        "useRates": {"rates": [{"index": 3, "active": 1, "totemDuration": 8.0, "totemPlacementTime": 0.5}]}}, **kw)


@BOTH
def test_the_warrior_totems_numbers_are_the_exports(export, game):
    export(game)
    assert live_stats.value("AncestralWarriorTotemPlayer", "active_skill_requires_X_endurance_charges", 0) == m6.WARRIOR_CHARGES
    assert live_stats.value("AncestralWarriorTotemPlayer", "non_modifiable_totem_limit", 0) == 10


def test_without_endurance_charges_there_is_no_warrior_totem():
    """(TRAIN193A G, real PoB: 40,306 DPS with no source of charges.)"""
    main = warriors()[0]
    mods, (note,) = m6.warrior_totems(warrior_build(), warriors(), main, [])
    assert [(m["skill"], m["scale"], m["group"]) for m in mods] == [("Boneshatter", -100.0, 3)] and note["value"] == 0
    assert "makes none" in note["play"]
    asked = warrior_build(charge_wanted={"Endurance": {m6.WARRIOR: 3.75}}, charge_flow={})  # (the charge model ran: no source)
    assert m6.warrior_totems(asked, warriors(), main, [])[1][0]["value"] == 0
    assert m6.warrior_totems(warrior_build(), warriors(), main, [], {m6.WARRIOR_ENTRY}) == ([], [])


def test_a_warrior_totem_without_its_charges_takes_none_of_your_time(monkeypatch):
    """(TRAIN193A, 24 Dec, real PoB: 0.639 placements a second charged where one charge a second pays for 0.333.)"""
    from builder.search import assumptions

    def deaths(build, found, main, stats, texts, out=None):
        out.update(rows={m6.WARRIOR: {"totemPlacementTime": 0.5}}, each={m6.WARRIOR: 0.64})
        return 0.64, ""

    monkeypatch.setattr(assumptions, "totem_deaths", deaths)
    monkeypatch.setattr(models, "PLAYER_TIME", True)
    main, build = warriors()[1], warrior_build()
    place = lambda: assumptions.Assumptions.main_totem_placing(build, warriors(), main, {}, [])  # noqa: E731
    assert place()[0] == pytest.approx(0.32)  # (no charge model ran: the totem's own limit, as before)
    m6.warrior_totems(build, warriors(), main, ["Gain an Endurance Charge every second"])
    assert build.warrior_paid == {3: pytest.approx(1 / 3)} and place()[0] == pytest.approx(0.5 / 3)
    m6.warrior_totems(build, warriors(), main, [])
    assert place() == (0.0, f"{m6.WARRIOR}: no Endurance Charges, so none is placed")


def test_the_charges_that_reach_it_set_how_many_warrior_totems_stand():
    main = warriors()[0]
    line = "Gain an Endurance Charge every second"
    mods, (note,) = m6.warrior_totems(warrior_build(), warriors(), main, [line])  # (before the charge model ran: the lines)
    assert note["value"] == pytest.approx(8 / 3, abs=0.01) and mods[0]["scale"] == pytest.approx(100 * (8 / 3 - 1), abs=0.01)
    # beside another spender: what is left for it
    shared = warrior_build(charge_wanted={"Endurance": {m6.WARRIOR: 3.0, "Perfect Strike": 1.0}}, charge_flow={"Endurance": (1.0, "x")})
    assert m6.warrior_totems(shared, warriors(), main, [line])[1][0]["value"] == pytest.approx(0.75 / 3 * 8)
    rich = warrior_build(charge_wanted={"Endurance": {m6.WARRIOR: 99.0}}, charge_flow={"Endurance": (99.0, "x")})
    assert m6.warrior_totems(rich, warriors(), main, [])[1][0]["value"] == 10.0  # (its limit)
    # beside another main skill: one placed at most
    side = warrior_build(charge_wanted={"Endurance": {m6.WARRIOR: 99.0}}, charge_flow={"Endurance": (99.0, "x")})
    assert m6.warrior_totems(side, warriors(), models.Skill("Spark", group=1), [])[0] == []


def test_ancestral_bond_needs_no_charges_but_spirit():
    main = warriors()[0]
    bond = ["No Charge requirement for placing Totems", "Totems reserve 75 Spirit each"]
    got = m6.warrior_totems(warrior_build({"SpiritUnreserved": 160.0}), warriors(), main, bond)[1][0]
    assert got["value"] == 3.0


def test_the_warrior_totem_asks_three_charges_a_placement():
    build = warrior_build()
    assert m6.warrior_asks(build, 2.0) == 6.0
    m6.warrior_totems(build, warriors(), warriors()[0], [])
    assert m6.warrior_asks(build, 2.0) == pytest.approx(3 * 10 / 8)  # (its limit re-placed each 8 s)


def test_a_totems_heavy_stuns_make_you_no_charge(monkeypatch):
    from builder.search import r10_mechc2

    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats, *a: (0.2, "said"))
    mine = {"_main_skill": "Boneshatter"}
    assert r10_mechc2.boneshatter_charge_gains("Endurance", mine)[0][2][0] == pytest.approx(0.6)
    assert r10_mechc2.boneshatter_charge_gains("Endurance", {**mine, "TotemLife": 900.0})[0][2][0] == 0.0


def test_the_rupture_limit_and_the_gore_explosions_hold():
    from builder.preview import rupture

    assert rupture.rupture_limit(200.0) == rupture.rupture_limit(400.0) == rupture.rupture_limit(0.0) == rupture.LIMIT
    assert rupture.rupture_limit(220.0) == rupture.rupture_limit(420.0) == pytest.approx(rupture.LIMIT + 0.2)
    many = rupture.explosions_a_second(2.0, 0.5, 5.0, 10_000.0, 100.0)  # (a big Bleed: every Hit finds it)
    assert many == 2.0 and rupture.explosions_a_second(2.0, 0.5, 5.0, 100.0, 100.0) == pytest.approx(0.5)
    assert rupture.explosions_a_second(2.0, 0.0, 5.0, 100.0, 100.0) == 0.0


@BOTH
def test_haemorrhage_cannot_bleed_in_the_exports(export, game):
    from builder.preview import rupture

    export(game)
    assert live_stats.value("HaemorrhagePlayer", rupture.RUPTURE_STAT, -1) in (200, 400)


# --- U105: monsters on Full Life, on a map ----------------------------------------------------------------------------------------
def test_one_hit_a_monster_finds_it_on_full_life():
    assert m6.full_life_hits(100.0, {"Normal": 1.0}, {"Normal": 100.0}) == 1.0  # (every Hit kills: every Hit is a first Hit)
    assert m6.full_life_hits(25.0, {"Normal": 1.0}, {"Normal": 100.0}) == pytest.approx(0.25)
    mixed = m6.full_life_hits(100.0, {"Normal": 0.5, "Rare": 0.5}, {"Normal": 100.0, "Rare": 900.0})
    assert mixed == pytest.approx((0.5 + 0.5) / 5)  # (2 first Hits of 10)
    assert m6.full_life_hits(0.0, {"Normal": 1.0}, {"Normal": 100.0}) == 0.0


def test_opening_blows_go_on_to_each_raritys_threshold():
    one = m6.full_life_hits(10.0, {"Normal": 1.0}, {"Normal": 100.0}, wider=1.0)
    assert one == pytest.approx(0.4)  # (Hits at 100, 90, 80 and 70 of 100: 65 or higher)
    assert m6.full_life_hits(10.0, {"Rare": 1.0}, {"Rare": 100.0}, wider=1.0) == pytest.approx(0.2)  # (100 and 90)
    assert m6.full_life_hits(10.0, {"Normal": 1.0}, {"Normal": 100.0}, wider=2.0) == pytest.approx(0.8)
    assert m6.full_life_hits(10.0, {"Normal": 1.0}, {"Normal": 100.0}) < one


class PoBLike(FakeBuild):
    """A build as the real one hands its numbers over: `stats` holds the score's own fields alone, the rest has to be asked for."""
    def __init__(self, pob, **kw):
        from builder.search import objective

        super().__init__(**kw)
        self.pob = pob
        self.stats = {k: v for k, v in pob.items() if k in (*objective.BASE_FIELDS, "SkillDPS", "TotalDot")}

    def call(self, name, **kw):
        return {f: self.pob[f] for f in kw["fields"] if f in self.pob} if name == "stats" else super().call(name, **kw)


ONE_HIT = {"CombinedDPS": 35e3, "Speed": 2.0, "HitChance": 50.0}


def test_the_damage_a_hit_is_read_on_a_build_whose_own_stats_have_no_hit_rate(on_a_map):
    """(TRAIN193A, real PoB, 24 Dec: 0 in every build, so no Mark's buff and no full-Life line ever counted on a map.)"""
    build = PoBLike(ONE_HIT, boss_stats=on_a_map)
    assert "Speed" not in build.stats and "HitChance" not in build.stats
    assert missing4.damage_a_hit(build) == missing4.mark_adds(build, {})["per_hit"] == pytest.approx(35e3)
    assert missing4.damage_a_hit(PoBLike({**ONE_HIT, packs.USE_SHARE: 0.5})) == pytest.approx(70e3)  # (half its uses paid for)
    build.main_hits_per_use = 5.0
    assert missing4.damage_a_hit(build) == pytest.approx(7e3)
    minion = PoBLike({**ONE_HIT, "Minion.CombinedDPS": 90e3, "Minion.Speed": 3.0})
    assert missing4.damage_a_hit(minion) == pytest.approx(30e3)
    assert missing4.damage_a_hit(PoBLike({**ONE_HIT, "LedgerNoHit": 1})) == 0.0 == missing4.damage_a_hit(FakeBuild())


def test_a_map_reads_the_packs_and_a_boss_reads_nothing_here(on_a_map, monkeypatch):
    build = PoBLike(ONE_HIT, boss_stats=on_a_map)
    share, how, fight = m6.full_life_on_a_map(build)
    assert 0 < share < 1 and fight == 5.0 and how.startswith("on a map")
    assert m6.full_life_on_a_map(build, opening=True)[0] >= share
    assert m6.full_life_on_a_map(build, only_over_time=True)[0] == 0.0
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    assert m6.full_life_on_a_map(build) is None


def test_the_conditions_round_takes_a_maps_share_without_probing(on_a_map):
    from builder.search import conditions

    me = conditions.Conditions.__new__(conditions.Conditions)
    me.build = PoBLike(ONE_HIT, boss_stats=on_a_map,
                       ctx=SimpleNamespace(gems={"Intense Agony": {"grantedEffectId": "SupportIntenseAgonyPlayer"}}))
    share, how = me._enemy_full_life(["30% increased Damage with Hits against Enemies that are on Full Life"], {})
    assert 0 < share < 1 and me.full_life_fight == 5.0
    value, said, *_ = conditions._enemy_full_life([], {"_enemy_full_life": (share, how)})
    assert "monsters on Full Life" in said
    assert me._enemy_full_life([], {"Intense Agony": set()})[0] == 0.0  # (over time only: its first tick ends Full Life)


def test_what_a_first_hit_leaves_helps_the_rest_of_the_hits():
    from builder.search import conditions

    assert m6.after_the_first_hit(0.25, 100.0, 5.0) == pytest.approx(0.75)
    assert m6.after_the_first_hit(0.25, 1.0, 5.0) == pytest.approx(0.2)
    assert m6.after_the_first_hit(0.25, 0.0, 5.0) == 0.0 == m6.after_the_first_hit(1.0, 9.0, 5.0)
    stats = {"_main_types": {"Attack"}, "_enemy_full_life": (0.25, "on a map"), "_daze_fight_seconds": 100.0, "Speed": 1.0,
             "HitChance": 100.0, m6.FULL_LIFE_FIGHT: 4.0}
    line = ["Freezes targets with Opening Blows, no more than once per enemy"]
    on_map = conditions.opening_blow_frozen(line, stats)
    assert on_map[0] == pytest.approx(min(0.75, on_map[2] / 4.0)) and on_map[0] > 0.5
    boss = conditions.opening_blow_frozen(line, {**stats, m6.FULL_LIFE_FIGHT: 0.0})
    assert boss[0] < on_map[0]


# --- U96: alternate qualities nothing read --------------------------------------------------------------------------------------------
def alternate(name, stat, value, **kw):
    return FakeBuild(answers={"activeSkills": {"skills": [{"name": name, "levelStats": {stat: value}}]}}, **kw)


@BOTH
def test_the_alternate_qualities_are_the_exports(game):
    import json

    folder = next((q for q in sorted((ROOT / "data").glob(f"*{game}")) if (q / "tables" / "GrantedEffectQualityStats.json").is_file()),
                  None)
    if folder is None:
        pytest.skip(f"no export of game {game} here")
    read = lambda n: json.loads((folder / "tables" / f"{n}.json").read_text(encoding="utf-8"))  # noqa: E731
    ids = {r["_index"]: r["Id"] for r in read("Stats")}
    held = {ids[s]: v * 20 / 1000 for r in read("GrantedEffectQualityStats")
            for s, v in zip(r.get("AltStats") or [], r.get("AltStatValuesPermille") or [])}
    wanted = {m6.FLICKER_ALT: 30, m6.FIRE_TRAP_ALT: 30, m6.AWT_ALT: 6, m6.ANVIL_ALT: 25, m6.GRIM_ALT: 20, m6.VIPER_ALT: 30,
              m6.VOLLEY_POISONED: 6, m6.DETONATE_DAMAGE: 10}
    assert {s: held.get(s) for s in wanted} == wanted


def test_flicker_strikes_alternate_quality_is_mapped_on_the_full_life_box():
    text = (ROOT / "engine" / "data10_patch.lua").read_text(encoding="utf-8")
    at = text.index(f'["{m6.FLICKER_ALT}"]')
    assert 'mod("Damage", "MORE", nil, ModFlag.Hit' in text[at:at + 250] and 'var = "FullLife"' in text[at:at + 250]


def test_fire_traps_chaos_counts_while_the_target_is_engulfed():
    main = models.Skill("Fire Trap", group=1)
    build = alternate("Fire Trap", m6.FIRE_TRAP_ALT, 30.0)
    mods, notes = m6.alternates(build, main, {}, (0.5, "Baited", False), [])
    assert [m["value"] for m in mods] == [15.0] and notes
    assert m6.alternates(build, main, {}, None, [])[0] == []  # (nothing Engulfs it: 0, said)
    assert m6.alternates(alternate("Fire Trap", "x", 1.0), main, {}, (0.5, "", False), []) == ([], [])


def test_pestilent_volleys_wider_blast_needs_poison_and_a_pack(on_a_map, monkeypatch):
    main = models.Skill("Pestilent Volley", group=1)
    stats = {"AreaOfEffectRadius": 14.0, "ProjectileCount": 3.0}
    build = alternate("Pestilent Volley", m6.VOLLEY_POISONED, 10.0, boss_stats=on_a_map, ailment_uptimes={"Poisoned": 0.5})
    (note,) = m6.alternates(build, main, stats, None, [])[1]
    assert note[m6.PACK_TARGETS] == pytest.approx(3 * 7 * ((2.4 / 4) ** 2 - (1.4 / 4) ** 2) * 0.5)
    build.ailment_uptimes = {"Poisoned": 0.0}
    assert m6.alternates(build, main, stats, None, [])[1][0][m6.PACK_TARGETS] == 0.0
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    assert m6.alternates(build, main, stats, None, []) == ([], [])


def test_detonates_bonuses_need_calculated_traps():
    main = models.Skill("Explosive Trap", group=1)
    build = FakeBuild(answers={"activeSkills": {"skills": [
        {"name": "Detonate", "levelStats": {m6.DETONATE_DAMAGE: 10.0, m6.DETONATE_AREA: 30.0}}]}})
    trap = {"index": 1, "enabled": True, "gems": [{"name": "Explosive Trap"}, {"name": "Calculated Traps"}]}
    detonate = {"index": 2, "enabled": True, "gems": [{"name": "Detonate"}]}
    mods, notes = m6.alternates(build, main, {}, None, [trap, detonate])
    assert sorted((m["name"], m["value"]) for m in mods) == [("AreaOfEffect", 30.0), ("Damage", 10.0)] and len(notes) == 1
    assert m6.alternates(build, main, {}, None, [{**trap, "gems": trap["gems"][:1]}, detonate]) == ([], [])
    assert m6.alternates(build, main, {}, None, [trap]) == ([], [])


def test_grim_bargains_critical_hits_below_maximum_darkness():
    assert m6.below_maximum(20.0, 30.0) == 1.0 and m6.below_maximum(60.0, 30.0) == pytest.approx(0.5)
    build = alternate("Grim Bargain", m6.GRIM_ALT, 20.0)
    assert [m["value"] for m in m6.grim_crit(build, "Snap", 60.0, 30.0)] == [10.0]
    assert m6.grim_crit(alternate("Grim Bargain", "x", 1.0), "Snap", 60.0, 30.0) == []


def test_the_anvil_and_the_warrior_totem_read_their_own_stats():
    assert m6.anvil_alternate({"levelStats": {m6.ANVIL_ALT: 75.0}}) == 25.0
    assert m6.anvil_alternate({"levelStats": {m6.ANVIL_ALT: 50.0}}) == 0.0 == m6.anvil_alternate({})
    build = warrior_build(charge_wanted={"Endurance": {m6.WARRIOR: 3.75}}, charge_flow={"Endurance": (0.6, "a line")})
    mods, notes = m6.warrior_totems(build, warriors(level_stats={m6.AWT_ALT: 6.0}), warriors()[0], [])
    assert mods[-1]["scale"] == pytest.approx(6.0 * 1.6) and mods[-1]["group"] == 3 and len(mods) == 2  # (1.6 totems, not PoB's 10)
    assert notes[-1]["entry"] == m6.ALT_ENTRY


def test_a_second_serpent_counts_on_map_packs(on_a_map, monkeypatch):
    from builder.search import r10_gemr1 as g

    main = SimpleNamespace(name=g.VIPERS_BITE, group=1, stat_set="Strike")
    stats = {"HitChance": 100.0, "Speed": 2.0, "EnemyAilmentThreshold": 10.0, "CombinedDPS": 1000.0, "_main_share": 1.0}
    sets = [{"label": "Strike", "Speed": 2.0, "PoisonDuration": 2.0, "PoisonStackPotential": 5.0, "PoisonStacksMax": 1.0,
             "PoisonDPS": 500.0, "TotalDPS": 500.0},
            {"label": "Serpent", "AverageDamage": 100.0, "PoisonStackPotential": 1.0, "PoisonStacksMax": 1.0, "PoisonDPS": 50.0,
             "PoisonDuration": 2.0, "TotalDPS": 200.0}]
    build = alternate(g.VIPERS_BITE, m6.VIPER_ALT, 30.0, boss_stats=on_a_map)
    _, added, (note,) = g.vipers_bite(build, main, stats, "Strike", sets)
    assert added > 0 and note[m6.PACK_TARGETS] == pytest.approx(0.3 * added / (1000.0 + added))
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    assert m6.PACK_TARGETS not in g.vipers_bite(build, main, stats, "Strike", sets)[2][0]


# --- U96, the second half: alternate qualities our code named but typed at the plain number --------------------------------------
@BOTH
def test_the_named_alternate_qualities_are_the_exports(game):
    import json

    folder = next((q for q in sorted((ROOT / "data").glob(f"*{game}")) if (q / "tables" / "GrantedEffectQualityStats.json").is_file()),
                  None)
    if folder is None:
        pytest.skip(f"no export of game {game} here")
    read = lambda n: json.loads((folder / "tables" / f"{n}.json").read_text(encoding="utf-8"))  # noqa: E731
    ids = {r["_index"]: r["Id"] for r in read("Stats")}
    held = {ids[s]: v * 20 / 1000 for r in read("GrantedEffectQualityStats")
            for s, v in zip(r.get("AltStats") or [], r.get("AltStatValuesPermille") or [])}
    wanted = {m6.NOVA_ALT: 10, m6.FLURRY_ALT: 2, m6.WET_ALT: 20, m6.DISK_ALT: 1, m6.SUNDER_ALT: 10, m6.SHARD_MS: 4000,
              m6.SCRAP_ALT: 15, m6.AWE_GLORY: 10, "ghost_dance_max_stacks": 1, "number_of_tornados_allowed": 1,
              "companion_maximum_life_+%": 20}
    assert {s: held.get(s) for s in wanted} == wanted


def test_a_circle_of_eight_reaches_a_pack_not_a_lone_boss(on_a_map, monkeypatch):
    main = models.Skill("Fireball", group=1)
    build = alternate("Fireball", m6.NOVA_ALT, 10.0, boss_stats=on_a_map)
    (note,) = m6.alternates(build, main, {}, None, [])[1]
    assert note[m6.PACK_PROJECTILES] == pytest.approx(0.8 * m6.NOVA_FACING)
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: False)
    assert m6.alternates(build, main, {}, None, []) == ([], [])


def test_tempest_flurrys_final_strike_hits_more_of_a_pack(on_a_map):
    sets = [{"label": "Normal Strikes", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Third Strike", "TotalDPS": 100.0, "Speed": 1.0},
            {"label": "Fourth Strike", "TotalDPS": 300.0, "Speed": 1.0}]
    assert m6.final_strike_share(sets) == pytest.approx(300 / 800)  # (1 + 1 + 3 x 1 + 3)
    assert m6.final_strike_share([]) == 0.0
    build = alternate("Tempest Flurry", m6.FLURRY_ALT, 2.0, boss_stats=on_a_map)
    build.answers["setRates"] = {"sets": sets}
    (note,) = m6.alternates(build, models.Skill("Tempest Flurry", group=1), {}, None, [{"index": 1, "enabled": True}])[1]
    assert note[m6.PACK_TARGETS] == pytest.approx(0.75)


def test_sunder_and_wet_vines_read_their_own_value():
    plain, own = models.sundered_mods(0.5, "x")[0][0]["value"], models.sundered_mods(0.5, "x", 35.0)[0][0]["value"]
    assert own == pytest.approx(plain * 35 / 25) and models.sundered_mods(0.5, "x", 25.0)[0][0]["value"] == plain
    build = alternate("Thrashing Vines", m6.WET_ALT, 70.0, groups=[{"index": 1, "gems": [{"name": "Thrashing Vines"}]}])
    assert m6.wet_more(build) == {"Thrashing Vines": 70.0}
    assert m6.wet_more(FakeBuild(groups=[{"index": 1, "gems": [{"name": "Spark"}]}])) == {}


def test_a_fourth_sand_disk():
    from builder.search import mechr1

    build = alternate("Sand Scour", m6.DISK_ALT, 4.0)
    assert m6.more_disks(build, "Sand Scour") == 1.0 and m6.more_disks(build, "Cyclone") == 0.0
    assert m6.more_disks(alternate("Sand Scour", m6.DISK_ALT, 3.0), "Sand Scour") == 0.0
    three, four = mechr1.frenzy_disks("Sand Scour", 2.0, 1.0)[0], mechr1.frenzy_disks("Sand Scour", 2.0, 1.0, "", 1.0)[0]
    assert (three, four) == (3.0, 4.0)
    assert mechr1.add_count("Sand Scour", "Sand Disks", 1.0) == 4.0 and mechr1.add_count("Cyclone", "Sand Disks", 1.0) == 1.0


def test_a_second_tornado_hits_by_itself(monkeypatch):
    from builder.search import bosses

    monkeypatch.setattr(bosses, "stay_share", lambda boss, radius, life, moves=None: (1.0, "all of it"))
    one, _ = models.placed_skill_model("Tornado", 1.0, 8.0, 3.0, None, "x")
    two, notes = models.placed_skill_model("Tornado", 1.0, 8.0, 3.0, None, "x", limit=2.0)
    assert one == 1.0 and two == 2.0 and "Limit of 2" in notes[0]["basis"]
    assert models.placed_skill_model("Tornado", 0.15, 8.0, 3.0, None, "x", limit=2.0)[0] == pytest.approx(1.2)
    assert models.placed_skill_model("Solar Orb", 1.0, 10.0, 2.5, None, "x", limit=2.0)[0] == 1.0  # (as before)


def test_a_fourth_ghost_shroud_covers_more():
    from builder.search import recovery

    three, four = recovery.ghost_dance_share(4.0, 0.3), recovery.ghost_dance_share(4.0, 0.3, most=4)
    assert 0 < three <= four <= 1


def test_the_trap_and_companion_stats_are_mapped():
    text = (ROOT / "engine" / "data10_patch.lua").read_text(encoding="utf-8")
    assert '["trap_rearm_surpassing_%_chance"]' in text and '["companion_maximum_life_+%"]' in text


# --- What the real run found (TRAIN193A, 24 Dec) --------------------------------------------------------------------------------------
def test_the_plain_presence_holds_the_pack_you_stand_in():
    assert m6.pack_in_presence(4.0)[0] == 1.0 == m6.pack_in_presence(9.0)[0]
    assert m6.pack_in_presence(2.0)[0] == pytest.approx(0.25) and m6.pack_in_presence(0.0)[0] == 0.0


def test_a_contagion_main_that_gets_no_time_spreads_nothing(monkeypatch):
    sets = [{"TotalDot": 50e3, "Duration": 5.0, "Speed": 1.0, "AreaOfEffectRadius": 30.0}]
    build = mapping(monkeypatch, {"CombinedDPS": 50e3, "Speed": 1.0, "TotalDPS": 50e3}, sets=sets, groups=[PLAGUE_GROUP])
    main = SimpleNamespace(name="Contagion", group=1)
    read = {}
    for share in (1.0, 0.3, 0.0):
        monkeypatch.setattr(m6, "own_time", lambda b, m, s=share: s)
        read[share] = m6.on_packs(build, main, [], {"Contagion"})
    assert read[1.0][0] >= read[0.3][0] > 0
    assert float(read[0.3][1][0]["value"].split()[3]) > float(read[1.0][1][0]["value"].split()[3])  # (a pack takes longer)
    assert read[0.0][0] == 0.0 and read[0.0][1][0]["value"] == "0"


def test_a_slow_infernal_step_plays_its_uses_one_after_another():
    """TRAIN193A's build: 0.44 uses a second before its own Strikes."""
    assert missing4.step_uses(1.0) is None and missing4.step_uses(0.0) is None  # (a quick one holds 3 Flames)
    uses = missing4.step_uses(0.44)
    assert [n for n, _ in uses] == [1, 2, 3] and [t for _, t in uses] == pytest.approx([6.54, 9.74, 12.94], abs=0.01)
    assert [n for n, _ in missing4.step_uses(0.3)] == [1, 2] and [n for n, _ in missing4.step_uses(0.1)] == [1]


def test_a_slow_infernal_steps_numbers_do_not_move_with_its_own_mod(monkeypatch):
    from builder.search import conditions

    monkeypatch.setattr(conditions, "main_entry", lambda _build, _name, rows: rows[0])
    main = models.Skill(missing4.INFERNAL_STEP, group=1)
    seen = []
    for speed in (0.44, 0.08):  # (PoB's Speed before the model's own mod and with it: the same answer)
        build = FakeBuild(main_group=lambda: {"index": 1}, answers={
            "activeSkills": {"skills": [{"name": missing4.INFERNAL_STEP, "group": 1, "levelStats": {missing4.STEP_DAMAGE_STAT: 15}}]},
            "stats": {"Speed": speed, "FireResist": 75}, "setRates": {"sets": [{"Speed": 0.44}]}})
        build.sacrificial_flame = missing4.step_flames(build, {"Speed": speed})
        mods, _ = missing4.infernal_step_for(SimpleNamespace(build=build), main)
        seen.append({m["name"]: round(m["value"], 4) for m in mods if m.get("name")})
        assert 1 < build.sacrificial_flame[0] < 3 and 0 < build.sacrificial_flame[1] < 1
    assert seen[0] == seen[1]
    assert seen[0]["DPS"] == pytest.approx(700)  # (5, 8 and 11 Strikes: 8 a use)
    assert seen[0]["Damage"] == pytest.approx(15 * (5 * 1 + 8 * 2 + 11 * 3) / 24, abs=1e-3)
    assert seen[0]["LifeDegen"] == pytest.approx(3 / 29.22 * 400 * 2 * 0.25, rel=1e-3)


def test_an_ambush_build_with_grim_bargain_reads_through(monkeypatch):
    """The whole Ambush model with Grim Bargain held (its first version named a list before it was set: a crash no test saw)."""
    from builder.preview import duplicity, stealth
    from tests.test_news1_shadow import _assassin_build

    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.0, 0.0, "none"))
    own = {m6.GRIM_ALT: 20.0, m6.GRIM_CONSUME: 27.0}
    monkeypatch.setattr(m6, "own_stat", lambda build, name, stat: own.get(stat, 0.0))
    stats = {"Speed": 1.0, "CritChance": 50.0, "HitChance": 100.0}
    held = [{"index": 1, "gems": [{"name": "Bloodstalker"}]}, {"index": 2, "gems": [{"name": "Grim Bargain", "level": 20}]}]
    build = _assassin_build(["First Blood"], held, stats=stats, gems={"Test Strike": {"skillTypes": ["Attack", "Melee"]}})
    mods, _ = stealth.ambush_model(build, SimpleNamespace(name="Test Strike"), stats)
    (crit,) = [m for m in mods if m.get("name") == "CritChance"]
    assert 0 < crit["value"] <= 20
    own.clear()
    assert not [m for m in stealth.ambush_model(build, SimpleNamespace(name="Test Strike"), stats)[0] if m.get("name") == "CritChance"]


# --- U107: a Corpse skill as the main skill on a map -----------------------------------------------------------------------------------
def dead(**kw):
    return models.Skill("Detonate Dead", group=1, corpses=True, cast_time=0.8, **kw)


def corpses(*entries, each=200e3, **pob):
    """A map build with Detonate Dead as main, at the rate the last round left it (0), and these Full DPS entries beside it."""
    from builder.search import recovery

    got = {"CombinedDPS": 1e-30, "Speed": 1e-35, "AverageDamage": each, "AreaOfEffectRadius": 26.0, "EffectiveMovementSpeedMod": 1.0,
           "SkillDPS": [{"name": "Detonate Dead", "dps": 1e-30, "count": 1}, *entries], **pob}
    build = PoBLike(got, boss_stats={recovery.MAPPING_KEY: 80.0}, objective=SimpleNamespace(added_dps=0.0))
    build.corpse_main = m6.corpse_user(dead(), [dead()])
    return build


SPARK = {"name": "Spark", "dps": 25_948.0, "count": 1}


def kills_of(build):
    from builder.search import bosses

    got = packs.kill_stats(build, None, fresh=True)
    return got[bosses.KILLS_STAT], got["_map_kills_how"]


def test_a_corpse_skill_as_main_needs_a_first_kill():
    """(TRAIN193A, real PoB, 24 Dec: 0 on a map even beside a Spark that kills by itself.)"""
    none, why = kills_of(corpses())
    assert none == 0 and "nothing else in the build kills the first monster" in why
    weak, _ = kills_of(corpses(SPARK, each=0.0))  # (the Spark's own pace)
    both, how = kills_of(corpses(SPARK))
    assert 0 < weak < both and "25,948 DPS of your other damage" in how
    assert kills_of(corpses({**SPARK, "dps": 60e3}))[0] > both
    own = corpses()
    own.corpses_of_its_own = 0.3  # (Sacrifice's: no kill needed)
    assert kills_of(own)[0] > 0


def test_the_corpse_pace_holds_itself_up_and_stays_under_the_cast_rate():
    from builder.search import recovery

    build = corpses(SPARK)
    stats = {**build.pob, recovery.MAPPING_KEY: 80.0}
    seen, _ = m6.first_kills(build, stats, dead(), 1.0)
    uses = (seen["CombinedDPS"] - 25_948.0 / objective_targets(stats)) / 200e3
    assert uses == pytest.approx(min(packs.clear_cycle(seen)["kills"], 1 / 0.8), rel=1e-3)
    half = m6.first_kills(build, stats, dead(), 0.5)[0]["CombinedDPS"]  # (another Corpse skill takes half of them)
    assert half < seen["CombinedDPS"]
    huge = m6.first_kills(corpses(SPARK, each=9e9), {**stats, "AverageDamage": 9e9}, dead(), 1.0)[0]
    assert huge["CombinedDPS"] <= 9e9 / 0.8 * 1.001


def objective_targets(stats):
    from builder.search import objective

    return objective.clear_estimate(stats, 1.0)["targets"]


def test_who_needs_a_corpse():
    spark = models.Skill("Spark", group=1, cast_time=0.7)
    assert m6.corpse_user(spark, [spark, dead()]) is None and m6.corpse_user(None, []) is None
    other = models.Skill("Volatile Dead", group=2, corpses=True, cast_time=0.8)
    assert m6.corpse_user(dead(), [dead(), other, spark])[1] == 0.5
    assert m6.corpse_user(models.Skill("Unearth", group=1, corpses=True), []) is None  # (it hits without one)


def test_a_corpse_main_that_began_at_nothing_can_rise():
    """PoB's Speed for it is the rate this model gave it the round before."""
    from builder.search import bosses

    def rate(speed, kills):
        mods, notes = models.corpse_model([dead()], [], {"Speed": speed, bosses.KILLS_STAT: kills, models.ADD_KILLS_STAT: kills,
                                                         "_map_kills_how": "said"}, dead())
        return next(m["value"] for m in mods if m.get("key") == "triggerRate"), notes[-1]["basis"]

    assert rate(1e-35, 0.6)[0] == pytest.approx(0.6)
    assert rate(1e-35, 9.0)[0] == pytest.approx(1 / 0.8) and rate(2.0, 9.0)[0] == pytest.approx(2.0)
    assert "from the map's monsters you kill" in rate(1.0, 0.6)[1] and "boss" not in rate(1.0, 0.6)[1]


def test_a_storms_factor_reaches_its_damage_over_time():
    """(TRAIN193A H, real PoB: a second Tornado changed nothing, 876.5 DPS both ways.)"""
    (more,) = models.placed_dot_mods("Tornado", 1.897)
    assert (more["line"], more["scale"], more["skill"]) == ("1% more Damage over Time", pytest.approx(89.7), "Tornado")
    assert models.placed_dot_mods("Tornado", 1.0) == [] == models.placed_dot_mods("Thunderstorm", 0.5)  # (its bolts hit)
    # a wall that hits and burns: the burn is cut, the Ignite it leaves on the boss isn't
    burn, ignite = models.placed_dot_mods("Flame Wall", 0.25)
    assert burn["scale"] == pytest.approx(-75.0) and ignite["keywordFlags"] == ["Ignite"]
    assert (1 + burn["scale"] / 100) * (1 + ignite["value"] / 100) == pytest.approx(1.0)


def test_a_main_tornado_takes_no_hit_cut(monkeypatch):
    from builder.search import assumptions, bosses

    monkeypatch.setattr(bosses, "stay_share", lambda boss, radius, life, moves=None: (0.95, "most of it"))
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    main = models.Skill("Tornado", group=1, spell=True)
    groups = [{"index": 1, "enabled": True, "skills": [{"name": "Tornado"}], "gems": [{"name": "Tornado"}]}]
    build = FakeBuild(groups=groups, main_group=lambda: {"index": 1}, boss_held=None, objective=SimpleNamespace(full=False, entry_scales={}),
                      answers={"useRates": {"rates": [{"duration": 8.0, "instanceLimit": 2.0}]}, "setRates": {"sets": [{"AreaOfEffectRadius": 30}]},
                               "activeSkills": {"skills": []}, "stats": {"AreaOfEffectMod": 1.0}})
    mods, notes = assumptions.placed_skills(build, main, {"Speed": 1.0})
    (more,) = mods
    assert more["scale"] == pytest.approx(100 * (2 * 0.95 - 1)) and more["group"] == 1 and "hit_cut" not in more
    assert build.objective.entry_scales == {} and len(notes) == 1


# --- A Covenant on a map (TRAIN193A I) ------------------------------------------------------------------------------------------------
def covenant_on(monkeypatch, name, mapping, fight=3.0, travel=2.0):
    from builder.preview import covenant

    monkeypatch.setattr(packs, "is_mapping_build", lambda b: mapping)
    monkeypatch.setattr(packs, "kill_stats", lambda b: {"_map_fight": fight, "_map_travel": travel})
    build = FakeBuild(kills=(1.6 if mapping else 0.0, 0.0), answers={
        "sourceLines": {"lines": [{"text": f"Grants Skill: {name}"}]}, "groups": {"groups": []}, "stats": {"EnergyShield": 3000.0},
        "getConfig": {"input": {"enemyDistance": 50}}})
    main = models.Skill("Raise Zombie", group=1, spell=True, summon={"limit": 3})
    return covenant.covenant_model(build, main, {"PoisonDPS": 100.0})


def test_ktash_is_pressed_on_a_map_whatever_the_bosss_distance(monkeypatch):
    mods, notes = covenant_on(monkeypatch, "Covenant of K'Tash", False)
    assert mods == [] and "outside the Covenant" in notes[0]["basis"]
    mods, notes = covenant_on(monkeypatch, "Covenant of K'Tash", True)
    # (one cast each 15 s, a pack each 5 s of which 3 are the fight: a third of your fighting, none of it lost to a boss's moves)
    assert mods[0]["line"] == "Minions deal 1% more Damage" and mods[0]["scale"] == pytest.approx(15 / 3, abs=0.01)
    assert "come to you" in notes[0]["basis"] and "stays with the pack it was cast for" in notes[0]["basis"]
    assert [m for m in mods if m.get("line") == "Minions have 1% increased Skill Speed"]
    drain = next(m for m in mods if m.get("name") == "EnergyShieldDegenPercent")
    assert drain["value"] == pytest.approx(5 * 10 / 15, abs=1e-3)  # (it drains on when you have walked away)


def test_every_covenant_stays_with_its_pack(monkeypatch):
    """(Before, a map read 10 s of every 15 whatever the walking, times the time a BOSS leaves you standing still.)"""
    near, far = (covenant_on(monkeypatch, "Covenant of Ghorr", True, 3.0, walk)[0][0]["scale"] for walk in (2.0, 0.0))
    assert near == pytest.approx(15 / 3, abs=0.01) and far == pytest.approx(15 / 5, abs=0.01)  # (a pack each 5 s or 3 s)
    assert "stays with the pack" not in covenant_on(monkeypatch, "Covenant of Ghorr", False)[1][0]["basis"]


def test_the_share_of_a_map_a_covenant_covers():
    from builder.preview import covenant

    assert covenant.map_share(3.0, 2.0, 15.0) == (pytest.approx(1 / 3), pytest.approx(1 / 15))
    assert covenant.map_share(12.0, 8.0, 15.0) == (pytest.approx(10 / 12), pytest.approx(1 / 20))  # (one a pack)
    assert covenant.map_share(60.0, 2.0, 15.0)[0] == pytest.approx(10 / 15)  # (a pack that lasts: as on a boss)
    assert covenant.map_share(14.999, 0.0, 15.0)[0] == pytest.approx(10 / 15, abs=1e-3) == covenant.map_share(15.0, 0.0, 15.0)[0]


# --- U132: Ignites that spread ------------------------------------------------------------------------------------------
SPREADS = "Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds"
BOW_SPREADS = "Ignites inflicted with this Weapon Spread to other Enemies that stay within 2 metres for 0.5 seconds"
TOGETHER = tuple(tuple((1.0, j) for j in range(8) if j != i) for i in range(8))  # every monster 1 m from every other
WEAK_STATS = {"CombinedDPS": 60e3, "TotalDPS": 60e3, "Speed": 2.0}
IGNITER = {**WEAK_STATS, "IgniteDPS": 20e3, "IgniteDuration": 5.0, "IgniteStackPotential": 5.0, "IgniteChancePerHit": 50.0, "HitChance": 100.0}


def _wildfire(*gems, skills=()):
    return {"index": 1, "enabled": True, "skills": [{"name": "Spear Throw"}, *({"name": s} for s in skills)],
            "gems": [{"name": "Spear Throw", "enabled": True}, *({"name": g, "enabled": True} for g in gems)]}


@BOTH
def test_the_carriers_numbers_are_the_exports(export, game):
    export(game)
    assert live_stats.value(m6.WILDFIRE_SET, "support_ignite_proliferation_radius", -1.0) == 15
    assert live_stats.value(m6.PHANTASMAL_SET, "active_skill_ignite_proliferation_radius", -1.0) == 18
    for one in m6.FAN_SETS:
        assert live_stats.value(one, "active_skill_base_area_of_effect_radius", -1.0) == 35
        assert live_stats.value(one, "triggered_fan_the_flames_spread_ignite_to_hit_enemies", -1.0) == 1


def test_a_copy_burns_the_others_and_ends_with_the_first():
    # two hits kill a Normal, one a second. You turn to the first for 1 s; the hit that Ignites it is spent at 2 s, half a second
    # later all the others burn at ten Normal lives a second: they are dead by 3 s, when the one you hit dies too
    fire = (10.0, 100.0, ((1.5, 0.5),), 1.0, 0.0)
    assert m6._one_fight(TOGETHER, 1.0, 0.5, 1, 1.0, (), (), True, (), fire) == pytest.approx(3.0)
    # an Ignite of 0.7 s ends at 2.7 s on the copies too: the Rare monster (5) has lost 2, you turn to it at 3 s and need 1 + 6 s
    short = (10.0, 0.7, ((1.5, 0.5),), 1.0, 0.0)
    assert m6._one_fight(TOGETHER, 1.0, 0.5, 1, 1.0, (), (), True, (), short) == pytest.approx(10.0)
    # out of reach: hit by hit, one after another (8 turns of 1 s, and 14 lives)
    far = (10.0, 100.0, ((0.9, 0.5),), 1.0, 0.0)
    assert m6._one_fight(TOGETHER, 1.0, 0.5, 1, 1.0, (), (), True, (), far) == pytest.approx(36.0)
    # Fan the Flames II throws it at the next hit, the one that kills too (3 s): the Rare one burns its 5 lives by 3.5 s
    fan = (10.0, 100.0, (), 1.0, 3.5)
    assert m6._one_fight(TOGETHER, 1.0, 0.5, 1, 1.0, (), (), True, (), fan) == pytest.approx(3.5)


def test_an_ignite_dies_with_a_monster_one_hit_kills():
    """A67-611 (AUDIT112): the played pack let a monster live one use longer after its first hit than it does, so an Ignite
    passed on that dies with it in the game."""
    fire = (10.0, 100.0, ((1.5, 0.5),), 1.0, 0.0)
    # one hit kills a Normal: five of them, 2 s each, pass nothing on. The first Magic one takes two: hit at 12 s, it passes the
    # Ignite on at 12.5 s, and the Rare one has burned by 13 s, when the Magic one dies
    assert m6._one_fight(TOGETHER, 1.0, 1.0, 1, 1.0, (), (), True, (), fire) == pytest.approx(13.0)
    # one hit kills each of them: as without the Ignite
    assert m6._one_fight(TOGETHER, 1.0, 5.0, 1, 1.0, (), (), True, (), fire) == pytest.approx(
        m6._one_fight(TOGETHER, 1.0, 5.0, 1, 1.0, (), (), True, ()))
    # a hit and a half: the second is a whole one, 1 s after the first, so the Ignite still has its half second (and no more)
    assert m6._one_fight(TOGETHER, 1.0, 1 / 1.5, 1, 1.0, (), (), True, (), fire) == pytest.approx(3.0)
    late = (10.0, 100.0, ((1.5, 1.1),), 1.0, 0.0)
    assert m6._one_fight(TOGETHER, 1.0, 1 / 1.5, 1, 1.0, (), (), True, (), late) > 10


def test_the_played_pack_agrees_with_one_played_hit_by_hit():
    """AUDIT112's check (burn8.py): each hit lands whole and Ignites by chance, each Ignite has its own clock."""
    import random

    rnd = random.Random(3)
    life, radius, step = 40e3, 4.0, 0.02

    def played(near, damage, uses, glow, light, metres):
        lives, ends, due, t = [life * x for x in m6.PACK_LIVES], [-1.0] * 8, [], 0.0
        alive, first, following = set(range(8)), None, 0.0
        while alive:
            if first not in alive:
                first = min(alive, key=lambda i: (round(lives[i] / life, 3), i))
                following = t + 1 / uses
            t += step
            if t >= following - 1e-9:
                following += 1 / uses
                lives[first] -= damage / uses
                if rnd.random() < light:
                    ends[first] = t + 4.0
                    due.append((t + 0.5, first, t + 4.0, {first}))
            for i in alive:
                if ends[i] > t and i != first:
                    lives[i] -= glow * step
            alive = {i for i in alive if lives[i] > 0}
            ready, due = [d for d in due if d[0] <= t], [d for d in due if d[0] > t]
            for _, i, end, been in ready:
                for away, j in near[i]:
                    if i in alive and end > t and away <= metres and j in alive and j not in been:
                        been.add(j)
                        ends[j] = max(ends[j], end)
                        due.append((t + 0.5, j, end, been))
        return t

    for hits, uses, light, metres in ((1, 1.5, 1.0, 2.0), (2, 1.5, 1.0, 1.5), (4, 4.0, 1.0, 2.0), (4, 4.0, 0.3, 1.5)):
        damage = life / hits * uses
        glow = 0.7 * damage
        with_it = sum(played(near, damage, uses, glow, light, metres) for near in m6._layouts(radius) for _ in range(3))
        without = 3 * sum(played(near, damage, uses, 0.0, 0.0, metres) for near in m6._layouts(radius))
        ours = (m6.pack_seconds(life, radius, damage, 1.0, uses, (), (), (), (glow, 4.0, ((metres, 0.5),), light, 0.0))
                / m6.pack_seconds(life, radius, damage, 1.0, uses))
        assert ours == pytest.approx(with_it / without, rel=0.12), (hits, uses, light, metres)


def test_no_monster_gets_a_second_copy_from_one_chain():
    # one Ignite of 3 s, then none for 10 s: the copies pass between seven monsters all the time, and still end at 1 + 3 s
    fire = (0.5, 3.0, ((1.5, 0.5),), 0.1, 0.0)
    once = m6._one_fight(TOGETHER, 1.0, 0.05, 1, 1.0, (), (), True, (), fire)
    assert once > 30  # (were copies renewed by copies, the others would all burn to death by 15 s)


def test_a_wider_spread_a_quicker_one_and_a_likelier_ignite_are_never_slower():
    def take(metres, stay=0.5, light=1.0):
        return m6.pack_seconds(WEAK, 4.0, 20e3, 1.0, 2.0, (), (), (), (10e3, 5.0, ((metres, stay),), light, 0.0))

    plain = m6.pack_seconds(WEAK, 4.0, 20e3, 1.0, 2.0)
    assert take(0.01) == pytest.approx(plain)
    assert take(4.0) < take(2.0) < take(1.5) < plain
    assert take(2.0, 0.25) < take(2.0) and take(2.0) < take(2.0, light=0.2) < plain
    assert 1 < m6.burn_reach(4.0, 1.5) < m6.burn_reach(4.0, 2.0) < m6.burn_reach(4.0, 8.0) == 8


def test_fan_the_flames_burns_a_cone_behind_the_target():
    cones, near = m6._cones(4.0), m6._layouts(4.0)
    held = [len(c) for one in cones for c in one]
    assert all(set(c) <= set(a) for one, all_ in zip(cones, near) for c, a in zip(one, all_))
    assert 0 < sum(held) / len(held) < 7 / 2  # (well under half of the seven others)
    nobody = tuple(() for _ in range(8))
    fan = (10.0, 100.0, (), 1.0, 3.5)
    alone = m6._one_fight(TOGETHER, 1.0, 1.0, 1, 4.0, (), (), True, (), fan, nobody)
    assert alone == pytest.approx(m6._one_fight(TOGETHER, 1.0, 1.0, 1, 4.0, (), (), True, ()))  # (none behind: as without it)


def test_a_fight_too_long_to_play_out_is_never_read_as_short():
    slow = m6.pack_seconds(WEAK, 4.0, 1.0, 1.0, 5.0, (), (), (), (0.5, 1.0, ((8.0, 0.5),), 1.0, 0.0))
    assert slow > 14 * WEAK / (1.0 + 7 * 0.5)  # (no quicker than every monster burning all the time)


def test_the_ignite_is_read_while_it_burns():
    # 5 s, two uses a second, half of them Ignite: 5 in its time, so it is always up
    assert m6.ignite_of(IGNITER) == (20e3, 5.0, 0.5)
    # 5 s, one use each 20 s that always Ignites: up a quarter of the time, so it burns at four times PoB's average
    rare = {"IgniteDPS": 1000.0, "IgniteDuration": 5.0, "IgniteStackPotential": 0.25, "Speed": 0.05}
    assert m6.ignite_of(rare) == (pytest.approx(4000.0), 5.0, pytest.approx(1.0))
    assert m6.ignite_of({"Speed": 2.0}) == (0.0, 0.0, 0.0)


def test_who_spreads_an_ignite():
    build = FakeBuild(groups=[_wildfire(m6.WILDFIRE, m6.FAN_TWO, skills=(models.FAN_THE_FLAMES,))])
    spell = SimpleNamespace(name="Spear Throw", group=1, attack=False)
    bow = SimpleNamespace(name="Spear Throw", group=1, attack=True)
    hops, fans, off = m6.burn_carriers(build, spell, [])
    assert hops == [(1.5, 0.5, m6.WILDFIRE)] and fans == [(3.5, m6.FAN_TWO)] and off == []
    hops, _, off = m6.burn_carriers(build, spell, [SPREADS, BOW_SPREADS])
    assert len(hops) == 1 and len(off) == 1 and "isn't an Attack" in off[0]  # (two of the same size: one)
    faster = [BOW_SPREADS, "Modifiers which make Ignite deal damage faster also affect how quickly it Spreads",
              "Ignites you inflict deal Damage 100% faster"]
    assert m6.burn_carriers(build, bow, faster)[0] == [(2.0, 0.25, "a line of your gear, tree or gem")]  # (wider and as quick)
    hops, _, off = m6.burn_carriers(build, spell, [SPREADS], minion=True)
    assert [h[2] for h in hops] == [m6.WILDFIRE] and "minions" in off[0]
    alone = FakeBuild(groups=[_wildfire()])
    assert m6.burn_carriers(alone, spell, []) == ([], [], [])
    assert m6.burn_carriers(alone, SimpleNamespace(name=m6.PHANTASMAL, group=1, attack=True), [])[0] == [(1.8, 0.5, m6.PHANTASMAL)]
    held = FakeBuild(groups=[_wildfire()])
    held._groups[0]["gems"].append({"name": m6.WILDFIRE, "enabled": False})
    assert m6.burn_carriers(held, spell, []) == ([], [], [])


def test_another_gems_own_spread_line_is_left_out():
    rows = [{"text": SPREADS, "source": "gem:Brazier Trap"}, {"text": "a", "source": "item:Ring"}, {"text": "b"}]
    assert m6.own_lines(rows, SimpleNamespace(name="Spark")) == ["a", "b"]
    assert m6.own_lines(rows, SimpleNamespace(name="Brazier Trap")) == [SPREADS, "a", "b"]


def test_wildfire_pays_on_a_pack(monkeypatch):
    main = SimpleNamespace(name="Spear Throw", group=1, attack=True)
    build = mapping(monkeypatch, IGNITER, sets=[], groups=[_wildfire(m6.WILDFIRE)])
    chains, notes = m6.on_packs(build, main, [], set())
    row = next(n for n in notes if n["entry"] == m6.BURN_ENTRY)
    assert chains > 0 and "not" in row["value"] and "1.9 of 8" in row["basis"] and "without Wildfire" in row["play"]
    assert m6.on_packs(build, main, [], set(), 0.0, {m6.BURN_ENTRY}) == (0.0, [])
    assert m6.on_packs(mapping(monkeypatch, IGNITER, sets=[], groups=[_wildfire()]), main, [], set()) == (0.0, [])
    # a line that can't count, and a skill that doesn't Ignite: 0 and the reason, on `lines` where they are given
    bare = mapping(monkeypatch, IGNITER, sets=[], groups=[_wildfire()])
    chains, notes = m6.on_packs(bare, SimpleNamespace(name="Spear Throw", group=1, attack=False), [BOW_SPREADS], set())
    assert chains == 0 and notes[0]["value"] == "no faster" and "isn't an Attack" in notes[0]["basis"]
    assert m6.on_packs(bare, main, [SPREADS], set(), 0.0, frozenset(), []) == (0.0, [])
    cold = mapping(monkeypatch, WEAK_STATS, sets=[], groups=[_wildfire(m6.WILDFIRE)])
    chains, notes = m6.on_packs(cold, main, [], set())
    assert chains == 0 and "never Ignites" in notes[0]["basis"]


def test_a_monster_that_dies_at_once_passes_nothing_on(monkeypatch):
    fast = {**IGNITER, "CombinedDPS": 5e6, "TotalDPS": 5e6}
    chains, notes = m6.on_packs(mapping(monkeypatch, fast, sets=[], groups=[_wildfire(m6.WILDFIRE)]),
                                SimpleNamespace(name="Spear Throw", group=1, attack=True), [], set())
    assert chains == 0 and notes[0]["value"] == "no faster" and "dies before" in notes[0]["basis"]
    # (real PoB, 25 Dec, a bare Fireball: 0.1% a hit, 42 DPS; "dies before its Ignite can pass on" was the wrong reason)
    seldom = {**IGNITER, "IgniteStackPotential": 0.01, "IgniteChancePerHit": 0.1}
    chains, notes = m6.on_packs(mapping(monkeypatch, seldom, sets=[], groups=[_wildfire(m6.WILDFIRE)]),
                                SimpleNamespace(name="Spear Throw", group=1, attack=True), [], set())
    assert chains == 0 and "too seldom, and what you hit dies in 3 hits" in notes[0]["basis"]


def test_from_an_add_to_the_boss_only_while_it_doesnt_burn(monkeypatch):
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: False)
    main = SimpleNamespace(name="Spear Throw", group=1, attack=True)

    def fight(stats, forbidden=frozenset(), uptimes=None):
        build = FakeBuild(answers={"stats": stats}, groups=[_wildfire(m6.WILDFIRE)])
        build.stats, build.ailment_uptimes = stats, uptimes or {}
        return m6.burn_beside_a_boss(build, main, [], lambda metres: (0.1, 0.0, "a test's adds"), 1.0, 4 * WEAK_STATS["CombinedDPS"], forbidden)

    mods, notes = fight(IGNITER)  # (your own Ignite is always up: a copy adds nothing)
    assert mods == [] and notes[0]["value"] == "0.0 DPS" and "100%" in notes[0]["basis"]
    seldom = {**IGNITER, "IgniteStackPotential": 0.5, "IgniteChancePerHit": 5.0}  # (5% a hit: up half the time)
    mods, notes = fight(seldom)
    burning = 1 - 0.95 ** (2 * (4 - 0.5))
    assert mods[0]["value"] == pytest.approx(100 * 40e3 * 0.5 * 0.1 * burning * (5 - 0.5), rel=1e-3)  # (it ends with the first)
    # another skill of yours keeps the boss burning 90% of the time: the copy fills the tenth that is left (A67-614)
    more, notes = fight(seldom, uptimes={"Ignited": (0.9, "a side skill's")})
    assert more[0]["value"] == pytest.approx(mods[0]["value"] / 5, rel=1e-3) and "90% of the time by your own skills" in notes[0]["basis"]
    assert fight(seldom, uptimes={"Ignited": 1.0})[0] == []
    assert fight(seldom, {m6.BURN_ENTRY}) == ([], [])


def test_the_search_tries_what_only_a_pack_shows(monkeypatch):
    build = mapping(monkeypatch, IGNITER, sets=[])
    assert m6.pack_scouts(build) == {m6.WILDFIRE, m6.FAN_TWO}
    assert m6.pack_scouts(mapping(monkeypatch, WEAK_STATS, sets=[])) == set()
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: False)
    assert m6.pack_scouts(build) == set()  # (a boss only: PoB's what-if stands)
    from builder.search import gems

    source = inspect.getsource(gems.Gems.discover)
    assert "pack_scouts(self.build)" in source and "for _, move in tries" in source


def test_one_reader_for_the_spread_lines():
    from builder.search import assumptions

    body = inspect.getsource(assumptions.Assumptions.models).replace("\r\n", "\n")
    assert "for t in is_lines) and not (rules10.on() and missing6.clears(build)):" in body
    assert "models.number(build.cond_chains) + models.number(build.bleed_chains), forbidden, is_lines)" in body
    assert body.index("is_lines = [") < body.index("missing6.on_packs(")


# --- (TRAIN194, A67-629) lines whose game text holds a line break: PoB's item lists hold them as two rows -------------------------------


def test_the_bridge_hands_a_line_broken_over_two_rows_over_whole():
    import re
    from pathlib import Path

    from builder.pob.engine import POB_DIR
    from builder.pob.lua import LuaState
    from builder.search import conditions, mecha2, models, parse13_lines, r10_mechc2, r10_models10

    text = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    start = text.index("bridge.BROKEN_LINES = {")
    body = text[start:text.index("\nend\n", text.index("function bridge.wholeLines")) + 5]
    rows = [("Ring 1", "Ignites you inflict spread to other Enemies that"), ("Ring 1", "stay within 1.5 metres for 0.5 seconds"),
            ("Weapon 1", "Ignites you inflict spread to other Enemies that\\nstay within 1.5 metres for 0.5 seconds"),
            ("Ring 1", "Ignites you inflict spread to other Enemies that"), ("Ring 2", "stay within 1.5 metres for 0.5 seconds"),
            ("Helmet", "Minions explode on death, dealing 12% of their maximum"),
            ("Helmet", "life as Physical Damage to enemies within 2 metres"),
            ("Belt", "Skills which require Glory generate 10 Glory every"), ("Belt", "second if you have used a Life Flask Recently"),
            ("Amulet", "Increases and Reductions to Light Radius also"), ("Amulet", "apply to Ignite Magnitude"),
            ("Boots", "20% chance when you spawn a Remnant for it to"), ("Boots", "be a Power Charge Remnant instead"),
            ("Gift of the Plains", "10% chance that if you would gain Power Charges, you instead gain up to"),
            ("Gift of the Plains", "your maximum number of Power Charges"),
            ("Demolitionist", "Gain 4% of Damage as Extra Fire Damage for"), ("Demolitionist", "every different Grenade fired in the past 8 seconds"),
            ("Gloves", "+10% to Fire Resistance"), ("Gloves", "stay within 1.5 metres for 0.5 seconds")]
    listed = ",".join(f'{{ source = "item:{slot}", text = "{line}" }}' for slot, line in rows)
    code = (f"bridge = {{ }}\n{body}\nlocal lines = {{ {listed} }}\nlocal n = #lines\nbridge.wholeLines(lines)\n"
            "local out = { }\nfor i = n + 1, #lines do out[#out + 1] = lines[i].source .. '|' .. lines[i].text end\nreturn table.concat(out, ';')")
    state = LuaState(POB_DIR / "runtime")
    try:
        (said,) = state.run(code, "whole lines")
    finally:
        state.close()
    whole = [x.split("|") for x in said.decode().split(";")]
    assert [slot for slot, _ in whole] == ["item:Ring 1", "item:Weapon 1", "item:Helmet", "item:Belt", "item:Amulet", "item:Boots",
                                         "item:Gift of the Plains", "item:Demolitionist"]
    readers = [models.IGNITE_SPREAD, models.IGNITE_SPREAD, parse13_lines.WATCHER, r10_mechc2.GLORY_IF_LIFE_FLASK_RECENTLY,
               mecha2.LIGHT_RADIUS_IGNITE_LINE, r10_models10.POWER_REMNANT, conditions.FILL_CHARGES, models.GRENADE_FIRED]
    assert all(r.search(line) for r, (_, line) in zip(readers, whole)), whole
    assert conditions._extra_charges([line for _, line in whole], "Power")[1] == pytest.approx(0.1)
    assert re.search(r"\tbridge\.wholeLines\(lines\)", text)  # (sourceLines calls it)
