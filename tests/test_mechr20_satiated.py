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
    # (MECHR22, RESEARCH122 X9: Blade Plunge's pools stand 3-8 m away, round the Blades: a row, not under you)
    assert sources == []
    assert [r[0] for r in rows] == ["Blade Plunge", "Sevira's Devotion", "Vaal Standard"]
    assert rows[0][1:3] == (8.0, 4.0) and "3-8 m" in rows[0][3]  # (up 50%: a 4 s ground every 8 s)


def test_vampiric_embrace_onslaught_at_the_share_at_maximum():
    from builder.search import conditions

    line = "You have Onslaught while at maximum Satiated"
    assert conditions.onslaught_uptime([line], {"_satiated_max": 0.0})[-1] == 0.0
    assert abs(conditions.onslaught_uptime([line], {"_satiated_max": 0.6})[-1] - 0.6) < 1e-9


def test_mechr21_the_life_flask_nova_pool_lasts_8_seconds(monkeypatch):
    """MECHR21: TriggeredBloodNovaGroundFromLifeFlaskPlayer's base_skill_effect_duration is 8000 ms in 27434897 (Sevira's
    Devotion's TriggeredBloodNovaGroundPlayer 4000): a drink every 10 s keeps you on Blood Ground 8 of 10 s."""
    from builder.search import flasks

    class _Life:
        raw = "Rarity: Normal\nMedium Life Flask\n"

    class _FlaskBuild(_Build):
        def call(self, *_a, **_k):
            return {"results": [{}]}

    b = _FlaskBuild()
    b.equipped = {next(s for s, p in flasks.FLASK_SLOTS.items() if p == "Life"): _Life()}
    monkeypatch.setattr(flasks.Charges, "of", staticmethod(lambda build: None))
    monkeypatch.setattr(flasks, "uses_per_second", lambda info, gain, raw, pool: (0.1, "test"))
    sources, _ = mechr1.satiated_inputs(b, ["Trigger Blood Nova when you use a Life Flask"])
    assert sources[0][:3] == ("a Life Flask's Blood Nova", 10.0, 8.0)
