"""META1 (R10 1.0): the companion Meta gems that use their socketed skills (models.socket_companions, companion_uses,
spirit_vessel_groups / spirit_vessel_notes). Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.search import models


def gem(name, *types, weapons=(), support=False):
    return {"name": name, "skillTypes": list(types), "weaponTypes": list(weapons), "support": support}


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


def test_the_1_0_companions_are_modelled_not_left_out():
    for name in ("Demon Magus", "Keeper of the Flame"):
        assert name in models.OTHER_METAS and name not in models.NOT_MODELED_YET
        assert name in models.GRANTED_FILLED and name in models.SOCKET_COMPANIONS_10
    # (META2) Summon Squire too: its weapon a copy of yours (ASSUMED, said in COMPANION_ASSUMED)
    assert "Summon Squire" in models.OTHER_METAS and "Summon Squire" not in models.NOT_MODELED_YET
    assert "Summon Squire" in models.GRANTED_FILLED and "Summon Squire" in models.COMPANION_ASSUMED
    assert models.SPIRIT_VESSEL in models.socket_companions()


def test_under_0_5_only_spirit_vessel(rules05):
    assert set(models.socket_companions()) == {models.SPIRIT_VESSEL}


def test_the_demon_magus_uses_spells_but_not_triggered_persistent_or_meta_ones():
    uses = lambda g: models.companion_uses("Demon Magus", g)
    assert uses(gem("Fireball", "Spell", "Projectile", "Area"))
    assert not uses(gem("Cast on Critical", "Spell", "Meta"))
    assert not uses(gem("Spark", "Spell", "Triggered"))
    assert not uses(gem("Raise Zombie", "Spell", "CreatesMinion"))
    assert not uses(gem("Arc Bolt", "Spell", "Persistent"))
    assert not uses(gem("Falling Thunder", "Attack", "Melee", weapons=["Staff"]))
    assert not uses(gem("Spell Echo", "Spell", support=True))


def test_the_keeper_uses_quarterstaff_melee_skills_only():
    uses = lambda g: models.companion_uses("Keeper of the Flame", g)
    assert uses(gem("Falling Thunder", "Attack", "Melee", weapons=["Staff"]))
    assert not uses(gem("Boneshatter", "Attack", "Melee", weapons=["One Hand Mace", "Two Hand Mace"]))
    assert not uses(gem("Fireball", "Spell"))


def test_spirit_vessel_keeps_its_own_rule():
    uses = lambda g: models.companion_uses(models.SPIRIT_VESSEL, g)
    assert uses(gem("Maul", "Attack", "Bear", "Persistent"))  # (only Meta is excluded for it, as before)
    assert not uses(gem("Rampage", "Bear", "Meta"))


def test_a_magus_group_counts_in_full_dps_and_says_what_it_rests_on():
    skills = [{"name": "Summon Demon Magus", "group": 3, "disabled": False},
              {"name": "Fireball", "group": 3, "disabled": True},
              {"name": "Keeper of the Flame", "group": 4, "disabled": False},
              {"name": "Spark", "group": 5, "disabled": False}]
    assert models.spirit_vessel_groups(skills) == {3}
    notes = models.spirit_vessel_notes(skills)
    assert [n["label"] for n in notes] == ["Summon Demon Magus's companion uses Fireball*"]
    assert "cost YOU their Mana" in notes[0]["basis"] and "first" in notes[0]["basis"].lower()


def test_under_0_5_a_magus_group_is_not_read(rules05):
    skills = [{"name": "Summon Demon Magus", "group": 3, "disabled": False},
              {"name": "Fireball", "group": 3, "disabled": True}]
    assert models.spirit_vessel_groups(skills) == set() and models.spirit_vessel_notes(skills) == []


SHARED = "You and your Keeper of the Flame Melee Hits grant the other Flame Training"


def test_flame_training_needs_shared_teachings_and_keeper_hits():
    main = models.Skill(name="Falling Thunder", attack=True, melee=True)
    assert models.flame_training_model([], 2.0, main) == ([], [])  # no Shared Teachings: max 0
    mods, notes = models.flame_training_model([SHARED], 0.0, main)
    assert mods == [] and notes[0]["value"].startswith("0.00 stacks")
    mods, notes = models.flame_training_model([SHARED], 0.5, main)  # 0.5 hits/s x 4 s = 2 stacks = 8%
    assert mods[0]["line"] == "Gain 1% of Damage as Extra Chaos Damage" and mods[0]["scale"] == pytest.approx(8.0)
    assert mods[0]["skill"] == "Falling Thunder" and notes[0]["confidence"] == "LOW"
    mods, _ = models.flame_training_model([SHARED], 10.0, main)  # capped at 5 stacks
    assert mods[0]["scale"] == pytest.approx(20.0)


def test_flame_training_is_for_attacks():
    mods, notes = models.flame_training_model([SHARED], 2.0, models.Skill(name="Fireball", spell=True))
    assert mods == [] and "isn't an Attack" in notes[0]["basis"]


def storm_caster(group=4, recovery=1.0):
    return [models.Skill(name="Storm Caster", group=group, spell=True, triggered=True),
            models.Skill(name="Storm Caster", group=group, cooldown_recovery=recovery)]


def test_storm_caster_tornado_rate_from_its_interval_and_duration():
    main = models.Skill(name="Fireball", group=1, spell=True)
    mods, notes, groups = models.storm_caster_model(storm_caster(), main, 6.0, 58.0)
    assert groups == {4}
    # one every 6 s lasting 6 s: 1 up, a hit every 0.2 s = 5 hits a second
    assert notes[0]["value"] == pytest.approx(5.0) and "58.0" in notes[0]["basis"]
    assert mods == models.trigger_rate("Storm Caster", 5.0)
    # 50% more Cooldown Recovery and a 9 s duration: one every 4 s, 2.25 up, 11.25 hits a second
    _, notes, _ = models.storm_caster_model(storm_caster(recovery=1.5), main, 9.0)
    assert notes[0]["value"] == pytest.approx(11.25)
    # no duration from PoB: the data's 6 s
    _, notes, _ = models.storm_caster_model(storm_caster(), main, None)
    assert notes[0]["value"] == pytest.approx(5.0)


def test_storm_caster_chases_for_one_second_then_is_a_storm_left_behind():
    """(U702) archon_of_chayula_chase_enemies_for_ms 1000 of the tornado's 6 s."""
    from builder.search import bosses

    main = models.Skill(name="Fireball", group=1, spell=True)
    stay = models.storm_stay({"_boss": bosses.DEFAULT}, 2.5, 5.0)
    assert 0 < stay[0] < 1
    _, notes, groups = models.storm_caster_model(storm_caster(), main, 6.0, 58.0, stay)
    assert groups == {4} and notes[0]["value"] == pytest.approx(5.0 * (1 + 5 * stay[0]) / 6, abs=1e-3)
    assert "follows all the way 5.00 a second" in notes[0]["basis"] and notes[0]["confidence"] == "LOW"
    # a tornado that lives no longer than its chase loses nothing
    _, notes, _ = models.storm_caster_model(storm_caster(), main, 0.8, 58.0, stay)
    assert notes[0]["value"] == pytest.approx(0.8 / 6 / 0.2, abs=1e-3)


