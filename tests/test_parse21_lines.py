"""PARSE21 (19 Dec 2026): Coagulation's "N% more Area of Effect of Ground Surfaces you create" widens the Blood Grounds
Rivers of Blood reads (models.widen_blood_grounds; MECHR38 FOR parse-3). Pure: no PoB."""
from __future__ import annotations

import inspect
import math

import pytest

from builder.search import assumptions, models

COAG = "20% more Area of Effect of Ground Surfaces you create"


def test_coagulation_widens_each_blood_ground_by_the_root_of_its_area():
    uses = {"Blade Plunge (from Blood Stance)": (0.5, "stance", 4.0, 2.0),
            "Blood Nova": (0.25, "nova", 4.0, 1.6)}
    out = models.widen_blood_grounds(uses, [COAG])
    k = math.sqrt(1.2)
    assert out["Blade Plunge (from Blood Stance)"][3] == pytest.approx(2.0 * k)
    assert out["Blood Nova"][3] == pytest.approx(1.6 * k)
    assert out["Blood Nova"][:1] == (0.25,) and out["Blood Nova"][2] == 4.0
    assert "x1.095 radius" in out["Blood Nova"][1]
    # the wider ground covers more of the pack, so more kills land on it (capped at the pack)
    assert models.blood_ground_share(out)[0] > models.blood_ground_share(uses)[0]


def test_no_coagulation_leaves_the_grounds_and_vaal_fields_are_not_widened():
    uses = {"Blade Plunge (from Blood Stance)": (0.5, "stance", 4.0, 2.0),
            models.VAAL_FIELDS_KEY: (0.3, "fields", 1.0, models.VAAL_FIELD_RADIUS),
            "old 2-tuple": (0.1, "no radius")}
    assert models.widen_blood_grounds(uses, ["Some other line"]) is uses
    out = models.widen_blood_grounds(uses, [COAG, COAG])
    assert out[models.VAAL_FIELDS_KEY] == uses[models.VAAL_FIELDS_KEY]
    assert out["old 2-tuple"] == uses["old 2-tuple"]
    assert out["Blade Plunge (from Blood Stance)"][3] == pytest.approx(2.0 * math.sqrt(1.44))


def test_the_rivers_block_widens_its_grounds_before_scoring_them():
    src = inspect.getsource(assumptions)
    i = src.index("rb_uses = models.widen_blood_grounds(")
    assert i < src.index("models.blood_ground_share(rb_uses)")
    assert src.index("rb_uses[models.VAAL_FIELDS_KEY]") < i


# --- A67-455 (AUDIT106, PLAUSIBLE OVER): Hiltless's Blood Loss on you is the part of the self hit that reaches Life ---
from builder.search import parse11_lines as p11  # noqa: E402

ADDED = "Attacks that consume Blood-Soaked deal 3 to 6 Added Physical Damage per 10 Blood Loss on you"
SELF = "Take Physical Damage equal to 8% of your maximum Life when you use an Attack"
BLOOD = "Physical damage taken this way causes Blood Loss"


def test_a_life_build_keeps_the_whole_self_hit_and_the_after_row_reads_its_regeneration():
    to_life, after, how = p11.self_hit_to_life(80.0, {"uses": 2.0, "life_regen": 100.0})
    assert to_life == 80.0 and after == pytest.approx(30.0) and how == ""  # (80 - 100 x 0.5 s)
    adds, notes = p11.blood_loss_added([ADDED, SELF, BLOOD], "Sword Slash", 1.0, 1000.0, "", {"uses": 2.0,
                                                                                              "life_regen": 100.0})
    assert adds == [("Sword Slash", pytest.approx(24.0), pytest.approx(48.0))]  # (as before: 8 steps)
    assert "30 Blood Loss, +9.0 to 18.0" in notes[0]["basis"]


def test_energy_shield_takes_what_it_refills_between_uses_and_mind_over_matter_its_share():
    # dt 0.5 s: ES regen 40/s x 0.5 = 20, recharge 100/s x (0.5 - 0.3 delay) = 20: ES takes 40 of the 80
    to_life, _, how = p11.self_hit_to_life(80.0, {"uses": 2.0, "es": 500.0, "es_regen": 40.0, "es_recharge": 100.0,
                                                  "es_delay": 0.3})
    assert to_life == pytest.approx(40.0) and "Energy Shield takes 40" in how
    to_life, _, how = p11.self_hit_to_life(80.0, {"uses": 2.0, "mom": 25.0})
    assert to_life == pytest.approx(60.0) and "Mind over Matter" in how
    # a pool that refills nothing between uses (delay past the interval, no regen) is drained: all to Life
    assert p11.self_hit_to_life(80.0, {"uses": 2.0, "es": 500.0, "es_recharge": 100.0, "es_delay": 2.0})[0] == 80.0
    adds, _ = p11.blood_loss_added([ADDED, SELF, BLOOD], "Sword Slash", 1.0, 1000.0, "",
                                   {"uses": 2.0, "es": 500.0, "es_regen": 40.0, "es_recharge": 100.0, "es_delay": 0.3})
    assert adds == [("Sword Slash", pytest.approx(12.0), pytest.approx(24.0))]  # (40 Blood Loss: 4 steps)


