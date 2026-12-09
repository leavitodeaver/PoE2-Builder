"""MECHD29 (9 Dec): RESEARCH102's answers R102-18..23 applied."""
import pytest

from builder.search import models
from builder.search.models import Skill


def test_electrocuting_arrows_rod_adds_its_1_0_default_extra_lightning_for_the_time_it_is_attached(monkeypatch):
    """R102-18 (MEDIUM): a Rod attaches to an Electrocuted boss and stays to its next Electrocution (the model's reading,
    now tagged); 1.0.0 line 888: hits on a Rod target gain 20% of Damage as extra Lightning by default, counted for the
    Rod's share of the fight under the 1.0 rules, absent under 0.5's."""
    ea = Skill("Electrocuting Arrow", attack=True, cast_time=0.8)
    other = Skill("Lightning Arrow", attack=True)
    stats = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 50}
    share, _ = models.rod_share(ea, stats, other)
    assert 0 < share < 1
    monkeypatch.setenv("POE2_RULES", "1.0")
    mods, notes = models.rod_model([ea, other], stats, other)
    gain = [m for m in mods if m["name"] == "DamageGainAsLightning"]
    assert len(gain) == 1 and gain[0]["type"] == "BASE" and gain[0]["value"] == pytest.approx(20 * share, abs=1e-3)
    assert "R102-18" in notes[0]["basis"] and "line 888" in notes[0]["basis"]
    none = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 0}  # never Electrocuted: the Rod stays, all 20%
    mods, _ = models.rod_model([ea], none, ea)
    assert [(m["name"], m["value"]) for m in mods] == [("DamageGainAsLightning", 20)]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not [m for m in models.rod_model([ea, other], stats, other)[0] if m["name"] == "DamageGainAsLightning"]


def test_charged_marks_ground_lasts_its_6_s_times_the_groups_skill_effect_duration():
    """R102-19 (MEDIUM-HIGH): Charged Mark's 6 s is base_skill_effect_duration, so the Mark group's DurationMod lengthens
    it (Conditions.charged_mark's 4th value; shocked_ground reads it, with the flat 6 s as a row); a 3-value entry keeps 6 s."""
    from types import SimpleNamespace
    from builder.search.conditions import Conditions, shocked_ground

    def call(what, **_):
        if what == "useRates":
            return {"rates": [{"durationMod": 1.5}]}
        return {"skills": [{"name": "Voltaic Mark", "group": 2, "castTime": 0.5, "cooldown": 1.0}]}
    c = Conditions.__new__(Conditions)
    c.build = SimpleNamespace(groups=lambda: [{"index": 2, "gems": [{"name": "Voltaic Mark", "level": 20},
                                                                    {"name": "Charged Mark", "level": 1}]}], call=call)
    rate, how, radius, seconds = c.charged_mark({"Speed": 1.0, "HitChance": 100, "ElectrocuteBuildupAvg": 50})
    assert seconds == pytest.approx(9.0) and rate > 0
    up, how = shocked_ground({"Speed": 1, "_sg_charged_mark": (0.05, "one per 20 s", 1.4, 9.0)}, [])
    flat, _ = shocked_ground({"Speed": 1, "_sg_charged_mark": (0.05, "one per 20 s", 1.4)}, [])
    assert up > flat > 0  # (both after the boss walks out of it: the standing-still rows are 45% / 30%)
    assert "standing still in it 45%" in how and "R102-19" in how and "flat 6 s: 30%" in how
    assert "R102-19" not in shocked_ground({"Speed": 1, "_sg_charged_mark": (0.05, "x", 1.4)}, [])[1]


def test_cadence_on_a_channelled_sustained_skill_gains_one_stack_per_sustain():
    """R102-24 (MEDIUM; replaces R102-20's flat rate): one stack per Sustain, Sustains/s = attacks/s / (the skill's
    sustain % / 100) (100% without a stat), stacks = min(6, 4 s x that) with their own speed, no lockout; non-main 0;
    a Sustained skill that isn't channelled takes the per-use rule, labelled."""
    import math
    rampage = Skill("Rampage", attack=True, group=1)
    n, why, play = models.cadence_share(rampage, {"Speed": 1.0}, rampage)
    assert n == pytest.approx(4 / (1 - 4 * 0.08)) and "R102-24" in why and "no lockout" in why  # 5.88 stacks
    assert models.cadence_share(rampage, {"Speed": 2.0}, rampage)[0] == pytest.approx(6.0)  # the cap
    # (prev: this line's last value taken back out: 47% applied with 1.47 attacks/s reads the same as 1.0)
    assert models.cadence_share(rampage, {"Speed": 1.47}, rampage, prev=47.0)[0] == pytest.approx(n)
    volcano = Skill("Volcano", attack=True, group=1)
    assert models.cadence_share(volcano, {"Speed": 1.0}, volcano)[0] == pytest.approx(n)  # its 100%
    inc = Skill("Incinerate", group=1)  # (its 500%: a Sustain every 5 casts)
    assert models.cadence_share(inc, {"Speed": 2.0}, inc)[0] == pytest.approx(1.6 / (1 - 1.6 * 0.08))
    assert models.cadence_share(rampage, {"Speed": 1.0}, Skill("Boneshatter", attack=True, group=2))[0] == 0.0
    rain = Skill("Rain of Arrows", attack=True, group=1)
    share, why, _ = models.cadence_share(rain, {"Speed": 1.0}, rain)
    assert share > 0 and "isn't channelled" in why and "R102-24" in why



