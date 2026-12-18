"""(GEMR21, MECHR18's unread rows) the "cannot generate / gain <kind> Charges" family on the main skill: Potential
(Power) and Rally (Endurance) read as Ferocity's: its hits feed no line of it."""
from builder.search import conditions as c

BASE = {"Speed": 3, "HitChance": 100, "CritChance": 50, "EffectiveBlockChance": 30}


def test_the_family_names_every_per_skill_stat():
    assert c.NO_GEN_STATS["Frenzy"] == ((c.NO_FRENZY_STAT,), "_main_no_frenzy")
    # (Eviscerate's while-in-use stat stays out until a side skill's hits feed the charge model: POE2T31341)
    assert all("cannot_gain_frenzy_charges_during_skill" not in v[0] for v in c.NO_GEN_STATS.values())
    assert c.NO_GEN_STATS["Power"][0] == ("skill_cannot_generate_power_charges",)
    assert c.NO_GEN_STATS["Endurance"][0] == ("skill_cannot_generate_endurance_charges",)


def test_each_kind_blocks_only_its_own_hit_lines():
    for kind, (ids, key) in c.NO_GEN_STATS.items():
        line = f"Gain a {kind} Charge on Critical Hit"
        stats = {**BASE, key: ids[-1]}
        got = c._charge_rate(line, kind, stats)
        assert got[0] == 0.0 and ids[-1] in got[1] and f"can't generate {kind} Charges" in got[1]
        assert c._charge_rate(line, kind, BASE)[0] == 1.5  # (without the stat: 3 hits/s x 50%)
        for other in {"Frenzy", "Power", "Endurance"} - {kind}:  # (another kind's line still counts)
            assert c._charge_rate(f"Gain a {other} Charge on Critical Hit", other, stats)[0] == 1.5


def test_events_that_are_not_the_main_skills_hits_still_count():
    stats = {**BASE, "_main_no_endurance": "skill_cannot_generate_endurance_charges"}
    assert c._charge_rate("20% chance to gain an Endurance Charge when you Block", "Endurance", stats)[0] > 0
