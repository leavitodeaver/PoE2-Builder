"""MECHBB5 (R10 MECH-B2): the TRAIN172 fix round's tests (AUDIT66 A66-49 / A66-69 / A66-73 / A66-75, AUDIT65
A65-171 / A65-185 / A65-191). The lane's Forge Hammer, Rolling Slam and Spirit Vessel tests come with 81e70dc86 /
04cc09273 / 77b183185 (TRAIN173)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, models
from builder.search.models import Skill


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(FIXUP11, the manager's 18 Dec 01:29 overlay-on decision) The 1.0 totem cost corrections tested here apply over
    PoB's 0.5 costs only (models._totem_costs_on_05_data); over the approved 1.0 overlay PoB reads 1.0's own costs
    (Ancestral Warrior Totem: no cost at all, overlay act_str.lua; vendor 0.5: 91 Mana at level 20) and they stand down:
    right. The tests feed 0.5-data costs, so they pin that path; test_totem_costs_stand_down_over_the_overlay checks the
    stand-down."""
    monkeypatch.setattr(models, "POB_DATA_05", True)
import math


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(MAINFIX1, AUDIT96 403p) This file pins its 1.0 corrections over PoB's 0.5 numbers: models.pob_data_05() and
    data10.active() say which PoB data is in force, and the corrections step aside over PoB's approved 1.0 data overlay
    (on by default since 14 Dec), whose numbers are 1.0's already. So every test here sets the 0.5 data; a test that
    sets models.POB_DATA_05 itself still wins. (checked for Earthshatter: the overlay's act_str.lua spike_slam_max_spikes
    by level, 5 / 6 / 7 / ... / 9 at 20, equals models.EARTHSHATTER_SPIKES_1_0; AUDIT96 checked the cast times. The
    overlay side of the other corrections here is pinned by no test: UNVERIFIED per model.)"""
    from builder.pob import data10

    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setattr(data10, "active", lambda *a, **k: False)


def test_a66_49_gas_grenades_1_0_cloud_grows_once_through_ramp16s_hook():
    import math
    from builder.search import bosses
    boss = next(({"_boss": n} for n in getattr(bosses, "PRESETS", []) if bosses.relocations({"_boss": n}, gain=False)[0] > 0),
                {"_boss": bosses.DEFAULT})
    if bosses.relocations(boss, gain=False)[0] <= 0:
        pytest.skip("no moving preset")
    before = (bosses.stay_share(boss, 1.8, 3.0)[0], bosses.stay_share(boss, 1.8, 6.0)[0],
              bosses.stay_share(boss, 1.8, 2.0)[0], "x", -math.log(max(bosses.still_there(boss, 1.8, 1.0)[0], 1e-12)))
    grown = models.cloud_growth_stay("Gas Grenade", 1.8, 6.0, 3.0, 2.0, boss, before, (30.0, 100.0, "radius"))
    # the same as the shares of the radius-growing cloud itself, from the 1.8 m landing radius: grown once
    rate, metres, _ = bosses.relocations(boss, gain=False)
    body = bosses.hit_radius(boss)[0]
    assert grown[1] == pytest.approx(models.cloud_grown_share(1.8, 6.0, 30.0, 100.0, rate, metres, body, "radius"))
    assert "GROWS 30% radius a second to +100% (1.8 m -> 3.6 m" in grown[3]
    # 0.5's own (RAMP16's area reading) unchanged without the override
    assert "20% radius" in models.cloud_growth_stay("Gas Grenade", 1.8, 6.0, 3.0, 2.0, boss, before)[3]


class _FlareBuild:
    """A fake build: group 1 [Fireball, Mana Flare] as the main group; `triggered` / `by_totem` on Fireball."""

    def __init__(self, triggered=False, by_totem=False):
        self.flags = {"triggered": triggered, "byTotem": by_totem}

    def call(self, name, **kw):
        if name == "groups":
            return {"mainSocketGroup": 1, "groups": [{"index": 1, "enabled": True, "fullDPS": True, "mainActiveSkill": 1,
                                                       "skills": [{"name": "Fireball"}, {"name": "Mana Flare"}]}]}
        assert name == "useRates"
        return {"rates": [{"index": 1, "name": "Fireball", "spell": True, "speed": 2.0, "critChance": 50.0}]}


def _flare_skills(**flags):
    return [{"name": "Fireball", "group": 1, "spell": True, **flags}, {"name": "Mana Flare", "group": 1, "triggered": True}]


@pytest.mark.parametrize("flags, word", [({"triggered": True}, "triggered"), ({"byTotem": True}, "used by a totem")])
def test_a66_69_mana_flare_supports_only_skills_you_use_yourself_under_1_0(monkeypatch, flags, word):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(assumptions, "support_granted", lambda build: set())
    a = assumptions.Assumptions(_FlareBuild())
    mods, note = a.mana_flare(_flare_skills(**flags))
    assert mods == models.trigger_rate(models.MANA_FLARE, 0.0)
    assert note["value"] == 0.0 and "1283" in note["basis"] and word in note["basis"]
    # the standing what-if rate: no spell the player uses, no rate
    standing, none = a.mana_flare([{"name": "Fireball", "group": 1, "spell": True, **flags}])
    assert none is None and standing == models.trigger_rate(models.MANA_FLARE, 0.0)


def test_a66_69_mana_flare_0_5_keeps_a_triggered_spells_flares(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    a = assumptions.Assumptions(_FlareBuild())
    standing, none = a.mana_flare([{"name": "Fireball", "group": 1, "spell": True, "triggered": True}])
    assert none is None and standing == models.trigger_rate(models.MANA_FLARE, 1.0)  # (2 x 50% crits, the 1 s cap)
    assert not models.mana_flare_not_yours_1_0({"triggered": True})


def test_a65_171_molten_aftershocks_read_1_0s_gap_damage_and_branches(monkeypatch):
    # one Volcanic Fissure maker: 1 use/s x 1 Fissure, 12 s, Limit 8, hit 100, the boss on all; 10 Slams/s of another
    # skill; 2 branches at full hit, in melee
    makers = [("Volcanic Fissure", 1.0, 1.0, 12.0, 8.0, 100.0, 1.0)]
    slams, branches = [("Boneshatter", 10.0)], {"Volcanic Fissure": (2.0, 1.0)}
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = models.molten_aftershock_model(makers, slams, branches=branches)[0][0]
    monkeypatch.setenv("POE2_RULES", "1.0")
    mods, notes = models.molten_aftershock_model(makers, slams, branches=branches)
    # 0.5: 5 Aftershocks a Fissure a second (0.2 s) x 8 lying x 3 (Fissure + 2 branches) x 100
    # 1.0: 2 a second (0.5 s) x 8 lying x 1 (branches part of the Fissure) x 100 x 0.3 (REL11: the live build's: 0.6 from 1.0.1)
    from builder.search import live_stats

    less = 1 + live_stats.value("VolcanicFissurePlayer", "active_skill_aftershock_damage_+%_final", -70) / 100
    assert less == pytest.approx(0.3) or live_stats.since_1_0_1()
    assert number_of(mods[0]) / number_of(old) == pytest.approx((2 * 8 * 1 * 100 * less) / (5 * 8 * 3 * 100))
    assert "871 / 872" in notes[0]["basis"]


def number_of(mod):
    return models.number(mod.get("value"))


def test_a66_73_75_totem_place_costs_under_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert models.totem_place_cost_1_0("Ancestral Warrior Totem")[0] == 0.0
    assert models.totem_place_cost_1_0("Shockwave Totem")[0] == pytest.approx(0.3)
    assert models.totem_place_cost_1_0("Spell Totem")[0] == 0.0  # (RECHECK3D: the 1.0 export, no cost to place)
    assert models.totem_place_cost_1_0("Summon Ballista Totem")[0] == 0.0
    assert models.totem_place_cost_1_0("Siege Ballista") == (1.0, "")  # (its own cost in 1.0: UNVERIFIED which, unchanged)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.totem_place_cost_1_0("Ancestral Warrior Totem") == (1.0, "")


@pytest.mark.parametrize("rules, spend", [("1.0", None), ("0.5", 50.0 * 2.0 * 3.0)])
def test_a66_73_awts_placement_cost_is_no_per_use_spend_under_1_0(monkeypatch, rules, spend):
    # (Ancestral Warrior Totem a "both" main: PoB's ManaCost 50 is its placement cost; 1.0 line 952: none)
    monkeypatch.setenv("POE2_RULES", rules)
    fake = SimpleNamespace(mods=[], totem_cut="both")
    awt = Skill("Ancestral Warrior Totem", 1, attack=True)
    got, _, _ = assumptions.Assumptions.totem_use_spend(fake, awt, {"ManaCost": 50.0, "Speed": 2.0}, 3.0)
    assert got.get("Mana") == (pytest.approx(spend) if spend else None)


class _CapBuild:
    stats = {}

    def call(self, name, **kw):  # (stops mana_cap at its first read after the reset)
        raise RuntimeError(name)


def test_a65_191_a_totem_mains_cost_scale_survives_the_reset():
    # (TRAIN172: MECHD30 4ccc924c4 replaced 'keep the last pass's cost_scale' with the cut PoB HOLDS: the ManaCap DPS
    # line in self.mods, else a totem main's count cut carried as count_held. So no pass keeps a stale cost_scale; a
    # totem main's held cut reaches the fight-pace term through count_held, read at the reset and then cleared)
    a = assumptions.Assumptions(_CapBuild())
    a.cost_scale, a.totem_cut, a.count_held = 0.4, "count", 0.4
    try:
        a.mana_cap(Skill("Shockwave Slam", 1, attack=True), {}, [])
    except Exception:
        pass  # (the fake build answers nothing past the reset; only the reset's outcome is read)
    assert a.cost_scale == 1.0 and a.count_held == 1.0
    b = assumptions.Assumptions(_CapBuild())
    b.cost_scale, b.totem_cut = 0.4, None
    try:
        b.mana_cap(Skill("Fireball", 1, spell=True), {}, [])
    except Exception:
        pass
    assert b.cost_scale == 1.0


def test_a_zero_totem_cost_ratio_zeroes_the_cost(monkeypatch):
    from builder.search import recovery
    monkeypatch.setenv("POE2_RULES", "1.0")
    stats = {"TotemPlacementSpeed": 1.5, "Speed": 1.0, "ManaCost": 91.0, "ManaPerSecondCost": 137.5}
    mods, rows = recovery.totem_cost_10(stats, "Ancestral Warrior Totem", {"Mana": 0.0})
    # (MECHBB6, A66-99: the floor is 0.01 now, recovery.totem_own_cost reads PoB's own cost back from ManaCostRaw)
    assert mods[0]["name"] == "ManaCost" and mods[0]["value"] == pytest.approx(-99.0)
    assert 1 + mods[0]["value"] / 100 > 0  # (still invertible: mana_cap divides the last pass's MORE out)
    assert recovery.totem_cost_10(stats, "Ancestral Warrior Totem", {})[0] == []  # (no pool read: nothing)


HAMMER = Skill("Forge Hammer", 1, attack=True, melee=True)


def test_lodged_cycle_with_a_warcry_under_0_5s_pob_rate():
    # 0.5: PoB's one a cooldown (0.125/s, the 8 s running during the 1 s throw); lodged: 1 + 8 = 9 s: x0.889 (the cry's
    # own cast is the Warcry time row's, not counted here)
    mods, notes = models.forge_hammer_loop_model(HAMMER, 0.125, 1.0, 8.0, 0.5, cry_how="a cry")
    assert mods[0]["value"] == pytest.approx(100 * (1 / 9 / 0.125 - 1), abs=0.01)
    assert models.USES_RAISE not in mods[0]
    assert notes[0]["value"] == "x0.889" and "Rows" in notes[0]["basis"] and "Time casting Warcries" in notes[0]["basis"]
    assert "Without the Warcry" in notes[0]["play"] and "with it" in notes[0]["play"]
    build = SimpleNamespace()
    assumptions.hit_cut(build, mods, "Forge Hammer")  # (the readers' hits: a time cut)
    assert build.main_hit_cut == pytest.approx(1 / 9 / 0.125, rel=1e-4)


def test_lodged_cycle_under_1_0_is_pobs_own_cycle():
    # (POE2T14363: PoB's 1.0 cooldown 8.976 s already holds the 1.685 s throw, line 854: speed 1 / 8.976; own 7.291 s)
    mods, notes = models.forge_hammer_loop_model(HAMMER, 1 / 8.976, 1 / 1.685, 7.291, 0.2)
    assert mods == [] and notes[0]["value"] == "x1" and "line 854" in notes[0]["basis"]


def test_lodged_cycle_waits_for_a_rarer_warcry():
    assert models.forge_lodged_rate(1.0, 8.0, 0.05) == pytest.approx(0.05)  # (one cry each 20 s: one hammer a cry)
    assert models.forge_lodged_rate(1.0, 8.0, 0.0) == 0.0
    mods, notes = models.forge_hammer_loop_model(HAMMER, 0.125, 1.0, 8.0, 0.05)
    assert mods[0]["value"] == pytest.approx(100 * (0.05 / 0.125 - 1)) and "held to" in notes[0]["basis"]


def test_lodged_cycle_is_not_a_play_the_request_can_ban():
    # (the game's rule, not a strategy: banning the loop entry leaves it)
    mods, _ = models.forge_hammer_loop_model(HAMMER, 0.125, 1.0, 8.0, 0.5, {models.FORGE_LOOP_ENTRY})
    assert mods and mods[0]["value"] < 0
    assert models.forge_hammer_loop_model(HAMMER, 0.125, 1.0, 8.0, 0.0, {models.FORGE_LOOP_ENTRY}) == ([], [])


def test_no_warcry_keeps_the_recall_loop():
    mods, notes = models.forge_hammer_loop_model(HAMMER, 0.125, 1.0, 8.0, 0.0)
    assert mods[0][models.USES_RAISE] == pytest.approx(1 / (1 + 1 / 1.7) / 0.125, rel=1e-3)
    assert "throw and recall" in notes[0]["label"]


def test_own_cooldown_takes_out_1_0s_added_use_time():
    # (line 854: PoB's cooldown carries the throw as CooldownRecovery BASE x the recovery mod; the lodged cycle adds it)
    row = {"cooldown": 9.0, "cooldownRecoveryMod": 1.25, "cooldownAdded10": 1.25}
    assert assumptions.forge_own_cooldown(row) == pytest.approx(8.0)
    assert assumptions.forge_own_cooldown({"cooldown": 8.0}) == pytest.approx(8.0)
    assert assumptions.forge_own_cooldown({}) == 0.0


class _SideHammer:
    """A fake build: Forge Hammer in a Full DPS side group, throw 1 s, 8 s cooldown, PoB's 0.125/s."""

    def __init__(self):
        self.objective = SimpleNamespace(full=True, entry_scales={})
        self.ctx = SimpleNamespace(gems={}, request=None)

    def groups(self):
        return [{"index": 1, "label": "main", "enabled": True, "fullDPS": True, "skills": [{"name": "Boneshatter"}],
                 "gems": [{"name": "Boneshatter"}]},
                {"index": 2, "label": "side", "enabled": True, "fullDPS": True, "skills": [{"name": "Forge Hammer"}],
                 "gems": [{"name": "Forge Hammer"}]}]

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": []}
        if name == "groups":
            return {"groups": self.groups()}
        if name == "useRates":
            return {"rates": [{"name": "Forge Hammer", "speed": 0.125, "castRate": 1.0, "cooldown": 8.0,
                               "cooldownRecoveryMod": 1.0}]}
        if name == "getConfig":
            return {"input": {}}
        assert name == "setRates"
        return {"sets": [{"label": "Impact", "TotalDPS": 20.0}, {"label": "Fissures", "TotalDPS": 40.0}],
                "chosen": "Fissures"}


