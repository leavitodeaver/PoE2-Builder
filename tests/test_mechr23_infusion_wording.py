"""MECHR23: the Infusion-collected damage line in its 1.0 wording ("in the past 8 seconds") and its 0.5 one ("last")."""
from builder.search import assumptions


def test_past_and_last_both_read():
    for word in ("past", "last"):
        m = assumptions.INFUSION_COLLECTED_DAMAGE.search(
            f"50% increased Fire Damage if you've collected a Fire Infusion in the {word} 8 seconds")
        assert m and m.group(1) == "50" and m.group(2) == "Fire" and m.group(3) == "Fire" and m.group(4) == "8"
    assert assumptions.INFUSION_COLLECTED_DAMAGE.search(
        "50% increased Fire Damage if you've collected a Fire Infusion in the next 8 seconds") is None


def test_frozen_count_duration_past():
    from builder.search import models
    for word in ("past", "last"):
        m = models.FROZEN_COUNT_DURATION.search(
            f"4% increased Skill Effect Duration per Enemy you've Frozen in the {word} 8 seconds, up to 40%")
        assert m and m.groups() == ("4", "8", "40")
