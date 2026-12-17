"""MECHR22 (AUDIT104 A67-415): hits that can't remove Corrupted Blood don't drain the boss's pool: Sevira's Malice's
hits_cannot_consume_corrupted_blood (by stat id) and hits that inflict Corrupted Blood (KeywordPopups CorruptedBlood).
Pure: no PoB."""
from builder import rules10
from builder.search import bosses, mechr1, models
from builder.search import conditions as conditions_mod

LINE = ("Your Blood Ground applies Blood Fever on enemies, causing them to gain 2% of their maximum Life as Corrupted "
        "Blood per second")
STAT = mechr1.CB_NO_CONSUME_STAT


def _boss(monkeypatch, life=1e7):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(conditions_mod, "boss_pool", lambda name, reading=None: life)
    monkeypatch.setattr(bosses, "life_share_of_pool", lambda name=None: 1.0)


def _value(note):
    return float(str(note["value"]).strip("+ DPS").replace(",", ""))


def test_the_stat_is_read_by_id_main_and_side():
    skills = [{"name": "Viper Strike", "group": 1, "supportStats": {STAT: 1}},
              {"name": "Frostbolt", "group": 2, "supportStats": {}},
              {"name": "Ice Strike", "group": 3, "supportStats": {STAT: 1}},
              {"name": "Ice Strike", "group": 4, "supportStats": {STAT: 1}},
              {"name": "Spark", "group": 5, "supportStats": {STAT: 1}, "disabled": True}]
    entries = [{"name": "Ice Strike", "dps": 300.0}, {"name": "Ice Strike", "dps": 50.0, "source": "Bleed"},
               {"name": "Frostbolt", "dps": 999.0}, {"name": "Spark", "dps": 7.0}]
    got = mechr1.cb_blocked_hits(skills, "Viper Strike", 1, 1000.0, entries)
    assert got == [("Viper Strike (main)", 1000.0), ("Ice Strike", 300.0)]  # (one Ice Strike name; no ailment entry)
    assert mechr1.cb_blocked_hits(skills[1:2], "Viper Strike", 1, 1000.0, entries) == []


def test_malice_on_the_main_with_no_other_damage_gives_zero(monkeypatch):
    _boss(monkeypatch)
    stats = {"FullDPS": 1e5, "TotalDPS": 1e5, "CombinedDPS": 1e5}
    before, _ = mechr1.blood_fever_model([LINE], stats, [("Sevira's Devotion", 1.0, "")], [])
    added, notes = mechr1.blood_fever_model([LINE], stats, [("Sevira's Devotion", 1.0, "")], [],
                                            blocked=[("Viper Strike (main)", 1e5)])
    assert before > 0 and added == 0.0 and notes[0]["value"] == 0 and notes[0]["cb_inflict"] == 2e5
    assert "can't remove" in notes[0]["basis"]


def test_a_partial_block_drains_less(monkeypatch):
    _boss(monkeypatch)  # 200,000 a second inflicted, far above the hits: every remaining hit doubled
    stats = {"FullDPS": 1e5, "TotalDPS": 1.0, "CombinedDPS": 1.0}
    added, notes = mechr1.blood_fever_model([LINE], stats, [("A", 1.0, "")], [], blocked=[("inflicting hits", 4e4)])
    assert abs(added - 6e4) < 1.0 and "40,000" in notes[0]["basis"]


def test_ambushing_hits_do_not_drain_their_own_pool(monkeypatch):
    _boss(monkeypatch, life=1e6)
    stats = {"TotalDPS": 10_000.0, "Speed": 2.0, "FullDPS": 10_000.0, "Life": 1000}
    hit = {"rate": 0.25, "each": 1.6, "how": "test"}
    line = ["Ambushing Hits inflict Corrupted Blood equal to 30% of Damage"]
    _, notes = mechr1.ambush_corrupted_blood(line, stats, hit, "T")
    inflict = 0.30 * 5000 * 1.6 * 0.25
    assert abs(notes[0]["cb_hit_dps"] - 5000 * 1.6 * 0.25) < 1e-6
    want = models.corrupted_blood_extra(inflict, 10_000.0 - 2000.0, 1e6, 0.0)[0]
    assert abs(_value(notes[0]) - want) <= 1
    # under Blood Fever only the hit part drains (damage over time can't), less the Ambushing hits
    dot = {**stats, "CombinedDPS": 20_000.0}
    _, fever = mechr1.ambush_corrupted_blood(line + [LINE], dot, hit, "T")
    want2 = models.corrupted_blood_extra(inflict, 10_000.0 * 0.5 - 2000.0, 1e6, 0.0)[0]
    assert abs(_value(fever[0]) - want2) <= 1


