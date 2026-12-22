"""MECH127: a side group's other hitting skills (a meta gem's triggered spells, a pressed skill that isn't the selected
one) are side rows of their own (conditions.SIDE_ACTIVES)."""
from types import SimpleNamespace

from builder.search import conditions, models

META = {"index": 3, "mainActiveSkill": 1, "skills": [{"name": "Cast on Critical"}, {"name": "Comet"}, {"name": "Arc"},
                                                     {"name": "Ice Nova"}]}
MAIN = {"index": 1, "mainActiveSkill": 1, "skills": [{"name": "Spark"}, {"name": "Living Bolt"}, {"name": "Fireball"}]}
SHARD = {"index": 5, "mainActiveSkill": 1, "skills": [{"name": "Fragment Self"}, {"name": "Spark"}]}
OFF = {"index": 6, "enabled": False, "mainActiveSkill": 1, "skills": [{"name": "Cast on Freeze"}, {"name": "Comet"}]}


def entry(name, group, triggered=False, hits=True):
    return {"name": name, "group": group, "triggered": triggered, "hitsOnUse": hits}


ENTRIES = [entry("Cast on Critical", 3, hits=False), entry("Comet", 3, True), entry("Arc", 3, True),
           entry("Ice Nova", 3, True), entry("Spark", 1), entry("Living Bolt", 1, True), entry("Fireball", 1),
           entry("Fragment Self", 5, hits=False), entry("Spark", 5), entry("Comet", 6, True)]


def test_triggered_spells_at_the_models_rate_and_pressed_ones_the_press_model_rated():
    rates = {("Comet", 3): 0.8, ("Arc", None): 0.5, ("Living Bolt", 1): 2.0, ("Comet", 6): 4.0}
    spots, gaps = conditions.side_active_spots([MAIN, META, SHARD, OFF], ENTRIES, rates, 1, "Spark", {"Fireball": 1.0},
                                               {5: 2})
    # (Ice Nova: no model rates its trigger; Fireball: another press in the main group is the main readers'; OFF: off)
    assert spots == {(3, 2): ("Comet", True), (3, 3): ("Arc", True), (1, 2): ("Living Bolt", True), (5, 2): ("Spark", False)}
    assert gaps == ["Ice Nova (group 3) not counted: triggered, and no model rates its trigger"]
    # (a press choice alone doesn't count a name another group's SELECTED skill answers to: it would press twice)
    assert (5, 2) not in conditions.side_active_spots([MAIN, SHARD], ENTRIES, {}, 1, "Spark", {"Spark": 1.0})[0]
    # (a measured 0 is no row and no gap)
    assert conditions.side_active_spots([META], ENTRIES[:3], {("Comet", 3): 0.0, ("Arc", 3): 0.0}, 1, "Spark") == ({}, [])


def test_two_copies_of_a_triggered_spell_in_one_meta_gem_both_count():
    both = {**META, "skills": [{"name": "Cast on Critical"}, {"name": "Comet"}, {"name": "Comet"}]}
    assert list(conditions.side_active_spots([both], ENTRIES, {("Comet", 3): 0.4}, 1, "Spark")[0]) == [(3, 2), (3, 3)]


def test_rates_by_group_keeps_each_groups_rate():
    mods = models.trigger_rate("Comet", 1.0) + models.in_group(models.trigger_rate("Arc", 2.0), 3, {"Arc"}) \
        + models.in_group(models.trigger_rate("Arc", 0.25), 4, {"Arc"})
    assert models.rates_by_group(mods) == {("Comet", None): 1.0, ("Arc", 3): 2.0, ("Arc", 4): 0.25}


def test_the_rows_carry_their_own_group_and_buildup():
    asked = {}

    def call(method, **kw):
        asked[method] = kw
        return {"rates": [{"index": 3, "name": "Comet", "speed": 0.8, "HitChance": 100, "FreezeBuildupAvg": 25},
                          {"index": 3, "name": "Comet", "speed": 9.0}]}
    build = SimpleNamespace(call=call, triggered_now={("Comet", 3): 0.8, ("Arc", 3): 0.5}, press_choices={})
    stand = SimpleNamespace(build=build, main_skill="Spark")
    rows, groups, how = conditions.Conditions._side_actives(stand, [META], ENTRIES[:3], 1)
    assert asked["useRates"] == {"indices": [3, 3], "actives": [2, 3]}
    assert list(rows) == [(3, 2)] and rows[(3, 2)]["triggered"] is True and rows[(3, 2)]["group"] == 3
    assert "Arc (group 3) not counted: PoB scored Comet for it" in how  # (never another skill's numbers)
    out = conditions.buildup_others(rows, groups, {"Comet"}, 1)
    assert abs(out["Freeze"] - 0.8 * 0.25) < 1e-9


