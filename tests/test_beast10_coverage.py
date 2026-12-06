"""BEAST10 (5 Dec 2026): coverage closures in BEAST's ground (ledger/entries/models-beast10.yaml). Engine-free."""
import math

import pytest

from builder.ledger.coverage import stat_covered, stat_entries
from builder.search import conditions, models

SKILLS = '''skills["HyenaCompanionMelee"] = {
	name = "Basic Attack",
	statSets = {
		[1] = {
			constantStats = {
				{ "maim_on_hit_%", 25 },
			},
		},
	}
}
skills["WolfLeap"] = {
	name = "Leap",
	stats = {
		"global_maim_on_hit",
	},
}
skills["HyenaWhoop"] = {
	name = "Whoop",
}
skills["HyenaCacklePlayer"] = {
	name = "Cackling Companions",
	minionList = {
		"HyenaMinion",
	},
}
'''
MINIONS = '''minions["HyenaMinion"] = {
	name = "Cackling Companion",
	skillList = {
		"NoDataSkill",
		"HyenaCompanionMelee",
		"HyenaWhoop",
	},
	modList = {
	},
}
minions["Mongrel"] = {
	name = "Chaw Mongrel",
	skillList = {
		"HyenaWhoop",
		"WolfLeap",
	},
	modList = {
		-- MonsterMaimOnHit [global_maim_on_hit = 1]
	},
}
minions["Nymph"] = {
	name = "Plague Nymph",
	skillList = {
		"HyenaWhoop",
	},
	modList = {
		-- MonsterMaimOnHitChance [maim_on_hit_% = 25]
	},
}
'''


@pytest.fixture
def data():
    return models.minion_maim_data({"skills": SKILLS, "minions": MINIONS})


def test_minion_maim_data_reads_skills_flags_and_monster_mods(data):
    assert data["skills"] == {"HyenaCompanionMelee": 0.25, "WolfLeap": 1.0}
    assert data["summons"]["HyenaCacklePlayer"] == ["HyenaMinion"]
    assert data["minions"]["Mongrel"]["chance"] == 1.0 and data["minions"]["Nymph"]["chance"] == 0.25
    assert data["minions"]["HyenaMinion"]["chance"] == 0.0


def test_minion_maim_chance_at_the_counted_skill(data):
    # a gem's minion: its first listed skill PoB has data for (NoDataSkill skipped, as CalcActiveSkill)
    assert models.minion_maim_chance("HyenaCacklePlayer", None, data=data)[0] == pytest.approx(0.25)
    # a monster gem: the chosen skill (2nd usable: WolfLeap 100%) else the first (Whoop: none) + its own mod
    assert models.minion_maim_chance("SummonBeastPlayer", "Nymph", data=data) == (
        pytest.approx(0.25), "the monster's own Maim mod 25% (the first listed skill, LOW)")
    assert models.minion_maim_chance("SummonBeastPlayer", "Mongrel", 2, data=data)[0] == 1.0
    assert models.minion_maim_chance("SummonBeastPlayer", "Mongrel", 1, data=data)[0] == 1.0  # (its own mod)
    assert models.minion_maim_chance("Nothing", None, data=data) == (0.0, "")


def test_minion_maim_uptime_from_the_side_minion_rows(data):
    groups = [{"index": 3, "skills": [{"name": "Cackling Companions", "id": "HyenaCacklePlayer"}]},
              {"index": 4, "skills": [{"name": "Tamed Companion", "id": "SummonBeastPlayer", "minion": "Mongrel"}]}]
    rows = [{"index": (3, "minions"), "name": "Cackling Companions" + conditions.SIDE_MINION_LABEL, "hits": 2.0}]
    up, how = models.minion_maim_uptime(rows, groups, data=data)
    assert up == pytest.approx(1 - 0.75 ** 8)
    assert "Cackling Companions's minions" in how and "25% a hit" in how and "4 s each" in how
    rows.append({"index": 4, "name": "Tamed Companion" + conditions.SIDE_MINION_LABEL, "hits": 0.5})
    assert models.minion_maim_uptime(rows, groups, data=data)[0] == pytest.approx(1.0)
    # no hits, an unknown group, or no Maim: None
    assert models.minion_maim_uptime([{**rows[0], "hits": 0}], groups, data=data) is None
    assert models.minion_maim_uptime(rows, [], data=data) is None


def test_joined_maim_is_independent():
    assert models.joined_maim(None, None) is None
    assert models.joined_maim((0.5, "a"), None) == (0.5, "a")
    assert models.joined_maim(None, (0.4, "b")) == (0.4, "b")
    up, how = models.joined_maim((0.5, "a"), (0.4, "b"))
    assert up == pytest.approx(0.7) and how == "a; with b"


class _Build:
    def __init__(self, skills, groups):
        self.skills, self.groups = skills, groups

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": [{**s, "levelStats": s.get("own", {})} if kw.get("levelStats") else s for s in self.skills]}
        if name == "groups":
            return {"groups": self.groups, "mainSocketGroup": 1}
        raise AssertionError(name)


class _Cond:
    main_skill = "Chaotic Surge"

    def __init__(self, build):
        self.build, self.seen = build, None

    def _on_hit_events(self, found, stats, main_types, side_rows, main_index, attacks_only):
        self.seen = (found, attacks_only)
        return [(1.0 - c, 1.0) for _, _, c in found], [f"{n}: {c:.0%} a hit, 1.00 hits/s" for n, _, c in found]


