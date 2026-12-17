"""MECH140: a spectre's Temporal Chains (PoB gives it no Curse buff, so e3bdac04 puts its mods on the boss) acts only
where PoB's curse-slot rule would let it: not beside your own Temporal Chains (one instance of a curse acts; PoB keeps
yours) and not when the curses on the boss already fill every slot."""
import math

import pytest

from builder.search import models


@pytest.fixture(autouse=True)
def _no_animation_lengths(monkeypatch):
    """(COV84) spectre_stat_mods also returns models.spectre_animation_mods' Speed MORE and notes; these tests count
    the other spectre models' own, so the animation table is empty here (tests/test_cov84.py tests it)."""
    monkeypatch.setattr(models, "anim_lengths", lambda path=None: {"monsters": {}, "missing": {}})

RIBRATTLE = "Metadata/Monsters/PitifulFabrications/Canopy/PitifulFabrication02"
HALF = models.bosses.UNIQUE_CURSE_EFFECT


def ribrattle(index=1):
    return {"index": index, "enabled": True,
            "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre", "minion": RIBRATTLE, "minionSkill": 1}]}


def expiry(mods):
    return [m for m in mods if m.get("name") == "BuffExpireFaster"]


def test_the_spectre_curses_pob_name_is_read():
    names = models.spectre_skill_names()
    assert names["AzmeriFabricationTemporalChains"] == "Temporal Chains"
    assert names["AzmeriFabricationDespair"] == "Despair"
    assert models.spectre_skill_names('skills["X"] = {\n\tname = "Y",\n}\n') == {"X": "Y"}


def test_no_answer_or_a_free_slot_keeps_e3bdac04s_mods():
    for slots in (None, {}, {"curses": [], "slotNames": [], "slotsUsed": 0, "curseLimit": 1}):
        mods, _ = models.spectre_stat_mods([ribrattle()], curse_slots=slots)
        assert expiry(mods) == [models.raw_mod("BuffExpireFaster", "MORE", -38 * HALF, tag=models.SPECTRE_ENTRY,
                                               enemy=True)]
        assert len(mods) == 2


def test_your_own_temporal_chains_keeps_the_slot_and_the_spectres_adds_nothing():
    slots = {"curses": [{"name": "Temporal Chains"}], "slotNames": ["Temporal Chains"], "slotsUsed": 1,
             "curseLimit": 2}
    mods, notes = models.spectre_stat_mods([ribrattle()], curse_slots=slots)
    assert mods == []
    assert len(notes) == 2 and all(n["value"] == "0 (not applied)" and "your own Temporal Chains" in n["basis"]
                                   and "acted instead" in n["rows"][0] for n in notes)
    # an older bridge (no slotNames): the player's curses list alone decides
    mods, _ = models.spectre_stat_mods([ribrattle()], curse_slots={"curses": [{"name": "Temporal Chains"}]})
    assert mods == []


def test_a_full_set_of_curses_keeps_the_spectres_out():
    slots = {"curses": [{"name": "Despair"}], "slotNames": ["Despair"], "slotsUsed": 1, "curseLimit": 1}
    mods, notes = models.spectre_stat_mods([ribrattle()], curse_slots=slots)
    assert mods == [] and all("fill all 1 curse slot" in n["basis"] for n in notes)
    slots["curseLimit"] = 2
    assert len(models.spectre_stat_mods([ribrattle()], curse_slots=slots)[0]) == 2


def test_the_slots_are_asked_only_when_a_spectre_carries_a_curse():
    asked = []

    def ask():
        asked.append(1)
        return {"slotNames": ["Temporal Chains"]}

    harpooner = {"index": 2, "enabled": True, "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre",
                                                          "minion": "Metadata/Monsters/KelpDreg/KelpDregCrossbowSniper",
                                                          "minionSkill": 2}]}
    models.spectre_stat_mods([harpooner], curse_slots=ask)
    assert asked == []
    assert models.spectre_stat_mods([ribrattle()], curse_slots=ask)[0] == [] and asked == [1]


# Thrashing Vines (R93-6): its vines a second on one boss over PoB's one hit a cast
def vines(triggered=False, by_totem=False, cast=1.0):
    return models.Skill.of({"name": models.THRASHING_VINES, "group": 3, "spell": True, "castTime": cast,
                            "triggered": triggered, "byTotem": by_totem})


