"""SEARCH45 (SPEED8's no-change re-commit: example 14 read x0.892 after setting its main group again with the same
names, levels and quality): bridge.setGroup keeps each gem's own PoB settings from the gem of the same name it
replaces (the second global effect, a gem switched off, ...). Real PoB."""
from __future__ import annotations

import faulthandler
import re

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.gems import Gems
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def gem_attrs(xml: str, name: str) -> dict:
    tag = next(t for t in re.findall(r"<Gem\b[^>]*>", xml) if f'nameSpec="{name}"' in t)
    return dict(re.findall(r'(\w+)="([^"]*)"', tag))


def test_setting_a_group_again_keeps_each_gems_own_settings(engine):
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.main_group()
    support = build.call("supportCandidates", group=group["index"])["names"][0]
    build.set_group(index=group["index"], gems=[{"name": "Spark", "level": 19, "quality": 23},
                                                 {"name": support, "enabled": False}])
    # (a build's own setting PoB loads: the second global effect off, as a code without the attribute loads it)
    xml = build.call("exportXml")["xml"].replace('enableGlobal2="true"', 'enableGlobal2="false"')
    build.call("loadXml", xml=xml)
    group = build.main_group()
    build.set_group(index=group["index"], gems=Gems.gem_list([g["name"] for g in group["gems"]], group["gems"]))
    after = build.call("exportXml")["xml"]
    spark, other = gem_attrs(after, "Spark"), gem_attrs(after, support)
    assert (spark["level"], spark["quality"], spark["enableGlobal2"]) == ("19", "23", "false")
    assert other["enabled"] == "false" and other["enableGlobal2"] == "false"
    # (a caller that says enabled wins)
    group = build.main_group()
    build.set_group(index=group["index"], gems=[{"name": "Spark"}, {"name": support, "enabled": True}])
    assert gem_attrs(build.call("exportXml")["xml"], support)["enabled"] == "true"
