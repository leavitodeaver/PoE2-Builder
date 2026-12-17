"""MECHR20: Satiated from Sanguine Rite and the build's own Blood Ground under you (mechr1.satiated_model)."""
from __future__ import annotations

from builder.search import mechr1

RITE = "Gain 1 Satiated each second while standing on Blood Ground"


def test_gain_from_the_line():
    assert mechr1.satiated_gain([RITE]) == 1.0
    assert mechr1.satiated_gain(["Gain 1 Satiated each 2 seconds while standing on Blood Ground"]) == 0.5
    assert mechr1.satiated_gain(["other"]) == 0.0


def test_back_before_the_lapse_holds_the_maximum():
    stacks, at_max, own = mechr1.satiated_stacks(1.0, 4.0, 4.0)  # (a pool every 4 s lasting 4 s: always on)
    assert stacks == 10 and at_max == 1.0 and own == 8.0  # (own-expiry row: at most 8)
    stacks, at_max, _ = mechr1.satiated_stacks(1.0, 11.0, 4.0)  # (7 s off < 8 s: kept)
    assert stacks == 10 and at_max == 1.0


def test_a_long_gap_loses_them():
    stacks, at_max, own = mechr1.satiated_stacks(1.0, 20.0, 4.0)
    # 4 s climbing to 4 (area 8), 8 s held at 4 (32), 8 s at 0: 40 / 20
    assert abs(stacks - 2.0) < 1e-9 and at_max == 0.0 and abs(own - 1.6) < 1e-9


def test_no_rite_no_model_and_no_source_zero():
    assert mechr1.satiated_model(["x"], [("Blood Nova", 4.0, 4.0, "h")], []) == ([], [], 0.0)
    mods, notes, at_max = mechr1.satiated_model([RITE], [], [("Vaal Standard", 8.0, 4.0, "at the banner")])
    assert mods == [] and notes[0]["value"] == 0 and at_max == 0.0 and "Vaal Standard" in notes[0]["basis"]


def test_lines_at_the_stacks():
    mods, notes, at_max = mechr1.satiated_model([RITE], [("Blood Nova", 4.0, 4.0, "a Life Flask's")], [])
    assert at_max == 1.0 and notes[0]["value"] == 10
    assert [(m["line"], m["scale"]) for m in mods] == [("Gain 1% of Damage as Extra Physical Damage", 20.0),
                                                      ("1% increased maximum Life", 10.0)]


class _Build:
    def __init__(self, plunge=None, gems=()):
        self.plunge_blood_ground = plunge
        self.equipped = {}
        self._gems = gems

    def groups(self):
        return [{"gems": [{"name": g} for g in self._gems]}]


def test_inputs_from_blade_plunge_and_rows():
    sources, rows = mechr1.satiated_inputs(_Build((100.0, 0.5, 50.0), ("Sevira's Devotion", "Vaal Standard")), [RITE])
    assert sources == [("Blade Plunge", 8.0, 4.0, sources[0][3])]  # (up 50%: a 4 s ground every 8 s)
    assert [r[0] for r in rows] == ["Sevira's Devotion", "Vaal Standard"]


def test_vampiric_embrace_onslaught_at_the_share_at_maximum():
    from builder.search import conditions

    line = "You have Onslaught while at maximum Satiated"
    assert conditions.onslaught_uptime([line], {"_satiated_max": 0.0})[-1] == 0.0
    assert abs(conditions.onslaught_uptime([line], {"_satiated_max": 0.6})[-1] - 0.6) < 1e-9
