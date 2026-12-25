"""MISSING7: the readers of builder/search/missing7.py (what INVENTORY1's list of the whole game showed counted too high, or
not at all). Pure: no engine; numbers by hand."""
import math

import pytest

from builder import ledger
from builder.search import missing7 as m7

# --- 1. a consumed charge's window ------------------------------------------------------------------------------------

KRAITYN = "20% increased Evasion Rating if you've consumed a Frenzy Charge Recently"
ALIRA = "20% increased maximum Energy Shield if you've consumed a Power Charge Recently"
FLARE = "Gain 15% of Damage as Extra Fire Damage if you've consumed an Endurance Charge in the past 8 seconds"


def test_charge_window_lines_read_every_wording():
    texts = [KRAITYN, ALIRA, FLARE, "18% increased Fire Damage if you've consumed an Endurance Charge in the past 8 seconds",
             "30% reduced Critical Damage Bonus if you've consumed a Power Charge Recently",
             "25% increased Freeze Buildup if you've consumed an Power Charge Recently",
             "20% increased Armour if you've consumed an Endurance Charge Recently"]  # (the last: another model's line)
    got = m7.charge_window_lines(texts)
    assert [(v, text, kind, w) for _t, v, text, kind, w in got] == [
        (20.0, "1% increased Evasion Rating", "Frenzy", 4.0),
        (20.0, "1% increased maximum Energy Shield", "Power", 4.0),
        (15.0, "Gain 1% of Damage as Extra Fire Damage", "Endurance", 8.0),
        (18.0, "1% increased Fire Damage", "Endurance", 8.0),
        (-30.0, "1% increased Critical Damage Bonus", "Power", 4.0),
        (25.0, "1% increased Freeze Buildup", "Power", 4.0)]


def test_a_charge_held_but_never_spent_gives_nothing():
    # PoB: on, for one held charge. Nothing in the build consumes it: the whole 20% comes off again.
    mods, notes = m7.charge_window_model([KRAITYN], {}, {"Frenzy": 3.0})
    assert [(m["line"], m["scale"]) for m in mods] == [("1% increased Evasion Rating", -20.0)]
    assert notes[0]["value"].startswith("0%") and "Nothing in the build consumes" in notes[0]["play"]
    # none held, none consumed: PoB has it off already
    assert m7.charge_window_model([KRAITYN], {}, {"Frenzy": 0.0})[0] == []


def test_the_window_follows_the_consumption():
    # one consuming use every 8 s, always finding a charge: on 4 s in 8
    flows, held = {"Power": (0.125, "x")}, {"Power": 1.0}
    mods, _ = m7.charge_window_model([ALIRA], flows, held, {"Power": 0.125})
    assert mods[0]["scale"] == pytest.approx(20 * (0.5 - 1))
    # 1 a second: on all fight, nothing to correct while a charge is held, all of it added when PoB sees none
    assert m7.charge_window_model([ALIRA], {"Power": (1.0, "x")}, held, {"Power": 1.0})[0] == []
    assert m7.charge_window_model([ALIRA], {"Power": (1.0, "x")}, {"Power": 0.0}, {"Power": 1.0})[0][0]["scale"] == 20.0


def test_a_skill_that_spends_every_charge_is_one_event():
    # three charges a press, a press every 12 s: 0.25 charges a second, but one moment in 12 s
    share, how = m7.consumed_share(0.25, 0.25, {"Falling Thunder": (0.25, 1 / 12, "x")}, 4.0)
    assert share == pytest.approx(4 / 12) and "Falling Thunder" in how
    assert m7.consumed_share(0.25, 0.25, None, 4.0)[0] == pytest.approx(1.0)  # (three single uses instead)
    assert m7.consuming_uses(0.25, 0.25, {"Falling Thunder": (0.25, 1 / 12, "x")}) == pytest.approx(1 / 12)
    # no demand known: random in time
    assert m7.consumed_share(0.25, 0.0, None, 4.0)[0] == pytest.approx(1 - math.exp(-1))


def test_a_press_that_finds_no_charge_spends_nothing():
    """(TRAIN193A, real PoB) Eviscerate pressed 2.57 times a second with a Frenzy Charge every 12 s: "Recently" read 100%."""
    from types import SimpleNamespace as Row

    slow = {"Eviscerate": (1 / 12, 2.57, "x")}
    assert m7.consumed_share(1 / 12, 1 / 12, slow, 4.0)[0] == pytest.approx(4 / 12)
    assert m7.consuming_uses(1 / 12, 1 / 12, slow) == pytest.approx(1 / 12)
    # its own model waits for all three charges: one use every 36 s
    build = Row(consume_all={"Frenzy": slow}, charge_wanted={"Frenzy": {"Eviscerate": 1 / 12}}, spend_all_uses={"Eviscerate": 1 / 36})
    wanted, rows = m7.spend_of(build, "Frenzy")
    assert m7.consumed_share(1 / 12, wanted, rows, 4.0)[0] == pytest.approx(4 / 36)
    assert build.consume_all["Frenzy"] is slow and slow["Eviscerate"][1] == 2.57  # (the charge model's own row stays)
    # each of those uses spends charges, so "skills that have consumed a Frenzy Charge" is all of them
    assert m7.consuming_uses(1 / 12, wanted, rows) == pytest.approx(m7.real_uses(build, Row(name="Eviscerate"), 2.57))
    assert m7.real_uses(build, Row(name="Rake"), 2.57) == m7.real_uses(Row(), Row(name="Eviscerate"), 2.57) == 2.57
    # Rally's Endurance Charges, by the older model of the "Recently" lines
    from builder.search import models

    line = "20% increased Armour if you've consumed an Endurance Charge Recently"
    mods, _ = models.endurance_recent_model([line], 0.1, "x", 0.0, consume_all={"Boneshatter": (0.1, 1.5, "x")}, wanted=0.1)
    assert mods[0]["scale"] == pytest.approx(20 * 0.4)


def test_a_ban_on_the_entry_leaves_pob_alone():
    assert m7.charge_window_model([KRAITYN], {}, {"Frenzy": 1.0}, forbidden={m7.CHARGE_WINDOW_ENTRY}) == ([], [])


def test_the_ledger_names_the_reader():
    for text in (KRAITYN, ALIRA, "25% increased Freeze Buildup if you've consumed an Power Charge Recently"):
        assert ledger.model_entry(text).id == m7.CHARGE_WINDOW_ENTRY, text
    # the tree's 8 s lines keep handing PoB the form it reads: the model corrects from there
    entry, lines = ledger.translate(FLARE)
    assert entry.id == "tree10-d-endurance-consumed-extra-fire" and lines == [
        "Gain 15% of Damage as Extra Fire Damage if you've consumed an Endurance Charge Recently"]


# --- 2. "Cannot Block" and a raised shield ----------------------------------------------------------------------------

SAFFELL = ["Grants Skill: Raise Shield", "Cannot Block", "Modifiers to Maximum Block Chance instead apply to Maximum Resistances"]


def test_a_raised_shield_blocks_nothing_under_cannot_block():
    from builder.search import conditions, models

    taps = {models.RAISE_SHIELD: (0.5, "x")}
    assert m7.raised_block_share(None, taps, ["Grants Skill: Raise Shield"]) == pytest.approx(0.275)  # (0.5 x 0.55 s)
    assert m7.raised_block_share("Resonating Shield", {}, []) == 1.0
    assert m7.raised_block_share("Ice Nova", {}, []) == 0.0
    for main in (None, "Resonating Shield"):
        assert m7.raised_block_share(main, taps, SAFFELL) == 0.0
    # (another line that only mentions it isn't the line)
    assert not m7.cannot_block(["You cannot Block while Heavily Stunned"])
    # Magma Barrier's charge: none without a raised Block
    assert conditions.magma_barrier_rate({"_raised_share": m7.raised_block_share(None, taps, SAFFELL)}, 1.0)[0] == 0.0


