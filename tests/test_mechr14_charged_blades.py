"""MECHR14 (the manager 01:47 row 1): a charged Buried Blades set (Blade Plunge's Lightning Bolts, Buried Blade's /
Blades of the Blackguard's Charged Blades) needs the build's own Chaining Lightning beams: no maker -> not a choice."""

from types import SimpleNamespace

from builder.search import mechr1
from builder.search.gems import Gems

SKILLS = '''skills["LightningArrowPlayer"] = {
	statSets = {
		[1] = { stats = { "is_source_of_chaining_lightning_damage", }, },
	},
}
skills["TriggeredBladePillarPlayer"] = {
	statSets = {
		[2] = { label = "Charged Blades", stats = { "is_source_of_chaining_lightning_damage", }, },
	},
}
skills["SummonStormMagePlayer"] = {
	minionList = {
		"StormMage",
	},
}
skills["SummonZombiePlayer"] = {
	minionList = {
		"Zombie",
	},
}
skills["ArcMageMinion"] = {
	stats = { "is_source_of_chaining_lightning_damage", },
}
skills["BladePlungePlayer"] = {
	stats = { "fissures_nova", },
}
'''
MINIONS = '''minions["StormMage"] = {
	skillList = {
		"ArcMageMinion",
	},
}
minions["Zombie"] = {
	skillList = {
		"ZombieSlam",
	},
}
'''


def test_chain_sources_from_data():
    found = mechr1.chain_sources({"act.lua": SKILLS, "Minions.lua": MINIONS})
    assert found == {"LightningArrowPlayer", "ArcMageMinion", "SummonStormMagePlayer"}  # (Blades' own: need a charge)


def test_beam_makers_from_groups():
    src = frozenset({"LightningArrowPlayer"})
    groups = [{"gems": [{"name": "Blade Plunge", "skillId": "BladePlungePlayer"}],
               "skills": [{"name": "Buried Blade", "id": "TriggeredBladePillarPlayer"}]},
              {"enabled": False, "gems": [{"name": "Lightning Arrow", "skillId": "LightningArrowPlayer"}]}]
    assert mechr1.beam_makers(groups, src) == []  # (a disabled group makes no beams)
    groups[1]["enabled"] = True
    assert mechr1.beam_makers(groups, src) == ["Lightning Arrow"]
    groups[1]["gems"][0]["enabled"] = False
    assert mechr1.beam_makers(groups, src) == []


def test_charged_set_note():
    assert mechr1.charged_set_note("Earthrend", []) == []
    none = mechr1.charged_set_note("Blade Plunge", [], "Lightning Bolts")
    assert none[0]["set_never"] == ["Lightning Bolts"] and none[0]["entry"] == mechr1.CHARGED_ENTRY
    some = mechr1.charged_set_note("Buried Blade", ["Lightning Arrow"], "Charged Blades")
    assert "set_never" not in some[0] and some[0]["confidence"] == "LOW"
    # (MISSING10 U73) Blade Plunge's bolts are added to the plunge (missing10.charged_plunge), never scored in its place
    added = mechr1.charged_set_note("Blade Plunge", ["Lightning Arrow"], "Lightning Bolts")
    assert added[0]["set_never"] == ["Lightning Bolts"] and "Lightning Arrow" in added[0]["basis"]
    assert mechr1.charged_set_note("Buried Blade", [])[0]["set_never"] == ["Charged Blades"]


def test_never_sets_reads_set_never():
    group = {"mainActiveSkill": 1, "skills": [{"statSets": ["Blade Plunge", "Explosion", "Lightning Bolts",
                                                            "Blood Ground", "Sand Disks"]}]}
    stub = SimpleNamespace(assumptions=SimpleNamespace(active=mechr1.charged_set_note("Blade Plunge", [])))
    assert Gems.never_sets(stub, group) == {(1, "Lightning Bolts")}
    stub.assumptions.active = mechr1.charged_set_note("Blade Plunge", ["Arc"])  # (MISSING10 U73: the bolts are added)
    assert Gems.never_sets(stub, group) == {(1, "Lightning Bolts")}


def test_beam_makers_once_each():  # (POE2T31215: a gem and its group's skill row named it twice)
    src = frozenset({"LightningArrowPlayer"})
    groups = [{"gems": [{"name": "Lightning Arrow", "skillId": "LightningArrowPlayer"}],
               "skills": [{"name": "Lightning Arrow", "id": "LightningArrowPlayer"}]}]
    assert mechr1.beam_makers(groups, src) == ["Lightning Arrow"]