def test_a_grounds_radius_takes_its_skills_area():
    assert conditions.area_radius(2.0, None) == 2.0 and conditions.area_radius(2.0, 0) == 2.0
    assert abs(conditions.area_radius(1.4, 1.5) - 1.4 * 1.22) < 1e-9  # (PoB's whole-percent step: floor(122.47))
    assert abs(conditions.shocked_ground_radius("Lightning Warp", {"AreaOfEffectMod": 0.5}) - 3.0 * 0.70) < 1e-9
    assert conditions.shocked_ground_radius("Shocking Leap", {"AreaOfEffectMod": 2.0}) == 2.0  # (its own stat: UNVERIFIED)


def test_the_ignited_ground_reads_each_makers_own_area(monkeypatch):
    seen = []
    monkeypatch.setattr(conditions, "ground_stay", lambda stats, radius, seconds, rate, **kw: (
        seen.append(round(radius, 4)) or (1.0, 1.0, "")))
    makers = {"Incinerate": (0.5, "x"), "Ball Lightning": (0.5, "x")}
    conditions.ignited_ground(makers, [], {"_ground_areas": {"Incinerate": 1.21}}, None)
    assert seen[:2] == [round(1.4 * 1.1, 4), 0.9]


def test_the_makers_areas_come_from_the_main_skill_and_their_own_rows():
    groups = [{"index": 1, "gems": [{"name": "Incinerate"}]}, {"index": 2, "gems": [{"name": "Ball Lightning"}]}]

    def uses(_, names, rows=None):
        rows[2] = {"index": 2, "name": "Ball Lightning", "AreaOfEffectMod": 1.44}
        return {"Ball Lightning": 1.0}
    stand = SimpleNamespace(main_skill="Incinerate", build=SimpleNamespace(call=lambda *a, **k: {"groups": groups}),
                            _group_uses=uses, _chosen_use=lambda n: 0.0,
                            _infusion_supply=lambda lines, bomb=False, elements=None: ({"Fire": 1.0, "Any": 0.0}, ["x"]),
                            _incinerate_sustain=lambda: conditions.INCINERATE_SUSTAIN_PCT)  # (COV76 68324e17d; TRAIN172)
    stats = {"Speed": 2.0, "AreaOfEffectMod": 1.1}
    conditions.Conditions._ignited_makers(stand, [], stats)
    assert stats["_ground_areas"] == {"Incinerate": 1.1, "Ball Lightning": 1.44}


def test_a_side_voltaic_barriers_wall_hits_fill_the_bars():
    rows = {2: {"index": 2, "name": "Voltaic Barrier", "speed": 1.3, "duration": 9.0, "HitChance": 100,
                "ElectrocuteBuildupAvg": 4.0}, 3: {"index": 3, "name": "Arc", "speed": 1.0, "duration": 0}}
    groups = [{"index": 2, "gems": [{"name": "Voltaic Barrier"}]}]
    one = conditions.buildup_others(rows, groups, {"Voltaic Barrier"}, 1)["Electrocute"]
    conditions.wall_rows(rows, {"Voltaic Barrier": 17.5}, {}, 1)
    assert abs(conditions.buildup_others(rows, groups, {"Voltaic Barrier"}, 1)["Electrocute"] / one - 17.5) < 1e-6
    assert rows[3] == {"index": 3, "name": "Arc", "speed": 1.0, "duration": 0}
    main = {1: {"index": 1, "name": "Voltaic Barrier", "speed": 1.0}}
    conditions.wall_rows(main, {"Voltaic Barrier": 17.5}, {}, 1)
    assert main[1]["speed"] == 1.0  # (the main skill's goes through its hit cut)