def test_heartbound_loops_self_hit_is_cut_by_your_armour_at_its_own_size():
    """R102-25 (MEDIUM-LOW): 'N Physical Damage taken on Minion Death' is a Hit: Armour applies per ring line at its
    size (PoB's ratio 10, the cap); no Armour read: unreduced (the old pin)."""
    lines = ["300 Physical Damage taken on Minion Death", "1000 Physical Damage taken on Minion Death"]
    assert models.heartbound_damage(lines, (0.5, "x"))[0] == pytest.approx(650.0)
    taken, notes = models.heartbound_damage(lines, (0.5, "x"), armour=3000.0)
    kept = 300 * (1 - 3000 / 6000) + 1000 * (1 - 3000 / 13000)
    assert taken == pytest.approx(0.5 * kept) and "R102-25" in notes[0]["basis"] and "row unreduced 650" in notes[0]["basis"]
    assert models.heartbound_damage(lines[:1], (1.0, "x"), armour=1e9, cap=75.0)[0] == pytest.approx(75.0)


def test_resonance_fill_to_maximum_lines_key_on_the_gains_original_kind():
    """R102-28 (MEDIUM): 'if you would gain <K> Charges, you instead gain up to your maximum' rolls on the original kind
    before Resonance changes it, as the extra-charge chances (0.4.0): weighted by each kind's share of the gains."""
    from builder.search.conditions import _extra_charges_before_resonance
    line = "20% chance that if you would gain Frenzy Charges, you instead gain up to your maximum number of Frenzy Charges"
    # (Power gains, all from Frenzy sources turned by Resonance: the Frenzy line's 20%; half from each: 10%)
    _, fill, how = _extra_charges_before_resonance([line], "Power", {"Frenzy": 1.0, "Power": 0.0}, 1.0)
    assert fill == pytest.approx(0.2) and any("R102-28" in h for h in how)
    assert _extra_charges_before_resonance([line], "Power", {"Frenzy": 0.5, "Power": 0.5}, 1.0)[1] == pytest.approx(0.1)


def test_hits_destroying_kills_cut_only_the_hit_kill_share_of_the_adds_corpses():
    """R102-27 (MEDIUM-HIGH): 'Enemies killed by your Hits are destroyed': DoT and minion kills leave corpses; the cut is
    the main skill's hit share of its damage (0 for a minion main); True (old callers) the full cut."""
    stats = {models.ADD_KILLS_STAT: 0.5}
    share = models.hit_kill_share({"TotalDPS": 300.0, "IgniteDPS": 100.0}, Skill("Fireball", spell=True))
    assert share == pytest.approx(0.75)
    stats[models.KILLS_DESTROYED_STAT] = share
    assert models.corpse_supply(set(), stats) == pytest.approx(0.125) and "R102-27" in models.add_corpses_note(stats)
    minion = Skill("Skeletal Warrior", summon={"persistent": True, "limit": 4})
    assert models.hit_kill_share({"TotalDPS": 300.0}, minion) == 0.0
    assert models.hit_kill_share({}, None) == 1.0
    stats[models.KILLS_DESTROYED_STAT] = True
    assert models.corpse_supply(set(), stats) == 0.0


def test_natures_archons_limit_and_duration_raise_vine_arrows_plants_as_a_time_mix():
    """The manager 13:57: Nature's Archon's +2 Limit and 200% more Duration move no PoB DPS (POE2T16858), only the
    tool's count of plants standing: Vine Arrow's plants = (1 - u) x min(L, p s) + u x min(L + 2, p x 3 s)."""
    clouds = [("Gas Arrow", 1000.0, 1.0)]
    plain, _ = models.vine_plant_model(-50, 1, 0.25, 8.0, clouds)
    mods, notes = models.vine_plant_model(-50, 1, 0.25, 8.0, clouds, archon=(0.5, 2.0, 3.0))
    # plain: min(1, 2) = 1 plant; with the Archon: min(3, 6) = 3; mixed 0.5 x 1 + 0.5 x 3 = 2
    assert mods[0]["value"] == pytest.approx(2 * plain[0]["value"]) and "Nature's Archon up 50%" in notes[0]["basis"]
    assert models.vine_plant_model(-50, 1, 0.25, 8.0, clouds, archon=(0.0, 2.0, 3.0))[0] == plain
