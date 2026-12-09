"""MECHB112: Offering spikes the boss's areas kill (models.OFFERING_SPIKE_ENTRY). Pure: no PoB engine."""
import math

import pytest

from builder.search import bosses, models
from builder.search.models import Skill


def test_spike_life_is_its_share_of_the_monster_life_at_its_minion_level():
    assert models.pob_minion_level(20) == 40 and models.pob_minion_level(99) == 80 and models.pob_minion_level(0) == 0
    life, how = models.offering_spike_life("Pain Offering", 20, [])
    assert life == pytest.approx(0.18 * models.pob_monster_life(40)) and "18%" in how
    bone, _ = models.offering_spike_life("Bone Offering", 20, ["Offerings have 30% increased Maximum Life",
                                                               "Offerings have 15% reduced Maximum Life"])
    assert bone == pytest.approx(0.35 * models.pob_monster_life(40) * 1.15)


def test_uptime_from_a_death_rate_over_the_exposed_part_of_the_duration():
    assert models.offering_uptime(0.0, 6.0) == 1.0
    k = 0.5
    assert models.offering_uptime(k, 6.0) == pytest.approx((1 - math.exp(-3.0)) / 3.0)
    # (Utmost Offering: undamageable its first 4 s, exposed 2 s)
    assert models.offering_uptime(k, 6.0, 4.0) == pytest.approx((4 + (1 - math.exp(-1.0)) / k) / 6)
    assert models.offering_uptime(k, 4.0, 4.0) == 1.0


def test_areas_only_kill_a_spike_less_than_every_boss_use():
    life = 1000.0
    place = {"melee": True, "range": 12.0}
    areas, _ = models.minion_boss_kills({}, life, 0.0, place, "Skeletal Warrior Minion", bosses.DEFAULT, 1.0, None,
                                        3.0, 0.0)
    every, _ = models.minion_boss_kills({}, life, 0.0, place, "Skeletal Warrior Minion", bosses.DEFAULT, 1.0, 1.0,
                                        3.0, 0.0)
    assert 0 <= areas <= every and every > 0


def test_the_model_cuts_pain_and_soul_buff_effect_and_leaves_bone_to_the_shields():
    spikes = {"Pain Offering": {"up": 0.6, "how": "x", "rows": {models.OFFERING_EVERY: 0.3, models.OFFERING_NEVER: 1.0},
                                "skeleton": "your Skeletal Sniper"},
              "Bone Offering": {"up": 0.5, "how": "y", "rows": {}}}
    mods, notes = models.offering_spike_model(spikes)
    assert len(mods) == 1 and mods[0]["value"] == pytest.approx(-40.0)
    assert "60%" == notes[0]["value"] and "30% up" in notes[0]["play"] and "Skeletal Sniper" in notes[0]["play"]
    assert notes[1]["value"] == "50%" and "shields" in notes[1]["basis"]
    assert models.offering_spike_model({"Soul Offering": {"up": 1.0, "rows": {}}})[0] == []


def test_lust_for_sacrifice_reads_the_spikes_uptime():
    skel = Skill("Skeletal Warrior", group=3, summon={"limit": 4, "duration": 0, "persistent": True, "skeleton": True})
    skills = [Skill("Pain Offering", group=1), Skill("Soul Offering", group=2), skel]
    line = ["50% increased Minion Damage while you have at least two different active Offerings"]
    full = models.lust_for_sacrifice_model(line, skills, {})
    cut = models.lust_for_sacrifice_model(line, skills, {}, None, {"Pain Offering": {"up": 0.5},
                                                                     "Soul Offering": {"up": 0.8}})
    assert full[1][0]["value"] == "+50%" and cut[1][0]["value"] == "+20%"


