"""(R10 REL6; AUDIT98 A67-360, the manager 16 Dec 07:33) A rare priced beyond the rare price model's trade samples (an
extrapolation: more tier-1 lines than any sample of its kind, RarePriceModel.extrapolated) may really cost far more, so
a budget build could buy one it can't afford. The shopping list knows each rare's affix tiers (shopping.identify) and
labels such a rare; this copies that label onto the result's gear entry (the result card) and names the rare in the
Budget check's low-confidence list. Called by run.py once the shopping list is built."""
from __future__ import annotations

EXTRAPOLATED = "estimate (extrapolated"


def extrapolated_rares(shopping: dict | None) -> list[dict]:
    """The shopping list's rares whose price is an extrapolation."""
    return [item for item in (shopping or {}).get("items") or []
            if item.get("kind") == "rare" and str(item.get("confidence") or "").startswith(EXTRAPOLATED)]


def flag_extrapolated(result: dict) -> list[str]:
    """Mark the result's extrapolated rares (gear confidence + the Budget check's note); their names."""
    names = []
    gear = result.get("gear") or {}
    for item in extrapolated_rares(result.get("shopping")):
        entry = gear.get(item.get("slot"))
        if entry is not None:
            entry["confidence"] = item["confidence"]
        names.append(item.get("name") or item.get("slot") or "a rare")
    if names:
        for check in result.get("checks") or []:
            if check.get("label") == "Budget":
                check["note"] = (check.get("note") or "") + (
                    f"; low-confidence: {', '.join(names)} (rare price extrapolated past the trade samples: may cost far "
                    f"more; check the trade site)")
                check["extrapolated"] = names
    return names
