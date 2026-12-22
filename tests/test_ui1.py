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
    assert scripts.index("tooltip.js") < scripts.index("picker.js") < scripts.index("app.js") < scripts.index("live.js") < scripts.index("shell.js")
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
        # (UI2) each class's and ascendancy's illustration; the game's unused and disabled rows left out
        "Characters": [{"Name": "Duelist", "PassiveTreeImage": "Art/2DArt/BaseClassIllustrations/DuelistBaseIllustration.dds"}],
        "Ascendancy": [{"Name": "Titan", "PassiveTreeImage": "Art/2DArt/BaseClassIllustrations/TitanAscendancy.dds"},
                       {"Name": "[DNT-UNUSED] Rodman", "PassiveTreeImage": "Art/2DArt/BaseClassIllustrations/TitanAscendancy.dds"},
                       {"Name": "Old", "Disabled": True, "PassiveTreeImage": "Art/2DArt/BaseClassIllustrations/Old.dds"}],
    }
    wanted = plan(tables)
    assert wanted["classes"] == {"Duelist": "Art/2DArt/BaseClassIllustrations/DuelistBaseIllustration.dds"}
    assert wanted["ascendancies"] == {"Titan": "Art/2DArt/BaseClassIllustrations/TitanAscendancy.dds"}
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


# The rendered result page, with the scripts loaded as a browser loads them (the manager's review, 9 Dec 22:22: no icon
# and no hover card showed, because art.js's and tooltip.js's top-level consts were not on globalThis) -----------------

RENDER_FIXTURE = {
    "keywords": {"Shock": "Shock"},
    "art": {"available": True, "build": "1", "fonts": {}, "gems": {"Scouring Flame": "b.webp"},
            "skills": {"Tempest Bell": "a.webp"}, "uniques": {"Ring Of Tests": "c.webp"}, "bases": {}, "ui": {},
            "classes": {"Druid": "d.webp"}, "ascendancies": {"Oracle": "e.webp"}},
    "result": {
        "feasible": True, "label": "Oracle · Tempest Bell · Quarterstaff", "code": "eNo",
        "summary": {"className": "Druid", "ascendClassName": "Oracle", "level": 95, "allocated": 110, "ascendancyAllocated": 8},
        # (UI7; BUILDTEST4) the ascendancy passives taken: two notables, two small ones
        "ascendancy_nodes": [{"name": "Visions of Paradise", "type": "Notable", "virtual": False},
                             {"name": "Oracle", "type": "Normal", "virtual": False},
                             {"name": "Oracle", "type": "Normal", "virtual": False},
                             {"name": "Unfurling Mind", "type": "Notable", "virtual": False}],
        "dps": {"full": 1234567, "main": 1000000}, "stats": {}, "checks": [], "verified": True,
        "gear": {"Ring 1": {"name": "Ring Of Tests", "base": "Iron Ring", "unique": True, "price": 1, "confidence": "HIGH"}},
        "spent": 1.0,
        "shopping": {"items": [{"slot": "Ring 1", "kind": "unique", "name": "Ring Of Tests", "base": "Iron Ring", "price": 1.0,
                                "confidence": "poe.ninja"}], "total": 1.0, "budget": 10, "league": "Standard"},
        "groups": [{"enabled": True, "main": True, "gems": [{"name": "Tempest Bell"}, {"name": "Scouring Flame"}]}],
        "conditions": [], "notes": ["Shock makes targets take more damage (UNVERIFIED)."],
        "evaluations": 10, "seconds": 5, "evals_per_second": 2, "workers": 1, "saved_as": "r.json",
    },
}


def node_exe():
    found = sorted((pathlib.Path(__file__).resolve().parents[1] / "tools" / "node").glob("node-*/node.exe"))
    return found[-1] if found else None


