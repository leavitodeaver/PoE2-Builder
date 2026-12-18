"""MECHR21: Sanguinic Corruption's Blood Fever (2% of the boss's maximum Life as Corrupted Blood a second while on your
Blood Ground; only Hits remove it) into the boss's one Corrupted Blood pool. Pure: no PoB."""
from builder.search import bosses, mechr1
from builder.search import conditions as conditions_mod

LINE = ("Your Blood Ground applies Blood Fever on enemies, causing them to gain 2% of their maximum Life as Corrupted "
        "Blood per second")


def _boss(monkeypatch, life=1e7):
    monkeypatch.setattr(conditions_mod, "boss_pool", lambda name, reading=None: life)
    monkeypatch.setattr(bosses, "life_share_of_pool", lambda name=None: 1.0)


def _stats(full=1e5, hit=1.0):
    return {"FullDPS": full, "TotalDPS": hit, "CombinedDPS": 1.0}


def test_reads_the_line_and_target_wording():
    assert mechr1.blood_fever_pct([LINE]) == 2.0
    assert mechr1.blood_fever_pct([LINE.replace("enemies", "targets")]) == 2.0
    assert mechr1.blood_fever_pct(["Your Blood Ground deals 10% more damage"]) == 0.0


def test_no_line_nothing():
    assert mechr1.blood_fever_model([], _stats(), [("Sevira's Devotion", 1.0, "")], []) == (0.0, [])


def test_no_ground_under_the_boss_is_zero_with_a_note(monkeypatch):
    _boss(monkeypatch)
    added, notes = mechr1.blood_fever_model([LINE], _stats(), [], ["Worldcutter (ahead of you)"])
    assert added == 0.0 and notes[0]["value"] == 0 and "Worldcutter" in notes[0]["basis"]


def test_inflict_above_the_hits_doubles_every_hit(monkeypatch):
    _boss(monkeypatch, life=1e7)  # 2% of 1e7 = 200,000 a second, above 100,000 hit DPS: the pool never runs dry
    added, notes = mechr1.blood_fever_model([LINE], _stats(1e5), [("Sevira's Devotion", 1.0, "")], [])
    assert abs(added - 1e5) < 1.0 and notes[0]["cb_inflict"] == 2e5


def test_damage_over_time_removes_none(monkeypatch):
    _boss(monkeypatch, life=1e7)
    added, _ = mechr1.blood_fever_model([LINE], _stats(1e5, hit=0.5), [("Sevira's Devotion", 1.0, "")], [])
    assert abs(added - 5e4) < 1.0  # (only the hit half is doubled)


def test_a_small_inflict_adds_less_and_the_makers_union(monkeypatch):
    _boss(monkeypatch, life=1e6)  # 20,000 a second at full uptime against 100,000 hit DPS
    full, _ = mechr1.blood_fever_model([LINE], _stats(1e5), [("A", 1.0, "")], [])
    half, _ = mechr1.blood_fever_model([LINE], _stats(1e5), [("A", 0.5, "")], [])
    two, notes = mechr1.blood_fever_model([LINE], _stats(1e5), [("A", 0.5, ""), ("B", 0.5, "")], [])
    assert 0 < half < two < full < 1e5
    assert abs(notes[0]["cb_inflict"] - 0.75 * 2e4) < 1e-6


def test_the_one_pool_is_shared_with_other_sources(monkeypatch):
    _boss(monkeypatch, life=1e6)
    alone, _ = mechr1.blood_fever_model([LINE], _stats(1e5), [("A", 1.0, "")], [])
    shared, _ = mechr1.blood_fever_model([LINE], _stats(1e5), [("A", 1.0, "")], [], other_inflict=9e4)
    assert 0 <= shared < alone


def test_sevira_pool_from_the_build_hits(monkeypatch):
    monkeypatch.setattr(conditions_mod, "ground_stay", lambda stats, r, s, p, still=0.0: (1.0, 1.0, ""))
    assert mechr1.sevira_ground_up({}, 0.0)[0] == 0.0
    up, _ = mechr1.sevira_ground_up({}, 2.0)  # a pool every 4 + 0.25 s, 4 s each
    assert abs(up - 4 / 4.25) < 1e-9


def test_sevira_in_a_side_group_at_its_own_hits(monkeypatch):
    """(the manager 07:18 row 3) A side group's Sevira's Devotion lays its pool at that group's hits a second
    (build.side_rows); the main group is the main's branch; a side group with no hits is a row."""
    monkeypatch.setattr(conditions_mod, "ground_stay", lambda stats, r, s, p, still=0.0: (1.0, 1.0, ""))
    sev = {"name": "Sevira's Devotion", "enabled": True}
    groups = [{"index": 1, "gems": [{"name": "Viper Strike"}, sev]},
              {"index": 2, "gems": [{"name": "Side Attack"}, sev]},
              {"index": 3, "gems": [{"name": "Unused Attack"}, sev]},
              {"index": 4, "gems": [{"name": "Other"}]}]
    rows = [{"index": 2, "hits": 2.0}, {"index": 4, "hits": 5.0}]
    grounds, named = mechr1.sevira_side_grounds(groups, rows, 1, {})
    assert len(grounds) == 1 and "side group 2" in grounds[0][0]
    assert abs(grounds[0][1] - 4 / 4.25) < 1e-9
    assert len(named) == 1 and "side group 3" in named[0]
    assert mechr1.sevira_side_grounds(groups, None, 1, {})[0] == []
