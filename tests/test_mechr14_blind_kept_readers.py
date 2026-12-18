"""MECHR14 row 2 (PARSE13's named OVERCOUNT): conditions' own stats carry parse-3's Solerai Blind share, so the Rage-pause
es_dot and bosses.self_ignite_uptime ("while Ignited" lines) read the boss's Ignite cut like the scoring readers."""

import inspect

import pytest

from builder.search import boss_hits, conditions


def test_key_matches_parse3():
    assert conditions.BLIND_KEPT_STAT == getattr(boss_hits, "BLIND_KEPT", "BlindKeptDamagingAilments")
    assert conditions.BLIND_KEPT_STAT == "BlindKeptDamagingAilments"


def test_evidence_passes_blind_kept():
    src = inspect.getsource(conditions.Conditions.evidence)
    assert 'getattr(self.build, "blind_kept", None)' in src and "stats[BLIND_KEPT_STAT] = blind" in src


@pytest.mark.skipif(not hasattr(boss_hits, "blind_kept"), reason="parse-3's blind_kept: after the merge")
def test_ignite_chance_cut_after_merge():  # (the readers' common path, ignite_chance, with the key)
    base = boss_hits.ignite_chance({})[0]  # (no threshold read: every Fire hit Ignites, then the Blind cut)
    cut = boss_hits.ignite_chance({conditions.BLIND_KEPT_STAT: 0.4})[0]
    assert base == pytest.approx(1.0) and cut == pytest.approx(0.4)
