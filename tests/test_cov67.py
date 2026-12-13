"""COV67: gem stats of gems no league character can get are "unreachable" in the coverage audit (the manager 3 Dec 18:53,
RESEARCH88 R88-5: Reverberate removed since 0.3.0); engine-free."""

from builder.ledger import coverage


def test_removed_and_drop_disabled_gems_are_gone_but_item_granted_skills_are_not(monkeypatch):
    gone = coverage.gone_gems()
    for name in ("Reverberate", "Untouchable", "Wind Wave", "Shock Siphon"):
        assert name in gone, name
    assert "Freezefork" not in gone  # (GAP6: 1.0's Lineage Support Sin's Lament, context.BACK_IN_1_0)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert "Freezefork" in coverage.gone_gems()
    monkeypatch.delenv("POE2_RULES")
    # a skill an item grants (its free gem copy only is gone), or one no row shows unobtainable, stays open
    for name in ("Solar Orb", "Coiling Bolts", "Cackling Companions", "Detonate Minion", "Flame Pillar", "Relentless Rage"):
        assert name not in gone, name
