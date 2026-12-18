"""MECHR21: Coagulation's "Increases and reductions to Magnitude of Bleeding also apply to Blood Ground damage over time"
scales Blade Plunge's Blood Ground DoT by the build's increased Bleed Magnitude; PoB's own (unscaled) count is what is
taken off. Pure: no PoB."""
from builder.search import mechr1

LINE = "Increases and reductions to Magnitude of Bleeding also apply to Blood Ground damage over time"
SETS = [{"label": mechr1.PLUNGE_BLOOD_SET, "TotalDot": 100.0}]


def test_scale_from_the_build_increase():
    assert mechr1.coagulation_scale([], 50) == (1.0, "")
    f, how = mechr1.coagulation_scale([LINE], 50)
    assert f == 1.5 and "Coagulation" in how
    assert mechr1.coagulation_scale([LINE], -30)[0] == 0.7  # (reductions apply too)
    assert mechr1.coagulation_scale([LINE], -150)[0] == 0.0


def test_plunge_ground_scaled_and_pob_count_kept_raw():
    base, pair0, _ = mechr1.plunge_blood_ground(SETS, 2.0, 1.0)
    more, pair, notes = mechr1.plunge_blood_ground(SETS, 2.0, 1.0, scale=(1.5, "Coagulation: x1.50"))
    assert pair[0] == 150.0 and abs(more - 1.5 * base) < 1e-9 and "Coagulation" in notes[0]["basis"]
    # (PoB scores the set itself: it counted the raw 100, so only the rest is added)
    scored, pair2, _ = mechr1.plunge_blood_ground(SETS, 2.0, 1.0, scored=mechr1.PLUNGE_BLOOD_SET, scale=(1.5, "x"))
    assert pair2[2] == 100.0 and abs(scored - (150.0 * pair2[1] - 100.0)) < 1e-9
