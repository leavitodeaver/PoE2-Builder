"""UI14 (16 Dec 2026): the mechanics catalog's 1.0 terms, a stored catalog that follows catalog edits, and THE USER's
Mechanics page rendering the 1.0 catalog end to end (headless: nothing on screen)."""

from builder.ledger import mechanics

# the entries UI14 added for the 1.0 overlay's terms (ledger/mechanics/catalog.yaml, "1.0 terms")
ENTRIES_10 = ("stealth-ambush", "buried-wind-blades", "ready-stance", "strike-boosts-10", "dash", "blocking-skills",
              "electrified-impales", "weapon-penetration-local", "main-hand-rules", "whispers-of-the-damned", "honour-valour",
              "cultural-standards", "ruzhan-fire-rune", "fangs-of-agnar", "hobble", "verisium-sentry", "holyflame-link",
              "broken-stance-magnitude", "fissure-branch", "trap-rearm", "bleed-refresh", "armour-to-allies",
              "presence-zero-chaos-res", "tamed-beast-mods", "umbral-souls", "rain-skills-10", "totem-limit-by-kind")


def test_the_1_0_entries_are_in_the_catalog():
    ids = {e["id"] for e in mechanics.catalog_entries()}
    assert not set(ENTRIES_10) - ids


def test_a_1_0_gap_names_its_lane():
    # the brief's rule: a term that moves damage and nobody models is a "FOR <lane>", never a silent plan
    for e in mechanics.catalog_entries():
        if e["id"] in ENTRIES_10 and "Not read" in e.get("handling", "") and "UNDERCOUNT" in e.get("handling", ""):
            assert "FOR " in e["plan"]["how"], e["id"]
