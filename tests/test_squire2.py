"""(SQUIRE2) The Squire judged by his real worth, and what reaches any Linked or Banner-near minion (builder/search/squire.py).
No PoB: stand-in builds only, none of them a real player's."""
import re

import pytest

from builder import ROOT, rules10
from builder.search import models, squire
from builder.search.models import Skill


@pytest.fixture(autouse=True)
def on_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


# --- 1. he lives as long as he should (U141, U142) ---------------------------------------------------------------------

class LinkBuild:
    """One summon group (a Squire, or `limit` Skeletal Warriors) and, with `link`, a Holyflame Link in group 2."""
    ROW = {"minionLife": 2400.0, "minionLifeRegen": 0.0, "minionMelee": True, "minionRange": 6, "minionLevel": 90,
           "minionDefence": {"EnergyShield": 0, "Armour": 0, "FireResist": 30, "ColdResist": 30, "LightningResist": 30,
                             "ChaosResist": 0}}

    def __init__(self, link=0.0, taken=1.0, name="Summon Squire", main=1):
        self.link, self.name, self.main, self.ctx = link, name, main, None
        self.row = {**self.ROW, "minionDefence": models.with_taken(self.ROW["minionDefence"], taken)}

    def main_group(self):
        return {"index": self.main}

    def groups(self):
        out = [{"index": 1, "enabled": True, "gems": [{"name": self.name, "level": 20, "quality": 0}],
                "skills": [{"name": self.name}]}]
        if self.link:
            out.append({"index": 2, "enabled": True, "gems": [{"name": "Holyflame Link", "level": 18, "quality": 0}],
                        "skills": [{"name": "Holyflame Link"}]})
        return out

    def call(self, method, **kw):
        if method == "sourceLines":
            return {"lines": []}
        if method == "getConfig":
            return {"input": {"enemyDistance": 30}}
        if method == "summary":
            return {"level": 95}
        if method == "stats":
            return {"Life": 5000.0, "enemySkillTime": 0.0, "Ward": 0.0, "PresenceRadius": 60.0}
        if method == "activeSkills":
            skills = [{"name": self.name, "group": 1}]
            if self.link:
                skills.append({"name": "Holyflame Link", "group": 2,
                               "levelStats": {squire.LINKED_TAKEN: self.link} if kw.get("levelStats") else {}})
            return {"skills": skills}
        assert method == "useRates", method
        return {"rates": [{"index": i, "active": a, **self.row} for i, a in zip(kw["indices"], kw["actives"])]}


def killed(build, limit=1):
    from builder.search.assumptions import Assumptions, minion_boss_kill_rates
    found = [Skill(build.name, group=1, summon={"limit": limit, "duration": 0, "persistent": True, "melee": True})]
    return minion_boss_kill_rates(build, found, Assumptions(build).minion_rows(found), "Xesht, We That Are One")[(build.name, 1)]


def test_a_minion_that_takes_80_percent_less_damage_dies_far_less():
    before, now = killed(LinkBuild())[0], killed(LinkBuild(taken=0.2))[0]
    assert before > 0 and now < 0.6 * before


def test_the_linked_minion_takes_less_damage_and_the_row_without_it_is_the_old_reading():
    plain, _, plain_at = killed(LinkBuild())
    rate, how, at = killed(LinkBuild(link=-52.0))
    assert rate < plain and "takes 52% less damage (one of its 1)" in how
    assert at[squire.NO_LINK] == pytest.approx(plain)
    assert squire.NO_LINK not in plain_at


def test_one_link_covers_one_of_several_minions():
    plain = killed(LinkBuild(name="Skeletal Warrior Minion"), limit=5)[0]
    five = killed(LinkBuild(link=-52.0, name="Skeletal Warrior Minion"), limit=5)[0]
    alone = squire.linked_kills(lambda d, *a, **k: (d["PhysicalTaken"] if "PhysicalTaken" in d else 1.0, ""), 0.48, 1)({})[0]
    assert alone == pytest.approx(0.48)
    assert squire.linked_kills(lambda d, *a, **k: (d.get("PhysicalTaken", 1.0), ""), 0.48, 5)({})[0] == pytest.approx(
        (0.48 + 4) / 5)
    assert 0.75 * plain < five < plain


def test_you_link_the_main_skills_minion_else_the_summon_with_the_fewest():
    copies = {("Skeletal Warrior Minion", 1): 9, ("Summon Squire", 3): 1}
    assert squire.linked_copy(LinkBuild(main=1), copies) == ("Skeletal Warrior Minion", 1)
    assert squire.linked_copy(LinkBuild(main=7), copies) == ("Summon Squire", 3)
    assert squire.linked_copy(LinkBuild(), {}) is None


def test_no_link_asks_the_engine_nothing():
    build = LinkBuild()
    build.call = lambda *a, **k: pytest.fail("asked")
    assert squire.link_taken(build) == (1.0, "")


@pytest.mark.parametrize("game", ["27491293", "27643583"])
def test_the_games_own_numbers_of_the_squire_and_the_link(game):
    folder = ROOT / "data" / "pob-data-1_0" / f"game-{game}" / "Data" / "Skills" / "other.lua"
    if not folder.is_file():
        pytest.skip(f"no engine data of game {game} here")
    text = folder.read_text(encoding="utf-8")

    def entry(skill):
        start = text.index(f'skills["{skill}"] = {{')
        return text[start:text.index("\n}", start)]
    assert '"active_skill_minion_damage_taken_+%_final", -80' in entry("SquireCompanionPlayer")
    link = entry("HolyflameLinkPlayer")
    assert f'"{squire.LINKED_TAKEN}"' in link and re.search(r"\[20\] = \{ \d+, \d+, -54,", link)
    bridge = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'data.skillStatMap["active_skill_minion_damage_taken_+%_final"] = {' in bridge
