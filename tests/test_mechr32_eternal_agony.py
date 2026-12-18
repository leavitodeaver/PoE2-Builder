"""MECHR32: Eternal Agony "Curses on Enemies Pinned by you do not expire" stops a curse's clock while the boss is
Pinned (models.curse_pinned_hold)."""
from builder.search import models


def _use(**kw):
    base = dict(name="Vulnerability", share=0.45, how="triggered by Cast on Critical 0.050 times/s", duration=9.0)
    base.update(kw)
    return models.CurseUse(**base)


def test_triggered_curse_lasts_longer_while_pinned():
    [held] = models.curse_pinned_hold([_use()], 0.25, "probe Pin")
    assert abs(held.duration - 12.0) < 1e-9
    assert abs(held.share - 0.60) < 1e-9
    # (its applications a second unchanged)
    assert abs(held.share / held.duration - 0.45 / 9.0) < 1e-9
    assert "Eternal Agony" in held.how


def test_no_pin_and_excluded_uses_unchanged():
    use = _use()
    assert models.curse_pinned_hold([use], 0.0, "")[0] == use
    for kw in ({"lapse": True}, {"hexblast": True}, {"zone": "Cursed Ground"}, {"flat": True}):
        u = _use(**kw)
        assert models.curse_pinned_hold([u], 0.3, "x")[0] == u
    hand = _use(share=1.0, by_hand=True, how="cast by hand every 9 s")
    got = models.curse_pinned_hold([hand], 0.5, "x")[0]
    assert got.share == 1.0 and abs(got.duration - 18.0) < 1e-9


def test_line_matches():
    assert models.CURSE_PINNED_HOLD.search("Curses on Enemies Pinned by you do not expire")