def test_the_random_vine_share_follows_the_bosses_size():
    assert models.vines_random_share(1.0) == pytest.approx(4.5 * 3.0 / (math.pi * 16))  # (~0.27)
    assert models.vines_random_share(0.0) == pytest.approx(2.5 / (math.pi * 16))
    assert models.vines_random_share(10.0) == 1.0
    assert models.vines_hits_per_second(2.0, 1.0) == pytest.approx(2.0)  # (all facing)
    assert models.vines_hits_per_second(1.0, 1.0) == pytest.approx(1.0)
    p = models.vines_random_share(1.0)
    assert models.vines_hits_per_second(3.0, 1.0) == pytest.approx(2.0 + p)


def test_a_self_cast_main_gets_its_vines_a_second(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (1.0 line 1001: vines lock on with cast speed: test_mech147)
    skill = vines()
    stats = {"Speed": 1.5}
    mods, notes = models.thrashing_vines_model([skill], skill, stats)
    radius = models.bosses.hit_radius(stats)[0]
    hits = 2.0 + models.vines_random_share(radius) * 1.0  # (S = 1.5 / 0.5 = 3)
    factor = hits / 1.5
    assert len(mods) == 1 and mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(100 * (factor - 1), abs=0.01)
    assert mods[0]["hit_cut"] == pytest.approx(factor)
    assert notes[0]["value"] == f"x{factor:.3f}" and len(notes[0]["rows"]) == 3
    # the base cast speed: 2 vines a second, both facing: x2
    mods, _ = models.thrashing_vines_model([skill], skill, {"Speed": 1.0})
    assert mods[0]["value"] == pytest.approx(100.0)


def test_a_side_skill_reads_its_base_cast_time_and_a_triggered_one_keeps_pobs_rate():
    side = vines()
    mods, notes = models.thrashing_vines_model([side], None, {"Speed": 7.0})
    assert mods[0]["value"] == pytest.approx(100.0) and "side skill" in notes[0]["basis"]
    for skill in (vines(triggered=True), vines(by_totem=True)):
        mods, notes = models.thrashing_vines_model([skill], skill, {"Speed": 4.0})
        assert mods == [] and notes[0]["value"] == "PoB's rate"
    assert models.thrashing_vines_model([vines()], None, {}, {models.VINES_ENTRY}) == ([], [])


# Animus Splinters' press cost from the socketed skills' BASE costs (R93-16)
def test_the_animus_press_costs_its_percent_of_base_costs_times_the_metas_cost_modifiers():
    slam = {"name": "Slam", "totalDPS": 1000.0, "speed": 1.0, "manaCost": 30.0, "baseCost": 20.0, "eligible": True}
    # no cost modifiers on the meta, quality 20: 153% x 20 / 1.2
    ward, base, how = models.animus_press_cost(153.0, 20.0, [slam], {"costInc": 0, "costMore": 1, "effInc": 0,
                                                                      "effMore": 1})
    assert base == 20.0 and ward == pytest.approx(1.53 * 20 / 1.2) and "BASE costs" in how
    # the meta's own +50% cost and 30% cost efficiency (added to quality's, both INC)
    ward, _, _ = models.animus_press_cost(153.0, 20.0, [slam], {"costInc": 50, "costMore": 1, "effInc": 30,
                                                                 "effMore": 1})
    assert ward == pytest.approx(1.53 * 20 * 1.5 / 1.5)
    # an older bridge (no baseCost): MECH138's paid-cost reading
    old = {**slam, "baseCost": None}
    ward, paid, how = models.animus_press_cost(153.0, 20.0, [old])
    assert paid == 30.0 and ward == pytest.approx(1.53 * 30 / 1.2) and "PAID" in how
    # the model reads it and shows the paid reading as a row
    added, notes = models.animus_splinters_model(20, 20, 8.0, [slam], income=1.0, spent=0.0, pool=0.0,
                                                 meta_cost={"costInc": 0, "costMore": 1, "effInc": 0, "effMore": 1})
    assert added == pytest.approx(min(1 / 8.0, 1.0 / (1.53 * 20 / 1.2)) * 1000.0)
    assert any("paid costs instead" in r for r in notes[0]["rows"])


# Catharsis (R93-7): the supported main skill needs 20 Volatility a use
def test_catharsis_uses_solve_the_fixed_point():
    assert models.catharsis_uses(2.0, 0.0, 0.0, 10.5) == 0.0  # (no source: can't be used)
    assert models.catharsis_uses(2.0, 0.0, 5.25, 10.5) == pytest.approx(0.5)  # (other gains only)
    assert models.catharsis_uses(2.0, 1.0, 5.25, 10.5) == pytest.approx(5.25 / 9.5)  # (u = (u + 5.25) / 10.5)
    assert models.catharsis_uses(0.4, 1.0, 5.25, 10.5) == pytest.approx(0.4)  # (PoB's rate binds)
    assert models.catharsis_uses(50.0, 1.0, 100.0, 10.5) == pytest.approx(10 / 10.5)  # (10 gains a second at most)


def test_catharsis_with_no_volatility_source_zeroes_the_main_and_a_kill_source_caps_it():
    stats = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0, "IgniteChancePerHit": 50.0}
    mods, notes = models.catharsis_model([], stats, "Spark")
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(-100.0) and mods[0]["hit_cut"] == 0.0
    assert "can't be used" in notes[0]["basis"]
    # Inner Turmoil: 1 - (1 - 0.5)(1 - 0)(1 - 0) = 0.5 Volatility a use, + 10% on Kill at 3 kills a second
    texts = ["Gain 1 Volatility on inflicting an Elemental Ailment", "10% chance to gain Volatility on Kill"]
    mods, notes = models.catharsis_model(texts, stats, "Spark", kills=(1.0, 3.0, "adds"))
    u = models.catharsis_uses(2.0, 0.5, 0.3, 10.5)
    assert u == pytest.approx(0.3 / 10.0) and mods[0]["hit_cut"] == pytest.approx(u / 2.0, abs=1e-6)
    assert "every use explodes all 20" in notes[0]["rows"][0]
    assert models.catharsis_model(texts, stats, "Spark", forbidden={models.CATHARSIS_ENTRY}) == ([], [])


