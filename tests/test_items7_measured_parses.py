"""ITEMS7 (12 Dec 2026; AUDIT89 A67-199 / A67-200): a unique line retires from the coverage gap rows only on a MEASURED
effect on real PoB, never on a parse alone (Benevolence's Ignite line parses, yet PoB never applies it). The measurement:
scratch/items7/probe7.py on the probe server (POE2T15237 / POE2T15238 with the 1.0 overlay, POE2T15239 with it off)."""
from builder.ledger import coverage


def test_the_measured_not_applied_lines_are_gap_rows_again():
    assert not set(coverage.MEASURED_NOT_APPLIED) & set(coverage.PROBED_PARSES)
    gaps = coverage.tool_unique_gaps()
    preview = coverage.preview_unique_gaps()
    both = {name: set(gaps.get(name, ())) | set(preview.get(name, ())) for name in set(gaps) | set(preview)}
    # Benevolence: PoB's own parse never applies (x1.000; AUDIT89), so the gap row stays and the ledger's stand-in
    # (UNIQ10's uniq10-ignite-magnitude-this-weapon, where it is merged) is added by Context.corrected_raw
    assert "(200-300)% increased Magnitude of Ignite inflicted with this weapon" in both["Benevolence"]
    assert "+1 to Level of all Trap Skills" in both["Rune Gear"]
    assert "(10-20)% increased Hazard Critical Hit Chance" in both["The Infinite Pursuit"]


def test_the_measured_applied_lines_stay_retired():
    both = {**coverage.tool_unique_gaps(), **coverage.preview_unique_gaps()}
    assert "(83-97)% more Spell Damage" not in both.get("Screamcatcher", ())
    assert "Grants Skill: Level (1-20) Maul" not in both.get("Dreadroar", ())
    assert "Cannot be Frozen" not in both.get("Shiversting", ())
    assert len(coverage.PROBED_PARSES) == 53 and len(coverage.MEASURED_NOT_APPLIED) == 3  # (ITEMS5 33 + ITEMS6 1 - 3 not applied + the 3 new grants, POE2T15240; + ITEMS9 17, POE2T24106; + ITEMS14 2, POE2T26001 / 26002)
