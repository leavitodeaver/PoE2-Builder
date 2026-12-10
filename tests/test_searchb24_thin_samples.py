"""(SEARCHB24) POE2_SEARCH_THIN_SAMPLES=0: samples with fewer than FULL_SUPPORT listings leave the rare price fit. Pure."""
from __future__ import annotations

import json

from builder.data import rare_prices

SAMPLES = [{"category": "ring", "tiers": [1, 1, 1, 1, 1], "price": 7752.0, "listed": 2},
           {"category": "ring", "tiers": [1, 2, 3], "price": 0.1, "listed": 1103},
           {"category": "ring", "tiers": [1, 1], "price": 0.0014, "listed": 1623}]


def test_min_listed_drops_the_thin_sample_from_the_fit():
    kept = rare_prices.fit(SAMPLES, "L", 1.0)
    dropped = rare_prices.fit(SAMPLES, "L", 1.0, min_listed=rare_prices.FULL_SUPPORT)
    assert kept.samples["ring"] == 3 and dropped.samples["ring"] == 2
    assert dropped.params["stack"]["t1"] < kept.params["stack"]["t1"]


def test_load_refits_from_the_file_only_with_the_switch_at_0(tmp_path, monkeypatch):
    monkeypatch.setattr(rare_prices, "DATA_ROOT", tmp_path)
    model = rare_prices.fit(SAMPLES, "L", 1.0)
    model.save({"samples_detail": SAMPLES})
    monkeypatch.delenv(rare_prices.SWITCH_THIN_SAMPLES, raising=False)
    assert rare_prices.RarePriceModel.load("L").samples["ring"] == 3  # (default: the file's model as it is)
    monkeypatch.setenv(rare_prices.SWITCH_THIN_SAMPLES, "0")
    assert rare_prices.RarePriceModel.load("L").samples["ring"] == 2
    assert json.loads((tmp_path / "prices" / "L" / rare_prices.MODEL_FILE).read_text())["samples"]["ring"] == 3  # (file untouched)
