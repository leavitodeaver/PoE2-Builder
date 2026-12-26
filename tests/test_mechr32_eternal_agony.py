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


def test_u239_the_pinned_boss_deals_less(monkeypatch):
    """(MISSING13, E2's U239) "Enemies Pinned by you deal 25% reduced Damage", for the share of the fight your Pins hold him; not
    beside "Pinned enemies cannot perform actions", where he deals nothing then already."""
    from builder.search import conditions

    line = "Enemies Pinned by you deal 25% reduced Damage"
    monkeypatch.setattr(models, "immobilised_share", lambda stats, kind: (stats.get("pinned", 0.0), "probe Pin"))
    mods, notes = conditions.pinned_deals_less([line], {"pinned": 0.4})
    assert [(m["line"], m["scale"]) for m in mods] == [("Nearby Enemies deal 1% reduced Damage", 10.0)] and "40%" in notes[0]["basis"]
    assert conditions.pinned_deals_less([line], {})[0] == [] and conditions.pinned_deals_less(["Pinned"], {"pinned": 1.0}) == ([], [])
    still = {"pinned": 0.4, "_texts": ["Pinned enemies cannot perform actions"]}
    assert conditions.pinned_deals_less([line], still)[0] == []
