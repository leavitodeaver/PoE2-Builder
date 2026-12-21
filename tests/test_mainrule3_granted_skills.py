"""MAINRULE3 row 1 (THE USER 14 Dec, memory item-granted-skills-selectable: "every granted skill must be choosable"):
the request compiler, the search and the form know every 1.0 unique, every granted skill and every skill PART.
REFBUILD1 / MAINRULE2 (19 Dec) found three refusals on THE USER's build: "Unknown unique 'Benevolence'" (plain
GameData), "Herald of Chayula isn't a gem, and no allowed passive, unique or weapon base grants it" (POE2T35264: under
1.0 only the Acolyte's Herald of the Dreamer grants it, a virtual node on the 0.5 tree) and "Unknown skill 'Chayula's
Will'" (Archon of Chayula's tornado, Gems.lua additionalGrantedEffectId1)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import preview
from builder.data import GameData, skill_parts
from builder.preview import new_nodes as nn
from builder.request.constraints import compile_request, fold_skill_parts
from builder.request.schema import BuildRequest


@pytest.fixture(scope="module")
def data():
    return GameData()


def _errors(compiled):
    return [i.message for i in compiled.issues if i.level == "error"]


def test_a_skill_part_is_read_from_the_game_data(data):
    parts = skill_parts.part_names(data.active_skills)
    assert parts["Chayula's Will"] == "Archon of Chayula"
    assert parts["Dreamer's Wrath"] == "Herald of Chayula"
    assert not set(parts) & set(data.active_skills)  # (a real skill's name always wins)
    assert not any(skill_parts.INTERNAL.search(p) or "<<" in p for p in parts)  # (no PoB internal ids offered)
    support = skill_parts.support_part_names(data.active_skills, data.supports)
    assert support["Doom Blast"] == "Imminent Doom" and "Fan the Flames" in support  # (no context suffix)


def test_a_required_part_is_its_gem_with_a_warning(data):
    request = BuildRequest.model_validate({"require": {"skills": ["Chayula's Will", "Archon of Chayula"]},
                                           "skill_supports": [{"skill": "Chayula's Will", "supports": ["Brutality I"]}]})
    compiled = compile_request(request, preview.data_for(request, data))
    assert not _errors(compiled)
    assert compiled.request.require.skills == ["Archon of Chayula"]  # (folded, the repeat dropped)
    assert compiled.request.skill_supports[0].skill == "Archon of Chayula"
    warnings = [i.message for i in compiled.issues if i.level == "warning" and "part of Archon of Chayula" in i.message]
    assert len(warnings) == 2


def test_a_request_naming_no_part_is_left_as_it_is(data):
    request = BuildRequest.model_validate({"require": {"skills": ["Archon of Chayula"]}})
    assert fold_skill_parts(request, data) == (request, [])


def test_a_supports_part_names_the_support(data):
    request = BuildRequest.model_validate({"require": {"skills": ["Doom Blast"]}})
    errors = _errors(compile_request(request, preview.data_for(request, data)))
    assert any("the support Imminent Doom grants" in e for e in errors)


def test_benevolence_is_known_with_plain_game_data_under_the_1_0_rules(data):
    """REFBUILD1's probe compiled against GameData() (no preview uniques added): Benevolence, 1.0's Keeper's Oblation,
    lives only in builder/preview/uniques.json."""
    assert "Benevolence" in preview.unique_names()
    request = BuildRequest.model_validate({"require": {"uniques": ["Benevolence"]}})
    assert not any("Benevolence" in e for e in _errors(compile_request(request, data)))


def test_herald_of_chayula_is_granted_by_its_virtual_node(data, monkeypatch):
    """Under 1.0 Herald of Chayula has no cut gem (data10.live_entry: 'passive: Herald of the Dreamer'), so the search
    offers it through its source; on the 0.5 tree that source is new_nodes' virtual node."""
    monkeypatch.setattr(nn, "_rules_on", lambda: True)
    monkeypatch.setattr(nn, "_real_tree", lambda: False)
    from builder.search.context import Context

    ctx = Context.__new__(Context)
    ctx.data = data
    ctx.request = BuildRequest()
    assert ("passive", "Herald of the Dreamer", "Acolyte of Chayula") in ctx.granted_by["Herald of Chayula"]
    from builder.web import app

    assert "Herald of Chayula" in app.granted_skill_names(data)
    monkeypatch.setattr(nn, "_real_tree", lambda: True)  # (tree 1_0: the real node's own line)
    assert nn.grants() == []


class _Build:
    """A fake build for new_nodes.choose: taking a virtual node never raises the score."""

    def __init__(self, ascendancy="Acolyte of Chayula", held=(1, 2)):
        self.new_nodes: list[str] = []
        self.score = 100.0
        self._facts = {"ascendClassName": ascendancy, "passives": [{"id": i} for i in held]}

    def call(self, method, **_):
        return {"facts": self._facts, "summary": {"mainSkill": "Archon of Chayula"},
                "pointBudget": {"ascendancy": 8}}[method]

    def snapshot(self):
        return None

    def restore(self, _snap):
        pass

    def refresh(self):
        pass


def _tree(build, required=()):
    nodes = {0: {"name": "start"}, 1: {"name": "Archon of Chayula"}, 2: {"name": "Grasp of the Void"}}
    ctx = SimpleNamespace(ascendancy_graph=lambda _a: (0, {0: [1, 2], 1: [0], 2: [0]}), nodes=nodes)
    return SimpleNamespace(build=build, ctx=ctx, required_names=set(required), resolve=None,
                           ascendancy_spent=lambda current: len(current))


def test_a_required_virtual_node_is_taken_whatever_it_scores(monkeypatch):
    monkeypatch.setattr(nn, "_rules_on", lambda: True)
    monkeypatch.setattr(nn, "_real_tree", lambda: False)
    free = _Build()
    nn.choose(_tree(free))
    assert free.new_nodes == []  # (no gain: not taken)
    needed = _Build()
    assert nn.choose(_tree(needed, {"Herald of the Dreamer"})) is True
    assert needed.new_nodes == ["Herald of the Dreamer"]
    needed.new_nodes_chosen_for = None
    nn.choose(_tree(needed, {"Herald of the Dreamer"}))
    assert needed.new_nodes == ["Herald of the Dreamer"]  # (never tried out again)


def test_the_form_offers_every_skill_part(data):
    from builder.web import app

    got = app.options()
    assert got["skill_parts"]["Chayula's Will"] == "Archon of Chayula"
    js = (app.Path(app.__file__).parent / "static" / "app.js").read_text(encoding="utf-8")
    assert "options.skill_parts" in js and "part of ${options.skill_parts[name]}" in js
