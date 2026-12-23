"""MECHR23 row 1: a charged Buried Blade zaps every 0.8 s for its 4 s charge (RESEARCH122 X13), PoB scores one hit."""
from builder.search import live_stats, mechr1


FAST = [("Arc", 1e6, 10, "test")]  # (charged all the time: a Blade zaps its whole life)


def _more(mods):
    return sum(m["value"] for m in mods if m.get("name") == "DPS" and m.get("type") == "MORE")


def test_five_zaps_at_base():
    mods, notes = mechr1.blade_zap_model("Buried Blade", "Charged Blades", {"Speed": 0.864, "Duration": 8.0},
                                         ["Arc"], beams=FAST)
    assert abs(_more(mods) - 900) < 1e-3  # charged all its 8 s life (MECHR24): 10 zaps
    assert notes and notes[0]["entry"] == mechr1.ZAP_ENTRY and "10.00 zaps" in notes[0]["value"]


def test_duration_scales_the_charge():
    mods, _ = mechr1.blade_zap_model("Blades of the Blackguard", "Charged Blades", {"Speed": 1.0, "Duration": 12.0},
                                     ["Arc"], beams=FAST)
    assert abs(_more(mods) - 100 * (10.0 / 0.8 - 1)) < 1e-3  # a 12 s Blade at the limit (10 / 1 a second): 10 s


def test_pob_charge_length_read_first():
    mods, _ = mechr1.blade_zap_model("Buried Blade", "Charged Blades",
                                     {"Speed": 0.864, "Duration": 8.019, "DurationSecondary": 4.8}, ["Arc"], beams=FAST)
    assert abs(_more(mods) - 100 * (8.019 / 0.8 - 1)) < 0.01  # all its 8.019 s life


def test_limit_shortens_a_blade_life():
    # 5 Blades a second, limit 10: each lives 2 s, zaps 2.5 times
    mods, notes = mechr1.blade_zap_model("Buried Blade", "Charged Blades", {"Speed": 5.0, "Duration": 8.0}, ["Arc"], beams=FAST)
    assert abs(_more(mods) - 150) < 1e-3
    assert "lives 2.00 s" in notes[0]["basis"]
    limit = mechr1.blade_zap_limit(["Rain of Steel"])  # (REL11: the live build's: 15 in 1.0.0)
    assert limit == 15 or live_stats.since_1_0_1()
    high, _ = mechr1.blade_zap_model("Buried Blade", "Charged Blades", {"Speed": 5.0, "Duration": 8.0}, ["Arc"],
                                     limit, beams=FAST)
    assert abs(_more(high) - 100 * (limit / 5 / 0.8 - 1)) < 1e-3  # limit 15: 3 s, 3.75 zaps (+275)


def test_gates():
    row = {"Speed": 1.0, "Duration": 8.0}
    assert mechr1.blade_zap_model("Buried Blade", "Eruption", row, ["Arc"], beams=FAST) == ([], [])
    assert mechr1.blade_zap_model("Buried Blade", "Charged Blades", row, []) == ([], [])  # no beams: charged_set_note
    assert mechr1.blade_zap_model("Blade Plunge", "Lightning Bolts", row, ["Arc"], beams=FAST) == ([], [])  # an explosion, one
    assert mechr1.blade_zap_model("Buried Blade", "Charged Blades", {"Speed": 0}, ["Arc"], beams=FAST) == ([], [])
    limit = mechr1.blade_zap_limit(["Earthrend", "Buried Blade"])  # (REL11: 10 in 1.0.0, 12 from 1.0.1)
    assert limit == live_stats.blade_limit() and (limit == 10 or live_stats.since_1_0_1())


def test_earthrend_rate_replaces_pob_speed():
    rows = [{"label": "Fissures", "Speed": 0.80}, {"label": "Earthrend", "Speed": 0.7275}]
    blades = mechr1.blade_parent_rate("Earthrend", rows)
    assert abs(blades[0] - 0.7275) < 1e-9 and blades[1] == 8.0
    mods, notes = mechr1.blade_rate_model("Buried Blade", "Eruption", {"Speed": 0.864}, blades)
    assert abs(_more(mods) - 100 * (0.7275 / 0.864 - 1)) < 0.01  # an OVERCOUNT of PoB's own rate closed
    zmods, _ = mechr1.blade_zap_model("Buried Blade", "Charged Blades", {"Speed": 0.864, "Duration": 8.0}, ["Arc"],
                                      10, blades, FAST)
    assert abs(_more(zmods) - 100 * (10 * 0.7275 / 0.864 - 1)) < 0.01
    # the charged set's rate is taken inside the zap model, not twice
    assert mechr1.blade_rate_model("Buried Blade", "Charged Blades", {"Speed": 0.864}, blades) == ([], [])


def test_blade_plunge_blades_live_to_the_release():
    from builder.preview import plunge
    blades = mechr1.blade_parent_rate("Blade Plunge", [{"label": "Blade Plunge", "Speed": 1.0}])
    n, _ = plunge.best_channel(1.0, 10)
    assert abs(blades[0] - min(10, 3 * n) / (n / 1.0)) < 1e-9
    assert abs(blades[1] - min(8.0, n / 2)) < 1e-9
    zmods, notes = mechr1.blade_zap_model("Buried Blade", "Charged Blades", {"Speed": 0.864, "Duration": 8.0},
                                          ["Arc"], 10, blades, FAST)
    life = min(8.0, blades[1], 10 / blades[0])
    assert abs(_more(zmods) - 100 * (life / 0.8 * blades[0] / 0.864 - 1)) < 0.01


def test_other_makers_keep_pob_rate():
    assert mechr1.blade_parent_rate("Rain of Steel", [{"Speed": 1.0}]) is None
    assert mechr1.blade_parent_rate(None, []) is None
    assert mechr1.blade_parent_rate("Earthrend", [{"label": "Earthrend", "Speed": 0}]) is None
