"""TESTFIX1: main's known test failures, each fixed at its cause (pure tests; the real-PoB proofs are named in each)."""

from __future__ import annotations

from builder.ledger import model_entry
from builder.search.models import item_read_by_models


def _jewel(line: str) -> str:
    return "\n".join(["Rarity: Rare", "Optimizer Jewel", "Sapphire", "Item Level: 82", "Implicits: 0",
                      "10% increased Spell Damage", line])


def test_the_jewel_effect_craft_line_gives_no_real_trial_of_its_own():
    """The crafted "N% increased Effect of Prefixes / Suffixes" line is written into the jewel (rares.boosted raises the
    other lines), so no model reads it at score time: it stays a modelled line for the audit (model_entry), but a jewel
    carrying it isn't sent to a real trial, so it is scored as the same jewel without it is (POE2T19503: the one real
    trial and the plain what-if disagreed by 0.0385 where the socket held a jewel the Mana models read)."""
    for line in ("60% increased Effect of Prefixes", "55% increased Effect of Suffixes", "(40-60)% increased Effect of Prefixes"):
        entry = model_entry(line)
        assert entry is not None and entry.id == "model-cov83-jewel-prefix-suffix-effect" and entry.raw.get("text_written")
        assert not item_read_by_models(_jewel(line), [])


def test_a_line_a_model_reads_still_gives_a_real_trial():
    line = "Your Totem Limit is doubled"  # (ledger ancestral-bond: a plain model-read line)
    entry = model_entry(line)
    assert entry is not None and not entry.raw.get("text_written") and not entry.raw.get("play_row")
    assert item_read_by_models(_jewel(line), [])
