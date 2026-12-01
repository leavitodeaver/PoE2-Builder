"""GEM56: the GEM readers of the boss walking away (Moonbeam's beam, Accelerated Growth's explosion, a gas cloud,
Firestorm's storm) pass the build's hold of the boss (bosses.HELD_INPUT, MECHD10's Build.boss_held), so a boss the
build Freezes / Electrocutes / Stuns / Pins walks out less (MECHD10's routed items)."""
import inspect
from types import SimpleNamespace

import pytest

from builder.search import assumptions, bosses, models
from builder.search.models import Skill


def test_a_held_boss_stays_in_each_readers_area():
    for radius, seconds in ((models.MOONBEAM_RADIUS, models.MOONBEAM_DELAY), (models.AG_BLAST_RADIUS, models.AG_DELAY),
                            (models.CLOUD_STAY_RADIUS, 6.0)):
        bare = {"_boss": bosses.DEFAULT}
        held = {**bare, bosses.HELD_INPUT: (0.5, "Frozen half the fight")}
        assert bosses.still_there(held, radius, seconds)[0] > bosses.still_there(bare, radius, seconds)[0]
        assert bosses.stay_share(held, radius, seconds)[0] > bosses.stay_share(bare, radius, seconds)[0]
        whole = {**bare, bosses.HELD_INPUT: (1.0, "never moves")}
        assert bosses.still_there(whole, radius, seconds)[0] == pytest.approx(1.0)
        none = {**bare, bosses.HELD_INPUT: None}  # (no resolver pass yet: the bare boss, as before)
        assert bosses.still_there(none, radius, seconds)[0] == bosses.still_there(bare, radius, seconds)[0]


def test_each_reader_hands_in_the_builds_hold():
    for fn in (assumptions.moonbeam, assumptions.accelerated_growth, assumptions.Assumptions.cloud_stay):
        src = inspect.getsource(fn)
        assert 'bosses.HELD_INPUT: getattr(build, "boss_held", None)' in src, fn.__name__
    src = inspect.getsource(assumptions.Assumptions.models)
    assert 'models.firestorm_infusion_model(' in src
    call = src.split('models.firestorm_infusion_model(', 1)[1].split('storm_notes = storm_notes', 1)[0]
    assert 'bosses.HELD_INPUT: getattr(build, "boss_held", None)' in call


def _cloud_self(held):
    calls = []

    def call(name, **kw):
        calls.append(name)
        return {"sets": [{"label": "Poison Cloud", "AreaOfEffectRadius": 15}]}
    build = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(boss=None)), call=call)
    if held is not None:
        build.boss_held = held
    return SimpleNamespace(build=build, skill_spot=lambda index, name: (1, 1))


def test_cloud_stay_reads_the_hold():
    bare = assumptions.Assumptions.cloud_stay(_cloud_self(None), 1, models.GAS_ARROW, 6.0, 3.0, 0.0)
    half = assumptions.Assumptions.cloud_stay(_cloud_self((0.5, "Frozen half the fight")), 1, models.GAS_ARROW, 6.0,
                                              3.0, 0.0)
    assert bare is not None and half is not None
    assert half[0] > bare[0] and half[1] > bare[1]
    assert half[4] == pytest.approx(bare[4] * 0.5, rel=1e-6)  # (the moves out a second, x (1 - held))
    held = assumptions.Assumptions.cloud_stay(_cloud_self((1.0, "never moves")), 1, models.GAS_ARROW, 6.0, 3.0, 0.0)
    assert held is None  # (a boss that never moves: the cloud's whole life, as cloud_stay's None says)


# (GEM54's labelled GAP) Bhatair's Vengeance on a Primed-Freeze skill: the Freezes it makes on a Primed boss are its own
def test_bhatair_credits_a_supported_arctic_howls_primed_freezes():
    main = Skill("Shred", 1, attack=True)
    howl = Skill("Arctic Howl", 2, spell=True, support_stats={models.BHATAIR_STAT: 15000})
    stats = {"Speed": 2, "HitChance": 100, "FreezeBuildupAvg": 10, "Rage": 30}  # Shred fills 0.2 bars/s
    rows = {2: {"index": 2, "name": "Arctic Howl", "speed": 1.0, "_press": 0.5, "HitChance": 100,
                "FreezeBuildupAvg": 0}}  # the Howl adds no buildup: 0.5 uses/s
    primed = (0.5, "Arctic Howl 0.500 uses/s")
    mods, notes = models.gem_stat_model([main, howl], stats={**stats, models.BHATAIR_PRIMED: primed}, main=main,
                                        groups=rows)
    alone, _ = models.gem_stat_model([main, howl], stats=stats, main=main, groups=rows)  # (its own uses stand in)
    assert alone == mods
    refill = models.immobilise_period(stats, "Freeze") - models.immobilise_duration(stats, "Freeze")
    p = min(1.0, 0.3 * refill * 0.5)
    freezes = models.buildup_rate({**stats, "_primed_freeze": primed}, "Freeze") * p
    assert [m["value"] for m in mods if m.get("name") == "DamageGainAsCold"] == [
        pytest.approx(15 * min(1.0, 15 * freezes), abs=0.01)]
    assert any("Primed-Freeze use" in n.get("basis", "") for n in notes)


