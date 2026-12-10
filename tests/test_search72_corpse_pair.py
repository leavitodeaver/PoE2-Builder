"""(SEARCH72; the manager's ruling 10 Dec 05:17 on BUILDTEST3's bt14) A corpse main with no corpse supply gets Sacrifice
+ an undead minion tried as ONE candidate, real trials, kept by the build's score. Gems.corpse_pair_option / commit."""
from types import SimpleNamespace

from builder.search import gems as gems_module
from builder.search.gems import Gems

GEMS = {
    "Detonate Dead": {"support": False, "skillTypes": ["Spell", "TargetsDestructibleCorpses"]},
    "Raise Zombie": {"support": False, "skillTypes": ["Spell", "TargetsDestructibleCorpses"]},
    "Spark": {"support": False, "skillTypes": ["Spell"]},
    "Sacrifice": {"support": False, "skillTypes": ["Buff", "Persistent"]},
    "Skeletal Warrior": {"support": False, "skillTypes": ["CreatesMinion", "CreatesUndeadMinion", "Persistent"]},
    "Skeletal Sniper": {"support": False, "skillTypes": ["CreatesMinion", "CreatesUndeadMinion", "Persistent"]},
    "Wolf Pack": {"support": False, "skillTypes": ["CreatesMinion", "Persistent"]},
}


def make(main="Detonate Dead", supply=False, banned=(), spirit=30.0):
    state = {"groups": [{"index": 1, "main": True, "fromItem": False, "label": "",
                         "gems": [{"name": main, "support": False}]}]}

    def score_of():
        names = {g["gems"][0]["name"] for g in state["groups"]}
        return 1.0 + (2.0 if {"Sacrifice", "Skeletal Warrior"} <= names else 0.0) + (
            0.5 if {"Sacrifice", "Skeletal Sniper"} <= names else 0.0)

    def set_group(gems, label):
        g = {"index": len(state["groups"]) + 1, "main": False, "fromItem": False, "label": label,
             "gems": [{"name": gems[0]["name"], "support": False}]}
        state["groups"].append(g)
        return g

    build = SimpleNamespace(groups=lambda: state["groups"], set_group=set_group,
                            snapshot=None, restore=lambda snap: state.update(groups=[dict(g) for g in snap]),
                            worse=lambda before: False, gem_deltas=lambda cases, skip_ehp: [(0, {}) for _ in cases])
    g = SimpleNamespace(build=build, ctx=SimpleNamespace(gems=GEMS), resolve=None,
                        usage_stats=lambda: {}, _offered=lambda n, left, usage: n not in banned,
                        usable_level=lambda n: 20, corpse_offered=lambda present: supply,
                        persistent_gem=lambda n: [{"name": n, "level": 20}])
    g.corpse_main = lambda groups: Gems.corpse_main(g, groups)
    g.trial_corpse_pair = lambda a, b: Gems.trial_corpse_pair(g, a, b)
    return g, state, score_of, spirit


class Build(SimpleNamespace):
    @property
    def score(self):
        return self._score()


def wire(g, state, score_of, spirit, monkeypatch):
    b = g.build
    g.build = Build(**vars(b), _score=score_of, stats={"SpiritUnreserved": spirit})
    monkeypatch.setattr(gems_module, "takeback_snapshot", lambda build: [dict(x) for x in state["groups"]])
    monkeypatch.setattr(gems_module, "gem_group_limit", lambda build: 9)
    return g


def test_the_pair_with_the_best_score_is_offered_and_kept(monkeypatch):
    g = wire(*make(), monkeypatch)
    score, pair = Gems.corpse_pair_option(g, g.build.groups(), {"Detonate Dead"}, 100.0, 0)
    assert pair == ("Sacrifice", "Skeletal Warrior") and score == 3.0
    assert len(g.build.groups()) == 1  # (every trial taken back)
    assert Gems.commit_corpse_pair(g, pair, 1.0, None) is True
    assert [x["gems"][0]["name"] for x in g.build.groups()] == ["Detonate Dead", "Sacrifice", "Skeletal Warrior"]


def test_never_without_a_corpse_main_with_a_supply_a_ban_or_the_switch_off(monkeypatch):
    for kwargs in ({"main": "Spark"}, {"main": "Raise Zombie"}, {"supply": True}, {"banned": ("Sacrifice",)}):
        g = wire(*make(**kwargs), monkeypatch)
        assert Gems.corpse_pair_option(g, g.build.groups(), {g.build.groups()[0]["gems"][0]["name"]}, 100.0, 0) is None
    monkeypatch.setenv("POE2_SEARCH_CORPSE_PAIR", "0")
    g = wire(*make(), monkeypatch)
    assert Gems.corpse_pair_option(g, g.build.groups(), {"Detonate Dead"}, 100.0, 0) is None


def test_a_pair_short_of_spirit_isnt_offered_and_non_undead_minions_arent_tried(monkeypatch):
    g = wire(*make(spirit=-5.0), monkeypatch)
    assert Gems.corpse_pair_option(g, g.build.groups(), {"Detonate Dead"}, 100.0, 0) is None
    tried = {tuple(x["pair"]) for x in g.corpse_pair_log}
    assert ("Sacrifice", "Wolf Pack") not in tried and ("Sacrifice", "Skeletal Warrior") in tried


def test_the_real_data_has_undead_persistent_minions():
    from builder.data import GameData

    undead = [g["name"] for g in GameData().gems if not g.get("support")
              and {"CreatesUndeadMinion", "Persistent"} <= set(g.get("skillTypes") or ())]
    assert "Skeletal Warrior" in undead and "Sacrifice" not in undead
