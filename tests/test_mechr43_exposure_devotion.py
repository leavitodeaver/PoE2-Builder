"""MECHR43 (OVERCOUNT, the double-reader sweep): "N% chance to inflict <Element> Exposure on Hit if you have at least 150
Devotion" is PoB's own line (ExposureChance under StatThreshold Devotion 150). Our flag-giver handed PoB the CanApply flag
whatever the Devotion, and the uptime read it at any Devotion: real PoB POE2T34664, Spark with the Lightning form and no
Devotion, PoB alone +0.0%, the models +27.3%. Now the flag is PoB's and the uptime needs the Devotion."""

from builder.search import conditions

LINE = "10% chance to inflict Lightning Exposure on Hit if you have at least 150 Devotion"
PLAIN = "10% chance to inflict Lightning Exposure on Hit"


def _stats(devotion: float) -> dict:
    return {"Devotion": devotion, "Speed": 4.0, "HitChance": 100.0, "_main_types": {"Spell"}}


def test_no_flag_for_a_devotion_line():
    assert conditions.exposure_source_flags([LINE], {"Spell"}) == []
    flags = conditions.exposure_source_flags([PLAIN], {"Spell"})
    assert [f["name"] for f in flags] == ["Condition:CanApplyLightningExposure"]


def test_the_uptime_needs_the_devotion():
    up, how = conditions._exposure_source(LINE, "Lightning", _stats(0.0))
    assert up == 0.0 and "needs 150 Devotion" in how
    held, _ = conditions._exposure_source(LINE, "Lightning", _stats(150.0))
    plain, _ = conditions._exposure_source(PLAIN, "Lightning", _stats(0.0))
    assert held > 0 and abs(held - plain) < 1e-9