class _SpikeBuild:
    """a fake bridge: a Pain Offering (gem 20) and melee Skeletal Warriors."""
    ROW = {"minionLife": 2000.0, "minionLifeRegen": 0.0, "minionDefence": {}, "minionMelee": True, "minionRange": 12.0}

    def __init__(self, lines=()):
        self.lines = list(lines)

    def groups(self):
        return [{"index": 1, "enabled": True, "gems": [{"name": "Skeletal Warrior", "level": 20, "quality": 0}],
                 "skills": [{"name": "Skeletal Warrior Minion"}]}]

    def call(self, method, **kw):
        if method == "sourceLines":
            return {"lines": [{"text": t} for t in self.lines]}
        if method == "getConfig":
            return {"input": {"enemyDistance": 30}}
        if method == "stats":
            return {"enemySkillTime": 0.0}
        if method == "groups":
            return {"groups": [{"index": 2, "gems": [{"name": "Pain Offering", "level": 20}]}]}
        if method == "activeSkills":
            return {"skills": [{"name": "Skeletal Warrior Minion", "group": 1}]}
        assert method == "useRates", method
        if "actives" not in kw:
            return {"rates": [{"name": "Pain Offering", "duration": 6.0}]}
        return {"rates": [{"index": i, "active": a, **self.ROW} for i, a in zip(kw["indices"], kw["actives"])]}


def test_spike_uptimes_from_the_build_with_utmost_offering():
    from builder.search.assumptions import Assumptions, offering_spike_uptimes
    found = [Skill("Skeletal Warrior Minion", group=1, summon={"limit": 4, "duration": 0, "persistent": True,
                                                               "skeleton": True}),
             Skill("Pain Offering", group=2)]
    build = _SpikeBuild()
    out = offering_spike_uptimes(build, found, Assumptions(build).minion_rows(found), None)
    got = out["Pain Offering"]
    assert 0 < got["rows"][models.OFFERING_EVERY] <= got["up"] <= 1.0
    assert got["rows"][models.OFFERING_NEVER] == 1.0 and "Skeletal Warrior Minion" in got["skeleton"]
    safe = _SpikeBuild(["Offerings cannot be damaged if they have been created Recently"])
    got_safe = offering_spike_uptimes(safe, found, Assumptions(safe).minion_rows(found), None)["Pain Offering"]
    assert got_safe["up"] >= got["up"] and "Utmost Offering" in got_safe["how"]
    assert offering_spike_uptimes(build, found[:1], {}, None) == {}


# --- (MECHB112) boss skills' damage against player minions (models.boss_minion_penalty) ---

def test_the_penalty_data_holds_the_game_values():
    king = models.boss_minion_penalty("The King in the Mists")
    assert king["GAVoodooKingVineCascadeBig"] == 300 and king["MPSVoodooKing2SpellProjectile"] == 400
    assert models.boss_minion_penalty("Olroth, Origin of the Fall")["GAOlrothGroundSlamInitial"] == -50
    assert models.boss_minion_penalty("no such boss") == {}


def test_boss_hits_on_minions_read_the_penalty_but_not_on_totems(monkeypatch):
    place = {"melee": True, "range": 12.0}
    boss = "The King in the Mists"
    args = ({}, 20000.0, 0.0, place, "Skeletal Warrior Minion", boss, 1.0, 1.0, 3.0, 0.0)
    with_it = models.minion_boss_kills(*args)[0]
    totem = models.minion_boss_kills(*args, minion=False)[0]
    monkeypatch.setattr(models, "_BOSS_MINION_PENALTY", {})
    without = models.minion_boss_kills(*args)[0]
    assert with_it > without and totem == pytest.approx(without)


# --- (MECHB112) Skeletal Frost Mage's Ice Armour on your minions (models.ICE_ARMOUR's note) ---

def _mage(recovery=1.0, press=None):
    summon = {"limit": 2, "duration": 0, "persistent": True}
    if press is not None:
        summon["pressRate"] = press
    return Skill("Skeletal Frost Mage Minion", group=3, summon=summon, cooldown_recovery=recovery)


