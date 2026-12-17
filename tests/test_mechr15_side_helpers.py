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


def test_grasp_kept_with_another_maker():
    dup = {"index": 5, "enabled": True, "gems": [{"name": "Duplicity"}], "skills": [{"name": "Duplicity"}]}
    assert _scales([_g(4, "Blade of Night", "Grasp of Darkness"), dup]) == {}


def test_seething_sword_left_to_its_model():
    assert _scales([_g(2, "Seething Metal", "Floating Sword Projectile")]) == {}
