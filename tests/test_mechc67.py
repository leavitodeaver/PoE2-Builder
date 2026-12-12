"""MECHC67's tests (MECH-C): the charge-blocking rule by stat (AUDIT39 A39-66)."""
import re

import pytest
from pathlib import Path

from builder.search import conditions

POB_DATA = Path(__file__).resolve().parents[1] / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data"


def _groups(*groups, enabled=True):
    return [{"enabled": enabled, "gems": [{"name": n} for n in g]} for g in groups]


def test_charge_blockers_are_every_gem_whose_effect_carries_the_stat():
    """A39-66: CHARGE_BLOCKERS is every gem whose own or granted effect lists cannot_consume_power_frenzy_endurance_
    charges in PoB's skill data (Inhibitor's support, the Mirage / illusion hidden supports, the triggered Surges), and
    cannot_consume_infusions is Inhibitor's alone."""
    def carriers(stat):
        effects = set()
        for f in (POB_DATA / "Skills").glob("*.lua"):
            text = f.read_text(encoding="utf-8")
            for m in re.finditer(r'^skills\["([^"]+)"\] = \{(.*?)^\}', text, re.S | re.M):
                if f'"{stat}"' in m.group(2):
                    effects.add(m.group(1))
        gems = {}
        text = (POB_DATA / "Gems.lua").read_text(encoding="utf-8")
        for m in re.finditer(r'\["Metadata/Items/Gems/[^"]+"\] = \{(.*?)\n\t\},', text, re.S):
            body = m.group(1)
            own = re.search(r'\bgrantedEffectId = "([^"]+)"', body)
            extra = re.findall(r'additionalGrantedEffectId\d = "([^"]+)"', body)
            name = re.search(r'name = "([^"]+)"', body).group(1)
            if own and own.group(1) in effects:
                gems[name] = "self" if not own.group(1).startswith("Support") else "group"
            elif any(e in effects for e in extra):
                gems[name] = "group"
        return gems

    assert carriers(conditions.CHARGE_BLOCK_STAT) == {  # (GAP2) PoB 0.5's carriers; the 1.0 names are their renames
        k: v for k, v in conditions.CHARGE_BLOCKERS.items() if k not in conditions.CHARGE_BLOCKERS_10}
    assert carriers("cannot_consume_infusions") == conditions.INFUSION_BLOCKERS


def test_a_mirage_archer_copy_spends_no_charges_but_your_own_copy_does():
    """A39-66: a skill socketed in Mirage Archer (or Mirage Deadeye, Hollow Form) is the Mirage's: it can't spend your
    charges. The same skill in a group of your own still can; a self-carrier (a Surge) is blocked by itself."""
    assert conditions.inhibited_skills(_groups(["Mirage Archer", "Barrage", "Execute"])) == {"Barrage", "Execute"}
    assert conditions.inhibited_skills(_groups(["Mirage Archer", "Barrage"], ["Barrage", "Lasting Shock"])) == set()
    assert conditions.inhibited_skills(_groups(["Hollow Form", "Whirling Assault"])) == {"Whirling Assault"}
    assert conditions.inhibited_skills(_groups(["Hollow Form", "Inhibitor"])) == {"Hollow Form"}
    assert conditions.inhibited_skills(_groups(["Gemini Surge"])) == {"Gemini Surge"}
    assert conditions.inhibited_skills(_groups(["Mirage Archer", "Barrage"], enabled=False)) == set()


def test_only_inhibitor_blocks_infusions():
    """A39-66: cannot_consume_infusions is Inhibitor's alone, so a Mirage's copy still takes Infusions."""
    assert conditions.inhibited_skills(_groups(["Mirage Archer", "Lightning Arrow"]), True) == set()
    assert conditions.inhibited_skills(_groups(["Inhibitor", "Arc"]), True) == {"Arc"}


def test_the_note_names_the_gem_that_blocks():
    """A39-66: the note names the blocking gem (Inhibitor's wording unchanged)."""
    from builder.search.assumptions import Assumptions

    class Stub:
        def call(self, name, **_):
            return {"groups": [{"enabled": True, "gems": [{"name": "Mirage Archer"}, {"name": "Barrage"}]}]}

    a = Assumptions.__new__(Assumptions)
    a.build = Stub()
    assert a.inhibited() == {"Barrage"} and a.charge_blocker("Barrage") == "Mirage Archer"
    note = Assumptions.inhibited_note("Barrage", "x", a.charge_blocker("Barrage"))
    assert note["label"].startswith("Mirage Archer:") and "Mirage or illusions" in note["basis"]
    assert Assumptions.inhibited_note("Oil Barrage", "x")["basis"].startswith("Inhibitor supports Oil Barrage:")


def test_remnants_made_at_the_boss_are_collected_by_walking_in_from_range():
    """Item 4 (RESEARCH64 R64-9): Life / Mana / Kalguur Remnants appear near the target. Melee collects them where it
    stands; standing still at range collects none; moving at range walks in once per Remnant life (8 s)."""
    from builder.search.assumptions import target_walk

    assert target_walk(2.0, 1.5, 3.7, 0.3, 8.0, False)[:2] == (1.0, 0.0)  # (within 1.5 + 1.5 m)
    assert target_walk(2.0, 1.5, 3.7, 0.3, 8.0, True)[:2] == (1.0, 0.0)  # (melee standing still: still in reach)
    assert target_walk(8.0, 1.5, 3.7, 0.3, 8.0, True)[:2] == (0.0, 0.0)
    share, walk, how = target_walk(8.0, 1.5, 3.7, 0.3, 8.0, False)
    trip = 2 * (8.0 - 3.0) / 3.7
    assert share == 1.0 and walk == pytest.approx(trip / 8.0) and "walk in and back" in how
    # slower than one a life: one visit a Remnant
    assert target_walk(8.0, 1.5, 3.7, 0.05, 8.0, False)[1] == pytest.approx(0.05 * trip)
    # a longer pickup radius shortens the walk
    assert target_walk(8.0, 3.0, 3.7, 0.3, 8.0, False)[1] < walk


