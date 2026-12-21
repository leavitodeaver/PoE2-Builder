"""MECHR57 row 1 (a POSSIBLE OVERCOUNT): a no-cooldown side skill counts toward the "different Non-Instant Attacks /
Spells per 8 s" lines only at the rate the play really presses it (models.COUNT_PRESSED). Pure: no PoB."""
import math

from builder.search import models, persist_press


def _skill(name, cooldown=None, attack=True, group=2):
    return models.Skill(name, group, not attack, attack, False, False, False, 0.6, cooldown, 1.0)


MAIN = _skill("Tear Through Reality", group=4)


def _attacks(skills, periods):
    mods, notes = models.different_skills_counts(skills, MAIN, set(), None, periods)
    got = next(m for m in mods if m.get("name") == "DifferentNonInstantAttacks8s")
    return models.number(got.get("value")) / models.UNIT, notes


def test_an_unpressed_no_cooldown_side_attack_no_longer_counts():
    skills = [MAIN, _skill("Cyclone"), _skill("Dreamer's Wrath", group=7)]
    periods = models.pressed_periods(skills, MAIN, {})
    assert periods == {"Cyclone": math.inf, "Dreamer's Wrath": math.inf}
    count, notes = _attacks(skills, periods)
    assert count == 1.0  # (the main alone)
    basis = notes[0]["basis"]
    assert "Cyclone not pressed" in basis and "Dreamer's Wrath not pressed" in basis


def test_dreamers_wrath_once_a_fight_doesnt_count_but_a_chosen_press_each_5_s_does():
    skills = [MAIN, _skill("Cyclone"), _skill("Dreamer's Wrath", group=7)]
    periods = models.pressed_periods(skills, MAIN, {"Dreamer's Wrath": (1 / 114.0, "persist_press"),
                                                     "Cyclone": (0.2, "chosen")})
    count, notes = _attacks(skills, periods)
    assert count == 2.0
    assert "Dreamer's Wrath once each 114.0 s" in notes[0]["basis"]


def test_the_old_reading_without_periods_or_with_the_switch_off(monkeypatch):
    skills = [MAIN, _skill("Cyclone")]
    assert _attacks(skills, None)[0] == 2.0  # (callers handing no periods: as before)
    monkeypatch.setattr(models, "COUNT_PRESSED", False)
    assert _attacks(skills, {})[0] == 2.0
    monkeypatch.setattr(models, "COUNT_PRESSED", True)
    assert _attacks(skills, {})[0] == 1.0


def test_cooldown_skills_keep_their_cycle_and_the_main_still_counts():
    skills = [MAIN, _skill("Blade Conduit", cooldown=4.0)]
    periods = models.pressed_periods(skills, MAIN, {})
    assert "Blade Conduit" not in periods and "Tear Through Reality" not in periods
    assert _attacks(skills, periods)[0] == 2.0


def test_the_reader_regex_matches_every_line_that_reads_the_counts():
    for text in ("12% increased Attack Damage for each different Non-Instant Spell you've used in the past 8 seconds",
                 "12% increased Spell Damage for each different Non-Instant Attack you've used in the past 8 seconds",
                 "6% increased Cast Speed for each different Spell you've Cast in the last eight seconds",
                 "5% increased Cast Speed for each different Non-Instant Spell you've Cast Recently"):
        assert models.DIFFERENT_READER.search(text), text


class _B:
    pass


def test_persist_press_keeps_the_last_pass_for_readers_before_the_models():
    b = _B()
    persist_press.record(b, "Dreamer's Wrath", 0.01, "x")
    persist_press.reset(b)
    assert persist_press.last_rates(b) == {"Dreamer's Wrath": 0.01}
    persist_press.record(b, "Dreamer's Wrath", 0.02, "y")
    assert persist_press.last_rates(b) == {"Dreamer's Wrath": 0.02}