def test_bhatair_main_carrier_shares_primed_freezes_with_an_unsupported_howl():
    ice = Skill("Ice Strike", 1, attack=True, support_stats={models.BHATAIR_STAT: 15000})
    stats = {"Speed": 2, "HitChance": 100, "FreezeBuildupAvg": 10, "Rage": 30,
             models.BHATAIR_PRIMED: (5.0, "Arctic Howl 5 uses/s")}  # an unsupported Howl Freezes every Primed bar
    mods, notes = models.gem_stat_model([ice], stats=stats, main=ice)
    assert not [m for m in mods if m.get("name") == "DamageGainAsCold"]  # (every Freeze is the Howl's, not Ice Strike's)
    assert models.bhatair_primed_share(stats, None, 0.0) == ((0.0, 0.0), "")


# (A48-13) Upwelling: "not on full Mana" from every group's Mana spend, not the main skill's alone
def test_upwelling_reads_the_other_groups_mana_spend():
    zombie = Skill("Raise Zombie", 2, support_stats={models.UPWELLING_STAT: 30})
    main = Skill("Kelari, the Tainted Sands", 1)
    stats = {"ManaPerSecondCost": 0.0, "ManaRegenRecovery": 20.0}
    share, why, _ = models.not_full_mana_share(zombie, stats, main)
    assert share == 0.0 and "spends no Mana" in why  # (as before: nothing spends)
    side = {**stats, models.SIDE_MANA_SPEND: (10.0, "Contagion 20.0 Mana x 0.5/s on its duration")}
    share, why, _ = models.not_full_mana_share(zombie, side, main)
    assert share == pytest.approx(0.5) and "Contagion" in why
    both = {**side, "ManaPerSecondCost": 20.0, "_main_share": 0.25}  # (the main used a quarter of the fight: 5 Mana/s)
    assert models.not_full_mana_share(zombie, both, main)[0] == pytest.approx(0.75)
    assert models.not_full_mana_share(zombie, {**both, "_main_share": None}, main)[0] == pytest.approx(1.0)


def test_assumptions_hand_in_the_side_spend_for_upwelling_carriers():
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "models.SIDE_MANA_SPEND: (side_mana_spend(build, models.press_choices(build)) if any(" in src
    assert models.UPWELLING_STAT in models.gem_stat_support_stats()


# (A48-13) Lightning Conduit on a side group: the same boss Shocked share, its own bolts
def test_side_lightning_conduit_counts_its_bolts_at_the_bosses_shocked_share():
    mods, notes = models.lightning_conduit_side_model(2, 0.5, "Shocked Ground", {models.IN_FULL_DPS: True})
    assert mods == [models.raw_mod("DPS", "MORE", 100.0, models.LIGHTNING_CONDUIT, tag=models.CONDUIT_ENTRY)]
    assert "in the build's Full DPS" in notes[0]["basis"]
    assert models.lightning_conduit_side_model(2, 0.0, "none", None)[0] == []
    assert models.lightning_conduit_side_model(2, 0.5, "x", None, {models.CONDUIT_ENTRY})[0] == []


def _conduit_self(groups, levels):
    build = SimpleNamespace(groups=lambda: groups,
                            call=lambda name, **kw: {"skills": [{"name": models.LIGHTNING_CONDUIT,
                                                                 "levelStats": {models.CONDUIT_BOLTS_STAT: b}}
                                                                for b in levels]})
    me = SimpleNamespace(build=build, shock_set_share=lambda index, skill, consumes: (0.25, f"over group {index}"))
    me.side_lightning_conduit = lambda index, forbidden: assumptions.Assumptions.side_lightning_conduit(me, index,
                                                                                                       forbidden)
    return me


def test_side_lightning_conduit_reads_the_side_groups_and_the_lowest_bolts():
    conduit = {"name": models.LIGHTNING_CONDUIT}
    groups = [{"index": 1, "gems": [{"name": "Spark"}]}, {"index": 2, "fullDPS": True, "gems": [conduit]},
              {"index": 3, "gems": [conduit]}]
    mods, notes = _conduit_self(groups, [2, 1]).side_lightning_conduit(1, set())
    assert [m["value"] for m in mods] == [pytest.approx(25.0)]  # (the lower copy's 1 bolt x 25%)
    assert "over group 1" in notes[0]["basis"] and "in the build's Full DPS" in notes[0]["basis"]
    assert _conduit_self(groups[:1], [2]).side_lightning_conduit(1, set()) == ([], [])
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "self.side_lightning_conduit(group[\"index\"], forbidden)" in src


# (RESEARCH77, R76-10) Retreat counts only the player's own melee attack hits: not a totem's, not a non-Attack
def test_retreat_skips_melee_used_by_a_totem_or_not_an_attack():
    r8 = "support_retreating_assault_projectile_damage_+%_final_if_melee_hit_in_past_8_seconds"
    twister = Skill("Twister", 1, attack=True, support_stats={r8: 20})
    rows = {2: {"index": 2, "name": "Whirling Assault", "speed": 1.0, "cooldown": 2.0, "HitChance": 100}}
    own = Skill("Whirling Assault", 2, attack=True, melee=True)
    by_totem = Skill("Whirling Assault", 2, attack=True, melee=True, by_totem=True)
    not_attack = Skill("Whirling Assault", 2, melee=True)
    counted = models.retreat_model([twister, own], {"Speed": 3.0}, twister, rows, {})[0]
    assert [m for m in counted if m.get("name") != "DPS"]  # (the player's own melee attack: counted)
    for other in (by_totem, not_attack):
        mods, _ = models.retreat_model([twister, other], {"Speed": 3.0}, twister, rows, {})
        assert not [m for m in mods if m.get("name") != "DPS" and m.get("value")], other
