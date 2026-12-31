"""(FIX3, U278) Zalatl's Ire: "Can Consume Electrocution from targets as though it was Freeze"."""
import pytest

from builder.search import bosses, conditions, models

LINE = "Can Consume Electrocution from targets as though it was Freeze"
STATS = {"_boss": bosses.DEFAULT, "Speed": 2.0, "HitChance": 100.0, "ElectrocuteBuildupAvg": 4.0, "ElectrocuteDuration": 5.0}


def electrocuted(texts, **consumes):
    stats = {**STATS, **consumes}
    conditions.electrocution_as_freeze(texts, stats)
    return models.immobilised_share(stats, "Electrocute")[0]


def test_what_consumes_a_freeze_ends_the_electrocution_too():
    whole = electrocuted([LINE])
    assert whole > 0
    assert electrocuted([LINE], _consumes={"Freeze": "a support of it"}) < whole  # (three of the main skill's Hits, 1.5 s of its 5)
    assert electrocuted([LINE], _side_consumes={"Freeze": (1.0, "Snap 1/s", "MEDIUM")}) < whole
    assert electrocuted([LINE], _consumes={"Shock": "Discharge"}) == pytest.approx(whole)  # (consumes no Freeze)


def test_only_with_the_line_and_frostfire_takes_it_at_once(monkeypatch):
    freeze = {"_consumes": {"Freeze": "a support of it"}}
    assert electrocuted([], **freeze) == pytest.approx(electrocuted([LINE]))
    at_once = electrocuted([LINE], **freeze, _consumes_whole={"Freeze"})
    assert 0 < at_once < electrocuted([LINE], **freeze)
    monkeypatch.setattr(conditions, "CONSUME_ELECTROCUTION", False)
    assert electrocuted([LINE], **freeze) == pytest.approx(electrocuted([LINE]))


def test_an_electrocution_already_consumed_keeps_its_own_consumer():
    stats = {"_side_consumes": {"Freeze": (1.0, "a", "LOW"), "Electrocute": (3.0, "b", "LOW")}}
    conditions.electrocution_as_freeze([LINE], stats)
    assert stats["_side_consumes"]["Electrocute"][0] == 3.0
