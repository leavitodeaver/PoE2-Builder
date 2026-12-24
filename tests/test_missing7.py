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
