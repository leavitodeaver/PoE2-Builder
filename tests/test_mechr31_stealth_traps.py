"""MECHR31: the "Traps Triggered by breaking Stealth" notables (Careful Planning, Devastating Devices, Prospero's Pact)
on the main trap's Stealth sequence, from the build's own Stealth entries and throws."""
import pytest

from builder.search import mechr1

CAREFUL = ["Traps Triggered by breaking Stealth grant bonuses to the skills they Trigger based on order Triggered:",
           "First Trap: 50% increased Damage", "Second Trap: 50% increased Immobilisation Buildup",
           "Third Trap: 50% increased Magnitude of Non-Damaging Ailments"]
DEVICES = ["First Trap: +10% Surpassing chance to Rearm", "Second Trap: +20% Surpassing chance to Rearm",
           "Third Trap: +40% Surpassing chance to Rearm"]
PACT = ["First Trap: 11% chance for Damage with Hits to be Lucky", "Second Trap: 33% chance for Damage with Hits to be "
        "Lucky", "Third Trap: 66% chance for Damage with Hits to be Lucky"]


@pytest.fixture(autouse=True)
def _rules10(monkeypatch):
    monkeypatch.setattr(mechr1.rules10, "on", lambda: True)


def _mods(mods):
    return {(m["name"] if "name" in m else str(m)): m for m in mods}


def test_every_line_is_read():
    got = mechr1.stealth_trap_bonuses(CAREFUL + DEVICES + PACT)
    assert got == {(1, "damage"): 50, (2, "immobilise"): 50, (3, "ailments"): 50, (1, "rearm"): 10, (2, "rearm"): 20,
                   (3, "rearm"): 40, (1, "lucky"): 11, (2, "lucky"): 33, (3, "lucky"): 66}


def test_sequence_weights_each_trap_by_its_share():
    # 1 throw/s, a Stealth entry every 5 s, 3 stored uses, limit 5: N = 3 traps a sequence, S = 3 x 0.2 / 1 = 60%
    n, share = mechr1.stealth_trap_sequence(1.0, 0.2, 5, 3)
    assert (n, share) == (3.0, pytest.approx(0.6))
    mods, notes = mechr1.stealth_trap_notables(CAREFUL + PACT + DEVICES, "Fire Trap", 1.0, 0.2, "Shroud", 5, 3, 0.0)
    w = 0.6 / 3  # each of traps 1-3 is 20% of the throws
    by = {}
    for m in mods:
        by.setdefault(m["name"], []).append(m)
    assert by["Damage"][0]["value"] == pytest.approx(50 * w)
    assert by["EnemyImmobilisationBuildup"][0]["value"] == pytest.approx(50 * w)
    assert by["EnemyShockMagnitude"][0]["value"] == pytest.approx(50 * w)
    assert by["LuckyHitsChance"][0]["value"] == pytest.approx((11 + 33 + 66) * w)
    assert by["DPS"][0]["value"] == pytest.approx(100 * (10 + 20 + 40) * w / 100)
    assert notes and "3.00 traps a sequence" in notes[0]["basis"]


def test_one_trap_a_sequence_gets_only_the_first_bonus_and_own_rearm_divides():
    # one stored use: N = 1, so only "First Trap" lines count; own rearm 100% halves the rearm gain
    mods, _ = mechr1.stealth_trap_notables(CAREFUL + DEVICES, "Fire Trap", 1.0, 0.2, "Shroud", 5, 1, 100.0)
    names = [m["name"] for m in mods]
    assert "EnemyImmobilisationBuildup" not in names and "EnemyShockMagnitude" not in names
    dmg = next(m for m in mods if m["name"] == "Damage")
    assert dmg["value"] == pytest.approx(50 * 0.2)
    dps = next(m for m in mods if m["name"] == "DPS")
    assert dps["value"] == pytest.approx(100 * ((1 + 1 + 10 * 0.2 / 100) / 2 - 1))


def test_no_stealth_entries_is_zero_with_a_note():
    mods, notes = mechr1.stealth_trap_notables(PACT, "Fire Trap", 1.0, 0.0, "", 5, 3)
    assert mods == [] and notes[0]["value"] == 0


def test_the_live_trees_lines_start_with_a_list_bullet():
    """(TRAIN195) bridge.sourceLines gives them as the tree writes them, "\u2022First Trap: ..."; the model saw none of them."""
    from builder import ledger

    bulleted = ["\u2022" + t for t in CAREFUL[1:] + DEVICES + PACT]
    assert mechr1.stealth_trap_bonuses(bulleted) == mechr1.stealth_trap_bonuses(CAREFUL + DEVICES + PACT) != {}
    assert mechr1.stealth_trap_bonuses(["\u2022 " + t for t in CAREFUL[1:]]) == mechr1.stealth_trap_bonuses(CAREFUL)
    assert all((entry := ledger.model_entry(t)) and entry.raw["model"] == "stealth_trap_notables" for t in bulleted)
