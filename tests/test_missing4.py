"""(MISSING4) What the last 113 audit rows of MISSING_LIST.md hid (builder/search/missing4.py and two stat maps in
engine/data10_patch.lua). Each number read from the game's files is checked on both exports, 27491293 (1.0.0) and 27643583
(1.0.1). No PoB."""
from types import SimpleNamespace

import pytest

from builder import ROOT, rules10
from builder.search import conditions, live_stats, missing4 as m4, models

OLD, NEW = "27491293", "27643583"
BOTH = pytest.mark.parametrize("game", [OLD, NEW])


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
        self.__dict__.update(kw)

    def call(self, name, **_kw):
        return self.answers[name]

    def groups(self):
        return self._groups


def by_name(mods, name):
    return [m for m in mods if m["name"] == name]


# --- the numbers are the game's, on both exports ----------------------------------------------------------------------
@BOTH
def test_the_typed_numbers_are_the_exports(export, game):
    export(game)

    def read(stat_set, stat, level=None):
        return live_stats.value(stat_set, stat, -1.0, level)

    assert read(m4.INFERNAL_SET, "passions_rebuke_base_flicker_count") == m4.STEP_BASE
    assert read(m4.INFERNAL_SET, "passions_rebuke_extra_flickers_per_sacrificial_flame_stack") == m4.STEP_PER_FLAME
    assert read(m4.INFERNAL_SET, "flicker_strike_repeat_attack_speed_+%_final") == m4.STEP_REPEAT_MORE
    assert read(m4.INFERNAL_SET, m4.STEP_DAMAGE_STAT) == m4.STEP_DAMAGE
    assert read(m4.INFERNAL_SET, "take_x_fire_damage_per_sacrificial_flame_stack_on_skill_use") == m4.STEP_BURN
    assert read(m4.MIRAGES_SET, "gain_x_tailwind_stacks_on_skill_use") == m4.MIRAGES_TAILWIND
    assert read(m4.BUNKER_SET, m4.BUNKER_STAT, 20) == m4.BUNKER_PERMILLE


@BOTH
def test_a_covenants_buff_grows_with_its_level(export, game):
    export(game)
    for name in m4.COVENANT_BUFF:
        assert [m4.covenant_more(name, n) for n in (1, 11, 12, 14, 16, 18, 20)] == [10, 10, 11, 12, 13, 14, 15], name
        assert m4.covenant_more(name, 0) == 15  # (an unread level is 20)


def test_the_covenants_typed_table_is_the_files(monkeypatch):
    monkeypatch.setattr(live_stats, "_folder", lambda: None)
    assert [m4.covenant_more("Covenant of Ghorr", n) for n in range(10, 21)] == [10, 10, 11, 11, 12, 12, 13, 13, 14, 14, 15]


# --- Infernal Step ----------------------------------------------------------------------------------------------------
def test_infernal_steps_strikes_and_time_follow_its_flames():
    rate, strikes = m4.infernal_step(3)
    assert strikes == 11 and rate == pytest.approx(1 / (1 + 10 / 2.13))
    assert m4.infernal_step(0) == (pytest.approx(1 / (1 + 1 / 2.13)), 2)
    assert m4.infernal_step(9)[1] == 11  # (3 Flames at most)
    assert m4.infernal_step(2)[0] > rate  # (more Strikes take longer)


def step_build(flames, speed=0.5, resist=75, each=15):
    rows = {"skills": [{"name": m4.INFERNAL_STEP, "group": 1, "levelStats": {m4.STEP_DAMAGE_STAT: each}}]}
    return FakeBuild(sacrificial_flame=flames,
                     answers={"activeSkills": rows, "stats": {"Speed": speed, "FireResist": resist}})


