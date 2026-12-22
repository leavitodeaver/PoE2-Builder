"""MECHR64 for TRAIN191 on real PoB (boots an engine): AUDIT108's A67-546. Required Spark, a Wand, Impurity and Wanderlust
(Boots), the pasted build wearing Duskblight (Boots, grants Impurity): the character set up wears Wanderlust and has
Impurity, from Palm of the Dreamer in the off hand. At 388df4bfa it had none."""
from __future__ import annotations

from test_mechr62_engine import engine  # noqa: F401  (the engine fixture)

from builder.request.schema import BuildRequest, Choices
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons
from tests.test_mechr63_granted_source import pasted


def test_the_required_boots_and_the_granted_skill_are_both_on_the_build(engine):  # noqa: F811
    payload = make_payload(BuildRequest(level=90, weapon_type="Wand", seed_code=pasted("Duskblight", spare="Benevolence"),
                                        require=Choices(skills=["Spark", "Impurity"], uniques=["Wanderlust"])))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0, full=True)
    search.setup(quests=False)
    worn = {slot: item.name for slot, item in search.build.equipped.items() if item is not None}
    skills = {s["name"] for g in search.build.groups() if g.get("enabled", True) for s in g.get("skills") or []}
    print("worn", worn, "skills", skills, "problems", search.problems)
    assert worn.get("Boots") == "Wanderlust" and worn.get("Weapon 2") == "Palm of the Dreamer"
    assert "Impurity" in skills and not [p for p in search.problems if "Impurity" in p or "slot" in p]
