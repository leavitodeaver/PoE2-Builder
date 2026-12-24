"""(MISSING6) The open rows of MISSING_LIST.md that pay when something else dies or stands beside the target
(builder/search/missing6.py). Each number read from the game's files is checked on both exports, 27491293 (1.0.0) and 27643583
(1.0.1). No PoB."""
import math
from types import SimpleNamespace

import pytest

from builder import ROOT, rules10
from builder.search import live_stats, missing6 as m6, models, objective, packs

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
