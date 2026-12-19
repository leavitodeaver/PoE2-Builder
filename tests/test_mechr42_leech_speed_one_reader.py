"""MECHR42: a leech speed line PoB gets through a ledger rewrite (items-mana-leech-slower on items and the tree;
items-mana-leech-faster on items only) is left out of recovery.leech_line_fix's lines (it added the same N on PoB's
speed, which already held it: a double model)."""
from builder import ledger
from builder.search import recovery

SLOW = "Leech Mana 25% slower"
FAST = "Leech Mana 10% faster"


def test_the_entries_are_as_the_helper_takes_them():
    slow, fast = ledger.translate(SLOW), ledger.translate(FAST)
    assert slow[0].id == "items-mana-leech-slower" and slow[0].on_items and ledger.translate(SLOW, tree=True)
    assert fast[0].id == "items-mana-leech-faster" and fast[0].on_items


def test_rewritten_speed_lines_are_left_to_pob():
    lines = [{"text": SLOW, "source": "item:Gloves"}, {"text": "25% reduced Mana leeched per second", "source": "item:Gloves"},
             {"text": SLOW, "source": "passive:1"},
             {"text": FAST, "source": "item:Ring 1"}, {"text": "10% increased Mana leeched per second", "source": "item:Ring 1"},
             {"text": "Leech 8% faster", "source": "item:Amulet"},
             {"text": "20% increased amount of Mana Leeched", "source": "item:Gloves"}]
    got = recovery.leech_texts_one_reader(lines)
    assert SLOW not in got and FAST not in got
    assert "Leech 8% faster" in got and "20% increased amount of Mana Leeched" in got


def test_a_tree_faster_line_stays_the_models():
    tree = ledger.translate(FAST, tree=True)
    assert not tree or not tree[1]  # (an entry naming the model, no rewrite: passives-mechc83-leech-speed)
    assert recovery.leech_texts_one_reader([{"text": FAST, "source": "passive:2"}]) == [FAST]


def test_the_drawback_counts_once():
    stats = {"Mana": 1000.0, "ManaLeechInstanceRate": 1000.0 * recovery.LEECH_RATE_BASE * 0.75}  # (PoB: the -25% in)
    _a, speed, _h = recovery.leech_line_fix(stats, recovery.leech_texts_one_reader(
        [{"text": SLOW, "source": "item:Gloves"}, {"text": "25% reduced Mana leeched per second", "source": "item:Gloves"}]),
        "Mana")
    assert speed == 1.0  # (before: x0.667 on PoB's 0.75, 0.5 in all; real PoB POE2T34656)


def test_an_item_line_without_its_stand_in_stays_the_models():
    # (an item path that didn't add the ledger's stand-in: PoB reads nothing of it, the model's x0.75 stays)
    assert recovery.leech_texts_one_reader([{"text": SLOW, "source": "item:Gloves"}]) == [SLOW]
    assert recovery.leech_texts_one_reader([{"text": SLOW, "source": "item:Gloves"},
                                            {"text": "25% reduced Mana leeched per second", "source": "item:Ring 1"}]) == [
        SLOW, "25% reduced Mana leeched per second"]
