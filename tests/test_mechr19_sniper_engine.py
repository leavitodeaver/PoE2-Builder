"""MECHR19 on real PoB: 1.0 Sniper's "Arrows gain Critical Damage Bonus as they travel farther, up to N% increased Critical
Damage Bonus after 7 metres" (two tree lines PassiveTree joins) parses through the bridge's wrapper to PoB's own 0.x form
on CritMultiplier: INC N on Arrow hits with DistanceRamp {35,0},{70,1} (before: half-parsed and dropped, POE2T31425)."""
from __future__ import annotations

from tests.test_mechb49_engine import engine  # noqa: F401 (the module fixture)

SNIPER = "Arrows gain Critical Damage Bonus as they travel farther, up to 50% increased Critical Damage Bonus after 7 metres"
OLD = "Arrows gain Critical Hit Chance as they travel farther, up to 50% increased Critical Hit Chance after 7 metres"


def test_sniper_line_parses_to_a_crit_bonus_ramp(engine):  # noqa: F811
    res = engine.call("parseLines", lines=[SNIPER])["results"][0]
    assert res["supported"]
    (mod,) = res["parsed"]
    assert (mod["name"], mod["type"], mod["value"]) == ("CritMultiplier", "INC", 50)
    assert mod["tags"] == ["DistanceRamp"] and mod["keywordFlags"] != 0  # (KeywordFlag.Arrow)


def test_the_crit_chance_form_is_still_pobs(engine):  # noqa: F811
    (mod,) = engine.call("parseLines", lines=[OLD])["results"][0]["parsed"]
    assert mod["name"] == "CritChance"
