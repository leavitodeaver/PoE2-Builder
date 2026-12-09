"""SEARCHB24 (found by gate POE2T17001, 9 Dec): Charges.from_bridge passed main_skill and the three Reverie fields by
POSITION after MECHC101 (8bbbff56b) put self_curses / self_curses_how before them, so self_curses got the main skill's
name (a str: trigger_rate's `gain.self_curses > 0` raised TypeError on a "Used when you become Cursed" charm and a search
task died), main_skill got a bool, and Reverie's Life-flask lines were read into the wrong fields. Pure."""
from builder.search.flasks import Charges


def test_from_bridge_puts_each_bridge_field_in_its_own_slot():
    gain = Charges.from_bridge({"mainSkill": "Resonating Shield", "lifeFlaskUnusable": True, "lifeFlaskConstant": True,
                                "lifeFlaskLess": 25.0})
    assert gain.main_skill == "Resonating Shield"
    assert gain.self_curses == 0.0 and gain.self_curses_how == ""
    assert gain.life_flask_unusable is True and gain.life_flask_constant is True and gain.life_flask_less == 25.0


def test_a_cursed_trigger_charm_reads_without_error_when_nothing_curses_you():
    from builder.search.flasks import trigger_rate

    trigger_rate("Used when you become Cursed", Charges.from_bridge({"mainSkill": "Resonating Shield"}))
