"""MECHR25 row 4: the 1.0 'You are Unaffected by Chill / Shock while Channelling' wording, which PoB doesn't parse
(POE2T31892), is added at the channelling share whatever PoB's Channelling condition."""
from builder.search import models


def test_old_form_under_pob_on_is_kept_whole():
    mods, notes = models.channelling_lines_model(["Unaffected by Chill while Channelling"], 0.6, True, "x")
    assert mods == [] and "kept at PoB's all fight" in notes[0]["basis"]


def test_you_are_form_counts_at_the_share_even_with_pob_on():
    mods, notes = models.channelling_lines_model(["You are Unaffected by Chill while Channelling"], 0.6, True, "x")
    assert [(m["name"], m["type"], round(m["value"], 6)) for m in mods] == [("SelfChillEffect", "MORE", -60.0)]
    assert "doesn't parse" in notes[0]["basis"]


def test_you_are_form_without_channelling_main():
    mods, _ = models.channelling_lines_model(["You are Unaffected by Shock while Channelling"], 0.25, False, "x")
    assert [(m["name"], round(m["value"], 6)) for m in mods] == [("SelfShockEffect", -25.0)]
