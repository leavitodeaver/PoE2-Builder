"""RECHECK7: GGG's 1.0.0 Hotfix 4 / 5 (12 Dec 2026) lines, pure tests."""

import pytest

from builder.search import models, recovery, skeletons

IGNIFERIS_05_TEXT = "Every 4 seconds, Recover 1 Life for every 0.2 Life Recovery per second from Regeneration"
IGNIFERIS_10_TEXT = "Every 4 seconds, Recover 4 Life for every 0.2 Life Recovery per second from Regeneration"


def test_igniferis_reads_hotfix_5s_live_value_under_1_0(monkeypatch):
    """Hotfix 5 (an OVERCOUNT before, x4 on the 1.0 export's 4 per 0.2): the live game recovers 1 Life per 0.2
    regeneration every 4 s again, whatever the copy's text; TEMPORARY (REGEN_BURST_LIVE_10)."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert recovery.REGEN_BURST_LIVE_10 == (1.0, 0.2)
    for line in (IGNIFERIS_05_TEXT, IGNIFERIS_10_TEXT,
                 "Every 4 seconds, Recover 4 Life for every 0.5 Life Recovery per second from Regeneration"):
        income = recovery.Income()
        recovery.regen_burst_income(income, [line], 50.0)
        assert income.rates["LifeOnEventRecovery"] == pytest.approx(50 / 0.2 * 1 / 4)  # 62.5 a second


def test_igniferis_under_0_5_rules_reads_its_own_text(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    income = recovery.Income()
    recovery.regen_burst_income(income, [IGNIFERIS_10_TEXT], 50.0)
    assert income.rates["LifeOnEventRecovery"] == pytest.approx(50 / 0.2 * 4 / 4)


def test_igniferis_live_value_off_restores_the_export_reading(monkeypatch):
    """When GGG ships the corrected values: REGEN_BURST_LIVE_10 = None gives the copy's own numbers back."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(recovery, "REGEN_BURST_LIVE_10", None)
    income = recovery.Income()
    recovery.regen_burst_income(income, [IGNIFERIS_10_TEXT], 50.0)
    assert income.rates["LifeOnEventRecovery"] == pytest.approx(50 / 0.2 * 4 / 4)


def test_shroud_is_not_offered_as_the_main_skill_while_hotfix_4_holds():
    """Hotfix 4: Shroud can't kill with Hits nor inflict damaging ailments (TEMPORARY): never a main skill."""
    why = skeletons.UNCAPPED_MAIN["Shroud"]
    assert "Hotfix 4" in why and "can't finish a boss" in why and "Stealth" in why
    assert "Living Bomb" in skeletons.UNCAPPED_MAIN  # the entry before it stays


def test_fairgraves_spectral_fire_note_says_the_explosion_cant_ignite():
    """Hotfix 4: Spectral Fire can't Ignite; the headline never counted that (the same mods), the note says so."""
    line = ["Attack Hits inflict Spectral Fire for 8 seconds"]
    stats = {"IgniteDPS": 400.0, "IgniteDuration": 4.0, "FireHitAverage": 4000.0, "IgniteEffMult": 0.6,
             "CombinedDPS": 1000.0}
    mods, notes = models.spectral_fire_mods(line, stats, True)
    assert mods == [{"kind": "Line", "line": "1% less Magnitude of Ignite", "scale": pytest.approx(40.0)}]
    basis = notes[0]["basis"]
    assert "can't Ignite again" in basis and "Hotfix 4" in basis and "not counted" in basis
