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


GLOBAL = {"t1": 2, "top": 4, "lines": 4}


def test_a_rare_beyond_the_samples_of_its_kind_is_labelled_an_extrapolation():
    """(A67-337; A67-361: per model category, and total lines)"""
    model = rare_prices.fit(SAMPLES, "L")
    # (the [1, 1, 1] bow is on ONE listing: it covers nothing, so a weapon has no coverage at all)
    assert {k: v for k, v in model.covered.items() if k != "by_category"} == GLOBAL
    assert model.covered["by_category"]["belt"] == {"t1": 2, "top": 3, "lines": 3}
    assert "weapon" not in model.covered["by_category"]
    assert "extrapolated: 3 tier-1 lines; the belt trade samples" in model.confidence("Belt", 1.0, tiers=[1, 1, 1])
    assert "extrapolated: 4 tier-1/2 lines" in model.confidence("Belt", 1.0, tiers=[1, 2, 2, 2])
    assert "extrapolated: 4 lines in all" in model.confidence("Belt", 1.0, tiers=[1, 3, 3, 3])
    assert "extrapolated" not in model.confidence("Belt", 1.0, tiers=[1, 1, 2])
    # (the boots' four tier-2 lines cover boots, not rings: a ring with two tier-1/2 lines more than its own samples)
    assert "extrapolated" not in model.confidence("Boots", 1.0, tiers=[2, 2, 2, 2])
    assert "extrapolated: 3 tier-1/2 lines; the ring" in model.confidence("Ring 2", 1.0, tiers=[2, 2, 2])
    assert "extrapolated: 1 tier-1 lines; the weapon" in model.confidence("Weapon 1", 1.0, tiers=[1, 3])
    assert "extrapolated" not in model.confidence("Belt", 1.0)  # (no tiers known: the slot's label as before)
    assert "5 tier-1/2 lines; the trade samples" in model.extrapolated([1, 2, 2, 2, 2])  # (no slot: all)
    assert rare_prices.RarePriceModel().confidence("Belt", 1.0, tiers=[1, 1, 1]) == "estimate (uncalibrated)"


def test_a_model_saved_before_coverage_reads_it_from_its_samples():
    model = rare_prices.fit(SAMPLES, "L")
    old = {k: v for k, v in model.payload().items() if k != "covered"}
    assert rare_prices.RarePriceModel.from_payload({**old, "samples_detail": SAMPLES}).covered == model.covered
    # (06:42's file: coverage without the per-kind part is read again from its samples)
    flat = {**old, "covered": {"t1": 2, "top": 4}, "samples_detail": SAMPLES}
    assert rare_prices.RarePriceModel.from_payload(flat).covered == model.covered
    # (none stored: nothing is covered, so every line is labelled; never silently "covered")
    assert rare_prices.RarePriceModel.from_payload(old).covered == {"t1": 0, "top": 0, "lines": 0, "by_category": {}}


def test_the_league_line_names_what_the_samples_cover(tmp_path):
    (tmp_path / "leagues.json").write_text(json.dumps({"fetched_at": 0, "etag": None, "url": "",
                                                       "payload": [{"id": "Conquerors of Wraeclast"}]}), encoding="utf-8")
    (tmp_path / "Conquerors of Wraeclast").mkdir()
    model = rare_prices.fit(SAMPLES, "Conquerors of Wraeclast")
    (tmp_path / "Conquerors of Wraeclast" / prices.RARE_MODEL_FILE).write_text(json.dumps(model.payload()),
                                                                               encoding="utf-8")
    warnings = prices.PriceFeed(tmp_path).league_warnings("Conquerors of Wraeclast", priced=True)
    assert not any("interim" in w for w in warnings)
    assert any("at most 2 tier-1 lines (4 tier-1/2 lines, 4 lines in all), fewer for some item kinds" in w for w in warnings)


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
    assert {k: v for k, v in model.covered.items() if k != "by_category"} == GLOBAL


# (PRICE1; the manager 27 Dec 01:10) Two cheap tier-3 packages and none with a tier-4 line: the free fit puts tier 3 far
# below 1 and leaves tier 4 at the prior's 1.05, so a rare got cheaper by a better roll
UPSIDE_DOWN = SAMPLES + [_sample("gloves", [3, 3, 3], 0.003, listed=9000), _sample("amulet", [2, 3, 3], 0.003, listed=9000),
                         _sample("ring", [3, 3], 0.003, listed=9000)]