def test_no_shield_bash_after_a_block_that_cannot_happen():
    from builder.search import models

    lines = ["Off-hand Hits inflict Runefather's Challenge", "Grants Skill: Raise Shield"]
    assert models.challenge_share(lines, {}, 20.0, "Ice Nova")[0] > 0
    assert models.challenge_share([*lines, "Cannot Block"], {}, 20.0, "Ice Nova")[0] == 0.0


def test_no_stun_bar_from_blocks_that_cannot_happen():
    from builder.search import support10

    share, how, _ = support10.stun_buildup_share(None, {"_texts": SAFFELL, "_skills": []})
    assert share == 0.0 and "Cannot Block" in how


# --- 3. Movement Speed set by one item alone --------------------------------------------------------------------------

ALONE = "Other Modifiers to Movement Speed except for Sprinting do not apply"
QUEEN = "Increases Movement Speed by 25%, plus 1% per 600 Evasion Rating, up to a maximum of 75%"
GAZE = "1% increased Movement Speed per 15 Spirit, up to a maximum of 40%"


def test_movement_speed_is_the_items_own_number():
    stats = {"Evasion": 6100.0, "Spirit": 137.0, "MovementSpeedMod": 1.65}
    mods, notes = m7.movement_only_model([QUEEN, ALONE], stats)
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("MovementSpeed", "OVERRIDE", 1.35)]
    assert notes[0]["value"] == "+35%" and "x1.65" in notes[0]["basis"]  # (25 + floor(6100 / 600))
    assert m7.movement_only_model([QUEEN, ALONE], {"Evasion": 90000})[1][0]["value"] == "+75%"
    assert m7.movement_only_model([GAZE, ALONE], stats)[1][0]["value"] == "+9%"  # (floor(137 / 15))
    assert m7.movement_only_model([GAZE, QUEEN, ALONE], stats)[1][0]["value"] == "+35%"  # (both: the higher)
    # the bonus without the "do not apply" half is PoB's own business
    assert m7.movement_only_model([GAZE], stats) == ([], [])
    # the half alone, its bonus unknown: PoB's number stands, and the note says so
    mods, notes = m7.movement_only_model([ALONE], stats)
    assert mods == [] and notes[0]["value"] == "not read"
    assert m7.movement_only_model([QUEEN, ALONE], stats, {m7.MOVE_ONLY_ENTRY}) == ([], [])


def test_the_ledger_names_the_movement_reader():
    for text in (ALONE, QUEEN, GAZE):
        assert ledger.model_entry(text).id == m7.MOVE_ONLY_ENTRY, text


# --- 4. a weapon's own Stun Duration ----------------------------------------------------------------------------------


def test_a_weapons_stun_duration_is_for_its_own_attacks():
    from builder.search import bosses

    lines = ["30% increased Stun Duration", "20% increased Stun Duration on Enemies", "50% chance to double Stun Duration"]
    own = {"_texts": lines, "_main_types": {"Attack", "Melee"}}
    assert bosses.stun_duration_scale(own) == (pytest.approx(1.5 * 1.5), 50.0, 50.0)
    for types in ({"Spell"}, {"Attack", "NonWeaponAttack"}):  # (a Spell, a shield's own strike)
        assert bosses.stun_duration_scale({**own, "_main_types": types}) == (pytest.approx(1.2 * 1.5), 20.0, 50.0)
    # no types given: PoB's fields tell a weapon's hits from a Spell's; neither: counted as before
    assert bosses.stun_duration_scale({"_texts": lines, "FireCritAverage": 900.0})[1] == 20.0
    assert bosses.stun_duration_scale({"_texts": lines, "FireCritAverage": 900.0, "MainHand.FireCritAverage": 900.0})[1] == 50.0
    assert bosses.stun_duration_scale({"_texts": lines})[1] == 50.0


# --- 5. penalties whose condition PoB can't fill ----------------------------------------------------------------------

WRAP = "20% more damage taken while Cursed"
MANTLE = "Inflicts a random Curse on you when your Totems die, ignoring Curse limit"


def test_while_cursed_lines_follow_soul_mantles_curses():
    mods, part, notes = m7.while_cursed_model([WRAP, MANTLE], 0.1, reflected=False)
    share = 1 - math.exp(-0.1 * 6)  # (a curse every 10 s, 6 s each)
    assert part == pytest.approx(share)
    assert [(m["name"], m["type"]) for m in mods] == [("DamageTaken", "MORE")]
    assert mods[0]["value"] == pytest.approx(20 * share, rel=1e-3)
    assert m7.while_cursed_model([WRAP, MANTLE], 0.1, False, full=True)[0][0]["value"] == 20.0  # (the floors: whole)
    # the build's own curses reflected: PoB counts the line itself; nothing that curses you: 0, said
    assert m7.while_cursed_model([WRAP, MANTLE], 0.1, reflected=True) == ([], 0.0, [])
    mods, part, notes = m7.while_cursed_model([WRAP], 0.0, reflected=False)
    assert mods == [] and part == 0.0 and "nothing in the build Curses you" in notes[0]["basis"]
    assert m7.while_cursed_model([WRAP, MANTLE, "You are Immune to Curses"], 0.1, False)[0] == []
    # a movement line: a gain is left out of the floors, a loss whole in them
    gain, loss = "30% increased Movement Speed while Cursed", "4% reduced Movement Speed while Cursed"
    assert m7.while_cursed_model([gain, MANTLE], 0.1, False, full=True)[0] == []
    assert m7.while_cursed_model([loss, MANTLE], 0.1, False, full=True)[0][0]["value"] == -4.0


def test_while_cursed_lines_follow_dreamers_benediction_too():
    """(TRAIN193A, the join with ITEMS30) its curses land at your skill uses: 0.5 a second, 6 s each."""
    dream = "A random Curse is inflicted on you when you use a Skill, ignoring Curse Limit"
    mods, _part, notes = m7.while_cursed_model([WRAP, dream], 0.5, reflected=False)
    assert mods[0]["value"] == pytest.approx(20 * (1 - math.exp(-3.0)), rel=1e-3)
    assert "Dreamer's Benediction: 0.500 curses land on you a second" in notes[0]["basis"]


SAVAGE = "10% increased Damage taken if you've taken a Savage Hit Recently"


def test_the_savage_hit_penalty_follows_the_bosss_big_hits(monkeypatch):
    from builder.search import boss_hits

    monkeypatch.setattr(boss_hits, "boss_name", lambda stats: "a boss")
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 0.5)
    monkeypatch.setattr(boss_hits, "type_shares", lambda name=None: {"Fire": 0.4, "Physical": 0.6})
    stats = {"Life": 1000.0, "FireTakenHit": 150.0, "PhysicalTakenHit": 149.0, "enemySkillTime": 2.0}
    assert m7.savage_hit_chance(stats, 1000.0)[:2] == (pytest.approx(0.2), 2.0)  # (half land, 4 in 10 are Fire)
    mods, part, _ = m7.savage_taken_model([SAVAGE], stats)
    assert part == pytest.approx(1 - 0.8 ** 2) and mods[0]["value"] == pytest.approx(3.6)
    assert m7.savage_taken_model([SAVAGE], stats, full=True)[0][0]["value"] == 10.0
    # tanky enough that no hit is Savage: 0
    assert m7.savage_taken_model([SAVAGE], {**stats, "Life": 5000.0})[:2] == ([], 0.0)
    assert m7.savage_taken_model(["10% increased Damage"], stats) == ([], 0.0, [])


def test_the_ledger_names_the_penalty_readers():
    assert ledger.model_entry(WRAP).id == m7.SELF_CURSED_ENTRY
    assert ledger.model_entry(SAVAGE).id == m7.SAVAGE_TAKEN_ENTRY


