"""(MECHD33; AUDIT73 A67-95) real PoB: a Disciple of Varashta with the three djinns. PoB's Command rows carry their skill
id (the bridge's skillId); side_mana_spend leaves out only the Commands press_mana charges from item_presses (the Sand
Djinn's Knife Throw, the Fire Djinn's Living Bomb) and charges the rest from PoB's cost (the Water Djinn's Bubble)."""
from __future__ import annotations

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions, side_mana_spend
from tests.test_covp1_engine import engine  # noqa: F401 (the module fixture)

DJINN_NODES = [13289, 32705, 34207]  # Barya of Kelari / Navira / Ruzhan (TreeData 0_5: "Grants Skill: ...")
# the Command nodes (TreeData 0_5): Kelari's Malediction 36109, Deception 23265, Ruzhan's Reckoning 25683, Trap 64591,
# Navira's Fracturing 10561
COMMAND_NODES = [36109, 23265, 25683, 64591, 10561]


class _Build:
    def __init__(self, engine):
        self.engine = engine

    def main_group(self):
        return None

    def groups(self):
        return [{**g, "index": g.get("index", i + 1)} for i, g in enumerate(self.engine.call("groups")["groups"])]

    def call(self, what, **kw):
        if what != "useRates":
            return self.engine.call(what, **kw)
        # (useRates rates each group's selected skill; a Command is another active skill of its group: every active
        # skill of each group is asked for, rows kept once a (group, skill id))
        indices = [i for i in kw["indices"] for _ in range(4)]
        rows = self.engine.call("useRates", indices=indices, actives=[n % 4 + 1 for n in range(len(indices))])["rates"]
        seen, out = set(), []
        for r in rows:
            key = (r.get("index"), r.get("skillId"))
            if key not in seen:
                seen.add(key)
                out.append(r)
        return {"rates": out}


def test_pobs_command_rows_carry_their_ids_and_are_charged_once(engine):  # noqa: F811
    engine.call("newBuild")
    engine.call("setClass", className="Sorceress", ascendancy="Disciple of Varashta")
    engine.call("setLevel", level=90)
    engine.call("allocate", add=DJINN_NODES + COMMAND_NODES)
    build = _Build(engine)
    indices = [g["index"] for g in build.groups()]
    rows = build.call("useRates", indices=indices)["rates"]
    commands = [r for r in rows if str(r.get("skillId") or "").startswith("Command")]
    print("PROBE command rows:", [(r.get("name"), r.get("skillId"), r.get("manaCost")) for r in commands])
    if not commands:
        print("PROBE allocated:", engine.call("allocatedNodes"))
        print("PROBE groups:", [(g["index"], [(x.get("name"), x.get("skillId"), x.get("enabled")) for x in g.get("gems") or []])
                                for g in build.groups()])
        print("PROBE rows:", [(r.get("index"), r.get("name"), r.get("skillId"), r.get("manaCost")) for r in rows])
    ids = {r["skillId"] for r in commands}
    if not ids:
        pytest.skip("PoB listed no Command row for the djinns here")
    for r in commands:  # (PoB's cost agrees with the game data's table we charge)
        kind = next((k for k, v in models.COMMAND_SKILL_IDS.items() if v == r["skillId"]), None)
        if kind and r.get("manaCost") is not None:
            costs = models.COMMAND_MANA.get(kind) or models.DJINN_COMMAND_MANA.get(kind, ())
            assert any(abs(r["manaCost"] - c) < 0.5 for c in costs), r
    granted = {models.press_uses_key(r["index"], r["name"]): 1.0 for r in rows}
    spend, how = side_mana_spend(build, {}, granted=granted, skip_ids=models.ITEM_CHARGED_COMMAND_IDS)
    print(f"PROBE side spend at 1 use/s each: {spend:.2f} ({how})")
    left_out = ids & models.ITEM_CHARGED_COMMAND_IDS
    assert left_out, "no Command row press_mana charges from item_presses"
    # every row at 1 use a second: the spend is exactly PoB's cost of each row NOT left out
    want_side = sum(r.get("manaCost") or 0.0 for r in rows
                    if (r.get("manaCost") or 0) > 0 and r.get("skillId") not in models.ITEM_CHARGED_COMMAND_IDS)
    every = sum(r.get("manaCost") or 0.0 for r in rows if (r.get("manaCost") or 0) > 0)
    assert spend == pytest.approx(want_side)
    assert spend < every  # (the item_presses-charged Commands' rows aren't charged twice)
    if "CommandWaterDjinnBubblePlayer" in ids:  # (charged from PoB's own cost: never charged nowhere)
        bubble = next(r for r in commands if r["skillId"] == "CommandWaterDjinnBubblePlayer")
        assert (bubble.get("manaCost") or 0) > 0
    # the djinn Commands press_mana charges from item_presses (djinn_commands_model's names)

    class _Held:
        item_presses = {"Kelari's Brutality": (0.5, "x"), "Ruzhan's Brand": (0.25, "x")}

    a = Assumptions.__new__(Assumptions)
    a.build = _Held()
    paid, paid_how = a.press_mana(None, [])
    want = models.command_mana("Kelari's Brutality", 20) * 0.5 + models.command_mana("Ruzhan's Brand", 20) * 0.25
    print(f"PROBE press_mana djinn Commands: {paid:.2f} ({paid_how})")
    assert paid == pytest.approx(want)
