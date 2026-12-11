"""(TREADM1, AUDIT77 A67-129) The result's blind-spot rows show a passive tree line the way the bridge applies it: an
`items_only` entry (Waveshaper's first half, a 1.0 notable's same words) is not shown as the passive line's translation."""
from builder.search.run import annotate_blind_spots

LINE = "Increases and Reductions to Mana Regeneration Rate also"


def test_passive_line_skips_items_only_entries():
    from builder.ledger import translate

    on_item = translate(LINE)
    assert on_item is not None and on_item[0].raw.get("items_only")  # (Waveshaper's entry, TREAD4 459ccb694)
    row = annotate_blind_spots([{"line": LINE, "source": "passive:12345"}])[0]
    assert row.get("corrected_by") != on_item[0].id
