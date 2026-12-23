"""MECHR66 row 3, MECHR65's named small overcounts: Black Powder Blitz's Ignite, a Decay remover beside Dreamer's Wrath, a side
Sandblast's Shock and Ignite. Pure: no PoB."""
from types import SimpleNamespace

import pytest

from builder.search import conditions, decay_hits, follow_ups, models, persist_press, usage


@pytest.mark.parametrize("rate, chance, other, kept", [(0.1, 100.0, 0.0, 50.0), (0.1, 100.0, 40.0, 70.0), (0.1, 50.0, 0.0, 25.0),
                                                       (0.0, 100.0, 0.0, 0.0), (1.4, 100.0, 40.0, 100.0)])
def test_black_powder_blitzs_ignite_burns_only_after_its_blasts(rate, chance, other, kept):
    """Row 3 (an OVERCOUNT where the blast is ticked and PoB's best Ignite source): PoB keeps it up at 1.43 blasts a second."""
    rows = [{"name": "Black Powder Blitz", "IgniteDPS": 100.0, "IgniteDuration": 5.0, "IgniteChancePerHit": chance},
            {"name": "Fireball", "IgniteDPS": other}]
    entries = [{"name": "Best Ignite DPS", "dps": 100.0, "source": "Black Powder Blitz"}]
    calls = {"stats": {"SkillDPS": entries}, "useRates": {"rates": rows}}
    build = SimpleNamespace(objective=SimpleNamespace(full=True, press_scales={}), call=lambda what, **kw: calls[what],
                            groups=lambda: [{"index": 1, "fullDPS": True}, {"index": 2, "fullDPS": True}])
    how = follow_ups.blitz_ignite(build, rate)
    assert build.objective.press_scales == {"Best Ignite DPS from Black Powder Blitz": pytest.approx(kept / 100)}
    assert f"{kept:,.1f} DPS of PoB's 100.0" in how
    entries[0]["source"], build.objective.press_scales = "Fireball", {}  # (another skill's Ignite: untouched)
    assert follow_ups.blitz_ignite(build, rate) == "" and build.objective.press_scales == {}


def test_a_soul_extraction_main_loses_the_immune_seconds_decay_too(monkeypatch):
    """Row 3 (a small OVERCOUNT): each Dreamer's Wrath press leaves the boss immune to Decay for a second, so a channel beside
    it finds that much less Decay as well."""
    from builder.preview import soul

    monkeypatch.setattr(soul, "decay_sources", lambda b: ([("Herald of Chayula", 60.0, 1.0)], ["stub"]))
    main = SimpleNamespace(name="Soul Extraction")
    build = SimpleNamespace(main_group=lambda: {"index": 1, "gems": [{"name": "Soul Extraction", "level": 9}]})
    free = soul.soul_model(build, main, {})[0][0]["value"]
    build.persistent_presses_last = {persist_press.DREAMERS_WRATH: (0.25, "the last pass's")}
    build.persistent_presses = {"Grim Resurrection": (0.1, "this pass, another button")}
    mods, notes, _ = soul.soul_model(build, main, {})
    assert mods[0]["value"] == pytest.approx(0.75 * free, abs=2e-3) and "immune to Decay" in notes[0]["basis"]
    assert persist_press.rate_of(build, persist_press.DREAMERS_WRATH) == 0.25 and persist_press.rate_of(build, "none") == 0.0


@pytest.mark.parametrize("chance, seconds, paid, life", [(1.0, 8.0, 1 / 24, 20.0), (1.0, 8.0, 1 / 60, 20.0), (0.02, 8.0, 1 / 60, 20.0),
                                                         (0.3, 4.0, 1 / 40, 12.0), (1.0, 8.0, 1 / 15, 20.0)])
def test_a_side_sandblasts_ailments_go_by_its_disks_cycle(chance, seconds, paid, life):
    """Row 3: the share of a cycle the boss is Shocked, tick by tick (a hit each 0.15 s while the disk is up), against the source
    disk_source gives the readers."""
    row = {"name": "Sandblast", "HitChance": 100.0, "ShockChancePerHit": 100 * chance, "ShockDuration": seconds, "ShockEffectMod": 1.0,
           "IgniteChancePerHit": 100 * chance, "IgniteDPS": 5.0, "IgniteDuration": seconds, "cooldown": 1.0}
    share, how = conditions.disk_source(row, chance, seconds, 0.2, lambda u: (paid, life, "stub"))
    step, cycle, on, none = 0.15, 1 / paid, 0.0, 1.0
    window, held = int(round(seconds / step)), []
    for turn in range(3):
        on = 0.0
        for i in range(int(round(cycle / step))):
            held.append(1 - chance if i * step < min(life, cycle) else 1.0)
            none = 1.0
            for miss in held[-window:]:
                none *= miss
            on += (1 - none) * step
    assert share == pytest.approx(min(on / cycle, 1.0), abs=0.012)
    rows, groups = {3: row}, [{"index": 3, "gems": [{"name": "Sandblast"}]}]
    held_by = lambda u: (paid, life, "stub")  # noqa: E731
    out, mags, text = conditions.shock_others(rows, groups, {"Sandblast"}, 1, {}, 100.0, sandblast=held_by)
    name, hits, each, lasts = out[0]
    assert 1 - (1 - each) ** (hits * lasts) == pytest.approx(share) and mags["Sandblast"] == pytest.approx(20.0)
    assert "Sand Disk" in text and conditions.ignite_others(rows, groups, {"Sandblast"}, 1, {}, held_by)[0][0][2] == pytest.approx(share)
    assert conditions.shock_others(rows, groups, {"Sandblast"}, 1, {}, 100.0, sandblast=lambda u: (0.0, life, ""))[0] == []  # (no Glory)
    assert conditions.disk_source({**row, "name": "Fireball"}, chance, seconds, 0.2, held_by) is None


