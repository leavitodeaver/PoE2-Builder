"""GEM67 (5 Dec 2026): coverage-slice models (gem-stat "behaviour"), pure tests (no PoB engine)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models


def test_mortar_share_uniform_distance():
    # (reach 1.3 m, landing 0.5-1.5 m from the centre: 80% of distances fall inside)
    assert models.mortar_share(1.3, 0.5, 1.5) == pytest.approx(0.8, abs=0.01)
    assert models.mortar_share(2.0, 0.5, 1.5) == pytest.approx(1.0)
    assert models.mortar_share(0.4, 0.5, 1.5) == 0.0
    # (over the ring's area: (1.3^2 - 0.5^2) / (1.5^2 - 0.5^2) = 0.72)
    assert models.mortar_share(1.3, 0.5, 1.5, area=True) == pytest.approx(0.72, abs=0.01)
    # (from the boss's edge, the landing spots shift outward: fewer inside)
    assert models.mortar_share(1.3, 0.5, 1.5, offset=0.3) < 0.8


def test_volcanic_eruption_mortars_on_a_default_boss():
    mods, notes = models.mortar_landed_model("Volcanic Eruption", 4, 10, 5, 15, 0.3)
    # 4 projectiles x 80% = 3.2 hits a use against PoB's one
    assert mods == [models.raw_mod("DPS", "MORE", 220.0, "Volcanic Eruption")] or \
        mods[0]["value"] == pytest.approx(220.0, abs=2.0)
    assert notes[0]["value"].startswith("x3.2")
    assert notes[0]["entry"] == models.MORTAR_ENTRY
    assert "PoB's one x1.000" in notes[0]["basis"]


def test_mortars_with_more_area_all_land_and_tiny_area_is_a_cut():
    _, notes = models.mortar_landed_model("Molten Shower", 4, 13, 5, 15, 0.3)  # 1.3 m + 0.3 m >= 1.5 m: all land
    assert notes[0]["value"] == "x4.000"
    mods, _ = models.mortar_landed_model("Volcanic Eruption", 3, 3, 5, 15, 0.3)  # 0.6 m reach: 10% of 3 = 0.3 hits
    assert mods[0]["value"] < 0
    assert models.mortar_landed_model("Volcanic Eruption", 0, 10, 5, 15, 0.3) == ([], [])
    assert models.mortar_landed_model("Volcanic Eruption", 4, None, 5, 15, 0.3) == ([], [])


class _Build:
    def __init__(self, groups, rows):
        self._groups, self._rows = groups, rows

    def groups(self):
        return self._groups

    def call(self, name, **kw):
        assert name == "useRates"
        return {"rates": [self._rows[(kw["indices"][0], kw["actives"][0])]]}


def test_mortar_landing_tags_each_group_by_granted_effect():
    groups = [
        {"index": 1, "enabled": True, "skills": [{"name": "Boneshatter", "skillId": "BoneshatterPlayer"},
                                                 {"name": "Volcanic Eruption", "skillId": "TriggeredVolcanicEruptionPlayer"}]},
        {"index": 2, "enabled": True, "skills": [{"name": "Ancestral Cry", "skillId": "AncestralCryPlayer"},
                                                 {"name": "Volcanic Eruption", "skillId": "AncestralCryProjectilePlayer"}]},
        {"index": 3, "enabled": False, "skills": [{"name": "Molten Shower", "skillId": "TriggeredMoltenShowerPlayer"}]},
    ]
    rows = {(1, 2): {"projectileCount": 4, "areaRadius": 10}, (2, 2): {"projectileCount": 3, "areaRadius": 8}}
    mods, notes = assumptions.mortar_landing(_Build(groups, rows), {})
    assert [m["group"] for m in mods] == [1, 2]
    assert all(m["skill"] == "Volcanic Eruption" for m in mods)
    assert len(notes) == 2


def test_corpse_keep_chance_and_factor():
    assert models.corpse_keep_chance(["15% chance to not destroy Corpses when Consuming Corpses",
                                      "25% chance to not destroy Corpses when Consuming Corpses", "10% increased Damage"]) == 40
    assert models.corpse_keep_chance(["Don't destroy Corpses when Consuming Corpses"]) == 100
    assert models.corpse_keep_factor({models.CORPSE_KEEP_STAT: 50}) == pytest.approx(2.0)
    assert models.corpse_keep_factor({models.CORPSE_KEEP_STAT: 100}) == pytest.approx(100.0)  # (held to 99%)
    assert models.corpse_keep_factor({}) == 1.0
    skill = SimpleNamespace(support_stats={models.CORPSE_KEEP_SUPPORT: 25})
    # (the lines' 50% + the support's 25%: 1 / 0.25 = 4 uses a corpse, x2 on top of the lines' x2)
    assert models.corpse_keep_support({models.CORPSE_KEEP_STAT: 50}, skill) == pytest.approx(2.0)
    assert models.corpse_keep_support({}, SimpleNamespace(support_stats={})) == 1.0


def test_corpse_supply_counts_the_kept_corpses():
    base = models.corpse_supply(set(), {models.ADD_KILLS_STAT: 0.4})
    assert base == pytest.approx(0.4)
    assert models.corpse_supply(set(), {models.ADD_KILLS_STAT: 0.4, models.CORPSE_KEEP_STAT: 20}) == pytest.approx(0.5)
    assert models.corpse_supply(set(), {models.CORPSE_KEEP_STAT: 20}) == 0.0  # (no corpse source: still 0)


def test_corpse_keep_reads_the_skill_quality_chance():
    # (Profane Ritual / Volatile Dead: the same stat as a quality stat, 10% at 20 quality)
    skill = SimpleNamespace(support_stats={}, level_stats={models.CORPSE_KEEP_SUPPORT: 10})
    assert models.corpse_keep_support({}, skill) == pytest.approx(1 / 0.9)
    assert set(models.CORPSE_KEEP_SKILLS) <= set(models.gem_stat_skills())


def test_crescendo_repeats_the_final_strike():
    sets = [{"label": "Normal Strikes", "TotalDPS": 100.0, "Speed": 2.0},
            {"label": "Third Strike", "TotalDPS": 150.0, "Speed": 1.0}]
    _, plain = models.combo_sequence_model("Ice Strike", "Normal Strikes", sets)
    mods, notes = models.combo_sequence_model("Ice Strike", "Normal Strikes", sets, repeat_final=True)
    # (50 + 50 + 150) / (0.5 + 0.5 + 1) = 125 DPS plain; with Crescendo (50 + 50 + 150 + 150) / 3 = 133.3
    assert plain[0]["value"] == "x1.250"
    assert notes[0]["value"] == "x1.333"
    assert "Crescendo" in notes[0]["basis"]


def test_disengage_quality_second_shockwave():
    sets = [{"label": "Initial Strike", "TotalDPS": 100.0}, {"label": "Shockwave", "TotalDPS": 200.0}]
    plain = models.Skill("Disengage")
    _, base = models.shock_set_model(plain, "Initial Strike", sets, 0.5, "half the hits")
    q20 = models.Skill("Disengage", level_stats={models.DISENGAGE_SECOND: 20})
    _, more = models.shock_set_model(q20, "Initial Strike", sets, 0.5, "half the hits")
    # (100 + 200 x 0.5 = 200, x2.000; with a 20% second Shockwave 100 + 240 x 0.5 = 220, x2.200)
    assert base[0]["value"] == "x2.000"
    assert more[0]["value"] == "x2.200"
    assert "second Shockwave" in more[0]["basis"]
    assert models.DISENGAGE in models.gem_stat_skills()


def test_greatwood_more_damage_per_allied_totem():
    main = models.Skill("Shockwave Totem", group=1, totem_limit=1,
                        support_stats={models.TOTEM_ONE_STAT: 1, models.GREATWOOD_DAMAGE: 10, models.GREATWOOD_AREA: 5,
                                       models.GREATWOOD_CAP: 5})
    other = [models.Skill("Artillery Ballista", group=2, totem_limit=2), models.Skill("Mortar Cannon", group=3, totem_limit=1)]
    mods, notes = models.greatwood_model(main, [main], [main, *other])
    assert {(m["name"], m["type"], m["value"]) for m in mods} == {("Damage", "MORE", 20.0), ("AreaOfEffect", "INC", 10.0)}
    assert notes[0]["value"] == "x1.200"
    assert models.greatwood_model(main, [main], [main]) [0] == []
    plain = models.Skill("Shockwave Totem", group=1, totem_limit=1, support_stats={models.TOTEM_ONE_STAT: 1})
    assert models.greatwood_model(plain, [plain], [plain, *other]) == ([], [])


def test_shattering_spite_needs_the_boss_in_its_presence_share():
    import math
    assert models.spite_reach(4.0, 200, 0.3) == pytest.approx(4.0 * math.sqrt(2) + 0.3)
    main = models.Skill(models.SHATTERING_SPITE)
    near, _ = models.shattering_spite_model(main, 1.0, 10.0, 30, 20, "spear hits", reach=(2.0, 5.96, "test"))
    far, notes = models.shattering_spite_model(main, 1.0, 10.0, 30, 20, "spear hits", reach=(8.0, 5.96, "test"))
    assert near[0]["value"] == pytest.approx(200.0)  # (10 lances x 20%)
    assert far[0]["value"] < 0  # (no lance shattered: held at the floor)
    assert "beyond Spite's" in notes[0]["basis"]


def test_durability_raises_the_bell_hit_limit():
    # (a fast Area builder: the Bell's hit limit binds; Durability's +2 Hits a Bell, 10 -> 12, more shockwaves)
    args = (0.5, 2.0, ("Tempest Flurry", 20.0, 100.0, True), 100.0, 50.0, 6.0, [])
    _, base = models.tempest_bell_model(*args)
    _, more = models.tempest_bell_model(*args, limit=models.BELL_LIMIT_BASE + 2)
    assert float(more[0]["value"].lstrip("x")) > float(base[0]["value"].lstrip("x"))
    assert models.DURABILITY_STAT == "support_number_of_additional_uses_before_expiry"


def test_harbinger_kill_path_is_a_row():
    mods, notes = models.harbinger_model(200.0, 2.0, "test", adds=(0.5, 1000.0))
    assert mods[0]["value"] == pytest.approx(400.0) or "400" in notes[0]["value"]  # (headline unchanged: 2 x 200)
    dps, how = models.harbinger_kill_row(200.0, 0.5, 1000.0)
    # (200 / 2.0 x 1.05 = 105 + 80 = 185 each, 0.5 a second)
    assert dps == pytest.approx(92.5)
    assert "+92 more" in notes[0]["basis"] or "+93 more" in notes[0]["basis"]
    assert models.harbinger_kill_row(200.0, 0.0, 1000.0)[0] == 0.0