def test_a_main_whose_hits_come_on_their_own_timer_counts_them():
    stats = {"Speed": 4.0, "HitSpeed": 30.0}
    assert conditions.timed_hits_per_use("Ball Lightning", stats, None) == 7.5
    assert conditions.timed_hits_per_use("Firestorm", {"Speed": 2.0, "HitSpeed": 5.0}, 0.2) == 0.5
    assert conditions.timed_hits_per_use("Spark", stats, None) is None  # (no timer: no change)
    assert conditions.timed_hits_per_use("Galvanic Field", stats, 1.0) == 1.0  # (its own reading)
    assert conditions.timed_hits_per_use("Ball Lightning", {"Speed": 4.0}, None) is None


def test_a_storms_hits_a_use(monkeypatch):
    monkeypatch.setattr(conditions.bosses, "stay_share", lambda stats, radius, seconds, *a, **k: (0.5, "x"))
    monkeypatch.setattr(conditions.bosses, "hit_radius", lambda stats, *a: (0.5, "x"))
    got = {"HitSpeed": 2.0, "Duration": 12.0, "AreaOfEffectRadius": 23, "AreaOfEffectRadiusSecondary": 8}
    p = models.firestorm_landing(0.8, 2.3, 0.5)
    rate = models.limited_landings(1 / 0.35, p, 0.5)
    assert abs(conditions.lingering_hits("Thunderstorm", got, 1 / 12, {}, 5)[0] - rate * 12 * 0.5) < 1e-9
    # (one storm at a time: cast twice as often, each lasts half as long)
    assert abs(conditions.lingering_hits("Thunderstorm", got, 1 / 6, {}, 5)[0] - rate * 6 * 0.5) < 1e-9
    orb = {"HitSpeed": 1 / 1.4, "Duration": 10.0, "AreaOfEffectRadius": 25}
    assert abs(conditions.lingering_hits("Solar Orb", orb, 0.1, {}, 5)[0] - 10 / 1.4 * 0.5) < 1e-9
    assert conditions.lingering_hits("Solar Orb", {"Duration": 10.0}, 0.1, {}, 5)[0] == 0.0  # (no timer read)
    ball = conditions.lingering_hits("Ball Lightning", {"HitSpeed": 5.0, "AreaOfEffectRadius": 18}, 1.0, {}, 5.0)[0]
    assert abs(ball - models.ball_reach_seconds(2.3, 4.0, 5.0, 2.0) / 0.2) < 1e-9


def test_a_lingering_side_row_becomes_its_hits_a_second(monkeypatch):
    monkeypatch.setattr(conditions, "lingering_hits", lambda name, got, uses, stats, metres: (20.0, "x"))
    monkeypatch.setattr(conditions, "_boss_metres", lambda stats: 5.0)
    build = SimpleNamespace(call=lambda *a, **k: {"sets": [{"label": "Thunderstorm", "HitSpeed": 2.0}]})
    rows = {2: {"index": 2, "name": "Thunderstorm", "speed": 1.2, "duration": 12.0, "repeats": 2},
            3: {"index": 3, "name": "Arc", "speed": 1.0}, 1: {"index": 1, "name": "Thunderstorm", "speed": 1.0}}
    conditions.Conditions._lingering_rows(SimpleNamespace(build=build), rows, {}, 1)
    assert abs(rows[2]["speed"] - 20.0 / 12.0) < 1e-9 and rows[2]["triggered"] and rows[2]["lingering"]
    assert "triggered" not in rows[3] and rows[1]["speed"] == 1.0


def test_a_main_skills_own_lines_reach_its_own_group_only():
    main = models.Skill("Ice Nova", 2)
    mods = [models.raw_mod("DPS", "MORE", -100, "Ice Nova"), models.raw_mod("Damage", "MORE", 10, "Frostbolt"),
            {**models.raw_mod("Damage", "MORE", 5, "Ice Nova"), "group": 4}]
    out = models.main_group_only(mods, main)
    assert out[0]["group"] == 2 and "group" not in out[1] and out[2]["group"] == 4
    assert models.main_group_only(mods, None) is mods
    assert models.main_group_only(mods, models.Skill("Ice Nova", None)) is mods


def test_mech_as_main_skill_models_are_pinned_to_the_main_group():
    import inspect
    from builder.search import assumptions
    src = inspect.getsource(assumptions)
    for call in ("com_mods = models.main_group_only(com_mods, main)", "nr_mods = models.main_group_only(nr_mods, main)"):
        assert call in src
    assert "models.main_group_only([models.raw_mod(\"Damage\", \"MORE\", more, skill=main.name)], main)" in \
        inspect.getsource(assumptions.stoicism)