def test_a_main_sandblasts_disk_inflicts_its_decay_once(monkeypatch):
    """Row 3 (an OVERCOUNT, x2): MECHR65's spread hits count the disk's ticks already, and the disk's own row came on top."""
    from builder.search import assumptions

    monkeypatch.setattr(assumptions, "main_time_share", lambda b, m: 1.0)
    monkeypatch.setattr(conditions, "dual_wield_hits_per_use", lambda *a: 1.0)
    got = {"Speed": 0.04, "HitChance": 100.0, models.SPREAD_HITS: 130.0}
    build = SimpleNamespace(call=lambda what, **kw: got if what == "stats" else {"skills": []}, groups=lambda: [],
                            main_group=lambda: {"index": 1}, sand_disks=(5.2, 1.0, "stub", "Sandblast"), ctx=None)
    main = SimpleNamespace(name="Sandblast", attack=True)
    hits, _, side = decay_hits.attack_hits(build, main)
    assert hits + sum(v for _, v in side) == pytest.approx(0.04 * 130)
    got.pop(models.SPREAD_HITS)  # (another main whose disks PoB's hits don't hold: its own row stays)
    build.sand_disks, main.name = (0.9, 1.0, "stub", "Vaulting Impact"), "Vaulting Impact"
    hits, _, side = decay_hits.attack_hits(build, main)
    assert hits == pytest.approx(0.04) and [v for _, v in side] == [pytest.approx(0.9)]


def test_a_glory_skill_builds_combo_at_the_uses_its_glory_pays(monkeypatch):
    """Row 3 (an OVERCOUNT): Sandblast was a Combo builder at PoB's nonstop speed."""
    build = SimpleNamespace(glory_pays={"Sandblast": 1 / 24}, sandblast_life=(20.0, "stub"))
    me = usage.Usage.__new__(usage.Usage)
    me.build, master = build, []
    monkeypatch.setattr(usage.Usage, "has_passive", lambda self, name: name in master)
    row = {"name": "Sandblast", "speed": 1.26}
    assert me.strikes(row) == pytest.approx(1 / 24)
    assert usage.combo_decayed("Tempest Bell", 10, me.strikes(row)) and not usage.combo_decayed("Tempest Bell", 10, 1.26)
    assert me.strikes({"name": "Tempest Flurry", "speed": 2.0}) == 2.0  # (no Glory: its own speed)
    assert me.strikes({"name": "Raise Shield", "speed": 1.24}) == pytest.approx(usage.builder_speed({"name": "Raise Shield", "speed": 1.24}))
    master.append(usage.MARTIAL_MASTER)  # (any Attack Hit builds Combo: the disk's, while it is up)
    assert me.strikes(row) == pytest.approx(20 / 24 / 0.15)
    build.glory_pays = {}  # (no Glory plan read: as before)
    assert me.strikes(row) == 1.26


def test_herald_of_chayula_above_gem_level_20_inflicts_its_own_levels_decay():
    """An UNDERCOUNT: the table stopped at level 20 (108), so a level 24 Herald read 108 Decay a hit; the 1.0 data has 173."""
    assert models.decay_from_hits(models.HERALD_OF_CHAYULA, 2.0, 24) == 2 * 173
    assert models.decay_from_hits(models.HERALD_OF_CHAYULA, 2.0, 20) == 2 * 108
    assert models.decay_from_hits(models.HERALD_OF_CHAYULA, 2.0) == 2 * 108  # (no level read: 20's)
    assert models.decay_from_hits(models.HERALD_OF_CHAYULA, 1.0, 55) == models.HERALD_CHAYULA_DECAY_10[39]
    assert models.granted_level_10(100) == 20  # (the node's Herald: PoB's tree-granted rule, 20 at most)
    assert len(models.HERALD_CHAYULA_DECAY_10) == len(persist_press.DREAMERS_WRATH_INDICATOR) == 40


def test_the_decay_gems_levels_hold_the_builds_plus_levels():
    """An UNDERCOUNT: the bare gem's level, though "+N to Level of all ... Skills" lines raise the Decay a hit and a second."""
    from builder.preview import soul

    class Build:
        def call(self, _method, **_kw):
            return {"skills": [{"name": "Contagion", "group": 2, "gemLevel": 23}, {"name": "Contagion", "group": 5, "gemLevel": 27}]}

    group = {"index": 2, "gems": [{"name": "Contagion", "level": 20}]}
    assert soul._gem_level(group, "Contagion", build=Build()) == 23  # (its own group's copy)
    assert soul._gem_level(group, "Contagion") == 20 and soul._gem_level({**group, "index": 9}, "Contagion", build=Build()) == 20
    assert soul._gem_level(group, "Contagion", build=SimpleNamespace()) == 20  # (a stand-in build)
