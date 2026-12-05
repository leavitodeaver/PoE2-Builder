"""COV67: gem stats of gems no league character can get are "unreachable" in the coverage audit (the manager 3 Dec 18:53,
RESEARCH88 R88-5: Reverberate removed since 0.3.0); engine-free."""

from builder.ledger import coverage


def test_removed_and_drop_disabled_gems_are_gone_but_item_granted_skills_are_not():
    gone = coverage.gone_gems()
    for name in ("Reverberate", "Untouchable", "Wind Wave", "Freezefork", "Shock Siphon"):
        assert name in gone, name
    # a skill an item grants (its free gem copy only is gone), or one no row shows unobtainable, stays open
    for name in ("Solar Orb", "Coiling Bolts", "Cackling Companions", "Detonate Minion", "Flame Pillar", "Relentless Rage"):
        assert name not in gone, name
