"""ROLES1, AUDIT97 A67-319 / A67-320 (pure, no PoB): a part-pressed maker's triggered children at its press scale; the
Concussive Runes shockwave known by its skill id under the 1.0 data's name."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import assumptions, models


def test_the_shockwave_is_known_by_its_id_not_the_support_name():
    assert models.is_wave(models.Skill("Concussive Runes", group=1, skill_id="ConcussiveRunesPlayer"))
    assert models.is_wave(models.Skill("Runic Shockwave", group=1))  # (the bridge's own, 0.5 data)
    assert not models.is_wave(models.Skill("Concussive Runes", group=1, skill_id="SupportConcussiveRunesPlayer"))
    assert not models.is_wave(models.Skill("Sandblast", group=1, skill_id="SandblastPlayer"))


def test_the_shockwave_rate_is_written_under_its_own_name():
    mods, notes = models.concussive_runes_model(0.0, "no Heavy Stun", [(1, "Sandblast", 0.5, "its share")],
                                                {1: "Concussive Runes"})
    rates = [m for m in mods if m.get("kind") == "SkillData" and m.get("key") == "triggerRate"]
    assert rates and all(m["skill"] == "Concussive Runes" and m["value"] == 0 for m in rates)
    assert "never Heavy Stunned" in notes[0]["basis"]
    old, _ = models.concussive_runes_model(0.2, "x", [(1, "Sandblast", 0.5, "its share")])
    assert all(m["skill"] == models.RUNIC_SHOCKWAVE for m in old if m.get("key") == "triggerRate")


class CutBuild:
    def __init__(self, scales):
        self.objective = SimpleNamespace(press_scales=scales, entry_scales={})
        self.ward_sustain = {}
        self.groups_ = [{"index": 1, "enabled": True, "fullDPS": True,
                         "skills": [{"name": "Sandblast"}, {"name": "Flesh Chunks"}, {"name": "Concussive Runes"}]}]
        self.dps = {2: 4209.0, 3: 11229.0}

    def groups(self):
        return self.groups_

    def call(self, method, **kw):
        if method == "activeSkills":
            return {"skills": []}
        if method == "useRates":
            return {"rates": [{"TotalDPS": self.dps[kw["actives"][0]]}]}
        if method == "groups":  # (TRAIN185 merge: gem-10's side-group cut asks which group is the main)
            return {"mainSocketGroup": 1}
        raise KeyError(method)


def cuts_for(scales, rated=None):
    got = {}
    me = SimpleNamespace(build=CutBuild(scales), cut_entries=lambda c, side=False: got.update(c))
    notes = assumptions.Assumptions.child_entry_cuts(me, rated)
    return got, notes


def test_a_part_pressed_makers_children_are_cut_to_its_press_scale():
    got, notes = cuts_for({"Sandblast": 0.448}, {"Concussive Runes"})
    assert abs(got["Flesh Chunks"] - 4209.0 * (1 - 0.448)) < 1e-6
    assert "Concussive Runes" not in got  # (its own model rates it from Sandblast's real uses: not cut twice)
    assert "44.8% as often" in notes[0]["value"] and "not cut again" in notes[0]["value"]


def test_an_unpressed_maker_still_cuts_every_child_wholly():
    got, _ = cuts_for({"Sandblast": 0.0}, {"Concussive Runes"})
    assert got == {"Flesh Chunks": 4209.0, "Concussive Runes": 11229.0}


def test_the_switch_restores_pobs_rate_for_a_part_pressed_maker(monkeypatch):
    monkeypatch.setattr(assumptions, "PARTIAL_CHILD_CUT", False)
    got, notes = cuts_for({"Sandblast": 0.448})
    assert got == {} and "Left at PoB's rate" in notes[0]["basis"]


# (ROLES2, row 1) the cut composes with a child's own model scale exactly once
class ScaledBuild(CutBuild):
    def __init__(self, scales, entry_scales, children):
        super().__init__(scales)
        self.objective.entry_scales = dict(entry_scales)
        self.groups_[0]["skills"] = [{"name": "Sandblast"}] + [{"name": c} for c in children]
        self.dps = {n: 1000.0 * n for n in range(2, 2 + len(children))}
        self.entries = [{"name": c, "dps": 1000.0 * n} for n, c in enumerate(children, 2)]

    def call(self, method, **kw):
        if method == "stats":
            return {"SkillDPS": self.entries}
        return super().call(method, **kw)


def resolve_cuts(scales, entry_scales, children, tally=None):
    build = ScaledBuild(scales, entry_scales, children)
    me = SimpleNamespace(build=build, entry_cuts=dict(tally or {}))
    me.cut_entries = lambda c, side=False: assumptions.Assumptions.cut_entries(me, c, side=side)
    notes = assumptions.Assumptions.child_entry_cuts(me, set())
    return build.objective.entry_scales, notes


def test_a_press_rated_childs_own_scale_is_not_overwritten_or_cut_twice():
    got, notes = resolve_cuts({"Sandblast": 0.453}, {"Brambles": 1.2103, "Implosion": 0.5},
                              ["Brambles", "Implosion", "Flesh Chunks"])
    assert got["Brambles"] == 1.2103 and got["Implosion"] == 0.5  # (POE2T28912 read 0.453 / 0.2265)
    assert abs(got["Flesh Chunks"] - 0.453) < 1e-9
    assert "the press share in it; not cut again" in notes[0]["value"]


def test_another_models_scale_is_kept_under_the_cut():
    got, notes = resolve_cuts({"Sandblast": 0.5}, {"Flesh Chunks": 0.8}, ["Flesh Chunks"])
    assert abs(got["Flesh Chunks"] - 0.8 * 0.5) < 1e-9
    assert "kept under the cut" in notes[0]["value"]


def test_an_unpressed_maker_still_zeroes_a_press_rated_child():
    got, _ = resolve_cuts({"Sandblast": 0.0}, {"Brambles": 1.2103}, ["Brambles"])
    assert got["Brambles"] == 0.0


def test_an_earlier_cuts_scale_is_not_taken_as_a_model_scale():
    got, _ = resolve_cuts({"Sandblast": 0.5}, {"Flesh Chunks": 0.9}, ["Flesh Chunks"], tally={"Flesh Chunks": 200.0})
    # 2,000 DPS entry: the earlier cut's 200 + this cut's 1,000 off, no extra x0.9 on top
    assert abs(got["Flesh Chunks"] - (2000 - 1200) / 2000) < 1e-9


def test_the_compose_switch_restores_the_overwrite(monkeypatch):
    monkeypatch.setattr(assumptions, "COMPOSE_CHILD_CUT", False)
    got, _ = resolve_cuts({"Sandblast": 0.453}, {"Brambles": 1.2103}, ["Brambles"])
    assert abs(got["Brambles"] - 0.453) < 1e-9