# --- 7. an item's own Exposure on Hit ---------------------------------------------------------------------------------

ICE = "Inflict Elemental Exposure on Hit, lowering Total Elemental Resistances by 30%"


def test_the_items_exposure_lasts_four_seconds_after_a_hit(monkeypatch):
    from builder.search import conditions, models

    monkeypatch.setattr(models, "at_main_share", lambda stats: stats)
    monkeypatch.setattr(models, "hits_per_second", lambda stats: stats["hits"])
    monkeypatch.setattr(conditions, "spread_up", lambda up, *a, **k: up)
    slow = m7.valued_exposure_shares([ICE, "10% increased Damage"], {"hits": 0.1})
    assert set(slow) == {ICE} and slow[ICE][0] == pytest.approx(0.4)
    mods, notes = m7.valued_exposure_model([ICE], slow)
    # PoB: floor(30 x half on a Unique) = 15 all fight; up 40%: 9 comes back on each element
    assert [(m["name"], m["value"], m["enemy"]) for m in mods] == [
        (f"{e}Resist", pytest.approx(9.0), True) for e in ("Fire", "Cold", "Lightning")]
    assert notes[0]["value"] == "40% of the fight"
    # a player who never hits: all of it; one who hits often enough: PoB's reading stands
    assert m7.valued_exposure_model([ICE], m7.valued_exposure_shares([ICE], {"hits": 0.0}))[0][0]["value"] == 15.0
    assert m7.valued_exposure_model([ICE], m7.valued_exposure_shares([ICE], {"hits": 2.0})) == ([], [])
    assert m7.valued_exposure_model([ICE], None) == ([], [])  # (not read yet)


def test_the_ledger_names_the_exposure_reader():
    assert ledger.model_entry(ICE).id == m7.VALUED_EXPOSURE_ENTRY


# --- 8. gains while you have an ailment -------------------------------------------------------------------------------

BEREK = "25% increased Critical Damage Bonus while Shocked"
PURSUIT = "20% increased Movement Speed while affected by an Ailment"
STAND = "Regenerate 1% of maximum Life per second while affected by any Damaging Ailment"


def test_gains_while_shocked_count_at_your_own_shocked_share():
    mods, part, notes = m7.while_ailing_model([BEREK, "10% increased Damage"], {"Shocked": 0.4})
    assert part == pytest.approx(0.4) and len(notes) == 1
    assert (mods[0]["line"], mods[0]["scale"]) == ("1% increased Critical Damage Bonus", pytest.approx(10.0))
    # off in the floors; never Shocked: 0; PoB's own box on: PoB applies it
    assert m7.while_ailing_model([BEREK], {"Shocked": 0.4}, floors=True)[0] == []
    assert m7.while_ailing_model([BEREK], {})[:2] == ([], 0.0)
    assert m7.while_ailing_model([BEREK], {"Shocked": 0.4}, {"conditionShocked": True}) == ([], 0.0, [])
    assert m7.while_ailing_model([BEREK], {"Shocked": 0.4}, forbidden={m7.WHILE_AILING_ENTRY}) == ([], 0.0, [])


def test_an_ailment_is_any_of_them_and_a_damaging_one_three_of_them():
    shares = {"Shocked": 0.5, "Ignited": 0.5, "Chilled": 0.0}
    assert m7.while_ailing_model([PURSUIT], shares)[0][0]["scale"] == pytest.approx(15.0)
    mods = m7.while_ailing_model([STAND], shares)[0]
    assert (mods[0]["line"], mods[0]["scale"]) == ("Regenerate 1% of maximum Life per second", pytest.approx(0.5))
    assert m7.reads_ailing(STAND) and m7.reads_ailing("10% increased Cast Speed while Chilled")
    # Berek's Grip's own line is another model's
    assert not m7.reads_ailing("Hits against you have 50% reduced Critical Hit Chance while you are Chilled")


def test_no_critical_damage_bonus_at_the_consecrated_ground_share():
    vigour = "Hits against you have no Critical Damage Bonus while on Consecrated Ground"
    mods, notes = m7.consecrated_crit([vigour], 0.3)
    assert (mods[0]["name"], mods[0]["type"], mods[0]["value"]) == ("ReduceCritExtraDamage", "BASE", pytest.approx(30.0))
    assert m7.consecrated_crit([vigour], 0.3, floors=True)[0] == []
    assert m7.consecrated_crit([vigour], 0.0)[0] == [] and m7.consecrated_crit([vigour], 0.3, boxed=True) == ([], [])
    assert m7.consecrated_crit(["10% increased Damage"], 0.3) == ([], [])
    assert ledger.model_entry(vigour).id == m7.CONSECRATED_CRIT_ENTRY
    for text in (BEREK, PURSUIT, STAND):
        assert ledger.model_entry(text).id == m7.WHILE_AILING_ENTRY


def test_a_share_of_armour_broken_on_heavy_stunning(monkeypatch):
    from builder.search import conditions, models

    monkeypatch.setattr(models, "at_main_share", lambda stats, **k: stats)
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (0.1, "test"))
    flat, share, full, how = conditions._armour_break_source("Break 40% of Armour on Heavy Stunning an Enemy", {})
    assert (flat, share, full) == (0.0, pytest.approx(0.04), 0.0) and "Heavy Stun" in how


def test_poisoned_hits_chill_you_only_while_poisoned():
    from builder.search import boss_hits

    text = "All Damage taken from Hits while Poisoned Contributes to Magnitude of Chill on you"
    assert boss_hits.chilling_share([text], {"_poisoned": 0.3}) == (pytest.approx(0.3), "while you're Poisoned 30% of the fight")
    assert boss_hits.chilling_share([text], {})[0] == 0.0
    assert boss_hits.chilling_share(["10% increased Damage"], {"_poisoned": 0.3, "_bleeding": (0.5, "x")})[0] == 0.0
    both = [text, text.replace("Poisoned", "Bleeding")]
    assert boss_hits.chilling_share(both, {"_poisoned": 0.5, "_bleeding": (0.5, "x")})[0] == pytest.approx(0.75)


# --- 9. Rage your own skills and weapons give on Hit ------------------------------------------------------------------

STRIKE = {"Attack", "Melee", "Area"}


def _rows(main="Boneshatter", entry=None, sides=(), types=None, texts=(), weapons=("Two Hand Mace",), top=30.0):
    kinds = {"Boneshatter": STRIKE, "Maul": STRIKE | {"Shapeshift", "Bear"}, "Spark": {"Spell", "Projectile"},
             "Skeletal Warrior": {"Minion", "CreatesMinion"}, **(types or {})}
    return m7.own_rage_rows(main, entry or {}, sides, kinds.get, texts, weapons, top)


def test_a_rage_support_and_mauls_own_rage_are_rows_of_their_own_skill():
    rows = _rows(entry={"supportStats": {"gain_x_rage_on_melee_hit": 5}},
                 sides=[{"name": "Maul", "group": 3, "levelStats": {"gain_x_rage_on_attack_hit": 7.0}},
                        {"name": "Skeletal Warrior", "group": 4, "supportStats": {"gain_x_rage_on_melee_hit": 5}}])
    assert [(r["skill"], r["index"], r["text"]) for r in rows] == [
        ("Boneshatter", None, "Gain 5 Rage on Melee Hit"), ("Maul", 3, "Gain 7 Rage on Hit")]  # (not the minions')
    felling = {"supportStats": {"support_medveds_felling_gain_x%_of_maximum_rage_on_melee_hit": 20}}
    assert _rows(entry=felling, top=39.0)[0]["text"] == "Gain 7 Rage on Melee Hit"  # (7.8: whole Rage)