def test_side_hammer_with_a_warcry_takes_the_lodged_cycle(monkeypatch):
    from builder.search import bosses, conditions
    build = _SideHammer()
    monkeypatch.setattr(conditions, "event_rates", lambda *a, **k: {"Warcry": (0.5, "a cry 0.5/s")})
    monkeypatch.setattr(bosses, "stay_share", lambda *a, **k: (1.0, "stays"))
    notes = assumptions.Assumptions(build).side_forge_hammer(Skill("Boneshatter", 1, attack=True), "Boneshatter",
                                                             set(), 1.0)
    # (20 + 1 x 40) x (1 / 9) / 0.125 over the 40 PoB scored
    assert build.objective.entry_scales["Forge Hammer"] == pytest.approx(60 / 40 / 9 / 0.125)
    assert "no cooldown while lodged" in notes[0]["basis"]


def test_rolling_slams_two_slams_are_two_hits_a_use_for_the_hit_readers():
    # (MECH149's finding) the summed-sets MORE carries its hits a use (2), not a time raise: uses unchanged
    sets = [{"label": "First Slam", "TotalDPS": 100.0}, {"label": "Second Slam", "TotalDPS": 200.0}]
    mods, notes = models.multi_set_model("Rolling Slam", "Second Slam", sets)
    assert mods[0]["value"] == pytest.approx(50.0) and mods[0][models.HIT_CUT_PER_USE] == 2
    build = SimpleNamespace()
    assumptions.hit_cut(build, mods, "Rolling Slam")
    assert build.main_hit_cut is None and build.main_hits_per_use == pytest.approx(2.0)
    assert "2 hits a use" in notes[0]["basis"]


