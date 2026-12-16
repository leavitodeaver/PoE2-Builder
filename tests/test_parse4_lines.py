"""(PARSE4 row 2) the dagger's Ambushing lines: hand weights, Break Armour at the Ambush share (Corrupted Blood:
mech-r1's mechr1.ambush_corrupted_blood since A67-332)."""
import pytest

from builder.preview import stealth
from builder.search import conditions, parse4_lines

CB_LOCAL = "Ambushing Hits with this Weapon inflict Corrupted Blood on Hit equal to 30% of Damage dealt"
CB_GLOBAL = "Ambushing Hits inflict Corrupted Blood equal to 40% of Damage"
BREAK = "Ambushing Hits with this weapon Break 500 Armour"
LUCKY = "Damage of Ambushing Hits with this weapon is Lucky"


def test_wordings_match():
    assert parse4_lines.AMBUSH_BREAK.match(BREAK)


def test_hand_weights():
    entries = [{"text": CB_LOCAL, "source": "item:Weapon 1"}, {"text": LUCKY, "source": "item:Weapon 2"},
               {"text": CB_GLOBAL, "source": "item:Ring 1"}]
    only_main = parse4_lines.hand_weights(entries, {"MainHandHitChance": 90})
    assert only_main == {CB_LOCAL: 1.0, LUCKY: 0.0}
    both = parse4_lines.hand_weights(entries, {"MainHandHitChance": 90, "OffHandHitChance": 88})
    assert both == {CB_LOCAL: 0.5, LUCKY: 0.5}
    double = parse4_lines.hand_weights(entries, {"MainHandHitChance": 90, "OffHandHitChance": 88,
                                                 "DualWieldDoubleHits": True})
    assert double == {CB_LOCAL: 1.0, LUCKY: 1.0}


def test_side_lines_weighted_by_hand():
    shares = {"alert": 0.0, "ambush": 0.5, "stealth": 0.0}
    mods, _ = stealth.stealth_side_lines([LUCKY], shares, "Viper Strike", {LUCKY: 0.0})
    assert mods == []
    mods, _ = stealth.stealth_side_lines([LUCKY], shares, "Viper Strike", {LUCKY: 0.5})
    assert mods and "25" in str(mods[0])
    mods, _ = stealth.stealth_side_lines([LUCKY], shares, "Viper Strike")  # (no weights: as before)
    assert mods and "50" in str(mods[0])


def test_break_only_on_ambushing_hits():
    stats = {"Speed": 2.0, "HitChance": 100, "_ambush_side": {"share": 0.25, "weights": {BREAK: 1.0}}}
    full = conditions._armour_break_source("Hits Break 500 Armour", dict(stats, _ambush_side=None))
    amb = conditions._armour_break_source(BREAK, stats)
    assert amb[0] == pytest.approx(full[0] * 0.25) and "Ambushing hits only" in amb[3]
    none = conditions._armour_break_source(BREAK, dict(stats, _ambush_side=None))
    assert none[0] == 0.0


def test_impale_cold_row_adds_cold_to_physical():
    assert parse4_lines.IMPALE_COLD.match("Treat Cold Damage as though it was Physical for determining Impale Magnitude")
    row = {"PhysicalHitAverage": 100.0, "PhysicalCritAverage": 200.0, "TotalDPS": 5.0}
    out = parse4_lines.impale_cold_row(row, {"ColdHitAverage": 50.0, "ColdCritAverage": 80.0,
                                             "MainHand.ColdHitAverage": None})
    assert out["PhysicalHitAverage"] == 150.0 and out["PhysicalCritAverage"] == 280.0 and out["TotalDPS"] == 5.0
    assert "MainHand.PhysicalHitAverage" not in out and row["PhysicalHitAverage"] == 100.0


def test_the_daggers_split_corrupted_blood_line_is_joined():
    """(PARSE5) the dagger base implicit comes as two item lines ("... Corrupted Blood on" / "Hit equal to N% ...")."""
    head, tail = "Ambushing Hits with this Weapon inflict Corrupted Blood on", "Hit equal to 30% of Damage dealt"
    entries = [{"text": head, "source": "item:Weapon 1"}, {"text": tail, "source": "item:Weapon 1"},
               {"text": "Hit equal to 5% of Damage dealt", "source": "item:Ring 1"}]
    joined = parse4_lines.joined_entries(entries)
    assert [e["text"] for e in joined] == [f"{head} {tail}", "Hit equal to 5% of Damage dealt"]
    weights = parse4_lines.hand_weights(entries, {"MainHandHitChance": 100})
    assert weights == {f"{head} {tail}": 1.0}


@pytest.mark.parametrize("line, entry_id", [
    ("Ambushing Hits with this weapon Break (1500-2000) Armour", "parse4-model-ambush-break-armour"),
    ("Treat Cold Damage as though it was Physical for determining Impale Magnitude", "parse4-model-impale-cold"),
])
def test_parse4_lines_have_model_entries_so_items_get_a_real_trial(line, entry_id):
    from builder import ledger
    from builder.search import models

    entry = ledger.model_entry(line)
    assert entry is not None and entry.id == entry_id
    assert models.item_read_by_models(f"Rarity: Rare\nX\nY\n{line}\n", [])


def test_parse3_no_longer_models_the_ambush_corrupted_blood_line():
    """AUDIT97 A67-332 (the manager 16 Dec 05:43): mech-r1 18b3ca596 (mechr1.ambush_corrupted_blood) keeps it; parse-3's
    copy is gone so the merged branches inflict it once."""
    import inspect

    from builder import ledger

    assert not hasattr(parse4_lines, "ambush_cb_model") and not hasattr(parse4_lines, "AMBUSH_CB")
    assert "ambush_cb_model" not in inspect.getsource(stealth)
    for line in (CB_LOCAL, CB_GLOBAL, "Ambushing Hits are Corrupting"):
        assert all(e.id != "parse4-model-ambush-corrupted-blood" for e in ledger.entries() if e.matches(line))