def test_a_self_hit_energy_shield_takes_whole_says_so():
    # (POE2T34681: Worldcutter, 7.2 s between Attacks past the 4 s delay: ES 8/s regen + 50/s recharge refills it all)
    adds, notes = p11.blood_loss_added([ADDED, SELF, BLOOD], "Worldcutter", 1.0, 1309.0, "",
                                       {"uses": 0.1389, "es": 400.0, "es_regen": 8.0, "es_recharge": 50.0,
                                        "es_delay": 4.0})
    assert adds == [] and notes[0]["basis"].startswith("no Life missing at a use: Energy Shield takes 105")

def test_the_hiltless_reader_passes_the_build_pools_and_the_self_hit_readers_uses():
    src = inspect.getsource(assumptions.hiltless_blood_loss)
    assert "HILTLESS_POOL_FIELDS" in src and "attack_self_uses" in src
    assert {"EnergyShield", "sharedMindOverMatter", "LifeRegenRecovery"} <= set(assumptions.HILTLESS_POOL_FIELDS)
    body = inspect.getsource(assumptions.Assumptions.models)
    assert body.index("build.attack_self_uses = sh11_uses") < body.index("hiltless_blood_loss(")


# --- MECHR42 (mech-r1, 19 Dec): the Ignite spread is a clear-only credit; a trap gem's own line only with that trap ---
from builder.search import objective  # noqa: E402


def test_the_spread_credit_is_clear_only_and_popped_into_the_clear_score():
    line = "Ignites you inflict spread to other Enemies that stay within 1.5 metres for 0.5 seconds"
    mods, notes = models.ignite_spread_model([line], 100.0, 0.5, 6.0, 2.0, 10.0, False)
    assert mods == [] and notes[0][objective.CLEAR_ADDED_NOTE] > 0
    body = inspect.getsource(assumptions.Assumptions.models)
    first = body.index("build.objective.set_clear_added(searchb33_pop(hand_notes))")
    assert first < body.index("is_clear = is_pop(is_notes)")  # (after the models' pop, so it is merged, not reset)
    assert "{**(getattr(build.objective, \"clear_added\", None) or {}), **is_clear}" in body


def test_a_trap_gems_own_spread_line_is_read_only_with_that_trap_as_the_main():
    body = inspect.getsource(assumptions.Assumptions.models)
    assert 'if not str(e.get("source") or "").startswith("gem:")' in body
    assert 'str(e.get("source"))[4:] == main.name' in body
    assert "ignite_spread_model(\n                is_lines," in body.replace("\r\n", "\n")


# --- round 2, MECHR26 row 1209: Riptide's Freeze Buildup on Parried targets (models.parry_line_mods) ---
RIPTIDE = "(200-300)% increased Freeze Buildup inflicted on Parried targets"


def test_riptide_raises_pobs_freeze_buildup_under_its_parried_box_when_the_build_parries():
    plan = models.ParryPlan(box=0.4, lost=0.1, how="parry the boss every 5 s")
    mods, notes = models.parry_line_mods(plan, {"_texts": ["250% increased Freeze Buildup inflicted on Parried targets"]},
                                         None)
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("EnemyFreezeBuildup", "INC", 250.0)]
    assert "ParryActive" in str(mods[0])  # (POE2T34684: PoB raises FreezeBuildupAvg x3.5 only with the box on)
    assert notes[0]["label"].startswith("Riptide") and "40%" in notes[0]["value"]


def test_riptide_gives_nothing_without_parrying():
    plan = models.ParryPlan(box=0.0, lost=0.0, how="")
    mods, notes = models.parry_line_mods(plan, {"_texts": ["250% increased Freeze Buildup inflicted on Parried targets"]},
                                         None)
    assert mods == [] and "doesn't parry" in notes[0]["basis"]
    assert models.RIPTIDE_FREEZE.match("300% increased Freeze Buildup inflicted on Parried enemies")


# --- round 2, MECHR26 row 1167: Ervig's Cane "Enemies you Hinder are Dazed" (conditions._dazed) ---
from builder.search import conditions  # noqa: E402