class _VesselBuild:
    """A fake build: an attack main, a Spirit Vessel group whose Arctic Howl PoB lists as Empowering others."""

    def __init__(self, first):
        self.first = first
        self.ctx = SimpleNamespace(gems={"Arctic Howl": {"skillTypes": ["Warcry"]}})

    def main_group(self):
        return {"index": 1}

    def groups(self):
        return [{"index": 1, "enabled": True, "gems": [{"name": "Boneshatter"}]},
                {"index": 2, "enabled": True, "gems": [{"name": self.first}, {"name": "Arctic Howl"}]}]

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": [{"name": "Boneshatter", "group": 1, "attack": True},
                               {"name": "Arctic Howl", "group": 2, "empowers": True}]}
        assert name == "useRates"
        return {"rates": [{"index": 2, "name": "Arctic Howl", "speed": 0.125, "castRate": 1.0}]}


def test_a_spirit_vessels_warcry_empowers_the_companion_not_the_player():
    a = assumptions.Assumptions(_VesselBuild("Spirit Vessel"))
    uses, how = a.empowered_uses({"Speed": 1.0}, None)
    assert uses == 0.0 and "Spirit Vessel companion's" in how
    uses, how = assumptions.Assumptions(_VesselBuild("Arctic Howl")).empowered_uses({"Speed": 1.0}, None)
    assert "Spirit Vessel" not in how  # (the player's own group still reaches the Warcry branches)


