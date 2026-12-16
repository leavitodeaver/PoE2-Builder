"""(PARSE4 row 2) the dagger's Ambushing lines: hand weights, Corrupted Blood, Break Armour at the Ambush share."""
import pytest

from builder.preview import stealth
from builder.search import conditions, parse4_lines

CB_LOCAL = "Ambushing Hits with this Weapon inflict Corrupted Blood on Hit equal to 30% of Damage dealt"
CB_GLOBAL = "Ambushing Hits inflict Corrupted Blood equal to 40% of Damage"
BREAK = "Ambushing Hits with this weapon Break 500 Armour"
LUCKY = "Damage of Ambushing Hits with this weapon is Lucky"


def test_wordings_match():
    assert parse4_lines.AMBUSH_CB.match(CB_LOCAL).group("n") == "30"
    assert parse4_lines.AMBUSH_CB.match(CB_GLOBAL).group("local") is None
    assert parse4_lines.AMBUSH_CB.match("Ambushing Hits with this Weapon are Corrupting")
    assert parse4_lines.AMBUSH_CB.match("Ambushing Hits with this Weapon inflict Corrupted Blood on\nHit equal to 21% of "
                                        "Damage dealt")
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


def test_cb_model_value_and_cap():
    # 25% of uses Ambush at x2 own, average more 0.25: the Ambushing part of hit DPS = 0.25 x 2 / 1.25 = 0.4
    mods, notes = parse4_lines.ambush_cb_model([CB_LOCAL, CB_GLOBAL], {CB_LOCAL: 1.0}, 0.25, 2.0, 0.25, "Viper Strike",
                                               1000.0, 0.5)
    m = mods[0]  # (an added source: TotalDPS x the factor in every what-if, not a PoB DPS MORE)
    assert m["kind"] == "Derived" and m["fn"] == "added" and m["name"] == "Added" + parse4_lines.CB_TAG
    assert m["value"] == pytest.approx(100 * 1000.0 * 0.7 * 0.4 * 0.5)
    assert "TotalDPS" in str(m) and "+140.0 DPS" in notes[0]["value"]
    # all of it Ambushing: nothing else removes it
    mods, _ = parse4_lines.ambush_cb_model([CB_GLOBAL], {}, 1.0, 1.0, 0.0, "X", 1000.0)
    assert mods[0]["value"] == pytest.approx(0.0)


def test_cb_model_zero_when_hand_unused_or_no_ambush():
    mods, notes = parse4_lines.ambush_cb_model([CB_LOCAL], {CB_LOCAL: 0.0}, 0.25, 2.0, 0.25, "X")
    assert mods == [] and "+0" == notes[0]["value"]
    mods, notes = parse4_lines.ambush_cb_model([CB_LOCAL], {CB_LOCAL: 1.0}, 0.0, 1.0, 0.0, "X")
    assert mods == [] and "no Ambush" in notes[0]["basis"]
    assert parse4_lines.ambush_cb_model(["something else"], {}, 0.5, 1.0, 0.0, "X") == ([], [])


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
    assert parse4_lines.has_cb([head, tail]) and not parse4_lines.has_cb([head])
    weights = parse4_lines.hand_weights(entries, {"MainHandHitChance": 100})
    assert weights == {f"{head} {tail}": 1.0}
    mods, notes = parse4_lines.ambush_cb_model([head, tail], weights, 0.25, 1.2, 0.05, "Viper Strike", 100.0)
    one, _ = parse4_lines.ambush_cb_model([f"{head} {tail}"], weights, 0.25, 1.2, 0.05, "Viper Strike", 100.0)
    assert mods and mods == one


@pytest.mark.parametrize("line, entry_id", [
    ("Ambushing Hits with this Weapon inflict Corrupted Blood on", "parse4-model-ambush-corrupted-blood"),
    ("Ambushing Hits with this Weapon inflict Corrupted Blood on Hit equal to (21-37)% of Damage dealt",
     "parse4-model-ambush-corrupted-blood"),
    ("Ambushing Hits inflict Corrupted Blood equal to 40% of Damage", "parse4-model-ambush-corrupted-blood"),
    ("Ambushing Hits are Corrupting", "parse4-model-ambush-corrupted-blood"),
    ("Ambushing Hits with this weapon Break (1500-2000) Armour", "parse4-model-ambush-break-armour"),
    ("Treat Cold Damage as though it was Physical for determining Impale Magnitude", "parse4-model-impale-cold"),
])
def test_parse4_lines_have_model_entries_so_items_get_a_real_trial(line, entry_id):
    from builder import ledger
    from builder.search import models

    entry = ledger.model_entry(line)
    assert entry is not None and entry.id == entry_id
    assert models.item_read_by_models(f"Rarity: Rare\nX\nY\n{line}\n", [])
