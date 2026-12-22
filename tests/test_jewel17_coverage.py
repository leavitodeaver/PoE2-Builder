"""JEWEL17 coverage (COVU4's family 6, the class-switch passive options): engine-free tests."""
import math

from builder.search import models
from builder.search.models import Skill

SOUL = "Soul Offering"


def _skel(limit, persistent=True, duration=0.0, name="Summon Skeletal Warriors"):
    return Skill(name, 2, summon={"persistent": persistent, "limit": limit, "duration": duration, "reviveSpeed": 1.0})


def _offering(name=SOUL, group=1):
    return Skill(name, group)


def _more(mods, name):
    return [m for m in mods if m.get("name") == name]


def test_no_skeleton_means_no_offering():
    mods, notes = models.offering_target_model([_offering()], {1: []}, [], {SOUL: 6.0})
    assert notes and notes[0]["value"] == "0%"
    assert {m["name"] for m in mods} == {"Damage", "BuffEffect"}
    assert all(abs(m["value"] + 100) < 1e-9 for m in mods)


def test_one_skeleton_shared_revive_cycle():
    # one Skeleton, 6 s spike, 7.5 s revive: up 6 of every 7.5 s
    mods, notes = models.offering_target_model([_offering(), _skel(1)], {1: []}, [], {SOUL: 6.0})
    assert notes[0]["value"] == "80%"
    assert abs(_more(mods, "BuffEffect")[0]["value"] + 20) < 1e-3


def test_many_skeletons_share_one_revive_timer():
    # (MECHR60's one revive timer; the old form gave each dead Skeleton its own) 4 Skeletons, a 2 s spike each: they die at
    # 0, 2, 4 and 6 s, each death puts 7.5 s / its place in the row on the timer (at most 7.5 s), so it ends at 13.375 s
    mods, notes = models.offering_target_model([_offering(), _skel(4)], {1: []}, [], {SOUL: 2.0})
    left = 0.0
    for place in range(1, 5):
        left = min(max(left - 2.0, 0.0) + 7.5 / place, 7.5)
    assert abs(6.0 + left - 13.375) < 1e-9
    share = 4 * 2 / (6.0 + left)
    assert abs(_more(mods, "BuffEffect")[0]["value"] + 100 * (1 - share)) < 1e-3


def test_many_skeletons_and_a_long_spike_are_always_up():
    # a 6 s spike: the timer always brings one back before the fourth dies
    assert models.offering_target_model([_offering(), _skel(4)], {1: []}, [], {SOUL: 6.0}) == ([], [])


def test_enough_time_between_casts_is_full_uptime():
    # a 20 s spike with 2 Skeletons: max(40, 27.5) = 40, up the whole time: no mod, no note
    mods, notes = models.offering_target_model([_offering(), _skel(2)], {1: []}, [], {SOUL: 20.0})
    assert mods == [] and notes == []


def test_danse_macabre_offerings_left_to_its_model():
    mods, notes = models.offering_target_model([_offering()], {1: [models.DANSE_MACABRE]}, [], {SOUL: 6.0})
    assert mods == [] and notes == []


def test_umbral_well_removes_skeleton_targets():
    texts = ["Skeletal Minions you would create instead grant you Umbral Souls for each Minion you would have created"]
    mods, notes = models.offering_target_model([_offering(), _skel(5)], {1: []}, texts, {SOUL: 6.0})
    assert notes[0]["value"] == "0%" and "Umbral Well" in notes[0]["basis"]


def test_temporary_skeletons_count_as_targets():
    mods, notes = models.offering_target_model(
        [_offering(), _skel(3, persistent=False, duration=8.0, name="Unearth Skeleton")], {1: []}, [], {SOUL: 6.0})
    assert mods == [] and notes == []


def test_unwilling_offering_uses_the_boss_adds():
    king = "The King in the Mists"
    kills = models.bosses.PRESETS[king].kills
    rate = sum(k.share * max(k.wave, 1) / k.every for k in kills)
    texts = ["Your Offerings can target Enemies in Culling range"]
    mods, notes = models.offering_target_model([_offering()], {1: []}, texts, {SOUL: 6.0}, king)
    want = 1 - math.exp(-rate * 6.0)
    assert 0 < want < 1
    assert abs(_more(mods, "BuffEffect")[0]["value"] + 100 * (1 - want)) < 1e-3
    assert notes[0]["confidence"] == "LOW"


def test_unwilling_offering_no_adds_is_zero():
    texts = ["Your Offerings can target Enemies in Culling range"]
    share, how = models.unwilling_add_share("no such boss", 6.0)
    assert share == 0.0
    mods, notes = models.offering_target_model([_offering()], {1: []}, texts, {SOUL: 6.0}, "no such boss")
    assert notes[0]["value"] == "0%"