def test_a_better_tier_never_costs_less():
    model = rare_prices.fit(UPSIDE_DOWN, "L")
    tier = model.params["tier"]
    assert rare_prices.tiers_in_order(tier)
    assert tier["3"] == pytest.approx(tier["4"]) and tier["2"] > tier["3"]  # (only what broke the order is tied)
    assert _predict(model, {"slot": "Ring 1", "tiers": [2, 2, 3, 3]}) >= _predict(model, {"slot": "Ring 1", "tiers": [2, 2, 4, 4]})
    # the best fit of all that keep the order: a small step from it, still in order, fits no better
    def loss(tier3, tier4):
        total = 0.0
        for s in UPSIDE_DOWN:
            p = {**model.params, "tier": {**tier, "3": tier3, "4": tier4}}
            y = (p["base"][s["category"]] + sum(p["tier"][str(t)] for t in s["tiers"])
                 + p["stack"]["t1"] * rare_prices.stacked(s["tiers"]))
            total += min(1.0, s["listed"] / rare_prices.FULL_SUPPORT) * (y - math.log(s["price"])) ** 2
        prior = rare_prices.prior()["tier"]
        return total + sum(rare_prices.PRIOR_WEIGHT_TIER * (v - prior[k]) ** 2 for k, v in (("3", tier3), ("4", tier4)))
    here = loss(tier["3"], tier["4"])
    for up, down in ((0.05, 0.0), (0.05, 0.05), (0.0, -0.05), (-0.05, -0.05)):
        assert loss(tier["3"] + up, tier["4"] + down) > here


def test_a_fit_already_in_order_is_left_alone():
    params = rare_prices.fit(SAMPLES, "L").params  # (the numbers the fit gave before it knew the order)
    assert rare_prices.tiers_in_order(params["tier"])
    assert [params["tier"][str(n)] for n in (1, 2, 3, 4)] == pytest.approx([1.966449107, 0.746424905, 0.368251039, 0.048790164], abs=1e-8)
    assert params["stack"]["t1"] == pytest.approx(0.100840796, abs=1e-8)


def test_a_saved_model_with_the_tiers_upside_down_is_fitted_again(tmp_path):
    model = rare_prices.fit(UPSIDE_DOWN, "L", now=1000.0)
    wrong = {**model.payload(), "params": {**model.params, "tier": {**model.params["tier"], "4": 0.05}}}
    (tmp_path / "L").mkdir()
    path = tmp_path / "L" / rare_prices.MODEL_FILE
    path.write_text(json.dumps({**wrong, "samples_detail": UPSIDE_DOWN}), encoding="utf-8")
    read = rare_prices.RarePriceModel.load("L", tmp_path)
    assert rare_prices.tiers_in_order(read.params["tier"]) and read.fitted_at == 1000.0
    assert _flat(read.params) == pytest.approx(_flat(model.params))
    # (without its samples there is nothing to fit: as saved)
    path.write_text(json.dumps(wrong), encoding="utf-8")
    assert rare_prices.RarePriceModel.load("L", tmp_path).params["tier"]["4"] == 0.05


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


def test_an_extrapolated_rare_is_labelled_on_its_card():
    """(AUDIT98 A67-360) A budget build may buy a rare whose real price is far higher: its card says so. The Budget
    verdict is ITEMS22's budget_verdict.settle (items-17), which reads the same label: this writes no note of its own."""
    from builder.report.rare_flags import flag_extrapolated
    label = "estimate (extrapolated: 5 tier-1 lines; the ring trade samples have at most 2, ...)"
    result = {"gear": {"Ring 1": {"name": "Rare Ring", "confidence": "calibrated 2026-12-16 (3 trade samples)"},
                       "Belt": {"name": "Rare Belt", "confidence": "calibrated 2026-12-16 (3 trade samples)"}},
              "checks": [{"label": "Budget", "note": "poe.ninja prices", "ok": True}],
              "shopping": {"items": [{"slot": "Ring 1", "kind": "rare", "name": "Rare Ring", "confidence": label},
                                     {"slot": "Belt", "kind": "rare", "name": "Rare Belt",
                                      "confidence": "calibrated 2026-12-16 (3 trade samples)"}]}}
    assert flag_extrapolated(result) == ["Rare Ring"]
    assert result["gear"]["Ring 1"]["confidence"] == label
    assert result["gear"]["Belt"]["confidence"].startswith("calibrated")
    assert result["checks"][0] == {"label": "Budget", "note": "poe.ninja prices", "ok": True}  # (settle's job)
    clean = {"gear": {}, "checks": [{"label": "Budget", "note": "poe.ninja prices"}], "shopping": {"items": []}}
    assert flag_extrapolated(clean) == [] and clean["checks"][0]["note"] == "poe.ninja prices"