def test_ice_armour_is_up_its_duration_over_its_cooldown(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    assert models.ice_armour_share(_mage())[0] == pytest.approx(0.5)
    assert models.ice_armour_share(_mage(recovery=2.0))[0] == pytest.approx(1.0)
    assert models.ice_armour_share(_mage(press=0))[0] == 0.0
    assert models.with_taken({"FireTaken": 0.5}, 0.6)["FireTaken"] == pytest.approx(0.3)
    assert models.with_taken({}, 0.6)["PhysicalTaken"] == pytest.approx(0.6)


def test_ice_armour_covers_the_side_with_most_minions_and_lowers_deaths(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: pins 0.5's numbers; 1.0's in tests/test_r10_mechbb1.py)
    from builder.search.assumptions import iced_kills, ice_armour_stats
    warrior = Skill("Skeletal Warrior Minion", group=1, summon={"limit": 6, "duration": 0, "persistent": True})
    mage = _mage()
    rows = {("Skeletal Warrior Minion", 1): {"minionMelee": True, "minionRange": 12.0},
            ("Skeletal Frost Mage Minion", 3): {"minionMelee": False, "minionRange": 60.0}}
    got = ice_armour_stats([warrior, mage], [("Skeletal Warrior Minion", 1), ("Skeletal Frost Mage Minion", 3)], rows)
    assert set(got) == {("Skeletal Warrior Minion", 1)} and got[("Skeletal Warrior Minion", 1)][0] == pytest.approx(0.5)
    assert ice_armour_stats([warrior], [("Skeletal Warrior Minion", 1)], rows) == {}
    args = ({}, 20000.0, 0.0, {"melee": True, "range": 12.0}, "Skeletal Warrior Minion", bosses.DEFAULT, 1.0, 1.0,
            3.0, 0.0)
    plain = models.minion_boss_kills(*args)[0]
    iced = iced_kills(models.minion_boss_kills, 0.5)(*args)[0]
    armoured = models.minion_boss_kills(models.with_taken({}, 0.6), *args[1:])[0]
    assert iced == pytest.approx(0.5 * plain + 0.5 * armoured) and armoured <= plain
    assert iced_kills(models.minion_boss_kills, 0.0) is models.minion_boss_kills


# --- (MECHB112) Umbral Well: no Skeleton stands (JEWEL17's OVERCOUNT) ---

def test_umbral_well_leaves_danse_macabre_and_lust_for_sacrifice_no_skeletons():
    well = ["Skeletal Minions you would create instead grant you Umbral Souls for each Minion you would have created"]
    assert models.umbral_well(well) and not models.umbral_well([])
    skel = Skill("Skeletal Warrior", group=3, summon={"limit": 4, "duration": 0, "persistent": True, "skeleton": True})
    pain = Skill("Pain Offering", group=1)
    supports = {1: [models.DANSE_MACABRE]}
    assert models.danse_macabre_model([pain, skel], supports)[1][0]["value"] != "0%"
    assert models.danse_macabre_model([pain, skel], supports, None, well)[1][0]["value"] == "0%"
    line = ["50% increased Minion Damage while you have at least two different active Offerings"]
    both = [pain, Skill("Soul Offering", group=2), skel]
    assert models.lust_for_sacrifice_model(line, both, {})[1][0]["value"] == "+50%"
    assert models.lust_for_sacrifice_model(line + well, both, {})[1][0]["value"] == "+0%"


def test_vivid_note_says_which_leaps_reach_the_boss():
    main = Skill("Boneshatter", group=1, attack=True)
    stampede = Skill(models.VIVID_STAMPEDE, group=2)
    notes = models.vivid_stampede_model(main, stampede, [], 0.5, 1.0, distance=8.0, radius=0.5)[1]
    got = notes[0]
    assert got["reach"] == models.vivid_landings(8.0, 0.5) and len(got["reach"]) == got["landings"]
    assert all(1 <= k <= 4 for k in got["reach"]) and got["reach"][0] > 1  # (at 8 m the first leap falls short)


def test_spike_life_reads_generic_minion_life_lines_too():
    base, _ = models.offering_spike_life("Pain Offering", 20, [])
    more, how = models.offering_spike_life("Pain Offering", 20, ["Minions have 40% increased maximum Life",
                                                                 "Offerings have 20% increased Maximum Life"])
    assert more == pytest.approx(base * 1.6) and "Minion Life" in how
