"""META1 (R10 1.0): the Weaver round (gems.Gems.weaver_round) and its gem test (gems.is_trap_gem). Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gems as gems_mod
from builder.search import models

TRAP = {"name": "Fire Trap", "skillTypes": ["Attack", "Area", "Cooldown"], "weaponTypes": ["TrapTool"], "tags": ["trap"]}
WEAVER = {"name": "Weaver's Trap", "skillTypes": ["ThrowsTrap", "Meta"], "weaponTypes": ["TrapTool"], "tags": ["trap"]}
POISON = {"name": "Poison Trap", "skillTypes": ["Attack", "Area", "Cooldown"], "weaponTypes": ["TrapTool"], "tags": ["trap"]}
SPELL = {"name": "Fireball", "skillTypes": ["Spell", "Projectile"], "tags": ["spell"]}


class _Build:
    """`others`: the build's other groups (META2: weaver_merge); a score is keyed by the main group's names and the
    other groups left (`scores` by the main group's names alone while no other group exists)."""

    def __init__(self, gems, scores, others=()):
        self.group = {"index": 2, "fromItem": False, "enabled": True, "gems": gems}
        self.others = [{"index": 3 + k, "fromItem": False, "enabled": True, "gems": list(g)} for k, g in enumerate(others)]
        self.scores, self.score, self.sets, self.removed = scores, 100.0, [], []

    def main_group(self):
        return self.group

    def groups(self):
        return [self.group, *self.others]

    def _rescore(self):
        key = tuple(g["name"] for g in self.group["gems"])
        left = tuple(tuple(x["name"] for x in g["gems"]) for g in self.others)
        self.score = self.scores.get((key, left) if self.others or (key, left) in self.scores else key,
                                     self.scores.get(key, 100.0) if not self.others else 100.0)

    def set_group(self, index, gems):
        self.sets.append([g["name"] for g in gems])
        self.group = {**self.group, "gems": [{"support": g["name"].startswith("S:"), "level": 20, "quality": 0, **g} for g in gems]}
        self._rescore()

    def remove_group(self, index):
        self.removed.append(index)
        self.others = [g for g in self.others if g["index"] != index]
        self._rescore()

    def snapshot(self):
        return (dict(self.group), list(self.others), self.score)

    def restore(self, snap):
        self.group, self.others, self.score = dict(snap[0]), list(snap[1]), snap[2]


def _gems(build):
    g = gems_mod.Gems.__new__(gems_mod.Gems)
    g.build, g.resolve, g.shortlist, g.left_out, g.required_supports = build, None, "kept", {}, set()
    g.ctx = SimpleNamespace(gems={"Fire Trap": TRAP, "Weaver's Trap": WEAVER, "Fireball": SPELL, "Poison Trap": POISON})
    g.allowed = lambda name: True
    g.usable_level = lambda name: 20
    g._offered = lambda name, left, usage: True
    g.budget_left, g.usage_stats = (lambda: 10.0), (lambda: None)
    g.weakest_slot = lambda index, slots: slots[-1]
    return g


def _gem(name, support=False):
    return {"name": name, "level": 20, "quality": 0, "support": support}


def test_is_trap_gem_reads_the_overlay_type_or_the_preview_rows():
    assert gems_mod.is_trap_gem(TRAP) and gems_mod.is_trap_gem({"skillTypes": ["ThrowsTrap"]})
    assert not gems_mod.is_trap_gem(WEAVER) and not gems_mod.is_trap_gem(SPELL)


def test_the_weaver_goes_in_front_of_the_main_trap_when_it_scores_better():
    build = _Build([_gem("Fire Trap"), _gem("S:A", True)], {("Weaver's Trap", "Fire Trap", "S:A"): 110.0})
    g = _gems(build)
    assert g.weaver_round(deadline=float("inf"))
    assert [x["name"] for x in build.group["gems"]] == ["Weaver's Trap", "Fire Trap", "S:A"] and g.shortlist is None


def test_kept_out_when_no_better_and_never_on_a_spell_group():
    build = _Build([_gem("Fire Trap")], {})
    g = _gems(build)
    assert not g.weaver_round(deadline=float("inf"))
    assert [x["name"] for x in build.group["gems"]] == ["Fire Trap"] and "no better" in g.left_out["Weaver's Trap"]
    spell = _Build([_gem("Fireball")], {})
    assert not _gems(spell).weaver_round(deadline=float("inf")) and spell.sets == []


def test_full_sockets_drop_the_weakest_support():
    supports = [_gem(f"S:{k}", True) for k in range(gems_mod.SUPPORT_SLOTS)]
    names = tuple(["Weaver's Trap", "Fire Trap"] + [s["name"] for s in supports[:-1]])
    build = _Build([_gem("Fire Trap"), *supports], {names: 120.0})
    assert _gems(build).weaver_round(deadline=float("inf")) and tuple(x["name"] for x in build.group["gems"]) == names


def test_weaver_s_trap_is_modelled_not_left_out():
    assert "Weaver's Trap" in models.OTHER_METAS and "Weaver's Trap" not in models.NOT_MODELED_YET


def test_another_trap_group_moves_into_the_weaver_when_it_scores_better():
    """(META2) weaver_merge: Poison Trap's group goes into the Weaver group (its supports left behind), kept only on a
    better score; a spell group is never moved."""
    main = [_gem("Weaver's Trap"), _gem("Fire Trap"), _gem("S:A", True)]
    merged = ("Weaver's Trap", "Fire Trap", "Poison Trap", "S:A")
    build = _Build(main, {(merged, (("Fireball",),)): 130.0}, others=[[_gem("Poison Trap"), _gem("S:B", True)], [_gem("Fireball")]])
    build.score = 100.0
    assert _gems(build).weaver_round(deadline=float("inf"))
    assert tuple(x["name"] for x in build.group["gems"]) == merged and build.removed == [3]
    assert [[x["name"] for x in g["gems"]] for g in build.others] == [["Fireball"]]


def test_a_merge_that_scores_no_better_goes_back():
    main = [_gem("Weaver's Trap"), _gem("Fire Trap")]
    build = _Build(main, {}, others=[[_gem("Poison Trap")]])
    assert not _gems(build).weaver_round(deadline=float("inf"))
    assert [x["name"] for x in build.group["gems"]] == ["Weaver's Trap", "Fire Trap"] and len(build.others) == 1


def test_a_merge_past_the_sockets_drops_the_weakest_support():
    """A meta gem's skills and supports share SUPPORT_SLOTS sockets: one trap in, one support out."""
    supports = [_gem(f"S:{k}", True) for k in range(gems_mod.SUPPORT_SLOTS - 1)]
    main = [_gem("Weaver's Trap"), _gem("Fire Trap"), *supports]
    want = tuple(["Weaver's Trap", "Fire Trap", "Poison Trap"] + [x["name"] for x in supports[:-1]])
    build = _Build(main, {(want, ()): 140.0}, others=[[_gem("Poison Trap")]])
    assert _gems(build).weaver_round(deadline=float("inf"))
    assert tuple(x["name"] for x in build.group["gems"]) == want


def test_weaver_cost_note_names_the_literal_reading_and_the_other_as_a_row():
    """(META2, AUDIT93 A67-293) the result note says the literal reading is scored (UNVERIFIED) and gives META1's
    reading (each trap 70% of its own base cost) as a row only where it differs by more than 1%."""
    from builder.search import models

    (note,) = models.weaver_cost_notes({"manaCost": 66, "speed": 0.2, "weaverOwnShare": 51 / 94},
                                       ["Fire Trap", "Poison Trap"])
    assert note["confidence"] == "UNVERIFIED" and note["value"] == 66
    assert "70% of the SUM" in note["basis"] and "Fire Trap, Poison Trap" in note["basis"]
    assert "13.2 Mana a second" in note["basis"] and "Row, the other reading" in note["basis"]
    assert "36 Mana a use, 7.2 a second" in note["basis"] and "RE-CHECK in game" in note["basis"]
    (alone,) = models.weaver_cost_notes({"manaCost": 36, "speed": 0.2, "weaverOwnShare": 1.0}, ["Fire Trap"])
    assert "Row" not in alone["basis"]
    assert models.weaver_cost_notes(None, ["Fire Trap"]) == []
