"""MECHR31 (FIXUP11): Refutation's own per-level parry_duration_ms_+ is added to ITS base only, before the Duration."""
from builder.search import mechr1
from builder.search.models import PARRIED_SECONDS


def test_refutation_own_seconds_on_its_base_only():
    got = ({"Parry": PARRIED_SECONDS * 1.5, "Refutation": PARRIED_SECONDS * 1.5}, "PoB")
    out, how = mechr1.with_parried_added(got, [], own={"Refutation": 1.9})
    assert abs(out["Parry"] - PARRIED_SECONDS * 1.5) < 1e-9
    assert abs(out["Refutation"] - (PARRIED_SECONDS + 1.9) * 1.5) < 1e-9
    assert "Refutation's own +1.9 s" in how


def test_refutation_own_seconds_stack_with_text_lines_and_fill_missing():
    texts = ["Parried lasts for an additional 1 seconds"]
    assert mechr1.parried_added_seconds(texts) == 1.0  # the sample line IS read (fails if it is ignored)
    out, how = mechr1.with_parried_added(({}, ""), texts, own={"Refutation": 0.4})
    assert abs(out["Refutation"] - (PARRIED_SECONDS + 1.0 + 0.4)) < 1e-9  # literal: 2 + 1 + 0.4 = 3.4 s
    assert abs(out["Parry"] - (PARRIED_SECONDS + 1.0)) < 1e-9
    assert "+1 s added" in how and "Refutation's own +0.4 s" in how


def test_level_one_zero_changes_nothing():
    got = ({"Refutation": 3.0}, "PoB")
    assert mechr1.with_parried_added(got, [], own={"Refutation": 0.0}) == ({"Refutation": 3.0}, "PoB")
