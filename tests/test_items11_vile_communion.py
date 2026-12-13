"""ITEMS11: Vile Communion's drink-or-feed choice for the Mana Flask (flasks.COMMUNION_FEED, assumptions.vile_communion,
inner.choose_communion_feed)."""
from dataclasses import replace
from types import SimpleNamespace

from builder import ledger
from builder.search import flasks

SET = "When you cast a Spell, set a Mana Flask with greater than 50% of maximum Charges remaining to 50%"
MORE = "That Spell deals 2% more Chaos Damage over Time per Flask Charge removed this way"


def test_the_lines_read():
    assert flasks.VILE_SET.match(SET).groups() == ("50", "50")
    assert flasks.VILE_MORE.match(MORE).group(1) == "2"


def test_feeding_takes_the_mana_flask_from_drinking_only():
    gain = replace(flasks.Charges(), mana_flask=2.0, communion_feed=True)
    assert flasks.thrown(gain, "Mana") and not flasks.thrown(gain, "Life")
    assert not flasks.thrown(flasks.Charges(), "Mana")
    info = {"kind": "Flask", "chargesUsed": 10, "chargesMax": 60}
    uses, how = flasks.uses_per_second(info, gain, "", "Mana")
    assert uses == 0.0 and "Vile Communion" in how


def test_the_choice_counts_only_while_offered():
    fed = SimpleNamespace(objective=SimpleNamespace(communion_feed=True), communion_offered=True)
    assert flasks.communion_fed(fed)
    assert not flasks.communion_fed(SimpleNamespace(objective=SimpleNamespace(communion_feed=True), communion_offered=False))
    assert not flasks.communion_fed(SimpleNamespace(objective=SimpleNamespace(), communion_offered=True))


def test_the_lines_are_ledger_models():
    for text in (SET, MORE):
        entry = ledger.model_entry(text)
        assert entry is not None and entry.raw["model"] == "vile_communion", text


def test_hinekoras_cooldown_chance_becomes_its_average_cooldown():
    # (ITEMS11: 33% not expended -> cooldown x 0.67 on average -> 49% more Cooldown Recovery Rate, PoB's whole numbers)
    from builder.ledger import item_lines, translate

    entry, lines = translate("Skills have 33% chance to not expend their Cooldowns when used")
    assert entry.id == "items-chance-to-not-expend-cooldowns"
    assert item_lines(lines) == ["49% more Cooldown Recovery Rate"]


def test_hinekoras_faster_recoup_is_a_row_only():
    from builder.search import assumptions

    rows = assumptions.recoup_speed_rows(["33% chance for Recouped Life or Mana to have 1000% increased Recoup Speed"])
    assert len(rows) == 1 and "0.73 s instead of 8 s" in rows[0]["value"] and "not scored" in rows[0]["label"]
    assert assumptions.recoup_speed_rows(["20% of Damage taken Recouped as Life"]) == []