def test_the_boss_is_dazed_at_least_while_the_build_hinders_it():
    stats = {"_debuff_extra": {"conditionEnemyHindered": (0.3, "a Hinder source 30% of the fight")}}
    value, how, *share = conditions._dazed(["Enemies you Hinder are Dazed"], stats)
    assert share and share[0] == pytest.approx(0.3) and "Dazed while Hindered" in how
    assert conditions._dazed(["Enemies you Hinder are Dazed"], {}) == (0.0, "")  # (no Hinder: no Daze)
    assert conditions._dazed([], stats) == (0.0, "")  # (Hinder without the line: no Daze)


def test_the_daze_line_is_no_hinder_source_and_fungal_terrain_hinders():
    value, how = conditions.debuff_uptime("conditionEnemyHindered")(["Enemies you Hinder are Dazed"], {})[:2]
    assert value == 0.0 and how == ""  # (POE2T34685: it showed as a 0 "Hinder source" before)
    assert "fungal_terrain_hinder_on_hit_%" in conditions.HINDER_HIT_STATS  # (POE2T34685: Hindered 50% on the Cane)


# --- round 2, MECHR26 row 1365: The Celestial Brace "Gain Fortified when you Block a Hit while your Shield is Raised" ---
FORT = "Gain Fortified when you Block a Hit while your Shield is Raised"


def test_fortified_uptime_from_raised_blocks_and_the_recently_lockout():
    # a boss hit every 2 s, half of them Blocked with the shield raised: (2 + 4) / (2 + 4 + 4 + 2 / 0.5) = 6 / 14
    assert models.fortified_uptime(2.0, 0.5) == pytest.approx(6 / 14)
    assert models.fortified_uptime(2.0, 0.0) == 0.0 and models.fortified_uptime(0.0, 0.5) == 0.0
    mods, notes = models.fortified_model([FORT], 2.0, 0.5, "the shield raised 50%")
    got = {(m["name"], m["type"]): m["value"] for m in mods}
    assert got[("BlockChanceMax", "BASE")] == pytest.approx(50 * 6 / 14, abs=1e-3)
    assert got[("BlockChance", "BASE")] == pytest.approx(50 * 6 / 14, abs=1e-3)
    assert got[("StunThreshold", "MORE")] == pytest.approx(100 * 6 / 14, abs=1e-3)
    assert "43% of the fight" in notes[0]["value"]


def test_no_raised_block_no_fortified_and_no_line_nothing():
    mods, notes = models.fortified_model([FORT], 2.0, 0.0, "no Raise Shield taps or held block channel")
    assert mods == [] and notes[0]["value"] == "0% of the fight"
    assert models.fortified_model(["something else"], 2.0, 0.5, "") == ([], [])


def test_cannot_be_light_stunned_while_channeling_drops_the_channelled_share():
    """(PARSE21, MECHR26 row 106) Ervig's Cane / a soul core: no Light Stun in the share of the fight you channel."""
    from builder.search import recovery
    from tests.test_mechd33_blocked_light_stun import _stats

    assert recovery.CHANNEL_NO_LIGHT_STUN.match("Cannot be Light Stunned while Channeling")
    stats = _stats(EffectiveBlockChance=30.0)
    rate, _ = recovery._light_stuns(stats)
    if rate <= 0:
        pytest.skip("the default boss's hits don't Light Stun at this threshold")
    blended, how = recovery._light_stuns_raised({**stats, "_channel_immune_share": 0.6})
    assert blended == pytest.approx(0.4 * rate) and "you channel" in how
    both, _ = recovery._light_stuns_raised({**stats, "_refute_share": 0.5, "_channel_immune_share": 0.8})
    assert both == pytest.approx(0.0, abs=1e-9)  # (Refutation's half first, the channel the half left)
    assert recovery._light_stuns_raised(stats)[0] == pytest.approx(rate)


def test_hits_to_fill_is_the_exact_expectation_over_the_hit_mix():
    """(PARSE21 r4) the blocked hits to fill the Heavy Stun bar from the hit mix, not ceil(1 / average)."""
    from builder.search import recovery

    assert recovery.hits_to_fill([(1.0, 3.0)]) == pytest.approx(1.0)  # (every hit fills it)
    assert recovery.hits_to_fill([(0.5, 3.0)]) == pytest.approx(2.0)  # (half the hits avoided: build nothing)
    assert recovery.hits_to_fill([(1.0, 0.5)]) == pytest.approx(2.0)
    assert recovery.hits_to_fill([(1.0, 0.4)]) == pytest.approx(3.0)
    # half big (fills alone), half small (a third): average 1.67 bars, so ceil(1 / mean) said 1 hit; really ~1.75
    mixed = recovery.hits_to_fill([(0.5, 3.0), (0.5, 1 / 3)])
    assert 1.6 < mixed < 1.9
    assert recovery.hits_to_fill([]) == float("inf")


