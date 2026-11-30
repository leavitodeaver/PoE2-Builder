"""MECHC78: Atziri's Step's "Cannot be Light Stunned by Deflected Hits" (recovery.DEFLECTED_NO_LIGHT_STUN) reaches the
two readers of the boss's Light Stuns on you that MECHC77 left: the "Stunned Recently" lines (recovery.stunned_recently_mods)
and the "when Stunned" recovery lines (Assumptions.hit_rates -> recovery.boss_stuns)."""
import pytest

from builder.search import bosses, recovery

ATZIRI = "Cannot be Light Stunned by Deflected Hits"
LINES = ["40% faster start of Energy Shield Recharge if you've been Stunned Recently"]
STATS = {"_boss": bosses.DEFAULT, "enemySkillTime": 1.0, "StunThreshold": 1500.0, "PhysicalTakenHit": 3000.0,
         "FireTakenHit": 3000.0, "ColdTakenHit": 3000.0, "LightningTakenHit": 3000.0, "ChaosTakenHit": 3000.0,
         "DeflectChance": 60.0, "DeflectEffect": 40.0}


def scale(texts):
    mods, how = recovery.stunned_recently_mods(texts, STATS, 0.0)
    return {m["line"]: m["scale"] for m in mods}["1% faster start of Energy Shield Recharge"], how


def test_stunned_recently_lines_see_atziris_step():
    without, _ = scale(LINES)
    with_line, how = scale(LINES + [ATZIRI])
    assert 0 < with_line < without
    assert "Atziri's Step" in how


def test_boss_stuns_fall_with_the_line():
    """hit_rates hands the build's lines to boss_stuns: with the line only the hits not Deflected stun."""
    plain, _ = recovery.boss_stuns(dict(STATS))
    kept, how = recovery.boss_stuns({**STATS, "_texts": [ATZIRI]})
    assert 0 < kept < plain and "Atziri's Step" in how


def test_hit_rates_pass_the_lines(monkeypatch):
    """Assumptions.hit_rates' `texts` reach recovery.boss_stuns (source check: the call site passes them)."""
    import inspect

    from builder.search.assumptions import Assumptions

    source = inspect.getsource(Assumptions.hit_rates)
    assert '"_texts": list(texts)' in source
    assert "texts=texts" in inspect.getsource(Assumptions)
