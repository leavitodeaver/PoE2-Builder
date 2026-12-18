"""MECHR38 (MECHR36's named upper reading): Sand in the Eyes applies to you only the Blinds you inflict WITH HITS
(conditions.blinded_by_hits): a Smoke Cloud's ground, a Presence Blind and "when they Hit you" Blinds don't count."""
from builder.search import conditions as c

LINE = "Blind you inflict with Hits against Enemies is also applied to You"
ON_HIT = "20% chance to Blind Enemies on Hit"
PRESENCE = "Enemies in your Presence are Blinded"
REFLEX = "Blind Enemies when they Hit you"


def _fake(monkeypatch, shares, smoke=None):
    monkeypatch.setattr(c, "_debuff_source", lambda text, var, lines, stats: (
        (shares[text], "probe") if text in shares else None))
    monkeypatch.setattr(c, "smoke_cloud_blind", lambda lines, stats: smoke)
    monkeypatch.setattr(c, "qualifies", lambda line, types: True)


def test_only_hit_blinds_blind_you(monkeypatch):
    _fake(monkeypatch, {ON_HIT: 0.5, PRESENCE: 0.9, REFLEX: 0.3})
    stats = {"_found_so_far": ({}, {"conditionEnemyBlinded": 0.97})}
    on, basis, up = c.self_blinded([LINE, ON_HIT, PRESENCE, REFLEX], stats)
    assert on and abs(up - 0.5) < 1e-9 and "with Hits" in basis


def test_the_skills_own_blind_on_hit_counts_with_the_lines(monkeypatch):
    _fake(monkeypatch, {ON_HIT: 0.5})
    stats = {"_found_so_far": ({}, {"conditionEnemyBlinded": 0.9}),
             "_debuff_extra": {"conditionEnemyBlinded": (0.5, "Twister's own Blind")}}
    _on, _b, up = c.self_blinded([LINE, ON_HIT], stats)
    assert abs(up - 0.75) < 1e-9


def test_a_smoke_cloud_alone_doesnt_blind_you(monkeypatch):
    _fake(monkeypatch, {}, smoke=(0.8, "Smoke Cloud"))
    value, basis = c.self_blinded([LINE], {"_found_so_far": ({}, {"conditionEnemyBlinded": 0.8})})
    assert value is False and "none of your Blinds is inflicted with a Hit" in basis


def test_no_source_read_keeps_the_boxs_share(monkeypatch):
    _fake(monkeypatch, {})
    _on, _b, up = c.self_blinded([LINE], {"_found_so_far": ({}, {"conditionEnemyBlinded": 0.6})})
    assert abs(up - 0.6) < 1e-9
