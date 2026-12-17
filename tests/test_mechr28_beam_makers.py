"""MECHR28 row 5 (MECHR24's named UNDERCOUNT): Orb of Storms charges Buried Blades with its bolts, not its casts;
Lightning Arrow's arrows fire beams at up to its extra targets an arrow (before: its ChainMax only)."""
from builder.search import mechr1


def test_orb_of_storms_beams_are_its_bolts():
    row = {"name": "Orb of Storms", "index": 3, "ChainMax": 3}
    name, rate, reach, how = mechr1.beam_maker_row(row, 0.083, "once per its 12 s duration", {3: 0.31})
    assert (name, rate, reach) == ("Orb of Storms", 0.31, 3) and "bolts" in how
    # no side-Orb cycle read: its casts, as before
    assert mechr1.beam_maker_row(row, 0.083, "x", {})[1:3] == (0.083, 3)


def test_lightning_arrow_reaches_its_arrows_extra_targets():
    row = {"name": "Lightning Arrow", "index": 2, "ChainMax": 0, "beamTargets": 3, "projectileCount": 2}
    _, rate, reach, _ = mechr1.beam_maker_row(row, 0.5, "pressed")
    assert rate == 0.5 and reach == 6
    lam, _ = mechr1.blade_beam_rate([mechr1.beam_maker_row(row, 0.5, "pressed")], 4.0)
    assert lam == 0.5  # (6 targets over 4 Blades: every Blade each use)


def test_other_makers_keep_chainmax():
    row = {"name": "Arc", "index": 4, "ChainMax": 5}
    assert mechr1.beam_maker_row(row, 1.0, "pressed") == ("Arc", 1.0, 5, "pressed")
