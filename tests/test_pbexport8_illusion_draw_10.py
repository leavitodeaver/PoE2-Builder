"""PBEXPORT8 (RESEARCH114 Q2, 16 Dec): a Lingering Illusion / 0.5 Void Illusion copy is meant to be hit but no source says
enemies prefer it, so the 50% of dodged uses landing on it stays a game-decided flat rate labelled LOW; with 1% Life it
absorbs one hit, so at most one destruction a copy (never more than the copies made or the boss uses). 1.0's Void
Illusion copy is a Shade and draws the boss's uses, still at most one a copy. Pure."""
import pytest

from builder.search import models


def test_dodged_share_is_a_low_game_decided_rate():
    rate, how = models.lingering_illusion_rate({"_boss": "Arbiter of Ash"})
    assert models.DODGED_ON_COPY == 0.5
    assert "game-decided rate, LOW" in how and "at most one a copy" in how and "RESEARCH114" in how


@pytest.mark.parametrize("draws", [True, False])
def test_at_most_one_absorbed_hit_a_copy(draws):
    # copies every 2 s, the boss swinging 10 times a second: still one destroyed copy each, never more
    got = models.copies_destroyed(2.0, 3.0, 0.1, draws=draws, dodge_gap=2.0, share=1.0)
    assert got <= 1 / 2.0 + 1e-12
    if not draws:  # (a Shade draws every use: no dodged share)
        assert models.copies_destroyed(2.0, 3.0, 0.1, draws=False, dodge_gap=2.0, share=0.5) <= 0.5 / 2.0 + 1e-12
