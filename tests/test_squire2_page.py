"""SQUIRE2 (U144): the page's parts for your Squire's gear, in headless Edge (no window) against a server in this process:
"Worn by: My Squire" on a pasted item, shown only with a Squire in the build, his gear panel, and the note that his gear is
missing. No PoB."""
from __future__ import annotations

import json
import os

from builder.pob import codes
from builder.request.schema import BuildRequest
from test_squire2_gear import MAUL, _xml
from test_ui10_page import drive  # noqa: F401 (the fixture)

SHOTS = os.environ.get("SQUIRE2_SHOTS")  # a folder for pictures of the page (looked at by hand; unset: none)


def _write(**fields) -> dict:
    return {"eval": f"(() => {{ writeForm({json.dumps(BuildRequest(**fields).model_dump(mode='json'))}); return 'WROTE it'; }})()"}


def _shot(name: str, clip: str) -> list[dict]:
    return [{"clip": clip, "shot": f"{SHOTS}/{name}.png"}] if SHOTS else []


BOXES = "document.getElementById('owned-wearer-box').hidden + ' ' + document.getElementById('owned-squire-hint').hidden"


def _until(js: str) -> dict:
    """Wait until `js` is true, 40 s at most (the first check of a cold server takes seconds)."""
    return {"eval": f"new Promise((done) => {{ const from = Date.now(); const t = setInterval(() => {{ if (({js}) || "
                    "Date.now() - from > 40000) { clearInterval(t); done('WAITED once'); } }, 200); })"}


def test_whose_item_it_is_is_asked_only_with_a_squire(drive):  # noqa: F811
    seed = codes.encode(_xml("Summon Squire", "Boneshatter"))
    said = drive([
        _write(), {"eval": "checkRequest().then(() => 'CHECKED it')"}, {"eval": f"'WITHOUT ' + {BOXES}"},
        _write(seed_code=seed), _until("!document.getElementById('owned-wearer-box').hidden"), {"eval": f"'WITH ' + {BOXES}"},
        {"eval": "'PROBLEMS ' + document.body.textContent.includes(\"Your Squire's gear is missing, so this number is too low\")"},
        {"eval": f"""(() => {{ document.getElementById('owned-text').value = {json.dumps(MAUL)};
            const who = document.getElementById('owned-wearer'); who.value = 'squire'; who.dispatchEvent(new Event('change'));
            document.getElementById('owned-read').click(); return 'SLOT ' + document.getElementById('owned-slot').disabled; }})()"""},
        _until("!document.getElementById('owned-add').disabled"), {"eval": "'READ ' + document.getElementById('owned-preview').textContent"},
        {"eval": "(() => { document.getElementById('owned-add').click(); return 'ADDED it'; })()"},
        {"eval": "checkRequest().then(() => 'CHECKED it')"},
        {"eval": "'LIST ' + document.getElementById('owned-list').textContent"},
        {"eval": "'SENT ' + JSON.stringify(readForm().owned_items.map((i) => [i.slot, i.wearer]))"},
        {"eval": "'STILL ' + document.body.textContent.includes(\"Your Squire's gear is missing, so this number is too low\")"},
        *_shot("form", "#sec-owned"),
    ])
    assert said["WITHOUT"] == "true true" and said["WITH"] == "false false" and said["PROBLEMS"] == "true"
    assert said["SLOT"] == "true" and "your Squire's Doom Crusher" in said["READ"]
    assert "Worn by your Squire (Weapon 1)" in said["LIST"]
    assert json.loads(said["SENT"]) == [["Weapon 1", "squire"]] and said["STILL"] == "false"


def test_the_result_has_a_panel_for_him_only_with_a_squire(drive):  # noqa: F811
    result = {"squire": {"skills": ["Whirling Assault", "Tempest Bell"], "supports": ["Expanse"], "where": "Skills Panel: here",
                         "check": "One level lower.", "free_slots": ["Gloves"], "note": None, "pasted": "came without his gear"},
              "squire_gear": {"Weapon 1": {"name": "Squire's Maul", "base": "Maul", "price": 3.0, "confidence": "estimate",
                                           "affixes": ["Adds 20 to 40 Physical Damage"]},
                              "Helmet": {"name": "My Hat", "base": "Hat", "price": 0.0, "confidence": "owned", "affixes": []}}}
    bare = {"squire": {**result["squire"], "note": "Your Squire's gear is missing", "pasted": None}, "squire_gear": {}}
    draw = "(() => { const box = document.createElement('div'); box.id = '%s'; box.append(squireSection(%s) ?? 'nothing'); " \
           "(document.querySelector('main') ?? document.body).prepend(box); return '%s ' + box.textContent; })()"
    said = drive([{"eval": draw % ("one", json.dumps(result), "PANEL")}, {"eval": draw % ("two", json.dumps(bare), "BARE")},
                  {"eval": draw % ("three", "{}", "NONE")}, *_shot("panel", "#one"),
                  {"eval": "'HIS ' + squireDpsNote({mainSkill: 'Shield Skill', squire: {dps: 17000, saved_dps: 397}}).textContent"},
                  {"eval": "'NOT ' + squireDpsNote({mainSkill: 'Shield Skill', squire: {dps: null, saved_dps: 397}})"}])
    assert "damage is your Squire's" in said["HIS"] and "saved on Shield Skill, which deals 397" in said["HIS"] and said["NOT"] == "null"
    panel = said["PANEL"]
    assert panel.startswith("Your Squire's gear") and "Skills Panel: here" in panel and "Squire's Maul" in panel
    assert "3" in panel and "divine" in panel and "yours" in panel and "Free choice: Gloves" in panel
    assert "His skills: Whirling Assault, Tempest Bell · with Expanse" in panel and "came without his gear" in panel
    assert "gear is missing" in said["BARE"] and said["NONE"] == "nothing"