def test_storm_caster_needs_its_group_and_is_not_the_main():
    assert models.storm_caster_model([models.Skill(name="Fireball", group=1, spell=True)], None, 6.0) == ([], [], set())
    main = models.Skill(name="Storm Caster", group=4, spell=True)
    assert models.storm_caster_model(storm_caster(), main, 6.0) == ([], [], set())


def test_a_curse_the_demon_magus_casts_takes_its_cast_rate_not_a_flat_100():
    """(AUDIT90 A67-223) recast as it runs out at the companion's casts a second: 6 s / (6 s + 1 / 0.5) = 75%."""
    groups = [{"index": 2, "gems": [{"name": "Demon Magus"}, {"name": "Vulnerability"}]}]
    gems = {"Demon Magus": {"skillTypes": ["Meta", "Persistent"]}, "Vulnerability": {"skillTypes": ["Spell", "AppliesCurse"]}}
    stats = {"_curse_durations": {"Vulnerability": 6.0}, "_companion_casts": {"Vulnerability": 0.5}}
    use = next(u for u in models.curse_uses(groups, gems, stats, 5.0) if u.name == "Vulnerability")
    assert use.share == pytest.approx(0.75) and not use.flat and "companion" in use.how
    stats["_companion_casts"] = {"Vulnerability": 0.0}  # no casts: 0, not a guess
    assert next(u for u in models.curse_uses(groups, gems, stats, 5.0)).share == 0.0


