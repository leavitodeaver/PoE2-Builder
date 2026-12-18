"""MECHR24 row 1 (A67-421 an OVERCOUNT; the re-charged Blades an UNDERCOUNT): a Blade is charged only by the beams that
reach it, from the beam makers' own uses x Chains (mechr1.blade_beam_rate / blade_charged_time)."""
import math

from builder.search import mechr1

ROW = {"Speed": 0.864, "Duration": 8.0}


def _more(mods):
    return sum(m["value"] for m in mods if m.get("name") == "DPS" and m.get("type") == "MORE")


def test_charged_time_limits():
    assert mechr1.blade_charged_time(8.0, 4.0, 0.0) == 0.0
    assert abs(mechr1.blade_charged_time(8.0, 4.0, 1e7) - 8.0) < 1e-4  # re-charged all its life
    lam = 0.01  # slow: about lam x (c^2 / 2 + (L - c) c)
    assert abs(mechr1.blade_charged_time(8.0, 4.0, lam) - lam * (8 + 16)) < 0.01
    # life shorter than the charge
    assert abs(mechr1.blade_charged_time(2.0, 4.0, 0.5) - (2 - (1 - math.exp(-1.0)) / 0.5)) < 1e-9


def test_no_beam_rate_no_zaps():
    mods, notes = mechr1.blade_zap_model("Buried Blade", "Charged Blades", ROW, ["Arc"])
    assert abs(_more(mods) + 100) < 1e-9  # the set never happens without a beam rate
    assert "no beam maker with a use rate" in notes[0]["basis"]
    mods, _ = mechr1.blade_zap_model("Buried Blade", "Charged Blades", ROW, ["Arc"], beams=[("Arc", 0.0, 6, "no press")])
    assert abs(_more(mods) + 100) < 1e-9
    mods, notes = mechr1.blade_zap_model("Buried Blade", "Charged Blades", ROW, ["Arc"], beams=[("Arc", 2.0, 0, "x")])
    assert abs(_more(mods) + 100) < 1e-9 and "can't chain" in notes[0]["basis"]


def test_share_from_the_makers_beams():
    # 0.864 Blades a second living 8 s: 6.91 alive; Arc 1.5 uses x 4 chains: each Blade 1.5 x 4 / 6.91 a second
    alive = 0.864 * 8
    lam = 1.5 * 4 / alive
    mods, notes = mechr1.blade_zap_model("Buried Blade", "Charged Blades", ROW, ["Arc"], beams=[("Arc", 1.5, 4, "t")])
    zaps = mechr1.blade_charged_time(8.0, 4.0, lam) / 0.8
    assert abs(_more(mods) - 100 * (zaps - 1)) < 0.01
    assert 5 < zaps < 10  # more than one charge (5), less than its whole life (10)
    # a slower maker charges less: the zaps follow the beams
    slow, _ = mechr1.blade_zap_model("Buried Blade", "Charged Blades", ROW, ["Arc"], beams=[("Arc", 0.2, 4, "t")])
    assert _more(slow) < _more(mods)
    # two makers add
    both, _ = mechr1.blade_zap_model("Buried Blade", "Charged Blades", ROW, ["Arc", "Orb of Storms"],
                                     beams=[("Arc", 0.2, 4, "t"), ("Orb of Storms", 0.5, 2, "t")])
    assert _more(both) > _more(slow)


def test_chains_capped_by_blades_alive():
    # few Blades alive: a use reaches each of them at most once
    lam, _ = mechr1.blade_beam_rate([("Arc", 1.0, 10, "t")], 2.0)
    assert lam == 1.0
    lam, _ = mechr1.blade_beam_rate([("Arc", 1.0, 10, "t")], 0.4)  # under one Blade alive: per Blade, chance 1
    assert lam == 1.0