def test_a_weapons_rage_counts_for_attacks_with_it():
    line = "Grants 3 Rage on Hit"
    assert [(r["text"], r["weight"]) for r in _rows(texts=[line], weapons=["One Hand Sword", "Shield"])] == [
        ("Gain 3 Rage on Hit", 1.0)]
    assert _rows(texts=[line], weapons=["One Hand Sword", "One Hand Axe"])[0]["weight"] == 0.5
    assert _rows(main="Spark", texts=[line]) == []
    assert _rows(types={"Boneshatter": STRIKE | {"NonWeaponAttack"}}, texts=[line]) == []


def test_the_rows_gain_on_their_own_hits_and_share_two_gains_a_second():
    from builder.search import conditions as c

    side = {"name": "Maul", "index": 3, "hits": 0.5, "crits": 0.0, "melee": True, "flagged": False, "how": "Maul 0.50 hits/s"}
    stats = {"Speed": 1.0, "HitChance": 100.0, "CritChance": 0.0, "MaximumRage": 30, "_main_types": {"Melee", "Attack"},
             "_side_rows": [side, {**side, "name": "Slam", "index": 4}]}
    rows = _rows(entry={"supportStats": {"gain_x_rage_on_melee_hit": 5}},
                 sides=[{"name": "Maul", "group": 3, "levelStats": {"gain_x_rage_on_attack_hit": 5}}])
    gain, events, how = m7.own_rage_gain({**stats, m7.OWN_RAGE_KEY: rows}, True, c._rage_gain)
    assert (gain, events, len(how)) == (pytest.approx(7.5), pytest.approx(1.5), 2)  # (the Slam holds no Rage of its own)
    # the main skill can't gain Rage while used: Maul's own hits only
    assert m7.own_rage_gain({**stats, m7.OWN_RAGE_KEY: rows}, False, c._rage_gain)[0] == pytest.approx(2.5)
    # one Rage-gaining Hit every 0.5 s across them all
    assert m7.own_rage_gain({**stats, "Speed": 5.0, m7.OWN_RAGE_KEY: rows}, True, c._rage_gain)[1] == pytest.approx(2.0)
    assert m7.own_rage_gain(stats, True, c._rage_gain) == (0.0, 0.0, [])


def test_a_melee_build_with_rage_iii_holds_rage():
    from builder.search import conditions as c

    stats = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 0.0, "MaximumRage": 30, "_main_types": {"Melee", "Attack"}}
    rows = _rows(entry={"supportStats": {"gain_x_rage_on_melee_hit": 5}})
    texts = ["Supports Melee Attacks, causing them to grant Rage on Hit."]
    assert c.rage_held(texts, dict(stats))[0] == 0.0  # (before: nothing read)
    held, how = c.rage_held(texts, {**stats, m7.OWN_RAGE_KEY: rows})
    assert held > 25.0 and "Boneshatter" in how


def test_pob_is_told_you_can_gain_rage():
    from types import SimpleNamespace

    assert m7.own_rage_mods(SimpleNamespace(m7_own_rage=[1]))[0]["name"] == "Condition:CanGainRage"
    assert m7.own_rage_mods(SimpleNamespace()) == []
    assert ledger.model_entry("Grants 3 Rage on Hit").id == m7.OWN_RAGE_ENTRY


# --- 10. damage and crit lines of the tree and the coins --------------------------------------------------------------

WEAK = "16% increased Damage if you've inflicted a Damaging Ailment in the past 8 seconds"
WEAK_IMPALE = "16% increased Damage if your Hits have Extracted Impale in the past 8 seconds"
ASSASSINATE = "10% increased Critical Hit Chance against targets that are on Low Life"
WINTER = "Enemies take 5% increased Cold Damage for each time you have Consumed Freeze from them in the past 8 seconds"
MERCY = "10% increased Magnitude of Poison you inflict per Shade you have"
FORCED = ("Gain 10% increased Critical Hit Chance each second, up to 40%. This Critical Hit Chance is lost whenever you "
          "Critically Hit")
DARK = "Inflict 1 Critical Weakness on Enemies within 3 metres of Shades you create"
DELAY = "-0.3 seconds to base Energy Shield Recharge delay"


def test_weak_points_reads_ailments_applied_in_the_past_eight_seconds():
    stats = {"Speed": 0.1, "HitChance": 100.0, "BleedChancePerHit": 100.0}
    up, how = m7.past8_events([WEAK], stats)["ailment"]
    assert up == pytest.approx(0.8) and "Bleed" in how  # (a hit every 10 s, each remembered for 8)
    assert m7.damage_lines_model([WEAK], {"ailment": (0.8, "")}, None)[0][0]["scale"] == pytest.approx(12.8)
    assert m7.past8_events([WEAK], {"Speed": 1.0, "HitChance": 100.0})["ailment"][0] == 0.0
    assert m7.past8_events(["10% increased Damage"], stats) == {}
    mods, how = m7.extracted_impale_mods([WEAK_IMPALE], 0.05)
    assert mods[0]["scale"] == pytest.approx(6.4) and "40%" in how
    assert m7.extracted_impale_mods([WEAK_IMPALE], 0.0)[0] == [] and m7.extracted_impale_mods([], 1.0) == ([], "")


def test_freezes_consumed_raise_cold_damage_taken(monkeypatch):
    from builder.search import models

    monkeypatch.setattr(models, "buildup_rate", lambda stats, ailment: 0.1)
    eaten = m7.past8_events([WINTER], {"_consumes": {"Freeze": "x"}})
    assert eaten["freeze"][0] == pytest.approx(0.1)
    mod = m7.damage_lines_model([WINTER], eaten, None)[0][0]
    assert (mod["name"], mod["value"], mod["enemy"]) == ("ColdDamageTaken", pytest.approx(4.0), True)
    assert m7.damage_lines_model([WINTER], m7.past8_events([WINTER], {}), None)[0] == []  # (nothing consumes Freeze)


def test_the_other_lines():
    assert m7.damage_lines_model([MERCY], None, (1.5, "x"))[0][0]["value"] == pytest.approx(15.0)
    assert m7.damage_lines_model([MERCY], None, None)[0] == []
    low = m7.damage_lines_model([ASSASSINATE], None, None)[0][0]
    assert (low["name"], low["value"]) == ("CritChance", 10.0) and "LowLife" in str(low)
    never = m7.damage_lines_model([FORCED], {"crits": (0.0, "")}, None)[0][0]["scale"]
    often = m7.damage_lines_model([FORCED], {"crits": (2.0, "")}, None)[0][0]["scale"]
    assert never == pytest.approx(40.0) and 0 < often < 2.0
    assert m7.damage_lines_model([DELAY], None, None)[0][0]["scale"] == pytest.approx(0.3)
    assert m7.shade_weakness_hits([DARK], (0.2, 0.2, ""), 2.0)[0][1] == pytest.approx(0.2)
    assert m7.shade_weakness_hits([DARK], (0.2, 0.2, ""), 6.0) == [] and m7.shade_weakness_hits([DARK], None, 2.0) == []
    assert m7.damage_lines_model([WEAK, ASSASSINATE], {}, None, {m7.DAMAGE_LINES_ENTRY}) == ([], [])


def test_a_coins_limit_line_reaches_skills_of_its_element():
    from builder.search import assumptions

    assert assumptions.limit_line_adds(["+1 to Limit for Fire Skills"], {"Spell", "Fire"}) == 1
    assert assumptions.limit_line_adds(["+1 to Limit for Fire Skills"], {"Spell", "Cold"}) == 0


def test_the_ledger_names_the_damage_lines():
    for text in (WEAK, WEAK_IMPALE, ASSASSINATE, WINTER, MERCY, FORCED, DARK, DELAY):
        assert ledger.model_entry(text).id == m7.DAMAGE_LINES_ENTRY, text