def test_delayed_reaction_spearfield_counts_the_blast_at_the_end_and_the_touched_ones_early():
    """(META1; AUDIT91 HOLD A67-239) Spearfield 5 m (25 spears in a 90 degree cone): the touched ones go off at once
    (x0.2 early); the rest within 0.6 m go off at the end of PoB's 10 s Duration (not 2 s), cut by the boss still being
    there (bosses.still_there), and above the 70 limit only the share that lasts to its end blasts."""
    from builder.search import bosses

    main = models.Skill("Spearfield", attack=True, early_hazard={"kind": "hazard", "more": -80, "atEnd": "Delayed Reaction"})
    stats = {"AreaOfEffectRadius": 50, "Duration": 10.0, "Speed": 0.2}  # 0.2 x 10 x 25 = 50 up: under the limit
    touched = models.hazards_on_boss(main, stats)[0]
    reach = models.hazards_on_boss(main, stats, reach=0.6)[0]
    there = bosses.still_there(stats, 0.6, 10.0)[0]
    count, share, how = models.delayed_reaction_shares(main, stats)
    assert count == pytest.approx(touched + (reach - touched) * there) and "10 s" in how
    assert share == pytest.approx(touched / count)
    # without a duration of its own: the gem's 2 s, and less boss movement in it
    short = models.delayed_reaction_shares(main, {**stats, "Duration": 0})[0]
    assert short == pytest.approx(touched + (reach - touched) * bosses.still_there(stats, 0.6, 2.0)[0])
    # (AUDIT92 A67-277) 1 use a second: 250 would be up against 70. The oldest replaced first, so at full speed none
    # reaches its end (not 70 / 250 of them): the better play is the pace 70 / (25 x 10) = 0.28 a second, every one
    # to its end, or full speed with the at-once hits only; the row where replaced ones blast too
    fast = {**stats, "Speed": 1.0}
    capped, capped_share, capped_how = models.delayed_reaction_shares(main, fast)
    assert capped == pytest.approx(max(touched, count * 0.28))
    assert capped < touched + (reach - touched) * there * 70 / 250 + 1e-9  # the old reading, an overcount
    assert "pace your uses to 0.28" in capped_how or "full speed, the at-once hits only" in capped_how
    assert capped_share == pytest.approx(share if count * 0.28 >= touched else 1.0)
    assert models.delayed_reaction_shares(main, fast, replaced_blast=True)[0] == pytest.approx(count)
    mods, notes = models.hazard_count_model(main, fast, delayed=True)
    assert "without it" in notes[0]["basis"] and "if a replaced hazard still blasts" in notes[0]["basis"]
    assert capped == pytest.approx(1.0) and mods == []  # full speed, the 1 under the boss: PoB's own count
    # (A67-278) no Speed: the limit can't be checked: the lower bound, the at-once hits only, labelled
    blind, _, blind_how = models.delayed_reaction_shares(main, {k: v for k, v in stats.items() if k != "Speed"})
    assert blind == pytest.approx(min(touched, count)) and "use rate is unknown" in blind_how
    early, _ = models.hazard_early_model([main], stats, main=main)
    assert early[0]["scale"] == pytest.approx(-80.0 * share, abs=0.01)
    assert models.delayed_reaction_shares(models.Skill("Brambles"), stats) is None