def test_channel_heavy_stun_reads_the_presets_skill_hits():
    from builder.search import boss_hits, recovery

    from builder.search import bosses

    name = sorted(bosses.REAL)[0]
    if not [r for r in boss_hits.skill_hits(name) if not r.get("nuke") and not r.get("red")]:
        pytest.skip("no skill list for the default boss")
    stats = {"StunThreshold": 1500.0, "enemySkillTime": 0.7, "_boss": name,
             **{f"{t}TakenHit": 800.0 for t in ("Physical", "Fire", "Cold", "Lightning", "Chaos")}}
    listed = recovery.skill_heavy_buildups(stats)
    assert listed is not None and "blockable damaging skills" in listed[1]
    share, rate, how = recovery.channel_heavy_stun(stats)
    assert 0 < share < 1 and "on average" in how


def test_channel_immunity_takes_raise_shield_and_reprieve_time_once():
    """(AUDIT106 A67-473) Raise Shield / Runic Reprieve are channels: with the line their time is immune, counted once."""
    from builder.search import recovery
    from tests.test_mechd33_blocked_light_stun import _stats

    stats = _stats(EffectiveBlockChance=30.0)
    rate, _ = recovery._light_stuns(stats)
    if rate <= 0:
        pytest.skip("the default boss's hits don't Light Stun at this threshold")
    on = {**stats, "_channel_immune": True}
    held, _ = recovery._light_stuns_raised({**on, "_channel_immune_share": 0.3, "_raised_share": 0.3})
    assert held == pytest.approx(0.7 * rate)  # (the 30% held is immune once, not 30% + 30%)
    side, _ = recovery._light_stuns_raised({**on, "_channel_immune_share": 0.0, "_raised_share": 0.3,
                                            "_reprieve_share": 0.2})
    assert side == pytest.approx(0.5 * rate)  # (their time immune even when the channel share missed it)


def test_fills_alone_readers_share_the_hit_mix_and_the_worst_preset():
    """(PARSE21 r5) a parry / a Raise Shield tap / a Runic Reprieve channel read the presets' own hits (recovery.hit_mix),
    the composite boss on its worst real preset (recovery.on_worst_preset)."""
    from builder.search import bosses, recovery

    stats = {**{f"{t}TakenHit": 900.0 for t in ("Physical", "Fire", "Cold", "Lightning", "Chaos")},
             "StunThreshold": 2500.0, "enemySkillTime": 0.7, "_boss": bosses.DEFAULT}
    for how in (recovery.parry_heavy_stun(stats)[1], recovery.raised_tap_heavy_stun(stats, 1.0, 0.3)[1],
                recovery.reprieve_heavy_stun(stats, 1.0, 0.2)[1]):
        assert "the worst real preset" in how and "blockable damaging skills" in how
    real = {**stats, "_boss": sorted(bosses.REAL)[0]}
    buildups, how = recovery.hit_mix(real)
    assert buildups and "blockable damaging skills" in how
    full = sum(w for w, b in buildups if b >= 1)
    assert recovery.reprieve_heavy_stun(real, 1.0, 0.2)[0] == pytest.approx(min(1.0, 0.2 * full * 3))


def test_a_channelled_hit_timer_main_takes_its_time_lines_as_dps_cuts():
    """(PARSE21 r7) Shield Charge's DPS runs on HitSpeed (its minimum channel time), so speed time lines become DPS MORE."""
    from builder.search import models

    tap = {**models.line(models.TIME_LINE, -24.5, skill="Shield Charge"), models.PLAYER_TIME_KEY: "Heavy Stuns from taps"}
    hold = {**models.line(models.TIME_LINE, -10, skill="Shield Charge"), models.PLAYER_TIME_KEY: False}
    other = models.line(models.TIME_LINE, -5, skill="Spark")
    mods, count = models.time_lines_as_dps([tap, hold, other], "Shield Charge")
    assert count == 1 and mods[1] == hold and mods[2] == other
    assert mods[0]["kind"] == "Raw" and mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(-24.5)
    assert models.time_cuts(mods, "Shield Charge") == [("Heavy Stuns from taps", pytest.approx(0.245))]
    assert models.time_cuts([tap], "Shield Charge") == models.time_cuts(mods, "Shield Charge")