# --- 11. Defiler, and the tree's recovery and defence lines --------------------------------------------------------------

KEEPER = "Every 3 seconds, Consume a Corpse in your Presence to gain 1 Defiler"
SPIKE = "Bone Spells remove 1 Defiler if able to gain 30% increased Critical Hit Chance"
ARMOUR = ["Lose 1 Defiler when you take Physical Damage from a Hit", "Take -150 Physical Damage from Hits while you have Defiler"]


def _by_name(mods, name):
    return [m for m in mods if m.get("name") == name]


def test_defiler_is_ten_percent_more_physical_spell_damage():
    flow = {"assumed": (1 / 3, "")}
    mods, share, notes = m7.defiler_model([KEEPER], flow, "Bone Blast", {"Spell", "Bone"}, 1.0, 1.0, 60.0)
    assert [m["value"] for m in _by_name(mods, "PhysicalDamage")] == [pytest.approx(10.0)] and share == 0.0
    assert "nothing spends it" in notes[0]["basis"]  # (no Bone Spike or Bone Armour: it stays up)
    assert m7.defiler_model([SPIKE, *ARMOUR], flow, "Bone Blast", {"Bone"}, 1.0, 1.0, 60.0) == ([], 0.0, [])  # (no source)
    assert m7.defiler_model([KEEPER], flow, "Bone Blast", {"Bone"}, 1.0, 1.0, 60.0, forbidden={m7.DEFILER_ENTRY})[0] == []


def test_bone_spells_and_hits_spend_defiler():
    flow = {"assumed": (0.3, "")}
    texts = [KEEPER, SPIKE, *ARMOUR]
    mods, share, _ = m7.defiler_model(texts, flow, "Bone Blast", {"Spell", "Bone"}, 1.0, 1.0, 100.0)
    assert share == pytest.approx(0.2)  # ((0.3 + 10 / 100) gained a second, 2 spent)
    assert _by_name(mods, "PhysicalDamage")[0]["value"] == pytest.approx(2.0)
    assert [m["scale"] for m in mods if m.get("scale")] == [pytest.approx(6.0)]
    assert _by_name(mods, "PhysicalDamageTakenWhenHit")[0]["value"] == pytest.approx(-30.0)
    floors, share, _ = m7.defiler_model(texts, flow, "Bone Blast", {"Bone"}, 1.0, 1.0, 100.0, in_floors=True)
    assert not _by_name(floors, "PhysicalDamageTakenWhenHit") and share == pytest.approx(0.2)
    other, _, _ = m7.defiler_model([KEEPER, SPIKE], flow, "Fireball", {"Spell"}, 1.0, 1.0, 100.0)
    assert _by_name(other, "PhysicalDamage")[0]["value"] == pytest.approx(10.0)  # (no Bone Spell: nothing spent)
    assert m7.defiler_gain([KEEPER, "Every 3 seconds, Consume a nearby Corpse to Recover 2% of maximum Life"], flow
                           ) == pytest.approx(0.15)  # (two ticks share the corpses)


def test_recovery_lines_pay_at_the_builds_own_events():
    from builder.search import recovery

    def pay(text, stats=None, **more):
        income = recovery.Income()
        m7.recovery_lines_income(income, [text], {"Life": 2000.0, "Mana": 1000.0, **(stats or {})}, **more)
        return {k: v for k, v in income.rates.items() if v}

    assert pay("Recover 8% of maximum Life when you place a Banner", banners=lambda: (0.1, "x")) == {
        "LifeOnEventRecovery": pytest.approx(16.0)}
    assert pay("Recover 8% of maximum Mana when you place a Banner", banners=lambda: (0.0, "none")) == {}
    bleed = "Recover 3% of maximum Life on Killing a Bleeding Enemy"
    assert pay(bleed, {"BleedChancePerHit": 50.0}, enemies=0.2) == {"LifeOnKillRecovery": pytest.approx(6.0)}
    assert pay(bleed, {"BleedChancePerHit": 50.0}) == {}  # (nothing dies)
    necro = "Recover 2% of maximum Mana on kill against enemies affected by Necrotic Poison"
    poison = {"PoisonChancePerHit": 100.0}
    assert pay(necro, poison, enemies=0.5, necrotic=lambda: (3.0, "")) == {"ManaOnKillRecovery": pytest.approx(10.0)}
    assert pay(necro, poison, enemies=0.5, necrotic=lambda: (0.0, "")) == {}
    assert pay("Gain 10 Life on dealing an Opening Blow", enemies=0.5, hits=2.0, window=0.05) == {
        "LifeOnEventRecovery": pytest.approx(6.0)}
    assert pay("You Recoup 10% of damage taken by your Shades as Life", shade_taken=lambda: (300.0, "")) == {
        "LifeOnEventRecovery": pytest.approx(30.0)}
    assert pay(bleed, {"BleedChancePerHit": 50.0}, enemies=0.2, forbidden={m7.RECOVERY_LINES_ENTRY}) == {}


def test_stealth_hazard_and_readied_lines():
    evasion = "30% increased Evasion Rating if Stealth has broken Recently"
    mods, up, _ = m7.recovery_lines_mods([evasion], {"rate": 0.125}, 0.0)
    assert mods[0]["scale"] == pytest.approx(15.0) and up == pytest.approx(0.5)
    assert m7.recovery_lines_mods([evasion], {"rate": 0.125}, 0.0, in_floors=True)[0] == []
    assert m7.recovery_lines_mods([evasion], None, 0.0)[0] == []  # (no Stealth)
    delay = "-1 second to Energy Shield Recharge Delay when you enter Stealth"
    assert m7.recovery_lines_mods([delay], {"rate": 1.0}, 0.0)[0][0]["scale"] == pytest.approx(2.0)  # (4 s passes in 2)
    leech = "Skills used while Readied have 30% increased amount Leeched"
    assert [m["scale"] for m in m7.recovery_lines_mods([leech], None, 0.5)[0]] == [pytest.approx(15.0)] * 2
    regen = "10% increased Life Regeneration rate per Hazard Triggered in the past 8 seconds, up to 30%"
    assert m7.hazard_regen_mods([regen], 0.25)[0][0]["scale"] == pytest.approx(20.0)
    assert m7.hazard_regen_mods([regen], 5.0)[0][0]["scale"] == pytest.approx(30.0)
    assert m7.hazard_regen_mods([regen], 0.0)[0] == []


def test_the_ledger_names_defiler_and_the_recovery_lines():
    for text in (KEEPER, SPIKE, *ARMOUR):
        assert ledger.model_entry(text).id == m7.DEFILER_ENTRY, text
    for text in ("Recover 8% of maximum Life when you place a Banner", "Recover 3% of maximum Life on Killing a Bleeding Enemy",
                 "10% increased Mana Regeneration rate per Hazard Triggered in the past 8 seconds, up to 30%",
                 "-1 second to Energy Shield Recharge Delay when you enter Stealth"):
        assert ledger.model_entry(text).id == m7.RECOVERY_LINES_ENTRY, text


# --- 12. totem lines -----------------------------------------------------------------------------------------------------

VORACITY = "Your Totems apply Ravenous on Hit for 8 seconds"
PROTECTION = "Your Totems cannot die if they have been Summoned Recently"
FURY = "Enemies killed by your Melee Totems have a 10% chance to Explode, dealing 25% of their maximum Life as Fire Damage"


def test_ravenous_doubles_life_leech_while_a_totem_hits():
    mods, notes = m7.ravenous_mods([VORACITY], 1.0)
    assert (mods[0]["name"], mods[0]["type"]) == ("MaxLifeLeechRate", "MORE") and mods[0]["value"] == pytest.approx(100.0, abs=0.1)
    assert m7.ravenous_mods([VORACITY], 0.05)[0][0]["value"] == pytest.approx(33.0, abs=0.1)
    assert m7.ravenous_mods([VORACITY], 0.0)[0] == [] and m7.ravenous_mods([], 1.0) == ([], [])
    assert m7.ravenous_mods([VORACITY], 1.0, forbidden={m7.RAVENOUS_ENTRY}) == ([], [])


