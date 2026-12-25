"""(R10 ITEMS22; AUDIT99 A67-379 + A67-360, the manager 16 Dec 12:37) The Budget check's low-confidence reading.

A67-379: run.py's Budget check named only items whose confidence was exactly "low" or "unknown", so the labels the
search writes for a GUESSED price never reached it: "estimate (LOW)" (pool_uniques: a build-chosen roll priced from the
feed's one price), "low (this version's trade floor ...)" (jewels), "estimate (extrapolated: ...)" (rel-6's
RarePriceModel.confidence, a rare past the trade samples), "capped at N divine ..." (the rare model's ceiling).
A67-360: a build within budget only on such a guessed price got ok = True, a plain pass, though the item "may cost far
more". Now the verdict is a warning (ok None, warning True, check["guessed"] names them) when the spend fits only on guessed prices;
over budget stays a fail. The shopping list's own rare labels (rel-6's extrapolated rares) count too, so the verdict
holds whichever of this and rel-6's rare_flags.flag_extrapolated runs first.
"""
from __future__ import annotations

from builder.search.afford import NO_PRICE

# A price the search could only guess, which may be far too low: the Budget verdict can't be a plain pass on it
GUESSED = ("estimate (low", "extrapolated", "capped at", "unknown", "price unknown")


def is_low(confidence) -> bool:
    """A low-confidence price: named in the Budget check's note."""
    text = str(confidence or "").strip().lower()
    return text.startswith("low") or "(low" in text or is_guessed(confidence)


def is_guessed(confidence) -> bool:
    """A guessed price that may be far too low: the Budget check warns rather than passes."""
    text = str(confidence or "").strip().lower()
    return text.startswith("unknown") or any(mark in text for mark in GUESSED if mark != "unknown")


def low_names(gear: dict | None) -> list[str]:
    """The gear entries (not owned) with a low-confidence price, by name."""
    return [g.get("name") or slot for slot, g in (gear or {}).items()
            if isinstance(g, dict) and not g.get("owned") and is_low(g.get("confidence"))]


def guessed_names(result: dict) -> list[str]:
    """The result's items priced by a guess: its gear entries and its shopping list's rares (rel-6's labels live there)."""
    names = [g.get("name") or slot for slot, g in (result.get("gear") or {}).items()
             if isinstance(g, dict) and not g.get("owned") and is_guessed(g.get("confidence"))]
    for item in (result.get("shopping") or {}).get("items") or []:
        if item.get("kind") == "rare" and is_guessed(item.get("confidence")):
            name = item.get("name") or item.get("slot") or "a rare"
            if name not in names:
                names.append(name)
    return names


def unpriced_names(result: dict) -> list[str]:
    """(ITEMS30, FRESH1 D45) The result's items with no known price, which the spend counts as 0: a unique the user requires
    that the price data doesn't list, or one their PoB code wears. Not self-found's (nothing there has a price). (MISSING10) And
    the supports nobody lists in the league (shopping_list's rows)."""
    from builder.search.context import NOBODY_OFFERS

    names = [g.get("name") or slot for slot, g in (result.get("gear") or {}).items()
             if isinstance(g, dict) and not g.get("owned") and g.get("price") is None
             and str(g.get("confidence") or "").startswith((NO_PRICE, "unpriced"))]
    ssf = bool((result.get("shopping") or {}).get("ssf"))
    return names + [x["name"] for x in (result.get("shopping") or {}).get("items") or []
                    if x.get("kind") == "gem" and x.get("confidence") == NOBODY_OFFERS and not ssf]


def settle(result: dict) -> list[str]:
    """The Budget check within budget only on guessed prices becomes a warning (ok None); the names. Idempotent. An item with
    no known price is said to be missing from the spend, and makes it a warning too."""
    names, missing = guessed_names(result), unpriced_names(result)
    for check in result.get("checks") or []:
        if check.get("label") != "Budget":
            continue
        if missing and "no price known for" not in (check.get("note") or ""):
            if check.get("ok") is not False:
                check["ok"], check["warning"] = None, True
            check["note"] = "; ".join(x for x in (check.get("note"), f"no price known for {', '.join(missing)}: not counted "
                                                  "here, so the build costs more than this") if x)
            check["unpriced"] = missing
        if not names:
            continue
        within = check.get("ok") is not False  # (True, or None from an earlier call; over budget stays a fail)
        if within:
            check["ok"], check["warning"] = None, True  # (the page's warning mark, app.js checksTable)
        note = check.get("note") or ""
        if "priced by a guess" not in note:
            note += f"; priced by a guess (may cost far more, check the trade site): {', '.join(names)}"
        if within and "within budget only if" not in note:
            note += "; within budget only if those guesses hold"
        check.update(note=note, guessed=names)
    return names
