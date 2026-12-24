"""(MISSING6) The open rows of MISSING_LIST.md that pay when something else dies or stands beside the target
(builder/search/missing6.py). Each number read from the game's files is checked on both exports, 27491293 (1.0.0) and 27643583
(1.0.1). No PoB."""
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
    assert m6.blood_on_deaths(MAP, 0, True, True, 1.0, 0.5)["acts"] == pytest.approx(0.2)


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
    assert maps == pytest.approx((1 + share) / 5, rel=0.02)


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
    assert m6.dominated_dps(82, 0) == pytest.approx(625 / packs.MONSTER_HIT_EVERY)
    assert m6.dominated_dps(82, 6250) == pytest.approx(312.5 / packs.MONSTER_HIT_EVERY)


def test_at_most_twelve_fight_for_you_and_only_where_the_casts_pay():
    assert m6.dominated(0.1, 800.0, 0.0, 0.7, 50_000.0) == (pytest.approx(1.5), pytest.approx(1200.0), 0.0)
    assert m6.dominated(5.0, 800.0, 0.2, 0.7, 50_000.0) == (12.0, 9600.0, pytest.approx(0.14))
    assert m6.dominated(0.1, 800.0, 0.2, 0.7, 50_000.0) == (0.0, 0.0, 0.0)


def test_dominate_on_a_map_on_adds_and_on_a_lone_boss(monkeypatch):
    from builder.search import bosses, recovery

    monkeypatch.setattr(m6, "dominated_dps", lambda level, armour: 800.0)
    main = models.Skill("Soulrend", group=1, spell=True)
    adds = next(n for n, b in bosses.PRESETS.items() if b.kills)
    build = FakeBuild(ctx=SimpleNamespace(request=SimpleNamespace(boss=adds)), stats={"TotalDPS": 20_000.0, "Speed": 1.0})
    monkeypatch.setattr(bosses, "adds_near", lambda name, metres: (0.1, 0.5, "half of them"))
    mods, note, dps = m6.dominated_for(build, main, {}, True, 0.7)
    assert mods == [] and dps == pytest.approx(1200.0) and "Cursed by the casts you make for the boss" in note["basis"]
    monkeypatch.setattr(bosses, "adds_near", lambda name, metres: (0.0, 0.0, "no adds"))
    assert m6.dominated_for(build, main, {}, True, 0.7)[1]["value"] == 0
    monkeypatch.setattr(packs, "is_mapping_build", lambda b: True)
    monkeypatch.setattr(packs, "kill_stats", lambda b: {"_map_fight": 3.0, "_map_travel": 2.0, bosses.KILLS_STAT: 1.6})
    build.boss_stats = {recovery.MAPPING_KEY: 80.0}
    mods, note, dps = m6.dominated_for(build, main, {}, False, 0.7)
    caught = (3.1 / 4) ** 2 * 0.5
    assert dps == pytest.approx(1.6 * caught * 15 * 800) and mods[0]["value"] == pytest.approx(-14.0)
    assert m6.dominated_for(build, main, {}, False, 0.7, {m6.DOMINATE_ENTRY}) == ([], None, 0.0)
