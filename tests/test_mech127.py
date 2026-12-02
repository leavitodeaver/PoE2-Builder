"""MECH127: a ground's radius takes its skill's area (A50-22), Voltaic wall rows, timed hits, main-group-only cuts
(m1's side-active tests stay with m1, held on its own branch)."""
from types import SimpleNamespace

from builder.search import conditions, models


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
                            _infusion_supply=lambda lines: ({"Fire": 1.0, "Any": 0.0}, ["x"]))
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