def _old_explosions(made, hit_time, breakers, seconds, limit):
    """midnight_explosions before MECHBB5 (the boss standing still), to pin leave=0 to it."""
    import math as m
    if made <= 0:
        return 0.0
    by_hits = hit_time is not None and hit_time <= seconds
    life = hit_time if by_hits else seconds
    if breakers > 0:
        explode = 1.0 if by_hits else 1.0 - m.exp(-breakers * seconds)
        mean = (1.0 - m.exp(-breakers * life)) / breakers
    else:
        explode, mean = (1.0 if by_hits else 0.0), life
    if explode <= 0:
        return 0.0
    if mean > 0:
        made = min(made, max(limit, 1.0) / mean)
    return made * explode


@pytest.mark.parametrize("args", [(1.0, 2.0, 0.0, 10.0, 10.0), (3.0, 4.0, 0.5, 10.0, 10.0), (1.0, None, 0.3, 10.0, 10.0),
                                  (5.0, 12.0, 0.2, 10.0, 10.0), (0.4, None, 0.0, 10.0, 10.0), (8.0, 1.5, 2.0, 10.0, 3.0)])
def test_midnight_explosions_standing_boss_unchanged(args):
    assert models.midnight_explosions(*args) == pytest.approx(_old_explosions(*args), rel=1e-9)
    assert models.midnight_explosions(*args, leave=0.0) == pytest.approx(_old_explosions(*args), rel=1e-9)


