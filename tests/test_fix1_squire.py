"""(FIX1) What was seen in game on 30 Dec 2026 about the Squire and other companions, held as rules. No PoB: stand-in builds only,
none of them a real player's."""
from types import SimpleNamespace

import pytest

from builder import ROOT, rules10
from builder.search import conditions, squire, usage


@pytest.fixture(autouse=True)
def rules_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(usage, "usage_rules", lambda build: build.rules)


def _set(label, hit, rate=1.0, **more):
    return {"label": label, "AverageDamage": hit, "CastRate": rate, "Speed": rate, **more}


class HisBuild:
    """A Squire with `skills` ({name: (types, sets)}) in group 2, the last of them his weapon's own attack."""

    def __init__(self, swing=60.0):
        self.skills, self.rules, self.gems = {}, {}, {}
        self.ctx = SimpleNamespace(gems=self.gems, any_gems=self.gems, request=None)
        self.swing = swing

    def give(self, name, types, hit, combo=0, **row):
        self.skills[name] = (types, [_set(name, hit, **row)])
        self.gems[name] = {"skillTypes": types}
        self.rules[name] = {"usageCondition": bool(combo), "stats": {"base_skill_required_number_of_combo_stacks": combo} if combo else {}}
        return self

    def groups(self):
        return [{"index": 2, "enabled": True, "gems": [{"name": n} for n in ("Summon Squire", *self.skills)]}]

    def call(self, method, **kw):
        if method == "companionSkills":
            rows = [{"id": n, "name": n, "types": t, "sets": s} for n, (t, s) in self.skills.items()]
            if self.swing:
                rows.append({"id": "Melee2HSwordPlayer", "name": "Sword Slash", "types": ["Attack", "Melee", "Area"],
                             "sets": [_set("Strike", self.swing), _set("Shockwave", 999.0)], "swing": True})
            return {"more": 20, "perUse": True, "position": 1, "movement": 1.0, "skills": rows}
        assert method == "activeSkills", method
        return {"skills": [{"name": n, "group": 2, "levelStats": {}} for n in self.skills]}


# --- U328: his weapon's own attack is a skill he uses --------------------------------------------------------------------

def test_with_one_attack_socketed_two_skills_count():
    """Seen in game: x1.2, then x1.4 with one Attack in his gem. PoB's number (the bridge's) has 20% for each skill in the list."""
    moves = squire.moves_of(HisBuild().give("Skewer", ["Attack", "Melee"], 100.0), 2)
    got = squire.rotation(moves)
    assert [m["name"] for m in moves] == ["Skewer", "Sword Slash"] and got["kinds"] == pytest.approx(2, abs=0.05)
    # one slash each 8 s, the rest Skewer, each at the x1.4 that PoB's own hit holds
    assert got["uses"]["Sword Slash"] == pytest.approx(1 / 8, rel=0.05)
    assert got["dps"] == pytest.approx((7 * 100 + 60) / 8, rel=0.02)
    alone = squire.rotation(squire.moves_of(HisBuild(swing=0).give("Skewer", ["Attack", "Melee"], 100.0), 2))
    assert alone["kinds"] == pytest.approx(1)


def test_the_note_shows_both_ends_of_how_often_he_swings():
    moves = squire.moves_of(HisBuild().give("Skewer", ["Attack", "Melee"], 100.0), 2)
    _, (note,), got = squire.rotation_model("Summon Squire", 2, moves)
    never = squire.rotation([{**m, "blocked": "never"} if m["swing"] else m for m in moves])["dps"] / 100
    assert never == pytest.approx(1.2 / 1.4)
    assert "seen in game, 30 Dec 2026" in note["basis"] and f"never did: x{never:.3f}" in note["basis"]
    often = squire.rotation([{**m, "every": 0.0} if m["swing"] else m for m in moves])["dps"] / 100
    assert often == pytest.approx(0.8, abs=0.01) and f"in turn with his other Attacks: x{often:.3f}" in note["basis"]


def test_he_swings_in_every_gap_and_builds_his_combo_with_it():
    """A gem of one Combo skill: before, "nothing he can use"."""
    build = HisBuild().give("A Combo Skill", ["Attack", "Melee", "HasUsageCondition"], 500.0, combo=4)
    got = squire.rotation(squire.moves_of(build, 2))
    assert got["uses"]["Sword Slash"] == pytest.approx(4 * got["uses"]["A Combo Skill"], rel=0.05)
    assert got["dps"] == pytest.approx((4 * 60 + 500) / 5, rel=0.03)
    group = {"index": 2, "enabled": True, "gems": [{"name": "Summon Squire"}, {"name": "Tempest Bell"}]}
    assert squire.own_strikes(group, "Tempest Bell", lambda n: {}) == [squire.SWING]
    keeper = {"index": 2, "enabled": True, "gems": [{"name": "Keeper of the Flame"}, {"name": "Tempest Bell"}]}
    assert squire.own_strikes(keeper, "Tempest Bell", lambda n: {}) == []


def test_a_mark_socketed_first_never_takes_his_damage():
    gems = {"Sniper's Mark": {"skillTypes": ["Mark"]}, "Summon Squire": {"skillTypes": ["Meta"]},
            "Eviscerate": {"skillTypes": ["Attack", "Melee", "HasUsageCondition"], "weaponTypes": ["Two Hand Sword"]}}
    group = {"index": 2, "enabled": True, "gems": [{"name": n, "enabled": True, "support": False}
                                                   for n in ("Summon Squire", "Sniper's Mark", "Eviscerate")]}
    assert conditions.companion_firsts([group], gems)[2] == ("Eviscerate", "Summon Squire")


