"""MECH126's pure tests (no PoB)."""
import pytest

from builder.search import conditions as c


def test_hit_recently_from_your_own_hits_beside_a_totem_main():
    """(MECH126; the x1.21 MECH125 left open) PoB's melee box implies Hit Recently, and PoB sets Hit Recently itself only
    for a main skill you use that hits; beside a totem main your own hits of any type now set it (an UNDERCOUNT before:
    a non-melee hit of yours read no Hit Recently once the melee box went off for a totem's melee hits)."""
    cond = next(x for x in c.CONDITIONS if x.var == c.HIT_RECENTLY_VAR)
    assert cond.value_fn is c._you_hit_recently and not cond.main_types
    assert c._you_hit_recently([], {}) == (0.0, "")
    assert c._you_hit_recently([], {"_own_side_hits": [{"name": "Spark", "hits": 0.0}]}) == (0.0, "")
    on, basis, up = c._you_hit_recently([], {"_own_side_hits": [{"name": "Spark", "hits": 0.125, "how": "Spark 0.12 hits/s"}]})
    assert on and up == pytest.approx(0.5) and "Spark" in basis
    on, _, up = c._you_hit_recently([], {"_own_side_hits": [{"name": "Spark", "hits": 3.0}]})
    assert on and up == 1.0
