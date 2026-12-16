"""(R10 REL6; AUDIT97 A67-337, the manager 16 Dec 06:22) The rare price model after the 1.0 re-fit: rares beyond its
trade samples are labelled extrapolations (and the league line says which), samples priced at the 1-Exalted floor fit
as upper bounds (censored), and the calibrate job prices 3-4 x tier-1 packages after both GENERIC sets."""
import json
import math

import pytest

from builder.data import GameData, prices, rare_prices
from builder.report import calibrate


SLOTS = {"helmet": "Helmet", "belt": "Belt", "ring": "Ring 1", "boots": "Boots", "weapon": "Weapon 1",
         "gloves": "Gloves", "amulet": "Amulet"}


def _sample(category, tiers, price, listed=50, censored=False):
    assert rare_prices.category(SLOTS[category]) == category
    return {"category": category, "slot": SLOTS[category], "tiers": tiers, "price": price, "listed": listed,
            "censored": censored}


SAMPLES = [_sample("helmet", [2, 2, 2], 0.05), _sample("belt", [1, 1, 2], 3.0), _sample("ring", [1, 2, 3], 0.9),
           _sample("boots", [2, 2, 2, 2], 1.0), _sample("weapon", [1, 1, 1], 40.0, listed=1)]


def test_a_rare_beyond_the_samples_is_labelled_an_extrapolation():
    model = rare_prices.fit(SAMPLES, "L")
    # (the [1, 1, 1] bow is on ONE listing: it covers nothing; the well-listed ones have two tier-1, four tier-1/2 lines)
    assert model.covered == {"t1": 2, "top": 4}
    assert "extrapolated: 3 tier-1 lines" in model.confidence("Belt", 1.0, tiers=[1, 1, 1])
    assert "extrapolated: 5 tier-1/2 lines" in model.confidence("Belt", 1.0, tiers=[1, 2, 2, 2, 2])
    assert "extrapolated" not in model.confidence("Belt", 1.0, tiers=[1, 1, 2])
    assert "extrapolated" not in model.confidence("Belt", 1.0)  # (no tiers known: the slot's label as before)
    assert rare_prices.RarePriceModel().confidence("Belt", 1.0, tiers=[1, 1, 1]) == "estimate (uncalibrated)"


def test_a_model_saved_before_coverage_reads_it_from_its_samples():
    model = rare_prices.fit(SAMPLES, "L")
    old = {k: v for k, v in model.payload().items() if k != "covered"}
    assert rare_prices.RarePriceModel.from_payload({**old, "samples_detail": SAMPLES}).covered == {"t1": 2, "top": 4}
    # (none stored: nothing is covered, so every tier-1 line is labelled; never silently "covered")
    assert rare_prices.RarePriceModel.from_payload(old).covered == {"t1": 0, "top": 0}


def test_the_league_line_names_what_the_samples_cover(tmp_path):
    (tmp_path / "leagues.json").write_text(json.dumps({"fetched_at": 0, "etag": None, "url": "",
                                                       "payload": [{"id": "Conquerors of Wraeclast"}]}), encoding="utf-8")
    (tmp_path / "Conquerors of Wraeclast").mkdir()
    model = rare_prices.fit(SAMPLES, "Conquerors of Wraeclast")
    (tmp_path / "Conquerors of Wraeclast" / prices.RARE_MODEL_FILE).write_text(json.dumps(model.payload()),
                                                                               encoding="utf-8")
    warnings = prices.PriceFeed(tmp_path).league_warnings("Conquerors of Wraeclast", priced=True)
    assert not any("interim" in w for w in warnings)
    assert any("at most 2 tier-1 lines (4 tier-1/2 lines)" in w and "extrapolation" in w for w in warnings)


def _flat(params):
    return [params[kind][key] for kind in sorted(params) for key in sorted(params[kind])]


def _predict(model, sample):
    return model.price(sample["slot"], sample["tiers"], craft=False)


def test_a_censored_sample_only_pulls_a_price_above_it_down():
    # far above every prediction: an upper bound that binds nothing, so the fit is as if it weren't there
    loose = _sample("gloves", [3, 3], 100.0, censored=True)
    assert _flat(rare_prices.fit(SAMPLES + [loose], "L").params) == pytest.approx(_flat(rare_prices.fit(SAMPLES, "L").params))
    # far below the prediction: it binds, and pulls the price down like a plain sample would
    tight = _sample("gloves", [3, 3], 0.0001, censored=True)
    without = _predict(rare_prices.fit(SAMPLES, "L"), tight)
    bound = _predict(rare_prices.fit(SAMPLES + [tight], "L"), tight)
    assert bound < without
    # and a censored sample the fit is under is no error: zero residual at full weight (weights: 4 x 1 + the bow's 0.2)
    weight = sum(min(1.0, s["listed"] / rare_prices.FULL_SUPPORT) for s in SAMPLES)
    assert rare_prices.fit(SAMPLES + [loose], "L").spread == pytest.approx(
        rare_prices.fit(SAMPLES, "L").spread * math.sqrt(weight / (weight + 1)))


def test_the_censored_fit_is_the_plain_fit_of_the_samples_it_keeps():
    floor = 0.0087
    samples = SAMPLES + [_sample("gloves", [3, 3], floor, censored=True), _sample("amulet", [2, 2], floor, censored=True),
                         _sample("helmet", [1, 2], floor, censored=True), _sample("belt", [3, 3], floor, censored=True)]
    model = rare_prices.fit(samples, "L")
    # (the fixed point: a censored sample predicted above its bound is fitted as a plain one, the others drop out)
    kept = [{**s, "censored": False} for s in samples if not s["censored"] or _predict(model, s) > s["price"] * 1.000001]
    assert len(kept) < len(samples) or all(_predict(model, s) > s["price"] for s in samples if s["censored"])
    assert _flat(rare_prices.fit(kept, "L").params) == pytest.approx(_flat(model.params), abs=1e-6)
    assert model.covered == {"t1": 2, "top": 4}


def test_calibration_marks_floor_prices_censored():
    rates = {"divine": 1.0, "exalted": 0.008679}
    assert calibrate.censored(0.008679, rates) and calibrate.censored(0.005, rates)
    assert not calibrate.censored(0.0174, rates) and not calibrate.censored(None, rates)
    assert not calibrate.censored(0.001, {"divine": 1.0})  # (no Exalted rate: never censored)


@pytest.fixture(scope="module")
def data() -> GameData:
    return GameData()


def test_the_job_prices_top_tier_packages_after_both_generic_sets(data):
    stats = {f"explicit.stat_{h}": {"text": "#", "type": "explicit"}
             for m in data.mods["Item"] + data.mods["Jewel"] for h in m.get("tradeHashes") or {}}
    packages = calibrate.generic_packages(data, stats)
    # (last: a short run still covers every slot's GENERIC packages first; the jewel's resolves 2 groups, and choose()
    # drops it there as a copy of a GENERIC jewel package)
    tops = packages[-len(calibrate.GENERIC_TOP) + 1:]
    assert all(all(a["tier"] == 1 for a in p["affixes"]) for p in tops)
    assert sum(1 for p in tops if len(p["affixes"]) >= 3) >= 8
    assert len({p["slot"] for p in tops}) == len(tops)
    assert any(len(p["affixes"]) == 4 for p in tops)  # (boots / rings: four tier-1 lines)
    assert len(packages) - len(calibrate.GENERIC_TOP) <= 2 * len(calibrate.GENERIC)  # (GENERIC's two sets before)
    assert len(packages) <= calibrate.MAX_SEARCHES