def test_the_bridge_takes_his_swing_from_the_games_own_table():
    """CharacterMeleeSkills: each pair of weapons he may hold -> its basic attack; bridge.squireSwing gives the same."""
    import json
    import re

    tables = ROOT / "data" / "game-27643583" / "tables"
    if not (tables / "CharacterMeleeSkills.json").is_file():
        pytest.skip("no tables of game 27643583 here")

    def load(name):
        return json.loads((tables / f"{name}.json").read_text(encoding="utf-8"))
    gems, effects, granted, melee = (load(n) for n in ("SkillGems", "GemEffects", "GrantedEffects", "CharacterMeleeSkills"))
    # (WeaponTypes' order, by each row's own skill: 0 no item, 30 any item)
    kinds = {3: "One Hand Sword", 8: "Two Hand Sword", 4: "One Hand Axe", 9: "Two Hand Axe", 5: "One Hand Mace", 10: "Two Hand Mace",
             14: "Claw", 1: "Dagger", 17: "Spear", 20: "Flail", 16: "Staff"}
    game = {(r["MainHand"], r["OffHand"]): granted[effects[gems[r["SkillGems"][0]]["GemEffects"][0]]["GrantedEffect"]]["Id"]
            for r in melee if r["MainHand"] in kinds}
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    block = text[text.index("local SWINGS = {"):text.index("function bridge.squireSwing()")]
    ours = {}
    for quoted, plain, row in re.findall(r'(?:\["([^"]+)"\]|(\w+)) = \{ ("[^}]+?) \}', block):
        ours[quoted or plain] = [None if x.strip() == "nil" else x.strip().strip('"') for x in row.split(",")] + [None, None]
    for main, name in kinds.items():
        alone, beside, twin = ours[name][:3]
        assert game.get((main, 0), game[(main, 30)]) == alone, name
        assert game[(main, 30)] == (beside or alone), name
        if (main, main) in game:
            assert game[(main, main)] == twin, name
    for one, two in ((3, 8), (4, 9), (5, 10)):  # a one-handed and a two-handed weapon of a kind: as two of a kind
        assert game[(one, two)] == game[(two, one)] == ours[kinds[one]][2] == ours[kinds[two]][2]


# ---- U327: Rage I to III and the other supports in his gem

def test_the_rage_of_a_support_in_his_gem_joins_his_items():
    """Seen in game, 30 Dec 2026: Rage III gives the Squire 5 a Hit, 30 at most, 1% more Attack damage each."""
    (more, slower), (note,) = squire.own_rage("Summon Squire", 2, [], 2.0, 120.0, support=5, quick=10)
    assert (more["name"], more["type"], more["minion"], more["modFlags"], more["group"]) == ("Damage", "MORE", True, ["Attack"], 2)
    assert more["value"] == pytest.approx(30 * (1 - 3 / 240))  # (10 a second: 3 s to 30)
    # its 10% increased Attack Speed holds below the maximum alone: 3 s of the 120
    assert (slower["name"], slower["type"]) == ("Speed", "INC") and slower["value"] == pytest.approx(-10 * (1 - 3 / 120), rel=1e-3)
    assert "support in his gem" in note["label"]
    both, _ = squire.own_rage("Summon Squire", 2, ["Gain 1 Rage on Melee Hit"], 2.0, 120.0, support=5)
    assert len(both) == 1 and more["value"] < both[0]["value"] < 30  # (never past the maximum, whatever gives it)


def test_a_minion_with_rage_iii_has_its_speed_below_the_maximum_alone():
    from builder.search import models

    assert models.rage_at_top(5, 2.0, 60.0) == pytest.approx(1 - 3 / 60)
    assert models.rage_at_top(5, 2.0, 2.0) == 0 and models.rage_at_top(5, 0.0, 60.0) == 0 and models.rage_at_top(1, 0.1, 60.0) == 0
    mods, _ = models.companion_runes_model([], 0.0, "", 0.0, [], 60.0, {("Skeletal Brute", 3): (5.0, 2.0, 10.0)})
    assert [(m.get("name"), m["group"]) for m in mods] == [(None, 3), ("Speed", 3)]
    assert mods[1]["value"] == pytest.approx(-9.5) and mods[1]["minion"]
    assert len(models.companion_runes_model([], 0.0, "", 0.0, [], 60.0, {("Skeletal Brute", 3): (5.0, 2.0)})[0]) == 1


def test_a_companions_support_rage_is_counted_in_one_place(monkeypatch):
    """in_the_fight holds it; with the Idol line (every Companion's Rage on hit) companion_runes_model holds it all."""
    monkeypatch.setattr(squire, "companion_groups", lambda groups: {2: "Summon Squire"})
    monkeypatch.setattr(squire, "link_fire", lambda build, copies: ([], []))
    monkeypatch.setattr(squire, "his_lines", lambda build: [])
    monkeypatch.setattr(squire, "moves_of", lambda *a, **k: [])
    monkeypatch.setattr(squire, "rotation_model", lambda *a: ([], [], {"hits": 2.0}))
    monkeypatch.setattr("builder.search.missing4.map_facts", lambda build: None)
    build = SimpleNamespace(groups=lambda: [], call=lambda method, **args: {"FullDPS": 1e5}, ctx=None)
    raging = {("Summon Squire", 2): (5.0, 1.0, 10.0)}
    mods, _ = squire.in_the_fight(build, [], {}, raging)
    assert [m["name"] for m in mods] == ["Damage", "Speed"]
    assert squire.in_the_fight(build, [], {}, raging, idol=True) == ([], [])
    assert squire.in_the_fight(build, [], {}, {}) == ([], [])