def test_a_rage_line_pob_does_not_know_switches_rage_on():
    """(TRAIN193A, real PoB) "Gain 3 Rage when you summon a Totem" alone: PoB's Maximum Rage read 0, so the gain was lost."""
    from types import SimpleNamespace as Row

    line = "Gain 3 Rage when you summon a Totem"

    def gain(text, stats, own_hits):
        assert stats["MaximumRage"] == 30 and own_hits
        return (0.25, 0.08, "x") if text == line else (0.0, 0.0, "none") if "Flask" in text else None

    every = lambda t: True  # noqa: E731
    build = Row()
    assert m7.line_rage(build, [line], {}, gain, every) is True
    assert m7.line_rage(build, ["Gain 8 Rage when you use a Life Flask", "10% increased Damage"], {}, gain, every) is False
    assert m7.line_rage(build, [line], {}, gain, lambda t: False) is False
    # PoB knows of the build's Rage by itself: nothing to hand over. Known only from our own flag: it stays
    assert m7.line_rage(build, [line], {"MaximumRage": 30}, gain, every) is False
    build.m7_line_rage = True
    assert m7.line_rage(build, [line], {"MaximumRage": 30}, gain, every) is True
    assert [m["name"] for m in m7.own_rage_mods(build)] == ["Condition:CanGainRage"] and m7.own_rage_mods(Row()) == []


def test_short_tempers_rage_needs_a_spent_frenzy_charge():
    """(TRAIN193A, real PoB) The condition was dropped: 27 Rage held on a build that spends no Frenzy Charge."""
    from types import SimpleNamespace as Row

    from builder.search import conditions

    line, plain = "Gain 5 Rage on Melee Hit if you've spent a Frenzy Charge Recently", "Gain 5 Rage on Melee Hit"
    stats = {"MaximumRage": 30, "Speed": 1.0, "HitChance": 100, "_main_types": {"Attack", "Melee"}, "_rage_own_events": 0.0}
    full = conditions._rage_gain(plain, dict(stats), True)
    assert full[0] > 0
    # nothing spends one, or the charge model hasn't been read: 0, and no Rage-gaining hit of its own
    none = {**stats, m7.CHARGE_SPENT_KEY: m7.charge_spent_shares(Row(charge_flow={}), [line])}
    assert conditions._rage_gain(line, none, True)[:2] == (0.0, 0.0) and none["_rage_own_events"] == 0
    assert conditions._rage_gain(line, dict(stats), True)[:2] == (0.0, 0.0)
    # one Frenzy Charge spent every 8 s: on for 4 of the 8 s, so half the plain line
    build = Row(charge_flow={"Frenzy": (0.125, "x")}, charge_wanted={"Frenzy": {"x": 0.125}}, consume_all={})
    shares = m7.charge_spent_shares(build, [line])
    assert shares["Frenzy"][0] == pytest.approx(0.5)
    half = conditions._rage_gain(line, {**stats, m7.CHARGE_SPENT_KEY: shares}, True)
    assert half[0] == pytest.approx(full[0] / 2) and half[1] == pytest.approx(1 / 8)  # (one burst every 8 s, of 4 s of gains)
    # a burst holds no more than the maximum: 4 s of a faster line's gains don't pass 30
    fast = conditions._rage_gain(line, {**stats, "Speed": 2.0, m7.CHARGE_SPENT_KEY: shares}, True)
    assert fast[0] == pytest.approx(30 / 8) and "30.0 Rage a window" in fast[2]
    # spent all the time: the plain line
    always = {**stats, m7.CHARGE_SPENT_KEY: {"Frenzy": (1.0, "x")}}
    assert conditions._rage_gain(line, always, True)[:2] == full[:2]
    # another kind's charges don't turn it on, and only the kinds the lines name are read
    assert m7.charge_spent_shares(build, [plain]) == {}
    assert m7.charge_spent_shares(Row(charge_flow={"Power": (1.0, "x")}), [line])["Frenzy"][0] == 0


def test_a_summoned_totems_rage_doesnt_ask_for_a_totem_main_skill():
    """(TRAIN193A, real PoB) Tukohama's Fury beside a Boneshatter: the word Totem dropped the line."""
    from builder.search import conditions

    line, melee = "Gain 3 Rage when you summon a Totem", {"Attack", "Melee"}
    assert not conditions.qualifies(line, melee) and conditions.rage_qualifies(line, melee)
    assert not conditions.rage_qualifies("Gain 1 Rage on Melee Hit", {"Spell"})
    assert not conditions.rage_qualifies("Minions gain 3 Rage when you summon a Totem", melee)
    stats = {"MaximumRage": 30, "Speed": 1.0, "_main_types": melee, "_totem_summons": (0.5, "x")}
    held, how = conditions.rage_held([line], stats)[:2]
    assert held > 0 and "a totem summoned" in how
    assert conditions.rage_held([line], {**stats, "_totem_summons": (0.0, "x")})[0] == 0


def test_ravenous_counts_the_skill_a_totem_uses_not_the_gem():
    """(TRAIN193A, real PoB) Shockwave Totem's row is the placing of it; what Hits is "Shockwave Slam", the group's byTotem skill."""
    from types import SimpleNamespace as Row

    main, totem = Row(group=1, totem_limit=0, name="Boneshatter"), Row(group=3, totem_limit=1, name="Shockwave Totem")
    asked = []

    def call(method, **kw):
        if method == "activeSkills":
            return {"skills": [{"name": "Boneshatter", "group": 1}, {"name": "Shockwave Totem", "group": 3},
                               {"name": "Shockwave Slam", "group": 3, "byTotem": True}]}
        assert method == "useRates"
        asked.append((kw["indices"], kw["actives"]))
        return {"rates": [{"index": 3, "active": 2, "name": "Shockwave Slam", "speed": 1.0, "HitChance": 80}]}

    build = Row(call=call, m7_totem_hits=0.0, groups=lambda: [
        {"index": 1, "skills": [{"name": "Boneshatter"}]},
        {"index": 3, "skills": [{"name": "Shockwave Totem"}, {"name": "Shockwave Slam"}]}])

    def fill(out):
        out.update(rows={"Shockwave Totem": {**_totem(), "index": 3}}, each={"Shockwave Totem": 0.1}, away={})

    hits, how = m7.totem_hits(build, [VORACITY], [main, totem], main, fill)
    assert hits == pytest.approx(0.8) and "Shockwave Slam" in how and asked == [([3], [2])]
    # no Ravenous line, or its entry banned: nothing asked; a totem main brings its own hits (Conditions')
    assert m7.totem_hits(build, [], [main, totem], main, fill) == (0.0, "")
    assert m7.totem_hits(build, [VORACITY], [main, totem], main, fill, {m7.RAVENOUS_ENTRY}) == (0.0, "") and len(asked) == 1
    build.m7_totem_hits = 1.5
    assert m7.totem_hits(build, [VORACITY], [totem], totem, fill)[0] == pytest.approx(1.5) and len(asked) == 1


def test_totems_live_four_seconds_with_hinekoras_protection():
    assert m7.safe_totem_deaths([PROTECTION], 2.0) == pytest.approx(0.25)
    assert m7.safe_totem_deaths([PROTECTION], 0.1) == pytest.approx(0.1)  # (it lived longer than that anyway)
    assert m7.safe_totem_deaths([], 2.0) == 2.0