def test_forbidden_entry_turns_it_off():
    assert models.offering_target_model([_offering()], {1: []}, [], {SOUL: 6.0},
                                        forbidden={models.OFFERING_TARGET_ENTRY}) == ([], [])


def test_mods_are_tagged_to_the_entry_and_skill():
    mods, _ = models.offering_target_model([_offering()], {1: []}, [], {SOUL: 6.0})
    assert all(m.get("tag") == models.OFFERING_TARGET_ENTRY for m in mods)


def test_rupture_explosions_move_no_build():
    # (the upper bound on every preset stays under 5 DPS: the no-effect entry's claim)
    worst = max(models.cursed_kill_explosion_bound(name)[0] for name in models.bosses.PRESETS)
    assert 0 <= worst < 5
    assert models.RUPTURE_EXPLODE.match("Cursed Enemies Killed by you, or by Allies in your Presence, have a 33% chance to "
                                        "Explode, dealing a quarter of their maximum Life as Physical Damage")
    assert models.RUPTURE_EXPLODE.match("Cursed Enemies killed by you, or by Allies in your Presence, have a 33% chance to "
                                        "explode, dealing a quarter of their maximum Life as Chaos damage")


SPEAR = models.Skill(models.EXPLOSIVE_SPEAR, 1)


def test_spear_frenzy_throws_from_the_charge_flow():
    flow = (1.0, "2.00/s made, 4.00/s wanted by Explosive Spear, Tame Beast")
    f, how = models.explosive_spear_frenzy_throws(3.0, flow)
    assert abs(f - 3.0 * 0.25) < 1e-9 and "25%" in how
    assert models.explosive_spear_frenzy_throws(3.0, (1.0, "2.00/s made, 4.00/s wanted by Storm Lance"))[0] == 0.0
    assert models.explosive_spear_frenzy_throws(3.0, None)[0] == 0.0


def test_spear_frenzy_throws_explode_and_hold_no_slot():
    # 3 throws/s, Limit 3, 2.5 s fuse: cap 1.2/s. Without Frenzy: x0.4. With 1 Frenzy-Charged throw/s: 1.2 + 1 = 2.2 -> x0.733
    mods0, _ = models.explosive_spear_limit_model(SPEAR, models.EXPLOSIVE_SPEAR_SET, 3.0, 3, 2.5)
    mods1, notes1 = models.explosive_spear_limit_model(SPEAR, models.EXPLOSIVE_SPEAR_SET, 3.0, 3, 2.5, frenzy=1.0,
                                                       frenzy_how="test")
    assert abs(mods0[0]["value"] - 100 * (0.4 - 1)) < 1e-3
    # (JEWEL18, R93-27: each Frenzy-Charged throw also sets off up to 3 lodged spears: 1.2 + 1 x 3 >= the 2 lodging
    # throws, so every spear explodes: x1; JEWEL17's x0.733 is the no-chaining row)
    assert mods1 == [] and notes1[0]["value"] == "x1" and "no chaining, x0.733" in notes1[0]["basis"]
    # 0.1 Frenzy throws/s: lodged 2.9, at most 1.2 + 0.1 x 3 = 1.5 explode, + 0.1: x0.533; no-chaining row x0.433
    mods3, notes3 = models.explosive_spear_limit_model(SPEAR, models.EXPLOSIVE_SPEAR_SET, 3.0, 3, 2.5, frenzy=0.1)
    assert abs(mods3[0]["value"] - 100 * (1.6 / 3 - 1)) < 1e-3
    assert "Frenzy-Charged" in notes3[0]["basis"] and "no chaining x0.433" in notes3[0]["basis"]
    # enough Frenzy that the rest fit under the Limit: PoB's rate
    mods2, notes2 = models.explosive_spear_limit_model(SPEAR, models.EXPLOSIVE_SPEAR_SET, 3.0, 3, 2.5, frenzy=2.0)
    assert mods2 == [] and notes2[0]["value"] == "x1"


def test_frostflame_freeze_from_ignite_is_modelled_once():
    # (the manager 5 Dec 18:11: GEM69's 5fa71712 models it; JEWEL16's duplicate 5d3d2da6 is removed, never both)
    import builder.search.assumptions as assumptions
    from pathlib import Path
    # (TRAIN 170 merge: GEM69's model names its entry constant FROSTFLAME_FREEZE_ENTRY too; JEWEL16's held its own id)
    assert not hasattr(models, "frostflame_freeze_model")
    assert getattr(models, "FROSTFLAME_FREEZE_ENTRY", "model-gem69-frostflame-freeze") == "model-gem69-frostflame-freeze"
    assert not hasattr(assumptions, "frostflame_freeze") or assumptions.frostflame_freeze.__doc__.startswith("(GEM69")
    entries = Path(__file__).resolve().parents[1] / "ledger" / "entries"
    assert not any("model-jewel16-frostflame-freeze-from-ignite" in p.read_text(encoding="utf-8")
                   for p in entries.glob("*.yaml"))
