"""SEARCH61 (RAMP11's question; the manager's 12:33 4 Dec ruling): a build's main skill is the author's own pick in the main
group (PoB's mainActiveSkill: the bridge's facts give its gem as mainActiveGem), not the group's first active gem, with
POE2_MAIN_AUTHOR_PICK. Pure: facts as the bridge gives them."""
from builder.request import constraints


def _facts(pick, gems=("Cast on Critical", "Skyfall")):
    group = {"main": True, "mainActiveGem": pick,
             "gems": [{"name": n, "enabled": True, "support": False} for n in gems]
             + [{"name": "Spell Cascade", "enabled": True, "support": True}]}
    return {"skillGroups": [{"main": False, "gems": [{"name": "Frost Darts", "enabled": True, "support": False}]}, group]}


def test_off_names_the_first_active_gem(monkeypatch):
    monkeypatch.setattr(constraints, "AUTHOR_PICK", False)
    assert constraints.main_skill(_facts("Skyfall")) == "Cast on Critical"


def test_on_names_the_authors_pick(monkeypatch):
    monkeypatch.setattr(constraints, "AUTHOR_PICK", True)
    assert constraints.main_skill(_facts("Skyfall")) == "Skyfall"  # (5b81ee7c0b's shape)
    assert constraints.main_skill(_facts("Cast on Critical")) == "Cast on Critical"  # (the meta itself picked)


def test_a_pick_outside_the_groups_active_gems_keeps_the_first(monkeypatch):
    monkeypatch.setattr(constraints, "AUTHOR_PICK", True)
    assert constraints.main_skill(_facts(None)) == "Cast on Critical"  # (older bridge: no field)
    assert constraints.main_skill(_facts("Spell Cascade")) == "Cast on Critical"  # (a support: not a main)
    assert constraints.main_skill(_facts("Tawhoa's Vengeance")) == "Cast on Critical"  # (no such gem in the group)


def test_the_switch_defaults_on():
    # (SEARCH64: ON by default on the manager's 16:41 5 Dec approval; POE2_MAIN_AUTHOR_PICK=0 turns it off)
    src = open(constraints.__file__, encoding="utf-8").read()
    assert 'os.environ.get("POE2_MAIN_AUTHOR_PICK", "1") != "0"' in src