def test_infernal_step_as_the_main_skill(monkeypatch):
    monkeypatch.setattr(conditions, "main_entry", lambda _build, _name, rows: rows[0])
    main = models.Skill(m4.INFERNAL_STEP, group=1)
    mods, notes = m4.infernal_step_for(SimpleNamespace(build=step_build((3.0, 1.0, "held"))), main)
    assert by_name(mods, "DPS")[0]["value"] == pytest.approx(1000)
    assert by_name(mods, "Damage")[0]["value"] == pytest.approx(45)
    assert by_name(mods, "Speed")[0]["value"] == pytest.approx(100 * (1 / (1 + 10 / 2.13) - 1), abs=0.01)
    assert by_name(mods, "LifeDegen")[0]["value"] == pytest.approx(0.5 * 400 * 3 * 0.25)  # (each use costs Life)
    assert notes[0]["entry"] == m4.INFERNAL_ENTRY
    # its quality counts, and before the Flames are read a use still gains one
    quality, _ = m4.infernal_step_for(SimpleNamespace(build=step_build(None, each=19)), main)
    assert by_name(quality, "Damage")[0]["value"] == pytest.approx(19)
    assert by_name(quality, "DPS")[0]["value"] == pytest.approx(400)


def test_infernal_step_is_left_alone_elsewhere(monkeypatch):
    held = SimpleNamespace(build=None)  # (no bridge call is made)
    assert m4.infernal_step_for(held, models.Skill("Fireball", group=1)) == ([], [])
    assert m4.infernal_step_for(held, None) == ([], [])
    assert m4.infernal_step_for(held, models.Skill(m4.INFERNAL_STEP, group=1), {m4.INFERNAL_ENTRY}) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert m4.infernal_step_for(held, models.Skill(m4.INFERNAL_STEP, group=1)) == ([], [])


# --- Dancing Mirages --------------------------------------------------------------------------------------------------
def mirage_build(uses=0.2, name=m4.MIRAGES, enabled=True):
    return FakeBuild(groups=[{"index": 4, "enabled": enabled, "gems": [], "skills": [{"name": name}]}],
                     answers={"useRates": {"rates": [{"index": 4, "active": 1, "uses": uses}]}})


@pytest.fixture
def rated(monkeypatch):
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, _choices: (row["uses"], "its cooldown", None))
    monkeypatch.setattr(models, "press_choices", lambda _build: {})


def test_dancing_mirages_gives_ten_tailwind_a_use(rated):
    main = models.Skill("Fireball", group=1)
    gains, time = m4.with_mirages(mirage_build(0.2), [(0.5, "Combo")], main)
    assert [g[0] for g in gains] == [0.5, pytest.approx(2.0)]
    assert time[0]["value"] == pytest.approx(-2) and models.PLAYER_TIME_KEY in time[0]  # (0.1 s of every 5)


@pytest.mark.parametrize("gap, hit", [(5.0, 2.0), (5.0, 8.0)])
def test_ten_at_once_is_the_even_climbs_mean(gap, hit):
    """The Tailwind model climbs evenly; ten stacks at once, all lost at the next hit, average the same."""
    steps = 20000  # (the time since the last use and since the last hit, each evenly spread)
    held = sum(10.0 for i in range(steps) if (i + 0.5) / steps * gap <= ((i * 7919) % steps + 0.5) / steps * hit) / steps
    climb = 10 / gap * hit
    even = climb / 2 if climb <= 10 else 10 - 100 / (2 * climb)
    assert held == pytest.approx(even, rel=0.02)


def test_no_mirages_changes_nothing(rated):
    main = models.Skill("Fireball", group=1)
    for build in (mirage_build(name="Fireball"), mirage_build(enabled=False)):
        assert m4.with_mirages(build, None, main) == (None, [])
    assert m4.with_mirages(mirage_build(), None, main, {m4.MIRAGES_ENTRY}) == (None, [])
    gains, time = m4.with_mirages(mirage_build(0.0), None, main)  # (not used: 0, said)
    assert gains[0][0] == 0 and time == []