def test_delayed_reaction_conductive_runes_arm_first_so_none_go_off_at_once():
    """(A67-240) Runes arm after 0.4 s: none taken as going off at creation; all at the end, cut."""
    runes = models.Skill("Conductive Runes", spell=True)
    stats = {"AreaOfEffectRadius": 14, "AreaOfEffectMod": 1.0, "Duration": 10.0, "Speed": 0.5}
    count, share, how = models.delayed_reaction_shares(runes, stats)
    assert share == 0.0 and "arm after 0.4 s" in how
    # (META2, with A67-277) a count under PoB's one a use is a cut, applied (it was dropped as the plain field's
    # lower bound); at 0.5 a second 50 would be up against the limit of 20: paced to 0.2 a second (the at-once hits
    # are none, so full speed gives 0)
    assert count < 1 and "pace your uses to 0.2 a second" in how
    mods, notes = models.hazard_count_model(runes, stats, delayed=True)
    assert mods and mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(100 * (count - 1), abs=0.01)
    assert "use it only 0.2 times a second" in notes[0]["play"]
    # (AUDIT93 A67-292) the pace is a use-rate cut (0.2 / 0.5 = 40% of the uses), its own tagged line, which
    # Assumptions.held_cost_cut reads with the Mana cap's: every rate reader (at_paid, main_time_share) sees it
    plan = models.delayed_reaction_plan(runes, stats)
    assert plan[3] == pytest.approx(0.4) and plan[0] == pytest.approx(count)
    pace = [m for m in mods if m.get("tag") == models.DELAYED_PACE_TAG]
    assert len(pace) == 1 and pace[0]["value"] == pytest.approx(-60.0) and pace[0].get("skill") == "Conductive Runes"
    assert notes[0]["value"] == pytest.approx(round(count * 0.4, 2))
    from builder.search.assumptions import MANA_CAP_TAG, Assumptions

    assert Assumptions.held_cost_cut(mods, runes) == pytest.approx(0.4)
    cap = models.raw_mod("DPS", "MORE", -50.0, "Conductive Runes", tag=MANA_CAP_TAG)
    assert Assumptions.held_cost_cut([*mods, cap], runes) == pytest.approx(0.2)  # both cuts, multiplied


def test_flame_training_not_on_a_totems_attack_or_the_keepers_own_skill():
    """(AUDIT91 A67-235 / NIT) a totem's main: your buff taken as not reaching it (a row says how much if it does); a
    main socketed in the Keeper's group is the Keeper's; a 2 s row beside the 8 s one (A67-236)."""
    totem = models.Skill(name="Falling Thunder", attack=True, melee=True, by_totem=True)
    mods, notes = models.flame_training_model([SHARED], 2.0, totem)
    assert mods == [] and "totem" in notes[0]["basis"] and "at 2 s" in notes[0]["basis"]
    own = models.Skill(name="Ice Strike", group=5, attack=True, melee=True)
    mods, notes = models.flame_training_model([SHARED], 2.0, own, keeper_groups={5})
    assert mods == [] and "Keeper's own" in notes[0]["basis"]


class _Rates:
    """A stand-in build for Assumptions.flame_training: one Keeper group with a useRates row."""

    def __init__(self, rows, own=None, gems=("Keeper of the Flame", "Ice Strike")):
        self.rows, self.own, self.gems = rows, own or {}, gems

    def call(self, method, **args):
        if method == "groups":
            return {"groups": [{"index": 3, "enabled": True, "gems": [{"name": n} for n in self.gems]},
                               {"index": 4, "enabled": True, "gems": [{"name": "Keeper of the Flame"}]}]}
        if method == "stats":
            return self.own  # (the main skill's own Speed and Hit Chance)
        assert method == "useRates" and args["indices"] == [3]  # (the empty Keeper group isn't read)
        return {"rates": self.rows}


