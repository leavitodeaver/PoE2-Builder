"""MECHR15, A67-402 (AUDIT102 pass 406x; a small OVERCOUNT): Seething Metal liquefies a Buried Blade every 2 s into a
sword, so the other readers of buried.blade_supply no longer count that Blade."""
from builder.preview import buried


def _setup(monkeypatch, seething=True):
    monkeypatch.setattr("builder.search.r10_models10.blade_limit_bonus", lambda lines: 0)
    monkeypatch.setattr("builder.search.r10_models10.build_lines", lambda build: [])
    monkeypatch.setattr(buried, "_uses", lambda build, main, stats, name:
                        (1.0, "one a second", {}) if name == buried.EARTHREND else (0.0, "", {}))
    monkeypatch.setattr(buried, "_rain_uses", lambda build, main, stats: (0.0, ""))
    monkeypatch.setattr("builder.preview.duplicity._group",
                        lambda build, name: {"index": 2} if seething and name == buried.SEETHING else None)


def test_swords_come_off_the_supply(monkeypatch):
    _setup(monkeypatch)
    s = buried.blade_supply(object(), None, {})
    assert abs(s.rate - 0.5) < 1e-9  # (1 a second made, 0.5 liquefied)
    assert "Seething Metal liquefies 0.50/s" in s.how()
    whole = buried.blade_supply(object(), None, {}, liquefy=False)
    assert abs(whole.rate - 1.0) < 1e-9 and abs(s.alive - whole.alive / 2) < 1e-9


def test_subset_reader_takes_its_share(monkeypatch):
    _setup(monkeypatch)
    s = buried.blade_supply(object(), None, {}, only={buried.EARTHREND})
    assert abs(s.rate - 0.5) < 1e-9


def test_no_seething_no_change(monkeypatch):
    _setup(monkeypatch, seething=False)
    s = buried.blade_supply(object(), None, {})
    assert s.rate == 1.0 and s.taken == ""