def test_pobs_skill_entries_cap_the_hits(monkeypatch):
    # (POE2T31852, Viper Strike + Malice) FullDPS 65.75 x hit share 9.61 / 19.68 read 32 hit DPS where PoB's own
    # entries hold 18.5 of hits (Viper Strike 9.61, Virulent Burst 8.88) and 47.26 of Poison: all blocked, so 0
    _boss(monkeypatch)
    stats = {"FullDPS": 65.75, "TotalDPS": 9.61, "CombinedDPS": 19.68,
             "SkillDPS": [{"name": "Best Poison DPS", "dps": 47.26, "source": "Viper Strike"},
                          {"name": "Viper Strike", "dps": 9.61}, {"name": "Virulent Burst", "dps": 8.88}]}
    blocked = [("Viper Strike (main)", 9.61), ("Virulent Burst", 8.88)]
    added, notes = mechr1.blood_fever_model([LINE], stats, [("Sevira's Devotion", 1.0, "")], [], blocked=blocked)
    assert added == 0.0 and notes[0]["value"] == 0
    # without Malice the entries' 18.49 hits are all doubled (the inflict far above them)
    free, _ = mechr1.blood_fever_model([LINE], stats, [("Sevira's Devotion", 1.0, "")], [])
    assert abs(free - 18.49) < 0.01
    # no list: the hit-share reading as before
    plain = {k: v for k, v in stats.items() if k != "SkillDPS"}
    assert abs(mechr1.blood_fever_model([LINE], plain, [("A", 1.0, "")], [])[0] - 65.75 * 9.61 / 19.68) < 0.01


def test_ambush_hits_helper_matches_the_ambush_model(monkeypatch):
    _boss(monkeypatch, life=1e6)
    stats = {"TotalDPS": 10_000.0, "Speed": 2.0, "FullDPS": 10_000.0}
    hit = {"rate": 0.25, "each": 1.6, "more": 0.0, "shade_each": 0.4, "how": "t"}
    _, notes = mechr1.ambush_corrupted_blood(["Ambushing Hits inflict Corrupted Blood equal to 30% of Damage"],
                                             stats, hit, "T")
    assert abs(mechr1.ambush_cb_hit_dps(stats, hit) - notes[0]["cb_hit_dps"]) < 1e-6
    assert mechr1.ambush_cb_hit_dps(stats, None) == 0.0


def test_hit_dps_takes_the_smaller(monkeypatch):
    stats = {"FullDPS": 100.0, "TotalDPS": 50.0, "CombinedDPS": 100.0}
    assert mechr1.hit_dps(stats)[0] == 50.0
    assert mechr1.hit_dps({**stats, "SkillDPS": [{"name": "A", "dps": 30.0}, {"name": "P", "dps": 70.0, "source": "A"}]}
                          ) == (30.0, "PoB's own skill entries")


def test_ambush_drain_under_fever_reads_pobs_entries(monkeypatch):
    _boss(monkeypatch, life=1e6)
    stats = {"TotalDPS": 10_000.0, "Speed": 2.0, "FullDPS": 10_000.0, "CombinedDPS": 20_000.0,
             "SkillDPS": [{"name": "T", "dps": 3_000.0}, {"name": "Best Poison DPS", "dps": 7_000.0, "source": "T"}]}
    hit = {"rate": 0.25, "each": 1.6, "how": "t"}
    line = ["Ambushing Hits inflict Corrupted Blood equal to 30% of Damage", LINE]
    _, notes = mechr1.ambush_corrupted_blood(line, stats, hit, "T")
    inflict = 0.30 * 5000 * 1.6 * 0.25
    want = models.corrupted_blood_extra(inflict, 3_000.0 - 2000.0, 1e6, 0.0)[0]  # (min(5,000, 3,000) less its own)
    assert abs(_value(notes[0]) - want) <= 1