def test_the_assumptions_reader_takes_the_keepers_speed_times_hit_chance():
    """(AUDIT91 A67-238) Assumptions.flame_training: the Keeper group's minionSpeed x minionHitChance; a real 0% hit
    chance stays 0 (the NIT: it read as 100%)."""
    from builder.search.assumptions import Assumptions

    main = models.Skill(name="Falling Thunder", group=1, attack=True, melee=True)
    lines = [{"text": SHARED}]
    a = Assumptions.__new__(Assumptions)
    a.build = _Rates([{"name": "Ice Strike", "minionSpeed": 0.5, "minionHitChance": 50}])
    mods, notes = a.flame_training(main, lines)  # 0.25 hits/s x 4 s = 1 stack = 4%
    assert mods[0]["scale"] == pytest.approx(4.0) and "0.250" in notes[0]["basis"]
    a.build = _Rates([{"name": "Ice Strike", "minionSpeed": 0.5, "minionHitChance": 0}])
    mods, notes = a.flame_training(main, lines)
    assert mods == [] and notes[0]["value"].startswith("0.00 stacks")
    a.build = _Rates([{"name": "Ice Strike", "minionSpeed": 0.5}])  # no hit chance read: taken as 100%
    assert a.flame_training(main, lines)[0][0]["scale"] == pytest.approx(8.0)
    # (MISSING13, U240) your own Melee Hits on the Keeper: 2 uses a second at 50% x 4 s = 4 stacks, on its group alone
    a.build = _Rates([{"name": "Ice Strike", "minionSpeed": 0.5}], {"Speed": 2.0, "HitChance": 50})
    own = [m for m in a.flame_training(main, lines)[0] if m.get("minion")]
    assert [m["value"] for m in own] == [pytest.approx(16.0)] and own[0]["skill"] == "Keeper of the Flame" and own[0]["group"] != 1


def test_the_squire_uses_melee_martial_attacks_warcries_and_marks():
    """(META2) SquireCompanionSupport: requires Melee / Warcry / Mark, excludes only InbuiltTrigger / SummonsTotem;
    "Can only use Non-Talisman Melee Martial Weapons"."""
    uses = lambda g: models.companion_uses("Summon Squire", g)
    assert uses(gem("Boneshatter", "Attack", "Melee", weapons=["One Hand Mace", "Two Hand Mace"]))
    assert uses(gem("Falling Thunder", "Attack", "Melee", weapons=["Staff"]))  # a Quarterstaff is a melee martial one
    assert uses(gem("Infernal Cry", "Warcry", "Area"))  # names no weapon: any
    assert uses(gem("Sniper's Mark", "Mark", "Spell"))
    assert uses(gem("Spark Strike", "Attack", "Melee", "Persistent", weapons=["Spear"]))  # not the Magus' excludes
    assert not uses(gem("Lightning Arrow", "Attack", "Projectile", weapons=["Bow"]))
    assert not uses(gem("Fireball", "Spell", "Projectile"))
    assert not uses(gem("Totem Strike", "Attack", "Melee", "SummonsTotem", weapons=["One Hand Mace"]))
    assert not uses(gem("Inbuilt", "Attack", "Melee", "InbuiltTrigger", weapons=["One Hand Mace"]))
    assert not uses(gem("Talisman Swipe", "Attack", "Melee", weapons=["Talisman"]))


def test_the_squire_s_copied_weapon_is_paid_for_twice():
    """(META2; AUDIT93 A67-294) the Squire's weapon is a copy of yours bought for it: its price joins the budget while
    an enabled Squire group holds a skill and the weapon is one it may wield (not a bow, not a caster staff)."""
    from types import SimpleNamespace

    from builder.search import state

    def spent_extra(kind, sub, groups):
        weapon = SimpleNamespace(price=3.0, type=kind, sub_type=sub)
        return state.Build.squire_weapon_price(SimpleNamespace(equipped={"Weapon 1": weapon}), groups)

    squire = [{"enabled": True, "gems": [{"name": "Summon Squire", "support": False}, {"name": "Boneshatter", "support": False}]}]
    empty = [{"enabled": True, "gems": [{"name": "Summon Squire", "support": False}]}]
    assert spent_extra("One Hand Mace", None, squire) == 3.0
    assert spent_extra("Staff", "Warstaff", squire) == 3.0
    assert spent_extra("Staff", None, squire) == 0.0  # a caster staff: it goes unarmed, nothing bought
    assert spent_extra("Bow", None, squire) == 0.0
    assert spent_extra("One Hand Mace", None, empty) == 0.0  # nothing socketed: it does nothing
    assert spent_extra("One Hand Mace", None, [{**squire[0], "enabled": False}]) == 0.0
    # (AUDIT93 A67-301) wherever the Squire sits: an imported group in another order pays too
    later = [{"enabled": True, "gems": [{"name": "Boneshatter", "support": False}, {"name": "Summon Squire", "support": False}]}]
    assert spent_extra("One Hand Mace", None, later) == 3.0
