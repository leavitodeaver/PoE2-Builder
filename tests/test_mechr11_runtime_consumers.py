"""MECHR11 (GEMR16's note via the manager 21:06, an OVERCOUNT of held charges): the charge model's consumers missed the
skills a 1.0 support makes spend charges at run time (Rally, Jagged Ground; Potential on a Hit Attack, whose static gem
types lack "Hit"). The bridge's activeSkills rows carry PoB's run-time chargeConsumes; conditions.runtime_charge_consumers
reads them; a Rally skill spends ALL Endurance Charges a use (consume_all_split's `extra`). Pure."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions


def _build(rows):
    return SimpleNamespace(call=lambda name, **kw: {"skills": rows})


def test_the_runtime_flags_name_the_consumers_and_ralys_consume_all():
    rows = [{"name": "Sword Slash", "chargeConsumes": {"Power": True}},  # (Potential on a Hit Attack)
            {"name": "Boneshatter", "chargeConsumes": {"Endurance": True, "allEndurance": True}},  # (Rally)
            {"name": "Earthquake", "chargeConsumes": {"Endurance": True}},  # (Jagged Ground: 1 a use)
            {"name": "Spark"},  # (none)
            {"name": "Leap Slam", "chargeConsumes": {"Endurance": True}, "disabled": True}]
    got = conditions.runtime_charge_consumers(_build(rows))
    assert got == [("Sword Slash", ["Power"], []), ("Boneshatter", ["Endurance"], ["Endurance"]),
                   ("Earthquake", ["Endurance"], [])]
    assert conditions.runtime_charge_consumers(SimpleNamespace(call=None)) == []  # (no bridge: none)


def test_a_rally_skill_spends_what_the_others_leave():
    split = conditions.consume_all_split
    assert split({"Boneshatter": 0.8}, "Endurance", 1.0, 3) == {}  # (not consume-all without the build's own list)
    got = split({"Boneshatter": 0.8, "Earthquake": 0.2}, "Endurance", 1.0, 3, extra=["Boneshatter"])
    assert got["Boneshatter"][0] == pytest.approx(0.8)  # (all the 1.0/s made but Earthquake's 0.2)


def test_held_endurance_falls_beside_a_rally_skill():
    held = conditions._charges_held("Endurance")
    lines = ["Gain an Endurance Charge every 2 seconds"]
    base = {"EnduranceChargesMax": 3, "EnduranceChargesDuration": 15}
    alone, _ = held(lines, dict(base))
    stats = {**base, "_consumers": {"Endurance": {"Boneshatter": 1.0}},
             "_consumes_all_names": {"Endurance": ["Boneshatter"]}}
    count, basis = held(lines, stats)
    assert alone > 2.0 and count <= 0.1  # (before: no consumer known, 3 held all fight)
    assert stats["_consume_all"]["Endurance"]["Boneshatter"][0] == pytest.approx(0.5)