def test_midnight_explosions_walk_out_cuts():
    # hit-broken only, 4 s after it is made, the boss leaving 0.1 a second: e^-0.4 of them break on it
    still = models.midnight_explosions(1.0, 4.0, 0.0, 10.0, 100.0)
    walk = models.midnight_explosions(1.0, 4.0, 0.0, 10.0, 100.0, leave=0.1)
    assert walk / still == pytest.approx(math.exp(-0.4), rel=1e-9)
    # breakers only: the share that breaks on the boss is b/(b+k)(1-e^-(b+k)D) of those made
    b, k, d = 0.5, 0.2, 10.0
    walk = models.midnight_explosions(1.0, None, b, d, 100.0, leave=k)
    assert walk == pytest.approx(b / (b + k) * (1 - math.exp(-(b + k) * d)), rel=1e-9)


def test_midnight_explosions_walk_out_holds_the_limit():
    # the Limit binds: crystals left behind live their 10 s, so fewer are made and the cut is deeper than the share
    made, hit_time, limit = 5.0, 2.0, 10.0
    still = models.midnight_explosions(made, hit_time, 0.0, 10.0, limit)
    walk = models.midnight_explosions(made, hit_time, 0.0, 10.0, limit, leave=0.2)
    share = math.exp(-0.2 * hit_time)
    assert still == pytest.approx(limit / hit_time)  # (Little's law at the Limit)
    mean = hit_time * share + 10.0 * (1 - share)
    assert walk == pytest.approx(limit / mean * share, rel=1e-9)
    assert walk / still < share


