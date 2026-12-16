"""ROLES1: every skill group gets a role from the build (damage / trigger / buff / defence), its light supports ranked by
it; no group is marked pure utility by the tool (THE USER, 15 Dec ~23:15-23:30). Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gems as gems_mod
from builder.search import roles

# the run1 skills' game types (data/pob-bb52d6b368-d10-f8cdfed8/gems.json, 1.0 build 27404403)
DATA = {
    "Sandblast": {"skillTypes": ["Area", "Attack", "CanGainGlory", "CreatesSandDisk", "Damage", "Duration",
                                 "HasUsageCondition", "Melee", "MeleeSingleTarget", "Physical", "Sustained"],
                  "description": "Build Glory by Hitting enemies with Attacks. When you have maximum Glory, whip up a "
                                 "deadly Sand Disk", "support": False},
    "Cast on Charm Use": {"skillTypes": ["AttackInPlace", "Buff", "GeneratesEnergy", "HasReservation", "Meta",
                                         "OngoingSkill", "Persistent", "Triggers"],
                          "description": "While active, gains Energy when one of your Charms is used and triggers "
                                         "socketed Spells on reaching maximum Energy.", "support": False},
    "Raise Shield": {"skillTypes": ["ActiveBlock", "Area", "Attack", "CanCancelActions", "Channel", "Damage", "Melee",
                                    "RequiresShield"],
                     "description": "Raise your Shield to Block all incoming Blockable hits. Release immediately after "
                                    "Blocking when an enemy is close to perform a Shield Bash", "support": False},
    "Into the Breach": {"skillTypes": ["AttackInPlace", "Buff", "GeneratesRemnants", "HasReservation", "OngoingSkill",
                                       "Persistent"],
                        "description": "Create a Breach around you, allowing you to see nearby Flames of Chayula.",
                        "support": False},
    "Blasphemy": {"skillTypes": ["Area", "Aura", "Buff", "HasReservation", "IsBlasphemy", "Meta", "Persistent"],
                  "description": "Turn socketed Curse skills into vile Auras", "support": False},
    "Dominate": {"skillTypes": ["AppliesCurse", "Area", "Minion", "Spell"], "description": "Curse all targets",
                 "support": False},
    "Hand of Chayula": {"skillTypes": ["Area", "Attack", "Chaos", "Damage", "Melee", "Meta", "Palm"],
                        "description": "Dash to an enemy and Strike them, triggering socketed Marks with increased "
                                       "effect and applying socketed Curses with increased duration.", "support": False},
    "Sniper's Mark": {"skillTypes": ["Cooldown", "Duration", "Mark", "Triggerable"], "description": "Mark a target.",
                      "support": False},
    "Tamed Companion": {"skillTypes": ["Companion", "CreatesCompanion", "CreatesMinion", "Minion", "Persistent"],
                        "description": "Summon a Reviving Beast Companion to aid you in combat.", "support": False},
    "Mystery Step": {"skillTypes": ["Movement", "Travel"], "description": "Move somewhere.", "support": False},
    # supports
    "Heightened Curse": {"support": True, "description": "Supports Curse Skills, increasing the effect of Curses."},
    "Brutality": {"support": True, "description": "Supports Attacks, causing them to deal only Physical damage."},
    "Shield Wall": {"support": True, "description": "Supports skills that Block, raising Block chance."},
}


def group(index, *names, full=False, main=False):
    return {"index": index, "enabled": True, "main": main, "fullDPS": full, "fromItem": False, "label": "",
            "gems": [{"name": n, "support": DATA[n]["support"], "enabled": True} for n in names], "skills": []}


def test_each_run1_skill_has_a_combat_role():
    got = {n: set(roles.gem_roles(DATA[n])) for n in DATA if not DATA[n]["support"]}
    assert roles.DAMAGE in got["Sandblast"]
    assert roles.TRIGGER in got["Cast on Charm Use"]
    assert {roles.DAMAGE, roles.DEFENCE} <= got["Raise Shield"]
    assert roles.BUFF in got["Into the Breach"]
    assert {roles.TRIGGER, roles.BUFF} <= got["Blasphemy"]
    assert roles.BUFF in got["Dominate"]
    assert {roles.DAMAGE, roles.TRIGGER} <= got["Hand of Chayula"]
    assert roles.BUFF in got["Sniper's Mark"]
    assert roles.DAMAGE in got["Tamed Companion"]


def test_a_group_no_role_reads_is_a_candidate_for_the_user_never_utility():
    groups = [group(1, "Sandblast"), group(2, "Mystery Step"), group(3, "Hand of Chayula", "Sniper's Mark")]
    cand = roles.candidates(groups, DATA)
    assert [c["group"] for c in cand] == [2]
    assert "Movement" in cand[0]["checked"][0]


def test_relevance_reads_the_groups_own_keywords():
    blas = group(1, "Blasphemy", "Dominate")
    assert roles.relevance(blas, DATA, "Heightened Curse") > roles.relevance(blas, DATA, "Brutality")
    shield = group(2, "Raise Shield")
    assert roles.relevance(shield, DATA, "Shield Wall") > 0


class StandIn:
    """A Gems with just what light_role / role_ranked read."""

    def __init__(self, deltas=None, defence=None):
        self.ctx = SimpleNamespace(gems={k: v for k, v in DATA.items() if k != "Cast on Charm Use"},
                                   all_gems={"Cast on Charm Use": DATA["Cast on Charm Use"]})
        self.build = SimpleNamespace(score=10.0, model_gem=None, objective=SimpleNamespace(full=True),
                                     gem_deltas=lambda cases: [(10.0 + (deltas or {}).get(c["gem"], 0.0), {})
                                                               for c in cases],
                                     call=self._call)
        self.defence = defence or {}

    def _call(self, method, **kw):
        if method == "stats":
            return {k: 100.0 for k in kw["fields"]}
        if method == "gemDeltas":
            return {"results": [{"BlockChance": 100.0 + self.defence.get(c["gem"], 0.0)} for c in kw["cases"]]}
        raise KeyError(method)

    _role_gems = gems_mod.Gems._role_gems
    light_role = gems_mod.Gems.light_role
    role_ranked = gems_mod.Gems.role_ranked

    def _reservation_adders(self, group, options):
        return set()

    def gem_cost(self, name):
        return 0.0


def test_light_role_by_what_the_build_counts():
    g = StandIn()
    assert g.light_role(group(1, "Sandblast", full=True)) == roles.DAMAGE
    assert g.light_role(group(2, "Sandblast")) == roles.BUFF  # (damage not counted: ranked by the whole build)
    assert g.light_role(group(3, "Raise Shield")) == roles.DEFENCE
    assert g.light_role(group(4, "Cast on Charm Use")) == roles.BUFF  # (granted: read from all_gems)
    assert g.light_role(group(5, "Cast on Charm Use", full=True)) == roles.DAMAGE  # (its spell counted)
    assert g.light_role(group(6, "Blasphemy", "Dominate")) == roles.BUFF


def test_role_ranked_damage_reads_the_what_if():
    g = StandIn(deltas={"Brutality": 2.0, "Shield Wall": 0.5})
    order = g.role_ranked(group(1, "Sandblast", full=True), roles.DAMAGE, 2, ["Heightened Curse", "Shield Wall",
                                                                                  "Brutality"])
    assert order[:2] == ["Brutality", "Shield Wall"]


def test_role_ranked_defence_reads_the_defence_fields():
    g = StandIn(defence={"Shield Wall": 5.0})
    order = g.role_ranked(group(1, "Raise Shield"), roles.DEFENCE, 2, ["Brutality", "Heightened Curse", "Shield Wall"])
    assert order[0] == "Shield Wall"


def test_role_ranked_buff_puts_the_relevant_support_first():
    g = StandIn()
    order = g.role_ranked(group(1, "Blasphemy", "Dominate"), roles.BUFF, 3, ["Brutality", "Shield Wall",
                                                                              "Heightened Curse"])
    assert order[0] == "Heightened Curse"


def test_roles_off_restores_the_old_light_order(monkeypatch):
    monkeypatch.setattr(roles, "ROLES_ON", False)
    assert StandIn().light_role(group(1, "Sandblast", full=True)) is None


def required_search(skills):
    from builder.search import inner

    s = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(require=SimpleNamespace(skills=skills))),
                        build=SimpleNamespace(ctx=SimpleNamespace(gems={k: v for k, v in DATA.items()
                                                                        if k != "Cast on Charm Use"},
                                                                  all_gems={"Cast on Charm Use":
                                                                            DATA["Cast on Charm Use"]})))
    return lambda g: inner.Search.required_damage_group(s, g)


def test_a_required_damaging_skill_stays_in_full_dps():
    keep = required_search(["Sandblast"])
    assert keep(group(1, "Sandblast"))
    assert not keep(group(2, "Raise Shield"))  # (not required)
    assert not keep(group(3, "Sandblast", main=True))  # (the main is the main's)


def test_a_required_buff_is_not_forced_into_full_dps():
    keep = required_search(["Into the Breach", "Cast on Charm Use"])
    assert not keep(group(1, "Into the Breach"))
    assert keep(group(2, "Cast on Charm Use"))  # (a trigger: scored through the spell it triggers)


def test_required_damage_in_switch(monkeypatch):
    from builder.search import inner

    monkeypatch.setattr(inner, "REQUIRED_DAMAGE_IN", False)
    assert not required_search(["Sandblast"])(group(1, "Sandblast"))
