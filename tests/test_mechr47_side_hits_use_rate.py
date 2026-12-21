"""MECHR47, REFBUILD1 row (a) (an OVERCOUNT): assumptions._skill_hits read a side group outside Full DPS with no press
share at PoB's own rate, as if used nonstop (Fan the Flames on THE USER's side Cyclone: 2.47 hits a second, while Glory
read the same Cyclone at 0.60, once per its duration). Now such a group is read at conditions.skill_use_rate's rate.
Pure: stand-in builds."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, models


class Fake(SimpleNamespace):
    def call(self, method, **kw):
        if method == "useRates":
            return {"rates": [r for i in kw.get("indices") or [] for r in self.rates.get(i, [])]}
        if method == "groups":
            return {"groups": self.group_list, "mainSocketGroup": 1}
        return {}

    def groups(self):
        return self.group_list


CYCLONE = {"name": "Cyclone", "speed": 2.47, "HitChance": 100.0, "duration": 1.58}


def _build(side: dict, row: dict, choices: dict | None = None):
    groups = [{"index": 1, "skills": [{"name": "Archon"}], "fullDPS": True}, {"index": 2, **side}]
    obj = SimpleNamespace(busy=lambda: 0.0, press_scales={})
    if choices is not None:
        setattr(obj, models.PRESS_CHOICES, choices)
    return Fake(group_list=groups, rates={1: [{"name": "Archon", "speed": 1.0, "HitChance": 100.0}], 2: [row]},
                objective=obj), groups


def test_a_side_group_outside_full_dps_is_read_at_its_use_rate():
    b, groups = _build({"skills": [{"name": "Cyclone"}]}, CYCLONE)
    hits = assumptions._skill_hits(b, groups[1], 1, {})[0]
    assert hits == pytest.approx(1 / 1.58, rel=0.02)  # (once per its duration, Glory's 0.60-0.63; not 2.47)
    assert hits < 2.47


def test_a_full_dps_side_group_a_triggered_one_and_a_pressed_one_keep_pobs_rate(monkeypatch):
    b, groups = _build({"skills": [{"name": "Cyclone"}], "fullDPS": True}, CYCLONE)
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(2.47)
    b, groups = _build({"skills": [{"name": "Cyclone"}]}, {**CYCLONE, "triggered": True})
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(2.47)
    b, groups = _build({"skills": [{"name": "Cyclone"}]}, CYCLONE)
    assert assumptions._skill_hits(b, groups[1], 1, {"Cyclone": 0.5})[0] == pytest.approx(2.47 * 0.5)
    monkeypatch.setattr(assumptions, "SIDE_HITS_USE_RATE", False)  # (the switch off: the old reading)
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(2.47)


def test_no_source_is_zero_and_a_chosen_rate_is_read():
    row = {"name": "Spark", "speed": 3.0, "HitChance": 100.0}
    b, groups = _build({"skills": [{"name": "Spark"}]}, row)
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == 0.0  # (no cooldown, duration or chosen rate: 0)
    b, groups = _build({"skills": [{"name": "Spark"}]}, row, {"Spark": 1.2})
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(1.2)
    b, groups = _build({"skills": [{"name": "Spark"}]}, row, {"Spark": 9.0})
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(3.0)  # (never above PoB's own speed)


def test_a_triggered_attack_by_data_keeps_pobs_rate():
    """useRates flags only Spells as triggered: an attack PoB types Triggered (activeSkills' flag) keeps its rate."""
    b, groups = _build({"skills": [{"name": "Volcanic Eruption"}]},
                       {"name": "Volcanic Eruption", "speed": 1.5, "HitChance": 100.0})
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == 0.0
    b.active = [{"name": "Volcanic Eruption", "group": 2, "triggered": True}]
    b.call = (lambda orig: lambda method, **kw: {"skills": b.active} if method == "activeSkills" else orig(method, **kw))(b.call)
    assert assumptions._skill_hits(b, groups[1], 1, {})[0] == pytest.approx(1.5)


def test_readied_share_names_an_entering_skill_in_the_build_at_zero_uses():
    """REFBUILD1 row (e): Gladiator's Prowess in the build with no Frenzy Charges was reported as no such skill."""
    from builder.search import r10_models10
    how = r10_models10.readied_share("Cyclone", 2.0, {"Gladiator's Prowess": (0.0, "0 presses* (LOW: no source, 0)"),
                                                      "Bloodied Blade": (0.0, "")})[2]
    assert how.startswith("Gladiator's Prowess in the build, 0 uses (") and "Bloodied Blade" not in how
    assert "no skill that enters" in r10_models10.readied_share("Cyclone", 2.0, {"Bloodied Blade": (0.0, "")})[2]


def test_sandblast_is_a_glory_skill_at_ten_an_attack_hit_on_the_boss():
    """REFBUILD1 row (g): 100 Glory a use, 100% of the boss's 20 Power an Attack hit, 50% less from a Unique."""
    from builder.search import r10_mechc2
    assert models.glory_row("Sandblast") == (100, {"attack hit": 10.0})
    assert r10_mechc2.glory_skill("Sandblast", models.glory_row("Sandblast")) == (100, {"attack hit": 10.0})


def test_herald_of_chayula_takes_decay_from_the_other_attacks_hits(monkeypatch):
    """REFBUILD1 row (f): THE USER's side Cyclone's hits inflict the gem's Decay too (was: the main's hits only)."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    base, _ = models.herald_of_chayula_gem_model(20, 3.0, [], 0.0, "Archon of Chayula")
    more, notes = models.herald_of_chayula_gem_model(20, 3.0, [], 0.0, "Archon of Chayula",
                                                     side=[("Cyclone (group 5)", 1.0)])
    assert base > 0 and more == pytest.approx(base * 4.0 / 3.0)
    assert "Cyclone (group 5) 1.00" in notes[0]["basis"]
    # a Herald main: its own hits inflict none, the side Attack's still do
    herald, _ = models.herald_of_chayula_gem_model(20, 3.0, [], 0.0, "Herald of Blood", herald_main=True,
                                                   side=[("Cyclone (group 5)", 1.0)])
    assert herald == pytest.approx(base / 3.0)


def test_herald_side_reader_takes_the_press_models_share(monkeypatch):
    """FIXUP13, AUDIT106 A67-497 (an OVERCOUNT): the Herald gem's side reader called _skill_hits with an EMPTY press dict,
    so a pressed Full DPS side Attack fed Decay at PoB's nonstop rate x 1. It now passes objective.press_scales, as every
    other _skill_hits reader does: a side Cyclone pressed at 0.25 of its time feeds 0.25 of its nonstop hits."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    herald = {"index": 3, "enabled": True, "gems": [{"name": models.HERALD_OF_CHAYULA, "level": 20}],
              "skills": [{"name": models.HERALD_OF_CHAYULA}]}
    main = {"index": 1, "enabled": True, "gems": [], "skills": [{"name": "Archon"}], "fullDPS": True}
    side = {"index": 2, "enabled": True, "gems": [], "skills": [{"name": "Cyclone"}], "fullDPS": True}

    class B(Fake):
        def call(self, method, **kw):
            if method == "getConfig":
                return {"input": {}}
            return Fake.call(self, method, **kw)

        def main_group(self):
            return main

    seen = {}

    def model(level, hits, other, resist, name, node, forbidden, herald_main, side_):
        seen["side"] = side_
        return 0.0, []

    monkeypatch.setattr(models, "herald_of_chayula_gem_model", model)
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: ("Attack",) if name == "Cyclone" else ())
    for press, want in (({"Cyclone": 0.25}, 2.47 * 0.25), ({}, 2.47)):
        b = B(group_list=[main, side, herald], rates={2: [CYCLONE]}, ctx=SimpleNamespace(),
              objective=SimpleNamespace(busy=lambda: 0.0, press_scales=press))
        assumptions.herald_of_chayula_gem(b, SimpleNamespace(name="Archon", attack=False), {})
        assert [n for n, _ in seen["side"]] == ["Cyclone (group 2)"]
        assert seen["side"][0][1] == pytest.approx(want)  # (unpressed Full DPS side: PoB's rate, as before)