# --- Bunkerbuster -----------------------------------------------------------------------------------------------------
def test_bunkerbuster_adds_the_consumed_minions_life():
    found = [models.Skill(m4.BUNKER, group=2)]
    build = FakeBuild(answers={"activeSkills": {"skills": [{"name": m4.BUNKER, "levelStats": {m4.BUNKER_STAT: 140}}]}})
    mods, notes = m4.bunker_life(build, found, {("Skeletal Brute", 1): 10000.0, ("Skeletal Sniper", 3): 4000.0})
    assert [(m["name"], m["value"]) for m in mods] == [("FireMin", pytest.approx(980)), ("FireMax", pytest.approx(980))]
    assert "4,000 to 10,000" in notes[0]["basis"]
    none, said = m4.bunker_life(build, found, {})
    assert none == [] and said[0]["value"] == 0  # (no minion: 0, with the reason)
    assert m4.bunker_life(build, [models.Skill("Fireball", group=1)], {"x": 1.0}) == ([], [])
    assert m4.bunker_life(build, found, {"x": 1.0}, {m4.BUNKER_ENTRY}) == ([], [])


# --- the renamed stats, and the two stat maps -------------------------------------------------------------------------
def test_several_mores_multiply():
    assert m4.both_more(30, 50) == pytest.approx(95) and m4.both_more(0, 20) == pytest.approx(20) and m4.both_more() == 0


@BOTH
def test_the_mapped_stats_are_in_the_export(export, game):
    export(game)
    ids = set(live_stats._stat_ids(live_stats._folder()))
    assert {m4.PINNED_STAT, m4.BREAKER_STAT, "is_sand_disk_stat_set",
            "number_of_additional_poison_stacks_while_dual_wielding",
            "sand_disk_non_skill_physical_damage_%_to_gain_as_lightning"} <= ids


def test_the_engine_maps_viper_strikes_poison_and_sandstorms_lightning():
    text = (ROOT / "engine" / "data10_patch.lua").read_text(encoding="utf-8")

    def entry(stat):
        return text.split(f'["{stat}"] = {{')[1].split("\n\t\t}")[0]

    poison = entry("number_of_additional_poison_stacks_while_dual_wielding")
    assert '"PoisonStacks", "BASE"' in poison and '"PoisonCanStack", "FLAG"' in poison
    assert poison.count("DualWielding") == 2
    assert '"Condition:SandDiskSet", "FLAG"' in entry("is_sand_disk_stat_set")
    gain = entry("sand_disk_non_skill_physical_damage_%_to_gain_as_lightning")
    assert '"DamageGainAsLightning", "BASE"' in gain and 'var = "SandDiskSet"' in gain  # (that part only)


# --- every Meta gem of the 1.0.1 files has a model or a reason ---------------------------------------------------------
@BOTH
def test_every_meta_gem_of_both_exports_is_handled_or_says_why(game):
    """test_models' rule on each export by itself: that test reads the newest data/game-* folder, so it can't see 1.0.1's
    gems before the switch."""
    import json

    file = next((q / "live.json" for q in sorted((ROOT / "data").glob(f"*{game}")) if (q / "live.json").is_file()), None)
    if file is None:
        pytest.skip(f"no live.json of game {game} here")
    gems = json.loads(file.read_text(encoding="utf-8"))["gems"]
    tables = (models.META_GEMS, models.NO_ENERGY_ON_A_BOSS, models.NOT_MODELED_YET, models.TOTEM_METAS, models.MIRAGE_METAS,
              models.OTHER_METAS, models.DEPRECATED)
    metas = [n for n, e in gems.items() if e["meta"] and (e["status"] in ("live", "live (inferred)", "unresolved")
                                                          or n in models.DEPRECATED)]
    assert len(metas) >= 25
    assert [n for n in metas if sum(n in table for table in tables) != 1] == []
    assert [n for n in metas if not any(models.meta_handling(n))] == []
