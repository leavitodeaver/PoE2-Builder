"""(R10 REL6; AUDIT98 A67-360, the manager 16 Dec 07:33) A rare priced beyond the rare price model's trade samples (an
extrapolation: more tier-1 lines than any sample of its kind, RarePriceModel.extrapolated) may really cost far more, so
a budget build could buy one it can't afford. The shopping list knows each rare's affix tiers (shopping.identify) and
labels such a rare; this copies that label onto the result's gear entry (the result card). Called by run.py once the
shopping list is built. The Budget verdict and note are ITEMS22's budget_verdict.settle (items-17 a2f75d168, run right
after this), which reads the same labels; this no longer writes its own note, so a merged result names the rare once."""
from __future__ import annotations

EXTRAPOLATED = "estimate (extrapolated"


def extrapolated_rares(shopping: dict | None) -> list[dict]:
    """The shopping list's rares whose price is an extrapolation."""
    return [item for item in (shopping or {}).get("items") or []
            if item.get("kind") == "rare" and str(item.get("confidence") or "").startswith(EXTRAPOLATED)]


def flag_extrapolated(result: dict) -> list[str]:
    """Copy each extrapolated rare's label onto its gear entry (the card); their names."""
    names = []
    gear = result.get("gear") or {}
    for item in extrapolated_rares(result.get("shopping")):
        entry = gear.get(item.get("slot"))
        if entry is not None:
            entry["confidence"] = item["confidence"]
        names.append(item.get("name") or item.get("slot") or "a rare")
    return names
