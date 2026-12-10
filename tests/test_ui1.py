"""UI1 (the interface overhaul): the hover cards' game text (builder/web/lore.py) and the page shell's wiring."""

from __future__ import annotations

import json
import pathlib
import re

from builder.web.lore import Lore, plain, unique_lines

STATIC = pathlib.Path(__file__).resolve().parents[1] / "builder" / "web" / "static"


class FakeData:
    gems = [{"name": "Fireball", "support": False, "reqInt": 100, "description": "PoB's words"},
            {"name": "Only In PoB", "support": True, "tags": ["support", "fire"], "description": "From PoB"}]
    tree = {"nodes": [{"name": "Zealot's Oath", "type": "Keystone", "stats": ["Energy Shield does not Recharge"]},
                      {"name": "Zealot's Oath", "type": "Normal", "stats": ["a small one"]}]}
    uniques = [{"name": "Ring Of Tests", "base": "Iron Ring", "raw": "Rarity: UNIQUE\nRing Of Tests\nIron Ring\nVariant: Old\n"
                "Variant: Current\nSelected Variant: 2\nImplicits: 1\n{tags:attack}Adds 1 to 4 Physical Damage to Attacks\n"
                "{variant:1}Old line\n{variant:2}{range:0.5}(10-20)% increased Fire Damage\n"}]
    bases = [{"name": "Iron Ring", "type": "Ring", "implicit": "Adds 1 to 4 Physical Damage to Attacks", "req": {"level": 1}}]


def write_tables(root: pathlib.Path) -> None:
    tables = root / "game-123" / "tables"
    tables.mkdir(parents=True)
    rows = {
        "KeywordPopups": [{"Id": "Ignite", "Term": "Ignite", "Definition": "An [Ailments|Ailment] that burns."},
                          {"Id": "Test", "Term": "Test", "Definition": "ignored"}],
        "BaseItemTypes": [{"Name": "Fireball"}, {"Name": "Fire Mastery"}],
        "SkillGems": [{"BaseItemType": 0, "GemEffects": [0], "UI_Image": "Art/hover"}, {"BaseItemType": 1, "GemEffects": [1]}],
        "GemEffects": [{"GrantedEffect": 0, "SupportText": "", "GemTags": [0]},
                       {"GrantedEffect": 1, "SupportText": "Supports [Fire] skills.", "GemTags": [0]}],
        "GrantedEffects": [{"ActiveSkill": 0}, {"ActiveSkill": None}],
        "ActiveSkills": [{"Description": "Launch a ball of [Fire|Fire].", "ShortDescription": "Boom.", "Icon_DDSFile": "Art/f.dds"}],
        "GemTags": [{"Name": "[Fire]"}],
    }
    for name, table in rows.items():
        (tables / f"{name}.json").write_text(json.dumps(table), encoding="utf-8")


def test_lore_from_game_tables_and_pob(tmp_path):
    write_tables(tmp_path)
    lore = Lore(FakeData(), root=tmp_path)
    fireball = lore.get("gem", "fireball")
    assert fireball["text"] == "Launch a ball of [Fire|Fire]." and fireball["support"] is False
    assert fireball["tags"] == ["[Fire]"] and fireball["req"]["int"] == 100 and fireball["source"] == "game files, build 123"
    assert lore.get("gem", "Fire Mastery")["support"] is True
    assert lore.get("gem", "Only In PoB")["text"] == "From PoB"  # a gem the export lacks: PoB's words
    assert lore.get("keyword", "ignite")["text"].startswith("An [Ailments|Ailment]")
    assert lore.get("keyword", "test") is None
    assert lore.get("passive", "Zealot's Oath")["type"] == "Keystone"  # the keystone, not a small node of that name
    ring = lore.get("unique", "Ring Of Tests")
    assert ring["implicits"] == ["Adds 1 to 4 Physical Damage to Attacks"]
    assert ring["lines"] == ["(10-20)% increased Fire Damage"]  # the selected variant only, braces gone
    assert lore.get("base", "Iron Ring")["type"] == "Ring"
    assert lore.get("nope", "x") is None and lore.get("gem", "missing") is None
    assert lore.keywords() == {"Ignite": "Ignite"}


