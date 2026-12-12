"""ITEMS8: Torchoak Step's totem Ignite and Fire Thorns (models.torchoak_model; BUILDTEST9 bt43 F19: 0 before)."""
import json
from pathlib import Path

import pytest

from builder import ledger
from builder.search import models

IGNITE = ("Your Totems Ignite Enemies within a radius of 2 metres as though dealing Base Fire Damage equal to 180% of "
          "their maximum Life")
THORNS = "Totems gain Fire Thorns damage equal to 90% of their maximum Life"


def totem(**kw):
    return {"name": "Shockwave Totem", "life": 7000.0, "up": 2.0, "near": 1.0, "near_how": "", "hits": None,
            "hits_how": "", **kw}


def test_lines_read():
    assert models.torchoak_lines([IGNITE, THORNS, "nothing"]) == ((2.0, 1.8), 0.9)
    assert models.torchoak_lines(["nothing"]) == (None, 0.0)


def test_no_line_no_note():
    assert models.torchoak_model(["nothing"], [totem()], 0, 0) == (0.0, 0.0, [])


def test_ignite_over_the_strongest():
    # 20% x 180% x 7,000 = 2,520 a second at 0% Fire resistance; 25% resistance x0.75
    ig, th, notes = models.torchoak_model([IGNITE], [totem()], 0, 0)
    assert ig == pytest.approx(2520.0) and th == 0
    ig, _, _ = models.torchoak_model([IGNITE], [totem()], 25, 0)
    assert ig == pytest.approx(1890.0)
    ig, _, _ = models.torchoak_model([IGNITE], [totem()], 0, 1000)  # only the strongest Ignite counts
    assert ig == pytest.approx(1520.0)
    ig, _, _ = models.torchoak_model([IGNITE], [totem()], 0, 5000)
    assert ig == 0


def test_ignite_scaled_by_standing_and_gate():
    ig, _, _ = models.torchoak_model([IGNITE], [totem(up=0.5, near=0.8)], 0, 0)
    assert ig == pytest.approx(2520.0 * 0.5 * 0.8)
    seen = []

    def gate(every):
        seen.append(every)
        return 0.25, "test gate"
    ig, _, notes = models.torchoak_model([IGNITE], [totem()], 0, 0, gate)
    assert ig == pytest.approx(2520.0 * 0.25)
    assert seen == [[(1.8 * 7000.0, 2.0)]]  # each totem up applies its own Flammability
    assert "test gate" in notes[0]["basis"]


def test_no_totem_life():
    ig, th, notes = models.torchoak_model([IGNITE, THORNS], [totem(life=0)], 0, 0)
    assert ig == th == 0 and len(notes) == 2


def test_thorns_from_the_boss_hits_on_totems():
    # 0.2 landed uses on one totem a second x 2 up x 25% melee x 90% of 7,000 Fire
    _, th, notes = models.torchoak_model([THORNS], [totem(hits=0.2)], 0, 0, None, (0.25, "test"))
    assert th == pytest.approx(0.2 * 2 * 0.25 * 6300.0)
    _, th, _ = models.torchoak_model([THORNS], [totem(hits=None)], 0, 0, None, (0.25, "test"))
    assert th == 0  # no hit data: 0, never a flat rate
    _, th, _ = models.torchoak_model([THORNS], [totem(hits=0.2)], 0, 0, None, (0.0, "not read"))
    assert th == 0


def test_tool_unique_rolls_the_game_range():
    data = json.loads((Path(__file__).resolve().parents[1] / "builder" / "data" / "tool_uniques.json")
                      .read_text(encoding="utf-8"))
    raw = json.dumps(data)
    assert "equal to (160-200)% of their maximum Life" in raw  # Mods UniqueTotemsInfernoAura1 (160-200), poe2db
    assert "equal to 171% of their maximum Life" not in raw


@pytest.mark.parametrize("line", [IGNITE, THORNS,
                                  IGNITE.replace("180%", "(160-200)%"), THORNS.replace("90%", "(80-100)%")])
def test_ledger_feeds_the_model(line):
    entry = ledger.model_entry(line)
    assert entry is not None and entry.raw["model"] == "torchoak_model"
