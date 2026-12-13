"""META1 (R10 1.0): the Weaver round (gems.Gems.weaver_round) and its gem test (gems.is_trap_gem). Pure: no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import gems as gems_mod
from builder.search import models

TRAP = {"name": "Fire Trap", "skillTypes": ["Attack", "Area", "Cooldown"], "weaponTypes": ["TrapTool"], "tags": ["trap"]}
WEAVER = {"name": "Weaver's Trap", "skillTypes": ["ThrowsTrap", "Meta"], "weaponTypes": ["TrapTool"], "tags": ["trap"]}
SPELL = {"name": "Fireball", "skillTypes": ["Spell", "Projectile"], "tags": ["spell"]}


class _Build:
    def __init__(self, gems, scores):
        self.group = {"index": 2, "fromItem": False, "gems": gems}
        self.scores, self.score, self.sets = scores, 100.0, []

    def main_group(self):
        return self.group

    def set_group(self, index, gems):
        self.sets.append([g["name"] for g in gems])
        self.group = {**self.group, "gems": [{"support": g["name"].startswith("S:"), "level": 20, "quality": 0, **g} for g in gems]}
        self.score = self.scores.get(tuple(g["name"] for g in gems), 100.0)


def _gems(build):
    g = gems_mod.Gems.__new__(gems_mod.Gems)
    g.build, g.resolve, g.shortlist, g.left_out, g.required_supports = build, None, "kept", {}, set()
    g.ctx = SimpleNamespace(gems={"Fire Trap": TRAP, "Weaver's Trap": WEAVER, "Fireball": SPELL})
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
