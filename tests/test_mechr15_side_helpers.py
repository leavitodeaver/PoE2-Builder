"""MECHR15, A67-401 (AUDIT102 pass 406w): a SIDE Full DPS group holding Shadow Assault / Shadow Extraction / Blade of
Night still had PoB score its hidden Shade Dash / Backstab / Grasp of Darkness at its own rate (x8-x19 of the group):
preview.skills.helper_side_notes zeroes the entry for every enabled group holding a parent."""
from builder.preview import skills as preview_skills


def _g(index, parent, helper, enabled=True, gem_enabled=True):
    return {"index": index, "enabled": enabled, "gems": [{"name": parent, "enabled": gem_enabled}],
            "skills": [{"name": parent}, {"name": helper}]}


class _Build:
    def __init__(self, groups):
        self.groups = groups

    def call(self, what, **_):
        return {"groups": self.groups}


def _scales(groups, done=None):
    notes = preview_skills.helper_side_notes(_Build(groups), done or {})
    out = {}
    for n in notes:
        out.update(n["full_dps"])
    return out


def test_side_groups_zero_their_helpers():
    main = {"index": 1, "enabled": True, "gems": [{"name": "Earthquake"}], "skills": [{"name": "Earthquake"}]}
    groups = [main, _g(2, "Shadow Assault", "Shade Dash"), _g(3, "Shadow Extraction", "Backstab"),
              _g(4, "Blade of Night", "Grasp of Darkness")]
    assert _scales(groups) == {"Shade Dash": 0.0, "Backstab": 0.0, "Grasp of Darkness": 0.0}


def test_disabled_group_or_gem_left_alone():
    assert _scales([_g(2, "Shadow Assault", "Shade Dash", enabled=False)]) == {}
    assert _scales([_g(2, "Shadow Assault", "Shade Dash", gem_enabled=False)]) == {}


def test_main_note_already_set_is_not_repeated():
    notes = preview_skills.helper_side_notes(_Build([_g(1, "Shadow Assault", "Shade Dash")]), {"Shade Dash": 0.0})
    assert notes == []


def test_grasp_zeroed_for_every_maker():
    # (POE2T31237: PoB scores one Grasp of Darkness entry per maker at its own rate, no Immobilise needed)
    dup = {"index": 5, "enabled": True, "gems": [{"name": "Duplicity"}],
           "skills": [{"name": "Duplicity"}, {"name": "Grasp of Darkness"}]}
    # (GEMR39, RESEARCH130 Q4 / POE2T35077: Duplicity's own entry is 0 too, the press deals no hit)
    assert _scales([_g(4, "Blade of Night", "Grasp of Darkness"), dup]) == {"Grasp of Darkness": 0.0, "Duplicity": 0.0}
    assert _scales([dup]) == {"Grasp of Darkness": 0.0, "Duplicity": 0.0}
    assert _scales([_g(6, "Null Trap", "Grasp of Darkness")]) == {"Grasp of Darkness": 0.0}
    # (A67-403: the dagger mod's item skill, PoB's gem "Engulf in Darkness")
    assert _scales([_g(7, "Engulf in Darkness", "Grasp of Darkness")]) == {"Grasp of Darkness": 0.0}


def test_seething_sword_left_to_its_model():
    assert _scales([_g(2, "Seething Metal", "Floating Sword Projectile")]) == {}


def test_press_cut_keeps_a_model_zero():
    # (POE2T31238: the press cut rebuilt Grasp of Darkness's scale from its tally, x1/3, over the helper note's 0)
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    entries = [{"name": "Grasp of Darkness", "dps": 26.9}] * 3 + [{"name": "Duplicity", "dps": 2798.6}]

    class B:
        objective = SimpleNamespace(entry_scales={"Grasp of Darkness": 0.0})

        def call(self, what, **_):
            return {"SkillDPS": entries}

    a = SimpleNamespace(build=B())
    Assumptions.cut_entries(a, {"Grasp of Darkness": 53.8, "Duplicity": 2798.6})
    assert a.build.objective.entry_scales == {"Grasp of Darkness": 0.0, "Duplicity": 0.0}
    a.build.objective.entry_scales = {}
    a.entry_cuts = {}
    Assumptions.cut_entries(a, {"Grasp of Darkness": 53.8})
    assert abs(a.build.objective.entry_scales["Grasp of Darkness"] - 1 / 3) < 1e-6