def test_more_maim_reads_the_skills_own_flag_and_the_minions(monkeypatch):
    build = _Build([{"name": "Chaotic Surge", "group": 1}, {"name": "Brambles", "group": 2,
                                                             "own": {models.MINION_MAIM_FLAG: 1}}],
                   [{"index": 5, "skills": [{"name": "Azmerian Wolf", "id": "SummonAzmerianWolfPlayer"}]}])
    cond = _Cond(build)
    stats = {"_side_rows": [], "_side_minion_rows": []}
    up, how = models.more_maim(cond, stats, {"Attack"}, [], None)
    assert cond.seen == ([("Brambles", 2, 1.0)], False) and up == pytest.approx(1.0) and "skills' own Maim" in how
    # joined to the support's; nothing new: None (the caller keeps the support's)
    assert models.more_maim(cond, stats, {"Attack"}, [], (0.2, "support"))[1].startswith("support; with ")
    build.skills = [{"name": "Chaotic Surge", "group": 1}]
    assert models.more_maim(cond, stats, {"Attack"}, [], (0.2, "support")) is None
    # the minions' (the real PoB data: the Azmerian Wolf's Basic Attack 100%)
    stats["_side_minion_rows"] = [{"index": (5, "minions"), "name": "Azmerian Wolf (minions)", "hits": 0.1}]
    up, how = models.more_maim(cond, stats, {"Attack"}, [], None)
    assert up == pytest.approx(0.4) and "Azmerian Wolf's minions" in how


def test_real_pob_data_carriers():
    d = models.minion_maim_data()
    assert models.minion_maim_chance("HyenaCacklePlayer", None, data=d)[0] == pytest.approx(0.25)
    assert models.minion_maim_chance("SummonAzmerianWolfPlayer", None, data=d)[0] == pytest.approx(1.0)
    assert models.minion_maim_chance("SummonBeastPlayer", "Metadata/Monsters/ChawMongrel/ChawMongrel", data=d)[0] == 1.0
    for sid in ("TriggeredBrambleslamPlayer", "TriggeredCaltropsPlayer", "SpearfieldPlayer"):
        assert d["skills"][sid] == 1.0


def test_maim_stats_are_covered():
    covered = stat_entries()
    assert stat_covered(covered, "maim_on_hit_%", "Basic Attack") == ("model", "model-beast10-minion-maim")
    assert stat_covered(covered, "global_maim_on_hit", "Brambles") == ("model", "model-beast10-skill-own-maim")


def test_minion_hit_breaks_reads_the_bears_maul():
    groups = [{"index": 7, "skills": [{"name": "Wild Protector", "id": "WildProtectorPlayer"}]},
              {"index": 8, "skills": [{"name": "Cackling Companions", "id": "HyenaCacklePlayer"}]}]
    rows = [{"index": (7, "minions"), "name": "Wild Protector (minions)", "hits": 1.5},
            {"index": (8, "minions"), "name": "Cackling Companions (minions)", "hits": 4.0}]
    seen = []
    out = models.minion_hit_breaks(rows, groups, lambda g, a: seen.append((g, a)) or 2000.0)
    assert seen == [(7, 1)] and len(out) == 1  # (the hyenas' Basic Attack breaks nothing)
    name, rate, how = out[0]
    assert name == "Wild Protector's CompanionBearMaul" and rate == pytest.approx(0.05 * 2000 * 1.5)
    assert "5% of its hit damage" in how and "PoB maps no such stat" in how
    assert models.minion_hit_breaks(rows, groups, lambda g, a: 0.0)[0][1] == 0.0


def test_bear_slam_model_adds_the_slam_less_the_maul_time():
    slam = {"AverageDamage": 5000.0, "Cooldown": 5.0, "CastRate": 1.25}
    dps, mods, notes = models.bear_slam_model(slam, 400.0, True)
    full = 1 / 1.25
    standing = full * (0.8 - 0.5) / 0.8
    assert dps == pytest.approx(1000.0 - 400.0 * standing / 5.0)
    assert len(mods) == 1 and notes[0]["entry"] == models.BEAR_SLAM_ENTRY and "moving" in notes[0]["basis"]
    assert f"{1000.0 - 400.0 * full / 5.0:,.1f}" in notes[0]["basis"]
    # alive share; not counted by the score; no hit
    assert models.bear_slam_model(slam, 400.0, True, 0.5)[0] == pytest.approx(dps / 2)
    assert models.bear_slam_model(slam, 400.0, False) [0] == 0.0
    assert models.bear_slam_model({}, 400.0, True)[1] == []


def test_bear_and_wolf_stats_are_covered():
    covered = stat_entries()
    assert stat_covered(covered, "armour_break_damage_%_dealt_as_armour_break", "Maul")[1] == "model-beast10-minion-break"
    for stat in ("bear_skills_additional_base_attack_time_when_performing_from_standing_stance",
                 "base_life_leech_from_any_attack_damage_permyriad"):
        assert stat_covered(covered, stat, "Slam") == ("model", "model-beast10-bear-slam")
    assert stat_covered(covered, "suppress_weapon_surges", "Leap Slam")[1] == "gem-stat-beast10-wolf-leap-no-surges"
