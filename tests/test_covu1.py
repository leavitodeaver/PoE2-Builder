"""COVU1 (the affix / unique coverage lane, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
import pytest

from builder.ledger import model_entry
from builder.search import models


def test_guided_tempest_and_freezing_shrines_are_added_sources():
    """The Tempest bolts (GSShrineLightningPlayer: effectiveness 10, ~2 bolts/s in a ~4 m zone) and the Freezing shards
    (MPSShrineColdPlayer: 0.6, one shard per 2.5 s) as fixed added sources at the boss's resistance."""
    tempest = ["Grants effect of Guided Tempest Shrine"]
    mods, notes = models.guided_tempest_freezing_model(tempest, 90, {"Lightning": 30.0}, (1.0, "x"))
    hit = models.shrine_hit(models.TEMPEST_EFFECTIVENESS, 90)
    # half a meteor's effectiveness (10 vs 20) at the same level
    assert hit == pytest.approx(models.meteor_hit(90) / 2)
    rate = 2.0 * (1.0 + 1.0) ** 2 / 4.0 ** 2  # 0.5 hits a second
    assert models.added_total(mods) == pytest.approx(hit * 0.7 * rate, abs=0.01)
    assert len(notes) == 1 and notes[0]["confidence"] == "LOW" and "R40-21" in notes[0]["basis"]
    # a wider zone hits less; a huge boss is capped at every bolt
    assert models.tempest_hits_per_second(1.0, 6.0) < models.tempest_hits_per_second(1.0, 3.0)
    assert models.tempest_hits_per_second(10.0) == pytest.approx(models.TEMPEST_BOLTS)

    freezing = ["Grants effect of Guided Freezing Shrine"]
    mods, notes = models.guided_tempest_freezing_model(freezing, 90, None)
    shard = models.shrine_hit(models.FREEZING_EFFECTIVENESS, 90)
    assert models.added_total(mods) == pytest.approx(shard / 2.5, abs=0.01)
    assert "not read: 0 taken" in notes[0]["basis"] and "Freeze buildup" in notes[0]["basis"]

    # the Meteoric one stays guided_meteor_model's; no shrine line, nothing
    assert models.guided_tempest_freezing_model(["Grants effect of Guided Meteoric Shrine"], 90, None) == ([], [])
    assert models.guided_tempest_freezing_model(["+20 to Intelligence"], 90, None) == ([], [])


def test_guided_shrine_lines_have_the_covu1_model_entry():
    for line in ("Grants effect of Guided Freezing Shrine", "Grants effect of Guided Tempest Shrine"):
        assert model_entry(line).id == "model-covu1-guided-tempest-freezing-shrines"
    assert model_entry("Grants effect of Guided Meteoric Shrine").id != "model-covu1-guided-tempest-freezing-shrines"
