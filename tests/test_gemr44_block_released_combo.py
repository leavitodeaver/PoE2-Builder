"""GEMR44 (an OVERCOUNT; real PoB POE2T36344): Raise Shield's Shield Bash is released only by Blocking a hit ("Release
immediately after Blocking"), so it builds Combo at most once a telegraphed boss hit (models.PARRY_EVERY, the cadence
models.bash_light_stuns counts the same bashes at), not at PoB's 1.24 uses a second."""
import json
import re
from pathlib import Path

import pytest

from builder.search import models, usage as usage_mod
from builder.search.usage import BLOCK_RELEASED, Usage, builder_speed

ROOT = Path(__file__).resolve().parents[1]
COMBO = {"Combo Finisher II": {"addsUsageCondition": True,
                               "stats": {"support_combo_finisher_required_number_of_combo_stacks": 5}}}
TYPES = {"Combo Finisher II": [], "Rolling Slam": ["Attack", "Melee", "Slam"],
         "Raise Shield": ["Attack", "Melee", "Channel", "ActiveBlock", "ShieldSkill"],
         "Armour Breaker": ["Attack", "Melee", "Area"]}


class Build:
    def __init__(self, *skills: str) -> None:
        self.ctx = type("Ctx", (), {"gems": {n: {"skillTypes": t, "support": not t} for n, t in TYPES.items()}})()
        self.speeds = {"Rolling Slam": 0.4, "Raise Shield": 1.24, "Armour Breaker": 0.81}
        self.list = [{"index": 0, "enabled": True, "gems": [{"name": "Rolling Slam", "support": False},
                                                            {"name": "Combo Finisher II", "support": True}]}]
        self.list += [{"index": i, "enabled": True, "gems": [{"name": n, "support": False}]}
                      for i, n in enumerate(skills, 1)]

    def groups(self):
        return self.list

    def call(self, name, **kwargs):
        if name == "useRates":
            return {"rates": [{"index": g["index"], "name": g["gems"][0]["name"],
                               "speed": self.speeds[g["gems"][0]["name"]]}
                              for g in self.list if g["index"] in kwargs["indices"]]}
        return {"gems": COMBO} if name == "usageRules" else {}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(usage_mod, "_RULES", None)
    monkeypatch.setattr(Usage, "finality_share", lambda self: (0.0, ""))


def test_a_shield_bash_comes_once_a_telegraphed_hit():
    assert builder_speed({"name": "Raise Shield", "speed": 1.24}) == pytest.approx(1 / models.PARRY_EVERY)
    assert builder_speed({"name": "Parry", "speed": 0.1}) == pytest.approx(0.1)
    assert builder_speed({"name": "Armour Breaker", "speed": 0.81}) == pytest.approx(0.81)
    assert builder_speed({"name": "Shield Charge", "speed": 0.7}) == pytest.approx(0.7)  # (hits without a Block)


def test_the_fastest_real_strike_builds_the_combo():
    uses, share, name = Usage(Build("Armour Breaker", "Raise Shield"), None).combo_rate("Combo Finisher II", 6)
    assert name == "Armour Breaker"
    assert uses == pytest.approx(1 / (6 / 0.81 + 1 / 0.4)) and share == pytest.approx(uses / 0.4)


def test_a_shield_bash_alone_still_builds_it_at_the_blocks_pace():
    uses, _, name = Usage(Build("Raise Shield"), None).combo_rate("Combo Finisher II", 6)
    assert name == "Raise Shield"  # (one every 5 s, inside 1.0's 6 s falloff)
    assert uses == pytest.approx(1 / (6 * models.PARRY_EVERY + 1 / 0.4))


def test_the_list_holds_every_block_released_melee_attack_of_the_data():
    folder = ROOT / "data" / "pob-data-1_0" / "game-27491293" / "Data" / "Skills"
    if not folder.exists():
        pytest.skip("the 1.0 overlay isn't here")
    text = (folder / "other.lua").read_text(encoding="utf-8")
    for name in BLOCK_RELEASED - {"Kinetic Bash"}:  # (0.5's name for Kinetic Overload's bash)
        body = re.search(rf'^\tname = "{re.escape(name)}",\n(?:\t.*\n)*?\tdescription = (".*"),\n', text, re.M)
        assert body, name
        words = json.loads(body.group(1))
        assert re.search(r"after (?:you )?Block|parry the next Hit", words), (name, words)
