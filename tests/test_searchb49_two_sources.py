"""SEARCHB49 (POE2T37373, the Little Minions request): a setup keeps its main skill's own source beside a required skill that something
else grants. Before, Runic Tempering (Serle's Grit) and His Winnowing Flame (The Unborn Lich) were refused there. No PoB."""
from unittest.mock import MagicMock

import pytest

from builder.request.schema import BuildRequest
from builder.search import inner
from builder.search.skeletons import Skeleton

DECEPTION = ("passive", "Kelari's Deception", "Disciple of Varashta")
IMPURITY = ("unique", "Palm of the Dreamer", None)


@pytest.mark.parametrize("granted_by, required, put_on, taken, adopted", [
    ("unique:Serle's Grit", DECEPTION, ["Serle's Grit"], [DECEPTION[1:]], "Serle's Grit"),
    ("unique:Serle's Grit", IMPURITY, ["Serle's Grit", "Palm of the Dreamer"], [], "Serle's Grit"),
    ("passive:Dark Passage", DECEPTION, [], [("Dark Passage", None), DECEPTION[1:]], "Dark Passage"),
])
def test_a_required_granted_skill_leaves_the_mains_own_source(granted_by, required, put_on, taken, adopted):
    search = MagicMock()
    search.skeleton = Skeleton("Sorceress", "Disciple of Varashta", "Runic Tempering", "One Hand Mace", None, offhand="Focus", granted_by=granted_by)
    search.ctx.request = BuildRequest(objective="boss", require={"skills": ["The required one"]})
    search.ctx.gems, search.ctx.granted_by, search.problems, search.swap_locked = {}, {}, [], []
    search.ctx.skill_source.return_value = required
    search.gems.add_required_supports.return_value = {}
    search.gear.setup.return_value = search.tree.allocate_required.return_value = []
    search.item_grants.return_value, search.gem_types.return_value = (), set()
    inner.Search.setup(search)
    assert search.gear.setup.call_args.args[0] == put_on
    assert [c.args for c in search.tree.require_source.call_args_list] == taken
    search.adopt_granted_skill.assert_called_once_with(adopted)
