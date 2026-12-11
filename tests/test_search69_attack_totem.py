"""SEARCH69 (COV76's bt2 via the manager 9 Dec 05:37): Ancestral Warrior Totem's spirits use a socketed Attack, so the
search sockets one (Gems.attack_totem_round), and a named main that deals none of the DPS is a WARNING (run.named_main_zero).
Pure. Real PoB: probe POE2T16925 (scratch/search68/probes/awt69.py): 0 DPS -> Earthquake socketed, main DPS 12 at setup."""
from builder.search import gems as gems_mod
from builder.search.gems import Gems
from builder.search.run import named_main_zero

GEMS = {
    "Ancestral Warrior Totem": {"skillTypes": ["Meta", "SummonsTotem", "Melee"], "weaponTypes": ["One Hand Mace"]},
    "Boneshatter": {"skillTypes": ["Attack", "Melee", "Totemable"], "weaponTypes": ["One Hand Mace", "Two Hand Mace"]},
    "Leap Slam": {"skillTypes": ["Attack", "Totemable", "Cooldown"], "weaponTypes": ["One Hand Mace"]},
    "Herald of Ice": {"skillTypes": ["Attack", "Totemable", "Persistent"], "weaponTypes": ["One Hand Mace"]},
    "Spear Stab": {"skillTypes": ["Attack", "Totemable"], "weaponTypes": ["Spear"]},
    "Mace Strike": {"skillTypes": ["Attack", "Melee"], "weaponTypes": ["One Hand Mace"]},  # (not Totemable)
    "Fireball": {"skillTypes": ["Spell", "Totemable"]},
    "Close Combat": {"support": True, "skillTypes": ["Attack", "Totemable"], "weaponTypes": ["One Hand Mace"]},
}


def test_the_attacks_the_totem_can_hold_follow_pobs_rule():
    g = object.__new__(Gems)
    g.ctx = type("Ctx", (), {"gems": GEMS})()
    assert g.attack_totem_attacks("Ancestral Warrior Totem") == ["Boneshatter"]
    assert "Ancestral Warrior Totem" in gems_mod.ATTACK_TOTEMS


def test_a_named_main_with_no_dps_of_its_own_is_a_warning():
    assert "WARNING" in named_main_zero("Ancestral Warrior Totem", {"dps": 35629.0, "main_dps": 0.0})
    assert named_main_zero(None, {"dps": 35629.0, "main_dps": 0.0}) is None  # (the search chose the main)
    assert named_main_zero("Boneshatter", {"dps": 35629.0, "main_dps": 1200.0}) is None
    assert named_main_zero("Boneshatter", {"dps": 0.0, "main_dps": 0.0}) is None  # (no damage at all: a reason already)


class _TotemBuild:
    """(SEARCH70) A main Boneshatter group; socketed in Ancestral Warrior Totem it scores `totem_gain` higher."""

    def __init__(self, totem_gain):
        self.gain, self.score = totem_gain, 1.0
        self.gems = [{"name": "Boneshatter", "level": 20, "quality": 0, "support": False},
                     {"name": "Close Combat", "level": 20, "quality": 0, "support": True}]

    def main_group(self):
        return {"index": 1, "main": True, "fromItem": False, "gems": self.gems}

    def set_group(self, index, gems):
        self.gems = [{**g, "support": g["name"] == "Close Combat"} for g in gems]
        self.score = 1.0 + (self.gain if self.gems[0]["name"] == "Ancestral Warrior Totem" else 0.0)

    def snapshot(self):
        return {"gems": [dict(g) for g in self.gems], "score": self.score}

    def restore(self, snap):
        self.gems, self.score = [dict(g) for g in snap["gems"]], snap["score"]


def _proposer(monkeypatch, gain):
    build = _TotemBuild(gain)
    g = object.__new__(Gems)
    g.build, g.resolve, g.left_out, g.required_supports, g.shortlist = build, None, {}, set(), []
    g.ctx = type("Ctx", (), {"gems": GEMS, "allowed_gem": staticmethod(lambda n: True)})()
    for attr, fn in {"budget_left": lambda: 0.0, "usage_stats": lambda: None, "usable_level": lambda n: 20,
                     "_offered": lambda n, left, usage: True, "choose_active_skill": lambda: None}.items():
        monkeypatch.setattr(g, attr, fn, raising=False)
    return g, build


def test_a_main_mace_attack_is_tried_in_the_totem_and_kept_when_it_scores(monkeypatch):
    monkeypatch.delenv(gems_mod.ATTACK_TOTEM_PROPOSE_SWITCH, raising=False)
    g, build = _proposer(monkeypatch, 0.3)
    assert g.totem_round(float("inf")) is True
    assert [x["name"] for x in build.gems] == ["Ancestral Warrior Totem", "Boneshatter", "Close Combat"]


def test_a_totem_that_scores_no_better_goes_back(monkeypatch):
    monkeypatch.delenv(gems_mod.ATTACK_TOTEM_PROPOSE_SWITCH, raising=False)
    g, build = _proposer(monkeypatch, -0.2)
    assert g.totem_round(float("inf")) is False
    assert [x["name"] for x in build.gems] == ["Boneshatter", "Close Combat"]
    assert "scored no better" in g.left_out["Ancestral Warrior Totem"]
