"""(MECHD34; AUDIT73's NIT on e847c8ef5) the ailments on you read the type you TAKE (as PoB, MEDIUM-LOW); the other
reading, the attacker's type before your "taken as" (UNVERIFIED), is a labelled row where a shift moves types."""
import pytest

from builder.search import boss_hits
from tests.test_mechd33_per_hit_shift import KEPT, _need, _shifted, _sizes


def test_the_source_reading_counts_the_hits_of_the_attackers_type_whole():
    shares, e = _sizes()
    _need(shares, e, "Physical")
    stats = _shifted(e)
    share, size = boss_hits.kind_hit({**stats, "_onyou_ailment_by_source": True}, "Physical")
    assert share == pytest.approx(shares["Physical"])
    assert size == pytest.approx(e["Physical"] * KEPT)  # (its whole hit: half Physical, half Lightning, each kept)
    # Lightning by source: only the boss's own Lightning hits, none of the moved Physical part
    l_share, _ = boss_hits.kind_hit({**stats, "_onyou_ailment_by_source": True}, "Lightning")
    assert l_share == pytest.approx(shares["Lightning"])
    assert boss_hits.kind_hit(stats, "Lightning")[0] >= l_share  # (the headline: every hit carrying Lightning)


def test_the_row_shows_only_where_a_shift_moves_types():
    shares, e = _sizes()
    _need(shares, e, "Physical")
    base = {"AilmentThreshold": 1000.0, "Life": 1000.0}
    label = "the game reads the attacker's damage type"
    shifted = boss_hits.ailments_on_you({**_shifted(e), **base}, ailments=("Shock",))["Shock"]
    assert any(r[0].startswith(label) for r in shifted["rows"])
    plain = boss_hits.ailments_on_you({**{f"{t}TakenHit": e[t] * KEPT for t in boss_hits.TYPES}, **base},
                                      ailments=("Shock",))["Shock"]
    assert not any(r[0].startswith(label) for r in plain["rows"])
