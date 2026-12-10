"""MECHD34 (10 Dec): AUDIT73's open remnant of A67-95 in real PoB, on the train's code (t175's mechd-r10 + mechd-pm):
the Azmerian Wolf's Command Mana with NO Command-uses reader (no Puppet Master). mechd-r10's 352068e8b (A66-107) writes
build.item_presses' "Command: Azmerian Wolf" whenever Eternal Hunt is pressed, and mechd-pm's press_mana charges every
item_presses Command at models.command_mana: so the Wolf's Command Mana is charged from its own presses, reader or not.
AUDIT73 saw mechd-pm alone, without 352068e8b."""
import pytest

from builder.search import models
from tests.test_mechd31_engine import engine  # noqa: F401  (the real-PoB fixture)


def test_a_plain_wolf_builds_command_mana_is_charged_from_its_own_presses(engine):  # noqa: F811
    """A Lightning Arrow Deadeye with an Azmerian Wolf, no Command-uses line: Eternal Hunt pressed (its note above 0)
    is recorded as "Command: Azmerian Wolf" and press_mana charges its 85 Mana (gem level 20) x its presses; a net loss
    (not pressed): neither recorded nor charged."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", ascendancies=["Deadeye"], level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[{"name": "Azmerian Wolf", "support": False, "level": 20, "quality": 0, "enabled": True}])
    search.settle()
    note = next(n for n in search.assumptions.active or [] if str(n.get("label")).startswith("Eternal Hunt"))
    presses = getattr(build, models.ITEM_PRESSES, None) or {}
    found = [models.Skill(models.AZMERIAN_WOLF, 0, level=20)]
    spend, how = search.assumptions.press_mana(None, found)
    print("PROBE hunt", note.get("value"), {k: v[0] for k, v in presses.items()}, "| spend", spend, "|", how)
    key = "Command: Azmerian Wolf"
    if models.number(note.get("value")) > 0:
        rate = presses[key][0]
        assert rate == pytest.approx(note["uses"]) and rate > 0
        assert models.command_mana(models.AZMERIAN_WOLF, 20) == 85
        assert key in how and spend >= 85 * rate - 1e-9
    else:  # (a net loss: not pressed, not charged)
        assert key not in presses and key not in how
