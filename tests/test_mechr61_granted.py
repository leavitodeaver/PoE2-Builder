"""MECHR61 row 5 (THE USER, 14 Dec: "every granted skill must be choosable"): a skill a passive or an item grants can be
required, by the gem list's name or by the name the item prints."""
import json
import re

import pytest

from builder.data import DATA_ROOT, ROOT, GameData
from builder.request.constraints import _Names, compile_request, fold_skill_parts
from builder.request.schema import BuildRequest, Choices
from builder.search import context

GRANT = re.compile(r"Grants Skill: (?:Level \S+ )?(.+?)\s*$")


def asked(skill):
    got = compile_request(BuildRequest(main_skill="Spark", require=Choices(skills=[skill])), GameData())
    return got.request.require.skills, [i.message for i in got.issues if i.level == "error"], [i.message for i in got.issues
                                                                                        if i.field == "require.skills"]


@pytest.mark.parametrize("printed, gem", [("Compose Requiem", "Requiem"), ("Load Graven Stakes", "Graven Stakes"),
                                          ("skeletal warrior minion", "Skeletal Warrior")])
def test_the_name_an_item_prints_is_the_gem(printed, gem):
    required, errors, said = asked(printed)
    assert gem in required and not errors and any("the name items use for " + gem in s for s in said)


def test_an_unknown_name_is_still_refused():
    assert asked("Load Graven Steaks")[1]


def tree10():
    path = DATA_ROOT / "pob-tree-1_0" / "tree.json"
    if not path.exists():
        pytest.skip("no 1.0 tree here")
    nodes = json.loads(path.read_text(encoding="utf-8"))["nodes"]
    return [n for n in (nodes.values() if isinstance(nodes, dict) else nodes) if isinstance(n, dict)]


def test_every_skill_a_1_0_passive_grants_can_be_required(monkeypatch):
    """The 1.0 tree's own lines (Blood Reservoir, the Standards, Assassin's Mark, ...): the request takes each name and the
    search finds the passive that grants it."""
    nodes = tree10()
    granted = {m.group(1) for n in nodes for line in n.get("stats") or [] if (m := GRANT.search(line))}
    assert len(granted) > 60 and {"Blood Reservoir", "Assassin's Mark", "Karui Standard"} <= granted
    ctx = context.Context(context.make_payload(BuildRequest(main_skill="Spark")))
    folded, _ = fold_skill_parts(BuildRequest(main_skill="Spark", require=Choices(skills=sorted(granted))), ctx.data)
    known = _Names(ctx.data.active_skills)
    assert not [s for s in folded.require.skills if known.resolve(s) is None]
    named = [{**n, "id": n["skill"], "ascendancy": n.get("ascendancyName"), "type": "Notable"} for n in nodes]
    monkeypatch.setitem(ctx.data.__dict__, "tree", {**ctx.data.tree, "nodes": named})
    assert not {s for s in granted if ctx.skill_source(s) is None and s not in ctx.gems}


def test_the_fallen_formation_is_back():
    raw = next(u["raw"] for u in GameData().uniques if u["name"] == "The Fallen Formation")
    assert "Enduring Legacy" in raw and not context.gone_unique("The Fallen Formation", raw)
    assert context.gone_unique("The Fallen Formation", "The Fallen Formation\nBanners always have maximum Valour")


def test_the_linux_launcher_starts_on_the_1_0_tree_as_the_windows_one():
    assert 'POE2_TREE="${POE2_TREE:-1.0}"' in (ROOT / "start.sh").read_text(encoding="utf-8")
    assert "set POE2_TREE=1.0" in (ROOT / "PoE2 Builder.bat").read_text(encoding="utf-8")