def test_the_remnant_pickup_base_is_the_users_measured_2_6_m():
    """RESEARCH66 R66-1 (THE USER's recording, MEDIUM): base 2.6 m, rows 2.4 / 2.8 (its range) and 3.0 (without
    Harmonic Remnants II); was 1.5 m with no source."""
    from builder.search import remnant_walk

    assert remnant_walk.BASE_PICKUP == 2.6 and remnant_walk.PICKUP_ROWS == (2.4, 2.8, 3.0)


def test_walking_in_for_remnants_at_the_boss_is_chosen_by_the_full_score():
    """The manager 26 Nov 11:47: walk in or leave them, whichever scores higher (floors included), both DPS in the play
    note; not offered: back to walking in."""
    from types import SimpleNamespace

    from builder.search import assumptions
    from builder.search.inner import Search

    def search(scores, offered=True):
        objective = SimpleNamespace(dps=lambda stats: stats["dps"])
        build = SimpleNamespace(objective=objective, target_walk_offered=offered, score=0.0, stats={})
        s = SimpleNamespace(build=build, play_notes={})

        def settle():
            skip = bool(getattr(objective, assumptions.TARGET_SKIP, False))
            build.score, build.stats = scores[skip], {"dps": scores[skip] * 10}
        s.settle = settle
        settle()
        return s

    s = search({False: 100.0, True: 120.0})  # (the walking costs more than the recovery gives)
    assert Search.choose_remnant_walk(s) is True and getattr(s.build.objective, assumptions.TARGET_SKIP) is True
    note = s.play_notes[assumptions.TARGET_SKIP]
    assert note["label"].startswith("Leave") and "1,000 DPS" in note["basis"] and "1,200 DPS" in note["basis"]
    s = search({False: 130.0, True: 120.0})  # (their recovery lifts the score: walk in)
    assert Search.choose_remnant_walk(s) is False and not getattr(s.build.objective, assumptions.TARGET_SKIP, False)
    assert s.play_notes[assumptions.TARGET_SKIP]["label"].startswith("Walk in")
    s = search({False: 100.0, True: 120.0}, offered=False)
    setattr(s.build.objective, assumptions.TARGET_SKIP, True)
    assert Search.choose_remnant_walk(s) is True and getattr(s.build.objective, assumptions.TARGET_SKIP) is False


def test_archon_of_undeath_play_line_names_the_commands_as_chosen():
    """The manager 26 Nov 01:50 (MECHB68: Explosive Demise pressed only at the search's chosen rate): the play line
    names each Command as counted, never 'on cooldown'."""
    from builder.search import models

    mods, notes = models.archon_of_undeath_model([], ["15% chance to gain Archon of Undeath when you use a Command skill"])
    assert "on cooldown" not in notes[0]["play"]


def test_the_flask_stock_adds_the_bosss_mid_fight_refills():
    """MECHD9's bosses.flask_refills: a refill adds its share of each flask's maximum to the stock (none on any preset)."""
    from dataclasses import replace

    from builder.search import flasks

    gain = replace(flasks.Charges(), fight=100.0)
    info = {"kind": "Flask", "chargesUsed": 10, "chargesMax": 60}
    assert flasks.stock_charges(info, gain) == pytest.approx(60 / 100)
    assert flasks.stock_charges(info, replace(gain, refills=2 * 0.5)) == pytest.approx((60 + 60) / 100)


def test_savage_fury_reaches_shapeshift_form_attacks_with_its_life_loss():
    """RESEARCH66 R66-2 (HIGH): the frenzy reaches every skill in animal form; PoB only UsableWhileShapeshifted ones. A
    Shapeshift form attack gets it at its earned share (added), a human-form skill none (it ends the frenzy)."""
    from builder.search import models

    skills = [{"name": "Savage Fury", "skillId": "SavageFuryPlayer",
               "levelStats": {"wild_beast_maximum_energy": 20, "wild_beast_energy_per_hit": 1}},
              {"name": "Savage Fury", "skillId": "SavageFuryActivePlayer",
               "levelStats": {"wild_beast_damage_+%_final": 29, "wild_beast_life_lost_%_per_minute_nonlethal": 180}}]
    stats = {"Speed": 2.0, "HitChance": 100}
    up = 10 / 20.6
    mods, rows = models.savage_fury_model(skills, stats, {"Attack", "Shapeshift"}, True, False, None, 1000.0)
    by = {m["name"]: m["value"] for m in mods}
    assert by["Damage"] == pytest.approx(up * 29, abs=0.01) and by["Speed"] == pytest.approx(20 * up, abs=0.01)
    assert by["LifeDegen"] == pytest.approx(30 * up, abs=0.01) and "PoB gives a Shapeshift form attack none" in rows[0]["basis"]
    # usable while shapeshifted: PoB has it all fight, the unearned share of its Life loss comes off too
    mods, _ = models.savage_fury_model(skills, stats, {"Attack", "UsableWhileShapeshifted"}, True, False, None, 1000.0)
    assert {m["name"]: m["value"] for m in mods}["LifeDegen"] == pytest.approx(-30 * (1 - up), abs=0.01)
    # a human-form attack: none
    mods, rows = models.savage_fury_model(skills, stats, {"Attack", "Bow"}, True, False, None, 1000.0)
    assert mods == [] and "human-form" in rows[0]["basis"]
