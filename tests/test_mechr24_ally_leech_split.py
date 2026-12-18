"""MECHR24: Corona of the Red Sun's ally Leech line read whole or over the two lines 1.0's description breaks it into."""
from builder.search import models

WHOLE = "Leeching Life from your Hits causes Allies in your Presence to also Leech the same amount of Life"


def test_whole_and_split():
    assert models.ally_leech_line([WHOLE])
    assert models.ally_leech_line(["+70 to maximum Life", "Leeching Life from your Hits causes Allies in your Presence to",
                                   "also Leech the same amount of Life"])
    assert not models.ally_leech_line(["Leeching Life from your Hits causes Allies in your Presence to"])
    assert models.ally_leech_heal(["Leeching Life from your Hits causes Allies in your Presence to",
                                   "also Leech the same amount of Life"], 50.0)[0] == 50.0
    assert models.ally_leech_heal(["+70 to maximum Life"], 50.0) == (0.0, "")
