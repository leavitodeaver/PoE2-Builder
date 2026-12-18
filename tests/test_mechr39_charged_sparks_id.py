"""MECHR39 (the 1.0 rename sweep): PoB's 1.0 overlay names Charged / Polar Sparks' triggered skill plain "Spark"
(TriggeredEmpoweredSparkPlayer / ...Two); the model finds it by its granted-effect id, never the main Spark."""
from pathlib import Path

from builder.search import models

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"


def test_found_by_id_under_the_1_0_name_and_not_the_main_spark():
    skills = [{"name": "Spark", "id": "SparkPlayer"}, {"name": "Spark", "id": "TriggeredEmpoweredSparkPlayer"}]
    assert models.empowered_spark_slot(skills) == 2
    two = [{"name": "Arc", "id": "ArcPlayer"}, {"name": "Spark", "id": "TriggeredEmpoweredSparkPlayerTwo"}]
    assert models.empowered_spark_slot(two) == 2


def test_05_names_still_found_and_none_without_it():
    assert models.empowered_spark_slot([{"name": "Arc"}, {"name": "Empowered Sparks"}]) == 2
    assert models.empowered_spark_slot([{"name": "Spark", "id": "SparkPlayer"}]) == 0


def test_the_overlay_still_names_them_spark():
    current = (OVERLAY / "current.txt").read_text(encoding="utf-8").strip()
    skills = OVERLAY / current / "Data" / "Skills"
    if not skills.is_dir():
        import pytest
        pytest.skip("no 1.0 overlay here")
    text = "".join(p.read_text(encoding="utf-8", errors="replace") for p in skills.glob("*.lua"))
    for sid in models.EMPOWERED_SPARKS_IDS:
        at = text.index(f'skills["{sid}"]')
        assert 'name = "Spark"' in text[at:at + 120]
