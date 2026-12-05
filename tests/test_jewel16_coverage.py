"""(JEWEL16) Coverage entries from the gem-stat 'behaviour' slice. Pure (no PoB engine)."""
from builder.ledger import coverage


def test_jewel16_hollow_focus_shockwave_cooldown_marked():
    got = coverage.stat_covered(coverage.stat_entries(), "bell_shockwave_cooldown_ms", "Hollow Focus")
    assert got is not None and got[0] == "ledger" and "jewel16" in got[1], got


def test_jewel16_entry_leaves_tempest_bell_to_its_model():
    got = coverage.stat_covered(coverage.stat_entries(), "bell_shockwave_cooldown_ms", "Tempest Bell")
    assert got is None or "jewel16" not in got[1], got


def test_herald_aggravate_cycle_zero_without_adds_near_the_boss():
    from builder.search import bosses, models
    for boss in bosses.PRESETS:  # (no preset's adds die within 1.5 m + the hit radius today: 0 everywhere, said)
        cycle, how = models.herald_aggravate_cycle(boss, 40, 1.5 + bosses.hit_radius({"_boss": boss})[0])
        assert cycle is None and ": 0" in how


def test_herald_aggravate_cycle_reads_the_preset_waves_and_placement():
    from builder.search import bosses, models
    king = "The King in the Mists"
    k = bosses.PRESETS[king].kills[0]
    near = max(s for m, s in k.near if m <= 5.0)
    cycle, how = models.herald_aggravate_cycle(king, 40, 5.0)
    want = k.share / k.every * (1 - (1 - 0.4 * near) ** k.wave)
    assert cycle is not None and cycle[0] == models.HERALD_OF_BLOOD and cycle[4] is True
    assert abs(1 / cycle[1] - want) < 1e-12
    assert models.herald_aggravate_cycle(king, 40, 5.0, {models.HERALD_AGGRAVATE_ENTRY})[0] is None
    assert models.herald_aggravate_cycle(king, 0, 5.0)[0] is None


def test_herald_aggravate_feeds_the_aggravate_model_and_moves_bleeding():
    from builder.search import models
    cycle = (models.HERALD_OF_BLOOD, 20.0, 0.0, 0.0, True, "test")
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "BleedDuration": 5.0, "BleedChancePerHit": 100}
    mods, notes = models.aggravate_model([], stats, {"Attack"}, False, None, None, [cycle], None)
    assert len(mods) == 1 and mods[0]["line"] == models.AGGRAVATE_LINE
    assert 0.15 < mods[0]["scale"] / 100 < 0.25  # (one event every 20 s, 5 s Bleeds: about 5 / 20 of the fight)
    out = models.herald_aggravate_notes(notes, "why")
    assert out[0]["entry"] == models.HERALD_AGGRAVATE_ENTRY and "Blood Loss" in out[0]["play"]
    assert "Rusted" not in out[0]["play"] and "Pin" not in out[0]["play"]
    with_moving = models.aggravate_model([], stats, {"Attack"}, True, None, None, [cycle], None)
    assert with_moving[0] == []  # (PoB's own Aggravated box on: nothing added)


def test_herald_aggravate_stat_fed_to_the_model():
    got = coverage.stat_covered(coverage.stat_entries(), "skill_herald_of_blood_explosion_aggravate_bleeding_chance_%",
                                "Herald of Blood")
    assert got is not None and got[0] == "model" and got[1] == "model-jewel16-herald-of-blood-aggravate", got


def test_shocking_rift_trigger_bound_is_tiny_on_every_preset():
    from builder.search import bosses, models
    for boss in bosses.PRESETS:
        rate, how = models.shocking_rift_trigger_bound(boss)
        assert rate < 1 / 600, (boss, rate, how)  # (closer or bigger add waves: reopen the entry)
    king, _ = models.shocking_rift_trigger_bound("The King in the Mists")
    k = bosses.PRESETS["The King in the Mists"].kills[0]
    assert abs(king - k.share / k.every * 0.25 ** 2) < 1e-12


def test_shocking_rift_consume_stats_marked():
    for stat in ("try_consuming_shock_to_trigger_shocking_rift_in_radius_on_shocking_enemy",
                 "consume_shock_of_X_enemies_to_trigger_shocking_rift"):
        got = coverage.stat_covered(coverage.stat_entries(), stat, "Electromagnetism")
        assert got is not None and "jewel16" in got[1], got
