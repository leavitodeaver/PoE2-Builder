"""MECHR32: For Battle's "Gain Onslaught for N seconds on Killing Blow with Boosted Skills" counts only the kills of the
main's Boosted uses (conditions.BOOSTED_KILL; an OVERCOUNT before: every kill)."""
from builder.search import conditions

LINE = "Gain Onslaught for 8 seconds on Killing Blow with Boosted Skills"
WHEN = "for 8 seconds on killing blow with boosted skills"


def _stats(share):
    stats = {"_kills": (0.5, 0.5, "mapping packs")}
    if share is not None:
        stats["_boosted_share"] = (share, "probe share")
    return stats


def test_kill_events_gated_by_boosted_share():
    plain, _ = conditions.kill_events("for 8 seconds on killing blow", _stats(0.4), twice=False)
    boosted, how = conditions.kill_events(WHEN, _stats(0.4), twice=False)
    assert abs(plain - 0.5) < 1e-9
    assert abs(boosted - 0.2) < 1e-9 and "Boosted" in how
    none, how = conditions.kill_events(WHEN, _stats(None), twice=False)
    assert none == 0.0 and "wasn't read" in how


def test_onslaught_source_uses_boosted_kills():
    full = conditions._onslaught_source("Gain Onslaught for 8 seconds on Killing Blow", [], _stats(0.4))
    part = conditions._onslaught_source(LINE, [], _stats(0.4))
    zero = conditions._onslaught_source(LINE, [], _stats(0.0))
    assert full[0] > part[0] > 0.0
    assert zero[0] == 0.0