def test_lore_without_an_export(tmp_path):
    lore = Lore(FakeData(), root=tmp_path)
    assert lore.get("gem", "Fireball")["text"] == "PoB's words"
    assert lore.get("keyword", "Ignite") is None


def test_plain_and_unique_lines():
    assert plain("Launch [Fire|fire] and [Ignite]") == "Launch fire and Ignite"
    assert unique_lines("no implicits line") == ([], [])


def test_shell_pages_and_scripts():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    for page in ("build", "run", "result", "library", "check", "settings"):
        assert f'data-page="{page}"' in html and f'href="#/{page}"' in html
    scripts = re.findall(r'<script src="/static/([\w.]+)"', html)
    assert scripts.index("tooltip.js") < scripts.index("app.js") < scripts.index("live.js") < scripts.index("shell.js")
    for name in scripts:
        script = (STATIC / name).read_text(encoding="utf-8")
        missing = sorted(i for i in set(re.findall(r'\$\("([\w-]+)"\)', script)) if f'id="{i}"' not in html)
        assert not missing, (name, missing)


def test_art_plan_names_each_things_texture():
    from builder.web.gameart import plan

    tables = {
        "BaseItemTypes": [{"Name": "Fireball", "ItemVisualIdentity": 0}, {"Name": "Iron Ring", "ItemVisualIdentity": 1},
                          {"Name": "A Chair", "ItemVisualIdentity": 2}],
        "ItemVisualIdentity": [{"DDSFile": "Art/2DItems/Gems/Fireball.dds"}, {"DDSFile": "Art/2DItems/Rings/Iron.dds"},
                               {"DDSFile": "Art/2DItems/Hideout/Chair.dds"}, {"DDSFile": "Art/2DItems/Rings/Uniques/Tests.dds"}],
        "UniqueStashLayout": [{"WordsKey": 0, "ItemVisualIdentityKey": 3}],
        "Words": [{"Text": "Ring Of Tests"}],
        "SkillGems": [{"BaseItemType": 0, "GemEffects": [0]}],
        "GemEffects": [{"GrantedEffect": 0}],
        "GrantedEffects": [{"ActiveSkill": 0}],
        "ActiveSkills": [{"Icon_DDSFile": "Art/2DArt/SkillIcons/Fireball.dds"}],
    }
    wanted = plan(tables)
    assert wanted["gems"] == {"Fireball": "Art/2DItems/Gems/Fireball.dds"}
    assert wanted["skills"] == {"Fireball": "Art/2DArt/SkillIcons/Fireball.dds"}
    assert wanted["uniques"] == {"Ring Of Tests": "Art/2DItems/Rings/Uniques/Tests.dds"}
    assert "A Chair" not in wanted["bases"] and wanted["bases"]["Iron Ring"] == "Art/2DItems/Rings/Iron.dds"


def test_art_folder_and_file_route(tmp_path, monkeypatch):
    from fastapi import HTTPException

    from builder.web import app as web, gameart

    assert gameart.current(tmp_path) is None
    folder = tmp_path / "game-art-42"
    (folder / "img").mkdir(parents=True)
    (folder / "img" / "abc.webp").write_bytes(b"RIFF")
    (folder / "index.json").write_text(json.dumps({"version": gameart.VERSION, "gems": {"Fireball": "abc.webp"}}), encoding="utf-8")
    (tmp_path / "game-art-41").mkdir()  # an unfinished older folder (no index) is skipped
    assert gameart.current(tmp_path) == folder
    monkeypatch.setattr(gameart, "current", lambda root=None: folder)
    assert web.art_file("img", "abc.webp").path == folder / "img" / "abc.webp"
    for group, name in (("img", r"..\index.json"), ("tables", "abc.webp"), ("img", "missing.webp"), ("img", ".hidden")):
        try:
            web.art_file(group, name)
        except HTTPException as error:
            assert error.status_code == 404
        else:
            raise AssertionError((group, name))
