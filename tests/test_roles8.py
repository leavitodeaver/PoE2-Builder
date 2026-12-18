"""ROLES8 (18 Dec 2026): THE USER's charm request (17 Dec) and the manager's 18 Dec decision on protective charms."""


def _freeze(boss, monkeypatch=None, on=True):
    from builder.search import flasks

    if monkeypatch is not None:
        monkeypatch.setattr(flasks, "PROTECT_AT_INFLICTER", on)
    hit = {"enemySkillTime": 1.0, "EvadeChance": 0.0, "EffectiveBlockChance": 0.0, "ColdTakenHit": 3000.0,
           "FireTakenHit": 3000.0, "LightningTakenHit": 3000.0, "PhysicalTakenHit": 3000.0}
    data = {"ailmentThreshold": 4000, "life": 5000}
    return {r[0]: r[1:] for r in flasks.boss_ailments({**hit, "_boss": boss}, data)}


def test_a_protective_charm_trigger_reads_the_boss_that_inflicts_its_ailment_on_the_worst_case(monkeypatch):
    """The manager's 18 Dec decision: on the worst-case pinnacle a charm "Used when you become Frozen" (Thawing, and
    the other ailment charms) reads the real preset that inflicts the ailment most, every boss's own rate in the note;
    before (and with POE2_CHARM_PROTECT_INFLICTER=0) the lowest real boss's (AUDIT29 A29-1), where it never fired."""
    from builder.search import boss_hits, bosses, flasks

    on = _freeze(bosses.WORST, monkeypatch, True)
    off = _freeze(bosses.WORST, monkeypatch, False)
    hit = {"enemySkillTime": 1.0, "EvadeChance": 0.0, "EffectiveBlockChance": 0.0, "ColdTakenHit": 3000.0,
           "FireTakenHit": 3000.0, "LightningTakenHit": 3000.0, "PhysicalTakenHit": 3000.0,
           "_boss": bosses.WORST}
    for ailment in ("Freeze", "Ignite", "Shock"):
        rate, how = on[ailment]
        assert rate >= off[ailment][0]
        if rate > 0:
            assert "inflicts it most" in how and "per boss, a minute" in how
    assert on["Freeze"][0] > 0 and off["Freeze"][0] == 0.0  # (the lowest real boss deals no Cold: never fired before)
    # the headline is the highest real preset's own rate (each read as protect_read reads it)
    stats = {**hit, "AilmentThreshold": 4000.0, "Life": 5000.0}

    def one(read):
        read = {**read, "enemySkillTime": bosses.benefit_skill_time(read)}
        return boss_hits.ailment_rate(read, "Freeze", boss_hits.landing_hits(read))

    each = [one(s)[0] for _, s in boss_hits.real_readings(stats)]
    assert abs(on["Freeze"][0] - max(each)) < 1e-12
    assert flasks.protect_read(stats, one)[0] == max(each)


def test_a_named_boss_reads_its_own_rate_either_way(monkeypatch):
    from builder.search import bosses

    name = next(n for n in bosses.REAL)
    assert _freeze(name, monkeypatch, True) == _freeze(name, monkeypatch, False)