# A spectre / companion skill whose hits can't be Evaded (base_skill_cannot_be_avoided_by_dodge_roll_or_evaded_or_blocked)
SILVERFIST = "Metadata/Monsters/Quadrilla/QuadrillaBossMinion1"


def test_a_spectre_skill_that_cant_be_evaded_sets_cannot_be_evaded_on_its_minion():
    stats = models.spectre_skill_stats()
    # (FIXUP9: STALE: PoB 0.5's Pillar Slam carries the flag (vendor Data/Skills/spectre.lua 8629); the 1.0.0c overlay
    # data/pob-data-1_0/game-27464856 Data/Skills/spectre.lua 8565 ff. doesn't (voll_slam_damage_+%_final_at_centre 20
    # instead; the flag is in no block of that file, and in no GrantedEffectStatSets Implicit / Constant stats of
    # data/game-27464856), so the reader correctly sets nothing there; the model's path is pinned by the sample below)
    flagged = stats["GAQuadrillaBossRectSlam"].get(models.SPECTRE_EVADE_STAT) == 1.0
    assert models.SPECTRE_EVADE_STAT not in stats.get("MASKelpDregCrossbow", {})
    slam = models.monster_skill_lists()[SILVERFIST][0].index("GAQuadrillaBossRectSlam") + 1
    group = {"index": 5, "enabled": True, "skills": [{"id": "SummonBeastPlayer", "name": "Tamed Companion",
                                                       "minion": SILVERFIST, "minionSkill": slam}]}
    mods, notes = models.spectre_stat_mods([group])
    evade = {**models.raw_mod("CannotBeEvaded", "FLAG", 1, tag=models.SPECTRE_ENTRY, minion=True), "group": 5}
    assert (evade in mods) == flagged
    assert any("can't be Evaded" in n["basis"] for n in notes) == flagged
    sample = 'skills["F"] = {\n\tstats = {\n\t\t"base_skill_cannot_be_avoided_by_dodge_roll_or_evaded_or_blocked",\n\t},\n}\n'
    assert models.spectre_skill_stats(sample) == {"F": {models.SPECTRE_EVADE_STAT: 1.0}}