def test_adds_a_melee_totem_kills_explode():
    dps, _ = m7.totem_explode_model([FURY], True, (0.5, 1.0, "x"), 10_000.0, 20.0)
    assert dps == pytest.approx(0.5 * 0.025 * 10_000 * 0.8)
    dps, notes = m7.totem_explode_model([FURY], False, (0.5, 1.0, "x"), 10_000.0, 20.0)
    assert dps == 0.0 and "isn't a Melee totem" in notes[0]["basis"]


def test_the_ledger_names_the_totem_lines():
    for text in (VORACITY, PROTECTION, FURY):
        assert ledger.model_entry(text).id == m7.RAVENOUS_ENTRY, text


# --- 13. three item lines ------------------------------------------------------------------------------------------------

BLUETONGUE = "Insufficient Mana doesn't prevent your Sword Skills"
MERIDIANS = "+2% to all Elemental Resistances per Rune in your Equipment"


def test_bluetongue_lifts_the_mana_cap_off_sword_skills():
    assert m7.sword_mana([BLUETONGUE], ["Sword"], False, 20.0, 50.0)[:2] == (50.0, pytest.approx(0.4))
    for texts, tags, triggered, income in (([], ["sword"], False, 20.0), ([BLUETONGUE], ["spell"], False, 20.0),
                                           ([BLUETONGUE], ["sword"], True, 20.0), ([BLUETONGUE], ["sword"], False, 60.0)):
        assert m7.sword_mana(texts, tags, triggered, income, 50.0) == (0.0, 1.0, "")


def test_resistances_per_rune_count_the_runes_worn():
    from types import SimpleNamespace as Row

    worn = Row(equipped={"Helmet": Row(raw="Helm\nSockets: S S\nRune: Greater Iron Rune\nRune: None"),
                         "Boots": Row(raw="Boots\nRune: Desert Rune\nRune: Soul Core of Azcapa"), "Belt": None})
    assert m7.worn_runes(worn) == 2
    assert m7.rune_resistance_mods([MERIDIANS], 2)[0][0]["scale"] == pytest.approx(4.0)
    assert m7.rune_resistance_mods([MERIDIANS], 0)[0] == [] and m7.rune_resistance_mods([], 2) == ([], [])


def test_runeforged_fists_give_runic_ward_per_two_levels():
    from builder.search import stonefist

    assert stonefist.per_level_10("Has +1 to maximum Runic Ward per 2 player levels") == (
        "+1 to maximum Runic Ward per 2 player levels")


def test_the_ledger_names_the_item_lines():
    for text in (BLUETONGUE, MERIDIANS):
        assert ledger.model_entry(text).id == m7.SWORD_FREE_ENTRY, text


# --- 14. the coin of Perfect Crime ---------------------------------------------------------------------------------------

SOAK = "12% of Damage from Hits is taken from your nearest Shade's Life before you"


def test_the_perfect_crime_coin_soaks_while_a_shade_is_up():
    mods, up, _ = m7.shade_coin_mods([SOAK], (2.0, ""), 1000.0, 6.0, 1000.0, 0.5)  # (120 a Hit: it outlives its 6 s)
    assert up == pytest.approx(1 - 2.718281828 ** -2) and mods[0]["scale"] == pytest.approx(12 * up, abs=1e-3)
    worn, sooner, _ = m7.shade_coin_mods([SOAK], (2.0, ""), 240.0, 6.0, 1000.0, 1.0)  # (dead after 2 Hits, 2 s)
    assert sooner == pytest.approx(1 - 2.718281828 ** -(2.0 / 3)) and worn[0]["scale"] < mods[0]["scale"]


def test_the_perfect_crime_coin_with_shades_that_last_until_killed():
    for taken in (1000.0, 0.0):  # (soaked to death, or never hurt)
        mods, up, _ = m7.shade_coin_mods([SOAK], (2.0, ""), 240.0, float("inf"), taken, 1.0)
        assert up == pytest.approx(1 - 2.718281828 ** -2) and mods[0]["scale"] == pytest.approx(12 * up, abs=1e-3)


def test_the_perfect_crime_coin_needs_a_shade_and_stays_out_of_the_floors():
    assert m7.shade_coin_mods([SOAK], None, 1000.0, 6.0, 1000.0, 0.5)[:2] == ([], 0.0)
    floors, up, _ = m7.shade_coin_mods([SOAK], (2.0, ""), 1000.0, 6.0, 1000.0, 0.5, in_floors=True)
    assert floors == [] and up > 0.8
    assert m7.shade_coin_mods([SOAK], (2.0, ""), 1000.0, 6.0, 1000.0, 0.5, forbidden={m7.SHADE_COIN_ENTRY}) == ([], 0.0, [])
    assert m7.shade_coin_for(None, ["10% increased Damage"], {}, False, set()) == ([], 0.0, [])  # (reads nothing)
    assert ledger.model_entry(SOAK).id == m7.SHADE_COIN_ENTRY
    node = "20% of Damage from Hits is taken from your nearest Shade's Life before you"  # (infiltrator's model has it)
    assert m7.shade_coin_mods([node], (2.0, ""), 1000.0, 6.0, 1000.0, 0.5) == ([], 0.0, [])


# --- 15. a totem beside the main skill -----------------------------------------------------------------------------------

WALL = "20% of Damage from Hits is taken from your nearest Totem's Life before you"
WITH_TOTEM = "8% increased Attack Speed while you have a Totem"
FORTIFIED = ["10% increased Attack Damage per Summoned Totem in your Presence",
             "10% increased Armour and Evasion Rating per Summoned Totem in your Presence"]


def _totem(duration=10.0, life=2000.0, **more):
    return {"name": "Shockwave Totem", "totemLife": life, "totemDuration": duration, "speed": 1.0, **more}


def test_a_side_totem_kept_up_counts_all_fight():
    share, held, life, _ = m7.side_totems({"Shockwave Totem": _totem()}, {"Shockwave Totem": 0.1}, {}, 1)
    assert (share, held, life) == (pytest.approx(1.0), pytest.approx(1.0), 2000.0)


def test_a_side_totem_the_boss_kills_or_a_cooldown_holds_is_part_time():
    killed = m7.side_totems({"Shockwave Totem": _totem()}, {"Shockwave Totem": 0.25}, {}, 1)  # (one lives 4 s of 10)
    assert killed[0] == pytest.approx(0.4)
    walked = m7.side_totems({"Shockwave Totem": _totem()}, {"Shockwave Totem": 0.25}, {"Shockwave Totem": 0.15}, 1)
    assert walked[0] == pytest.approx(1.0)  # (the boss walking off doesn't take the totem down)
    slow = m7.side_totems({"Shockwave Totem": _totem(cooldown=40.0)}, {"Shockwave Totem": 0.1}, {}, 1)
    assert 0 < slow[0] < 0.5


def test_no_side_totem_or_no_placement_read_is_zero():
    assert m7.side_totems({}, {}, {}, 0)[:3] == (0.0, 0.0, 0.0)
    assert m7.side_totems({"X": _totem(duration=0.0)}, {"X": 0.0}, {}, 1)[:3] == (0.0, 0.0, 0.0)


def test_side_totems_share_the_limit():
    rows = {"A": _totem(), "B": _totem(life=900.0)}
    share, held, life, _ = m7.side_totems(rows, {"A": 0.2, "B": 0.2}, {}, 1)
    assert share == pytest.approx(0.75) and held == pytest.approx(1.0) and life == 900.0