def test_midnight_zenith_model_walk_rows():
    level = {}
    kw = dict(crits=2.0, crits_how="x", area_hits=3.0, hit=2000.0, breakers=0.0, breakers_how="none",
              crystal_hit=1000.0, level=level, seconds=10.0, life=4768.0)
    still_mods, _ = models.midnight_zenith_model(**kw)
    mods, notes = models.midnight_zenith_model(**kw, leave=0.1, leave_fixed=0.05, leave_how="the preset's moves")
    assert mods[0]["value"] < still_mods[0]["value"]
    basis = notes[0]["basis"]
    assert "walking out of the 2.2 m blast" in basis and "standing still" in basis and "every move the mean length" in basis
    # no leave: no walk text, the old value
    _, still_notes = models.midnight_zenith_model(**kw)
    assert "walking out" not in still_notes[0]["basis"]


# --- Starborn Onslaught's ring of stars against the boss's path (MECHBB5; MECH149's item) ---

def test_star_ring_share_at_the_impact_is_the_old_area_reading():
    # the boss at the impact: the ring's sliver within reach, (reach^2 - inner^2) / (outer^2 - inner^2)
    assert models.star_ring_share(0.0, 2.3, 2.0, 6.0) == pytest.approx((2.3 ** 2 - 4) / (36 - 4), rel=1e-9)
    # inside the ring with the whole reach in it: pi reach^2 over the ring's area
    assert models.star_ring_share(4.0, 1.5, 2.0, 6.0) == pytest.approx(1.5 ** 2 / 32, rel=1e-9)
    # far outside: nothing
    assert models.star_ring_share(9.0, 2.3, 2.0, 6.0) == 0.0