def test_rendered_result_has_icons_and_hover_cards(tmp_path):
    import subprocess

    import pytest

    node = node_exe()
    if node is None:
        pytest.skip("no portable Node.js under tools/node (see builder/data/gamefiles.py)")
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps(RENDER_FIXTURE), encoding="utf-8")
    check = pathlib.Path(__file__).resolve().parent / "ui1_render_check.mjs"
    done = subprocess.run([str(node), str(check), str(STATIC), str(fixture)], capture_output=True, text=True, encoding="utf-8",
                          timeout=120, stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stderr
    page = json.loads(done.stdout.strip().splitlines()[-1])
    assert page["onGlobal"] == {"Art": "object", "Tips": "object"}
    # (UI8; THE USER 10 Dec: "if you remove or toggle a passive from req>ban (or vice versa), it doesn't update on the
    # tree. those need to match up") the tree draws exactly the Passives list after every change, from either side:
    # a tree click / right click, the chip's switch both ways, its ×, the row's picker, a click that clears, a load
    # (UI8; UIBREAK1 F25) a run Stop was pressed on: 'Stopping…' (off) and the stopping line, the strip too
    # (UI9; UIBREAK2 F29) a new request saved under a taken name asks (nothing sent), then '(copy)' or replaces row 7
    # (UI10; UIBREAK3 F36) unsaved edits: 'New request' / opening a row asks (Discard them / Keep editing), keeps the
    # edits until told, then shows the form; nothing unsaved: no question
    # (UI10; UIBREAK3 F44) Check a build names the request its rows judge (a saved result's own first); the button
    # re-checks against the Build form's request, and back
    # (UI10; UIBREAK3 F40) the Run page's status line: the phase until a build is scored, then progress; Finished
    r = page["runLine"]
    assert r["none"] == "Starting…" and r["screening"] == "Screening 393 skills · no build scored yet", r
    assert r["scored"].startswith("5 evaluations/s") and r["endedUnscored"] == "Finished.", r
    # (UI10; UIBREAK3 F42) the choose-one option taken, beside its parent; one whose parent isn't listed stays named
    assert page["choiceLine"] == "Knight: Glorious Entrance · Lead the Crusade (Crusade of Faith) · Lone Choice · 1 small passive", page["choiceLine"]
    # (QUEST1; THE USER 14 Dec, "Offer them, labelled") a quest-locked passive is named with its quest, small ones too
    assert page["questLine"] == ("Acolyte of Chayula: Chaos Damage (needs a quest: Q) · Archon of Chayula (needs a quest: Q)"
                                 " · 1 small passive"), page["questLine"]
    a = page["against"]
    assert a["bodies"] == [None, "form"], a
    assert 'searched with ("Knight request")' in a["first"]["note"] and "Build form's request instead" in a["first"]["note"], a
    assert "≥ 20" in a["first"]["row"] and "≥ 75" in a["second"]["row"], a
    assert a["second"]["note"].startswith("Judged against the Build form's request") and "own request" in a["second"]["note"], a
    d = page["discard"]
    assert d["asked"]["asked"] and d["asked"]["name"] == "Unsaved work" and d["asked"]["hash"] == "#/library", d
    assert "unsaved" not in d["asked"]["text"] and "haven't saved" in d["asked"]["text"] and '"Unsaved work"' in d["asked"]["text"], d
    assert d["asked"]["buttons"] == ["Discard them", "Keep editing"], d
    assert d["kept"] == {"asked": False, "name": "Unsaved work", "hash": "#/build"}, d
    assert d["discarded"] == {"asked": False, "name": "", "hash": "#/build"}, d
    assert d["clean"] == {"asked": False, "name": "", "hash": "#/build"}, d
    assert d["openAsked"]["asked"] and d["openAsked"]["name"] == "Unsaved again" and 'Opening "Other"' in d["openAsked"]["text"], d
    assert d["opened"] == {"asked": False, "name": "Other", "hash": "#/build"}, d
    # (UI10; UIBREAK3 F37) a Library row: its name in its own box, the date under it ('Saved ...'), so a long name can't
    # squeeze the date
    assert d["row"] == {"cls": "open request-entry", "kids": ["open-name", "hint saved-when"], "date": True}, d["row"]
    assert ".saved-list .open.request-entry { flex-direction: column;" in (STATIC / "style.css").read_text(encoding="utf-8")
    clash = page["nameClash"]
    assert clash["asked"]["posts"] == 0 and 'already called "My build"' in clash["asked"]["text"], clash
    assert clash["asked"]["buttons"] == ["Replace it", "Save as new", "Cancel"], clash
    assert clash["posts"] == [{"id": None, "overwrite": False, "name": "My build (copy)"},
                              {"id": 7, "overwrite": True, "name": "My build"}], clash["posts"]
    # (UI10; UIBREAK3 F38) 'my build' in other case / spaces asks too, nothing sent
    assert clash["caseAsked"]["posted"] == 0 and 'already called "My build"' in clash["caseAsked"]["text"], clash["caseAsked"]
    # (UI9; UIBREAK2 F30) a refused workers change: the select back to the server's 10, a plain error line
    assert page["workersFail"]["value"] == "10", page["workersFail"]
    assert page["workersFail"]["error"].startswith("Couldn't change the workers (") and "still uses 10" in page["workersFail"]["error"]
    # (UI9; UIBREAK2 F27) Keep working's minutes: refused with a plain line (nothing sent) unless a whole 1-240
    mins = page["minutes"]
    assert [v for v, problem in mins.items() if problem is None] == ["5", "240", " 30 "], mins
    assert "isn't a number" in mins["1e"] and "Type how many minutes" in mins[""] and "(not 2.5)" in mins["2.5"], mins
    src = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "Number(chosen.value) || 5" not in src and "minutesProblem(chosen.value, chosen.validity?.badInput)" in src
    st = page["stopping"]
    assert st["button"] == "Stopping…" and st["disabled"] is True, st
    assert st["status"].startswith("Stopping") and st["strip"].startswith('Stopping "Spark"'), st
    assert st["phase"].startswith("Stopping"), st  # (the Run page's phase line too, from the server's flag)
    # (the manager 21:36) once it has ended: 'Stopped' from the server's status, the Stop button and the strip gone
    assert st["ended"] == {"status": "Stopped: the best build so far is kept.", "phase": "Stopped: the best build so far is kept.",
                           "buttonHidden": True, "stripHidden": True}, st
    # (UI8; UIBREAK1 F20) 'Untitled request' is the name field's placeholder, not its text; it is still what's sent
    assert page["untitled"] == {"fresh": {"field": "", "sent": "Untitled request"},
                                "named": {"field": "My Spark build", "sent": "My Spark build"}}, page["untitled"]
    assert 'id="name" class="title-input" placeholder="Untitled request"' in (STATIC / "index.html").read_text(encoding="utf-8")
    # (UI8; UIBREAK1 F17) one tap per action (sweeps start 420 Hz select, 300 Hz ban): a refused Optimize click is the
    # ban tap alone, a starting one the select tap alone; an Enter pick taps, a refused one lower
    assert page["taps"] == {"refused": [300], "started": [420], "enter": [420], "enterRefused": [300]}, page["taps"]
    # (UI8; UIBREAK1 F14) a result that fails to open: its error under the plain 'Result' title, not the last result's
    assert page["failedOpen"] == {"title": "Result", "body": "Couldn't open nope.json: no such result"}, page["failedOpen"]
    # (UI8; UIBREAK1 F22) three quick 'Load and check' clicks: one calculation; the button is off meanwhile
    assert page["inspectOnce"] == {"empty": "Paste a build code (PoB's Export) first.", "calls": 1, "busy": True,
                                   "after": False, "shown": "not a build code"}, page["inspectOnce"]
    # (UI8; UIBREAK1 F8) a unique left out because its slots are full says so; Escape clears the note
    fr = page["fullRing"]
    assert fr["full"] == "“Blackheart” wasn't added: the ring slots are full (Ring A, Ring B, Ring C); remove one first.", fr
    assert fr["afterEscape"] == "" and "isn't in the list" in fr["unknown"] and fr["uniques"] == ["Ring A", "Ring B", "Ring C"], fr
    # (UI8; UIBREAK1 F16) Optimize decides on a fresh check: a fixed form starts, a newly illegal one posts nothing,
    # a failed start doesn't keep it blocked
    fc = page["freshCheck"]
    assert fc["fixed"] == 1 and fc["illegal"]["runs"] == 1 and "Arc is both required and banned" in fc["illegal"]["shown"], fc
    assert fc["failed"]["runs"] == 2 and fc["retried"] == 3, fc
    # (UI8; UIBREAK1 F15) a refused start says so, not "can't be met"
    assert fc["failed"]["shown"] == "Couldn't start the searcha run is going", fc
    # (UI8; the manager's ruling) a stale Save asks in the page; Cancel sends nothing more, Overwrite sends overwrite,
    # Save as new sends no id; the opened version goes out with every Save
    st = page["staleSave"]
    assert st["asked"]["buttons"] == ["Overwrite", "Save as new", "Cancel"] and "another tab" in st["asked"]["text"], st
    assert st["cancelled"] and st["overwritten"] == {"id": 5, "version": 3}, st
    # (the manager 21:36) the copy is named apart from the Library's rows: 'Opened' and 'Opened (copy)' exist
    assert st["asNew"] == {"id": 9, "version": 1, "field": "Opened (copy 2)"}, st
    assert st["posts"][-1]["name"] == "Opened (copy 2)" and st["posts"][2]["name"] == "Opened", st
    assert [(p["id"], p["overwrite"]) for p in st["posts"]] == [(5, False), (5, False), (5, True), (5, False), (None, False)], st
    assert all(p["version"] == 1 for p in st["posts"]), st
    # (UI8; UIBREAK1 F1-F5) an excluded name typed in full (Enter or leaving the field) is refused with why; a single
    # field keeps its pick; a loaded value stays; the Supports row refuses a support pinned in a skill
    ex = page["excludedPick"]
    assert ex["enter"] == {"got": [], "left": "", "flag": "“Arc” is banned, so it wasn't added."}, ex
    assert ex["typed"]["got"] == [] and ex["allowed"] == ["Spark"], ex
    assert ex["main"] == {"value": "Fireball", "flag": "“Arc” is banned (Skills row), so it wasn't taken."}, ex
    assert ex["loaded"] == "Arc", ex
    assert page["pinLists"]["forbid"] == [] and "is pinned in Arc" in page["pinLists"]["flag"], page["pinLists"]
    # (UI8; UIBREAK1 F7) Ban on one copy of two: the name goes to Ban (no copy), its chip says it holds both, and back
    # to Require gives both copies, the owned one still owned; a Ban chip's x forgets them
    cf = page["copiesFlip"]
    assert cf["banned"]["require"] == [] and cf["banned"]["forbid"] == ["Andvarius"] and cf["banned"]["owned"] == []
    assert "(all 2 copies, 1 owned: switch back for them)" in cf["banned"]["hint"], cf
    assert cf["back"] == {"require": ["Andvarius", "Andvarius"], "forbid": [], "owned": ["Andvarius"]}, cf
    assert cf["fresh"] == {"require": ["Andvarius"], "owned": []}, cf
    # (UI8; UIBREAK1 F18) a skill that left the list and came back: its pins, bans and owned ticks come back, and aren't
    # sent while it is away; a skill's x still clears its pins
    ms = page["mainSwitch"]
    assert ms["before"] == ms["back"] and json.loads(ms["back"]["pins"]) == [{"skill": "Arc", "supports": ["Arcane Surge"]}], ms
    assert json.loads(ms["back"]["bans"]) == [{"skill": "Arc", "supports": ["Ambush"]}] and ms["back"]["gems"] == ["Arcane Surge"]
    assert ms["away"] == {"pins": "[]", "bans": "[]", "gems": []} and ms["sparkCleared"], ms
    # (UI8; UIBREAK1 F12) unsaved edits: none after a load or a save, nor for a change the page made by itself; yes
    # after a typed edit or a chip change (the page's beforeunload asks then)
    assert page["unsaved"] == {"loaded": False, "quiet": False, "edited": True, "saved": False, "chip": True}
    static = (STATIC / "app.js").read_text(encoding="utf-8")
    assert 'addEventListener("beforeunload"' in static and "if (!hasUnsavedEdits()) return;" in static
    # (UI8; UIBREAK1 F11) adding or removing one of 'Your items' tells the form (the check re-runs, a live run hears it)
    assert page["ownedChange"] == {"added": {"items": 1, "changes": 1}, "removed": {"items": 0, "changes": 2}}
    # (UI8; UIBREAK1 F10) number boxes the browser can't read ("1e"): named at the button, Optimize posts nothing
    bad = page["badNumber"]
    assert bad["issues"] == ["Level: what's typed there isn't a number (fix it or empty the box)",
                             "Min resistance, Fire: what's typed there isn't a number (fix it or empty the box)"], bad
    assert bad["posted"] == 0 and "Level: what's typed" in bad["shown"] and bad["after"] == 0, bad
    sync = page["treeSync"]
    steps = {"treeRequire": (["Heartstopper"], []), "treeBan": (["Heartstopper"], ["Eldritch Battery"]),
             "listToBan": ([], ["Eldritch Battery", "Heartstopper"]), "listToRequire": (["Eldritch Battery"], ["Heartstopper"]),
             "listRemoved": (["Eldritch Battery"], []), "pickerAdded": (["Eldritch Battery", "Heartstopper"], []),
             "treeCleared": (["Heartstopper"], []), "loaded": (["Eldritch Battery"], ["Heartstopper"])}
    for step, (req, ban) in steps.items():
        state = sync[step]
        assert sorted(state["list"]["require"]) == req and sorted(state["list"]["forbid"]) == ban, (step, state)
        assert state["tree"] == {"require": [n.lower() for n in req], "forbid": [n.lower() for n in ban]}, (step, state)
    # hover-card targets: both gems, the unique on the shopping list, and a keyword in the notes
    assert {"gem:Tempest Bell", "gem:Scouring Flame", "unique:Ring Of Tests"} <= set(page["tips"]), page["tips"]
    assert "keyword:Shock" in page["tips"]  # the game's keyword in the search's notes
    assert page["labels"] >= 1  # the note's UNVERIFIED as a badge
    # the game's art: the main skill's icon in the header and the skill card, the support gem's, the unique's
    assert {"/api/art/img/a.webp", "/api/art/img/b.webp", "/api/art/img/c.webp"} <= set(page["icons"]), page["icons"]
    assert "/api/art/img/e.webp" in page["icons"] and "/api/art/img/d.webp" not in page["icons"]  # (UI2) the ascendancy's art
    assert page["header"].startswith("Druid · Oracle, level 95"), page["header"]  # not the ascendancy twice
    # (UI7; BUILDTEST4) the ascendancy's passives by name (hover cards), the small ones counted
    assert page["ascendancy"] == "Oracle: Visions of Paradise · Unfurling Mind · 2 small passives", page["ascendancy"]
    assert {"passive:Visions of Paradise", "passive:Unfurling Mind"} <= set(page["tips"]), page["tips"]
    # (UI2) the searchable dropdown: the whole list on focus (drawn a page at a time), typing narrows it, a click adds
    # at once and closes it, arrows + Enter add from the keyboard, each row has its hover card, a single field keeps it
    picker = page["picker"]
    assert picker["openOnFocus"] and picker["firstPage"] == 120 and picker["count"].startswith("302 to choose from")
    # (each row: the lettered icon placeholder, then the name)
    assert len(picker["filtered"]) == 2 and picker["filtered"][0].endswith("Fireball") and picker["filtered"][1].endswith("Firestorm")
    assert picker["rowTips"] == ["gem:Fireball", "gem:Firestorm"]
    assert picker["afterClick"] == {"picked": ["Firestorm"], "closed": True, "cleared": True}
    assert picker["afterKeys"] == ["Firestorm", "Gem 001"]
    assert picker["single"] == "Gem 002"
    # (UI2) each required skill as a card, 5 support slots each; the pin goes out per skill (MAINRULE2: no main card)
    cards = page["cards"]
    assert cards["cards"] == 2 and cards["main"] == 0 and cards["slots"] == 10, cards
    assert len(cards["filled"]) == 1 and cards["filled"][0].endswith("Chain I×"), cards  # (icon letter, name, ×)
    assert json.loads(cards["pins"]) == [{"skill": "Arc", "supports": ["Chain I"]}]  # the stale "Ghost" pin is gone
    assert json.loads(cards["afterRemove"]) == [{"skill": "Arc", "supports": ["Chain I"]}]
    # (UI2, the manager's review 10 Dec 10:04) (1) a click on a row closes the list, stops there (no <label> re-open)
    # and lets go of the field, in a single field and a list field alike; (2) the field only takes entries: typed text
    # that is exactly an entry (any case) counts as picked (the page hears it, as for a click), text that matches
    # nothing is refused with a note (a single field keeps its last pick), and a loaded free-text value is dropped
    fix = picker["fix"]
    assert fix["clickStopped"] and fix["closedAfterClick"] and fix["letGo"] and fix["value"] == "Gem 000", fix
    assert fix["typedExact"] == "Fireball"
    assert fix["typedJunk"]["value"] == "Fireball" and "isn't in the list" in fix["typedJunk"]["flag"]
    assert fix["enterJunk"] == "Fireball"
    assert fix["settled"]["value"] == "" and "nonsense" in fix["settled"]["flag"]
    assert fix["settledValid"] == "Gem 007"
    assert "pick Fireball" in fix["pageSaw"] and not any("echo" in s or "nonsense" in s for s in fix["pageSaw"])
    assert fix["multiLetGo"]
    assert fix["multi"]["picked"] == ["Gem 003", "Gem 010", "Gem 011"] and fix["multi"]["left"] == ""
    assert "zzz" in fix["multi"]["flag"]
    # (UI3; THE USER 10 Dec) a Require / Ban switch on every entry; 'owned' under it on what the search prices (uniques,
    # augments, priced gems such as lineage supports), not on an item class; owned goes out per kind and only while
    # required; a required skill and a pinned support switch to Ban (the pin leaves its slot), each card has
    # the switch (MAINRULE2: no main skill's card without one); the chosen class card clicked again unselects the class
    # (UI6) the Mechanics box by group with the game's definitions; raw names of older requests map to their entry;
    # the Themes row only with themes in the options, a slider each, 'themes' sent only when set
    ui6 = page["ui6"]
    assert ui6["mechRows"] == ["# Damage types", "Fire damage113 gems", "Cold damage94 gems", "# Minions & companions",
                               "Minions81 gems"], ui6
    assert ui6["mechTip"].startswith("Fire Damage: Fire damage is one of the five") and "Game names: fire" in ui6["mechTip"], ui6
    assert ui6["mechPicked"] == ["Cold damage"], ui6
    # (A67-106) a raw name becomes its entry only where the entry means exactly it (FIRE -> Fire damage); CreatesMinion
    # (Minions = minion + CreatesMinion) stays raw, noted, so a re-save asks for the same gems
    assert [m[0] for m in ui6["mapped"]] == ["CreatesMinion", "Fire damage", "Totemable", "Fire damage"], ui6
    assert "part of “Minions”" in ui6["mapped"][0][1] and "from the game name FIRE" in ui6["mapped"][1][1], ui6
    assert "no longer offered" in ui6["mapped"][2][1], ui6
    assert ui6["noThemesRow"] and ui6["noThemesSent"] and ui6["themesRow"], ui6
    assert ui6["themeRows"] == ["# Ailments", "Bleeding", "# Reach", "Area of effect size"], ui6
    assert ui6["themeLabel"] == "up to 35% DPS", ui6
    assert ui6["themesSent"] == [{"theme": "area", "max_dps_cost": 0.35}], ui6
    assert ui6["themesAfterRemove"] is False, ui6
    ui3 = page["ui3"]
    assert ui3["ringHasToggle"] and ui3["ringOwnBox"] and not ui3["shieldOwnBox"], ui3
    assert ui3["pinOwnBoxes"] == [True, False], ui3  # Rakiata's Flow is priced, Chain I isn't
    assert ui3["owned1"] == {"uniques": ["Ring Of Tests"], "gems": ["Rakiata's Flow"], "augments": ["Iron Rune"]}, ui3
    assert ui3["shieldBanned"] == {"require": [], "forbid": ["Shield"], "chip": True}, ui3
    assert ui3["shieldBack"] == ["Shield"]
    assert ui3["sparkBanned"] == {"require": ["Arc"], "forbid": ["Spark"]} and ui3["firstCardToggle"], ui3
    assert json.loads(ui3["chainBanned"]["pins"]) == [{"skill": "Arc", "supports": ["Rakiata's Flow"]}], ui3
    # (UI5; THE USER 10 Dec: "That skill only") the slot's ban keeps Chain I out of Arc alone, not the build
    assert ui3["chainBanned"]["forbid"] == [], ui3
    assert json.loads(ui3["chainBanned"]["bans"]) == [{"skill": "Arc", "supports": ["Chain I"]}], ui3
    assert "Banned from Arc:" in ui3["chainBanned"]["label"] and "whole build" not in ui3["chainBanned"]["label"], ui3
    assert ui3["owned2"] == [], ui3
    assert ui3["classPicked"] == "Sorceress" and ui3["classAgain"] == "", ui3
    # (UI3, items 3-5) problems beside Optimize: errors and the rule table's warnings (not other warnings), Optimize
    # blocked until they clear; a full Amulet slot offers no other amulet (two rings still leave room); an older
    # request's weapon unique / type / Shield become rows, its "no off hand" is kept; the two point boxes; sounds
    assert ui3["problems"] == {"shown": True, "items": ["X can't", "Y maybe"], "blocked": True}, ui3
    assert ui3["problemsCleared"] == {"hidden": True, "blocked": False}, ui3
    assert ui3["uniquesOffered"] == ["Ring Of Tests", "Ring B"], ui3  # (Amu B and Amu A: the Amulet slot is full)
    assert ui3["legacy"]["uniques"] == ["Ring Of Tests"] and ui3["legacy"]["classes"] == ["Bow"], ui3
    assert ui3["legacy"]["offhand"] == "none" and "None" in ui3["legacy"]["note"], ui3
    assert ui3["legacyShield"] == {"classes": ["Bow", "Shield"], "offhand": "any"}, ui3  # (added to the rows above)
    assert ui3["points"] == [2, 1, 0, 0], ui3
    # (UI5; THE USER 10 Dec: "if I own two of something ... I'll add another") one owned copy per entry
    assert ui3["dupRune"] == {"entries": 2, "ticked": ["augments:Iron Rune:1"], "require": ["Iron Rune"], "owned": ["Iron Rune"]}, ui3
    assert ui3["dupRuneRemoved"] == {"entries": 1, "owned": ["Iron Rune"]}, ui3
    assert ui3["loadedOwned"] == {"entries": 2, "gems": ["Rakiata's Flow"]}, ui3  # (one gem copy owned: the first pin's)
    assert json.loads(ui3["banToPin"]["bans"]) == [], ui3
    assert json.loads(ui3["banToPin"]["pins"]) == [{"skill": "Arc", "supports": ["Rakiata's Flow", "Chain I"]}, {"skill": "Spark", "supports": ["Rakiata's Flow"]}], ui3
    sounds = page["sounds"]
    assert sounds["beforeClick"] == 0 and sounds["afterClick"] == 2 and sounds["afterHover"] == 3 and sounds["mutedSilent"], sounds
    # (UI7; THE USER: "wooden tap") a click: a falling sine 420 -> 180 Hz + a noise click band-passed at 1800 Hz; the
    # noise buffer is made once however many taps play
    assert sounds["sweeps"][0] == [420, 180] and sounds["bands"][0] == 1800 and sounds["buffers"] == 1 and sounds["taps"] == 2, sounds