def test_side_totems_are_read_only_for_such_a_line_and_not_for_a_totem_main():
    from types import SimpleNamespace as Row

    main, totem = Row(group=1, totem_limit=0, name="Boneshatter"), Row(group=2, totem_limit=1, name="Shockwave Totem")

    def fill(out):
        out.update(rows={"Shockwave Totem": _totem()}, each={"Shockwave Totem": 0.1}, away={})

    assert m7.side_totems_for(Row(), [WITH_TOTEM], [main, totem], main, fill)[0] == pytest.approx(1.0)
    for texts, who, bans in ((["8% increased Attack Speed"], main, set()), ([WITH_TOTEM], totem, set()),
                             ([WITH_TOTEM], main, {m7.HAVE_TOTEM_ENTRY})):
        assert m7.side_totems_for(Row(), texts, [main, totem], who, fill, bans) is None


def test_the_have_a_totem_box_takes_the_side_totems_share():
    from builder.search import conditions as c

    on, how, up = c.have_side_totem([], {m7.HAVE_TOTEM_KEY: (0.6, 0.6, 2000.0, "x")})
    assert on is True and up == pytest.approx(0.6) and "60%" in how
    assert c.have_side_totem([], {}) == (0.0, "")
    assert c.have_side_totem([], {m7.HAVE_TOTEM_KEY: (0.6, 0.6, 2000.0, "x"), "TotemLife": 5000}) == (0.0, "")
    assert any(x.var == "conditionHaveTotem" for x in c.CONDITIONS)


def test_wooden_wall_takes_the_side_totems_life():
    from builder.search import conditions as c

    assert c.totem_life_before_you([WALL], {m7.HAVE_TOTEM_KEY: (1.0, 1.0, 2000.0, "x")})[0] == 2000
    assert c.totem_life_before_you([WALL], {"TotemLife": 5000.0})[0] == 5000
    assert c.totem_life_before_you([WALL], {})[0] == 0


def test_slowing_potency_takes_the_side_totems_share():
    from types import SimpleNamespace as Row

    from builder.search import r10_models10

    build = Row(call=lambda *a, **k: {}, m7_side_totems=(0.5, 0.5, 2000.0, "x"))
    assert r10_models10.have_totem_share(build)[0] == pytest.approx(0.5)
    assert r10_models10.have_totem_share(Row(call=lambda *a, **k: {}))[0] == 0.0


def test_fortified_location_counts_side_totems():
    mods, up, _ = m7.per_totem_mods(FORTIFIED, (0.75, 1.2, 900.0, "x"), "Boneshatter")
    assert [x["scale"] for x in mods] == [pytest.approx(12.0), pytest.approx(12.0)] and up == pytest.approx(0.75)
    assert mods[0]["skill"] == "Boneshatter"
    floors, _, _ = m7.per_totem_mods(FORTIFIED, (0.75, 1.2, 900.0, "x"), "Boneshatter", in_floors=True)
    assert len(floors) == 1  # (the defence part is off in the floors)
    assert m7.per_totem_mods(FORTIFIED, None, "Boneshatter") == ([], 0.0, [])


def test_the_ledger_names_the_side_totem_lines():
    for text in (WITH_TOTEM, *FORTIFIED, "15% increased Area of Effect while you have a Totem"):
        assert ledger.model_entry(text).id == m7.HAVE_TOTEM_ENTRY, text


# --- 16. the coin of Pyromantic Pact -------------------------------------------------------------------------------------

MANA_FIRE = "Non-Channelling Spells Gain 1% of Damage as extra Fire damage for each 100 current Mana you have"
MANA_COST = "Non-Channelling Spells cost an additional 2% of your maximum Mana"


def test_the_mana_held_over_a_fight():
    assert m7.mana_held(5000, 1000, 500, 2.0, 60)[0] == pytest.approx(5000 - 250 * 0.5 / 2)  # (refilled in half the time)
    assert m7.mana_held(5000, 100, 600, 2.0, 40)[0] == pytest.approx(5000 * 10 / 40 / 2)  # (dry after 10 s of 40)
    assert m7.mana_held(5000, 100, 200, 2.0, 20)[0] == pytest.approx(5000 - 100 * 20 / 2)  # (never dry)
    assert m7.mana_held(5000, 0, 0, 2.0, 40)[0] == 5000 and m7.mana_held(0, 10, 5, 1.0, 40)[0] == 0


def test_the_pyromantic_pact_coin_gives_fire_for_the_mana_held_and_always_costs():
    mods, notes = m7.mana_coin_mods([MANA_FIRE, MANA_COST], "Fireball", True, 5000, 2000, 100, 2.0, 60, False)
    assert [(x["name"], x["skill"]) for x in mods] == [("ManaCost", "Fireball"), ("DamageGainAsFire", "Fireball")]
    assert mods[0]["value"] == pytest.approx(100) and 45 < mods[1]["value"] < 50
    again, _ = m7.mana_coin_mods([MANA_FIRE, MANA_COST], "Fireball", True, 5000, 2000, 300, 2.0, 60, True)
    assert again == mods  # (PoB's cost now holds the coin's own: the same answer, no flip)
    poor, _ = m7.mana_coin_mods([MANA_FIRE, MANA_COST], "Fireball", True, 5000, 50, 100, 2.0, 60, False)
    assert poor[0] == mods[0] and poor[1]["value"] < mods[1]["value"]


def test_the_pyromantic_pact_coin_needs_a_spell_that_is_not_channelled():
    assert m7.mana_coin_mods([MANA_FIRE, MANA_COST], "Boneshatter", False, 5000, 2000, 100, 2.0, 60, False)[0] == []
    assert m7.mana_coin_mods([MANA_FIRE], "Fireball", True, 5000, 2000, 100, 2.0, 60, False, {m7.MANA_COIN_ENTRY}) == ([], [])
    assert m7.mana_coin_for(None, ["10% increased Damage"], "Fireball", {"Spell"}, [], None) == ([], [])  # (reads nothing)


def test_the_pyromantic_pact_coin_reads_the_builds_own_mana_at_the_mains_share(monkeypatch):
    from types import SimpleNamespace as Row

    from builder.search import flasks, recovery

    monkeypatch.setattr(flasks, "fight_length", lambda build: (60.0, ""))
    monkeypatch.setattr(recovery, "refill_rate", lambda stats, pool: (500.0, ""))
    build = Row(call=lambda *a, **k: {"Mana": 5000.0, "ManaPerSecondCost": 600.0, "Speed": 2.0})
    own = [{"tag": m7.MANA_COIN_TAG}]
    whole, _ = m7.mana_coin_for(build, [MANA_FIRE, MANA_COST], "Fireball", {"Spell"}, own, lambda: 1.0)
    half, _ = m7.mana_coin_for(build, [MANA_FIRE, MANA_COST], "Fireball", {"Spell"}, own, lambda: 0.5)
    assert whole[1]["value"] == pytest.approx(5000 * 50 / 60 / 2 / 100, abs=1e-2)  # (100 a second short: dry after 50 s of 60)
    assert half[1]["value"] == pytest.approx((5000 - 300 * 0.6 / 2) / 100, abs=1e-2)  # (300 a second spent: covered)
    assert m7.mana_coin_for(build, [MANA_FIRE], "Fireball", {"Spell", "Channel"}, own, lambda: 1.0)[0] == []


def test_a_cost_is_read_without_the_models_own_last_pass():
    calls = []

    class Fake:
        def call(self, what, mods, fields):
            calls.append([m["tag"] for m in mods])
            return {"stats": {"ManaPerSecondCost": 40.0}}

    mods = [{"tag": "Mine"}, {"tag": "Other"}]
    assert m7.cost_without(Fake(), mods, "Mine", 90.0) == 40.0
    assert calls == [["Other"], ["Mine", "Other"]]  # (and the build's mods put back)
    assert m7.cost_without(Fake(), [{"tag": "Other"}], "Mine", 90.0) == 90.0 and len(calls) == 2


def test_the_ledger_names_the_mana_coin():
    for text in (MANA_FIRE, MANA_COST):
        assert ledger.model_entry(text).id == m7.MANA_COIN_ENTRY, text