def test_star_path_hits_standing_boss_and_determinism():
    still = models.star_path_hits(20.0, 2.0, 6.0, 2.3, 0.3, 0.3, 0.0, 0.0)
    assert still == pytest.approx(20 * (2.3 ** 2 - 4) / 32, rel=1e-9)
    a = models.star_path_hits(20.0, 2.0, 6.0, 2.3, 0.3, 0.3, 0.2, 4.0)
    models.star_path_hits.cache_clear()
    assert models.star_path_hits(20.0, 2.0, 6.0, 2.3, 0.3, 0.3, 0.2, 4.0) == a  # (fixed seed: the same answer)
    # walking into the ring lands more stars than standing at the impact; huge moves carry it past the ring
    assert a > still
    far = models.star_path_hits(20.0, 2.0, 6.0, 2.3, 0.3, 0.3, 2.0, 40.0)
    assert far < still


def test_star_fall_hits_headline_is_the_fewer_of_the_two_ends():
    head0, scaled0, dist0, _ = models.star_fall_hits({}, 2.0, 0.3)
    head, scaled, dist, how = models.star_fall_hits({}, 2.0, 0.3, (("low", 8 / 60, 4.0), ("high", 12 / 60, 4.0)))
    lo = models.star_path_hits(20.0, 2.0, 6.0, 2.3, 0.3, 0.3, 8 / 60, 4.0)
    hi = models.star_path_hits(20.0, 2.0, 6.0, 2.3, 0.3, 0.3, 12 / 60, 4.0)
    assert head == pytest.approx(min(lo, hi)) and (scaled, dist) == (scaled0, dist0)
    assert head0 == pytest.approx(20 * (2.3 ** 2 - 4) / 32, rel=1e-9)  # (no moves: the old headline)
    assert "into the ring and out of it" in how and "standing at the impact" in how
    # a boss that doesn't move (rate 0) reads as standing
    assert models.star_fall_hits({}, 2.0, 0.3, (("none", 0.0, 4.0),))[0] == pytest.approx(head0)


def test_cloud_growth_reads_radius_by_default():
    # (MECHBB5: "Gains 20% more Radius per second, up to a maximum of 80%" read as radius: x1.8 at the cap, not x1.34)
    assert models.CLOUD_GROWTH_MODE == "radius"
    assert models.cloud_grown_radius(1.0, 4.0, 20.0, 80.0, models.CLOUD_GROWTH_MODE) == pytest.approx(1.8)
    assert models.cloud_grown_radius(1.0, 4.0, 20.0, 80.0, "area") == pytest.approx(math.sqrt(1.8))


def test_forge_hammer_and_starborn_make_molten_fissures():
    # (MECHBB5, R101-85 lll) their limits and Forge Hammer's Fissures' own 8 s (its hammer's 12 s is the Impact set's)
    assert models.MOLTEN_MAKERS["Forge Hammer"] == ("forge_hammer_base_maximum_number_of_fissures", 10.0)
    assert models.MOLTEN_MAKERS["Starborn Onslaught"] == ("volcanic_fissure_base_maximum_number_of_fissures", 8.0)
    assert models.MOLTEN_OWN_SET_DURATION == {"Forge Hammer": 8.0}
    assert {"Forge Hammer", "Starborn Onslaught"} <= models.MOLTEN_FISSURE_SKILLS_1_0
    # both lay every Fissure at the boss (spiral / nova): no arc share
    for name in ("Forge Hammer", "Starborn Onslaught"):
        assert models.molten_fissures_a_use(name, {"base_number_of_fissures": 5}, {}, [], 0.5) == 5


def test_totem_costs_stand_down_over_the_overlay(monkeypatch):
    """(FIXUP11) over the 1.0 overlay the placement / use factors are 1: PoB's own 1.0 costs are used as read."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.totem_place_cost_1_0("Ancestral Warrior Totem") == (1.0, "")
    assert models.totem_place_cost_1_0("Shockwave Totem") == (1.0, "")
