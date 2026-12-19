"""ROLES11 (the manager's DECISION 19 Dec 10:03): ONE display filter, report.display.for_display, takes the team's tags out
of everything THE USER reads at render time (the results page, the result cards, the live run view); the stored result
keeps them for the auditors. Checked on THE USER's real run1 + Lightning Coil result (its text fields, a fixture). Pure."""
import copy
import json
import re
from pathlib import Path

from builder.report.display import TAG, for_display, plain

FIXTURE = Path(__file__).parent / "fixtures" / "roles11_run1_coil_text.json"


def _tagged(text: str) -> bool:
    return isinstance(text, str) and " " in text and bool(re.search(r"\b" + TAG + r"\b", text) or "THE USER" in text)


def test_run1s_twenty_tagged_notes_read_plain_and_the_stored_result_keeps_them():
    stored = json.loads(FIXTURE.read_text(encoding="utf-8"))
    before = copy.deepcopy(stored)
    shown = for_display(stored)
    assert stored == before  # (the stored result is never changed)
    tagged = [i for i, n in enumerate(stored["notes"]) if _tagged(n)]
    assert len(tagged) == 20  # (the 20 general notes with a tag, of the result's 78)
    assert not any(_tagged(n) for n in shown["notes"])
    for i, (old, new) in enumerate(zip(stored["notes"], shown["notes"])):
        if i not in tagged:
            assert new == old  # (a note with no tag reads as stored)
    assert len(shown["notes"]) == len(stored["notes"])
    # the cases seen in the scan: a tag ending the note; a tag inside brackets beside words
    roles3 = next(n for n in shown["notes"] if n.startswith("Cast on Charm Use: the build's charms already spend"))
    assert roles3.endswith("so the charm feed left them as they are")
    melee = next(c for c in shown["conditions"] if str(c.get("label", "")).startswith("Melee hit recently"))
    assert melee["label"] == "Melee hit recently (your own melee hits)"


def test_every_prose_field_of_the_result_reads_plain():
    shown = for_display(json.loads(FIXTURE.read_text(encoding="utf-8")))

    def walk(x, key=None):
        if key in ("code",):
            return
        if isinstance(x, str):
            assert not _tagged(x), x[:200]
        elif isinstance(x, dict):
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)

    walk({k: v for k, v in shown.items() if k != "_source"})


def test_machine_text_and_one_word_strings_are_left_alone():
    stored = json.loads(FIXTURE.read_text(encoding="utf-8"))
    shown = for_display({**stored, "request": {"notes": "my MECHR42 build"}, "saved_as": "ROLES7_run1 POE2T33382.json",
                         "slot": "POE2T33382", "probes": ["POE2T34251"]})
    assert shown["code"] == stored["code"]
    assert shown["request"] == {"notes": "my MECHR42 build"} and shown["saved_as"] == "ROLES7_run1 POE2T33382.json"
    assert shown["slot"] == "POE2T33382" and shown["probes"] == ["POE2T34251"]


def test_plain_reads_the_team_s_words_as_the_player_s():
    assert plain("a question for THE USER") == "a question for you"
    assert plain("THE USER's run") == "your run"
    assert plain("(the highest of each, RESEARCH9; MEDIUM-HIGH)") == "(the highest of each; MEDIUM-HIGH)"
    assert plain("already counted (MECHD1, COV74, COV12) here") == "already counted here"
    assert plain("(MECH138's animus_splinters_model: presses from its cooldown)") == \
        "(animus_splinters_model: presses from its cooldown)"
    assert plain("the RESEARCH9 rows, as read") == "the rows, as read"
    assert plain("Charm 3 (98,881 DPS) up 33% (Lightning Coil, 50%)") == "Charm 3 (98,881 DPS) up 33% (Lightning Coil, 50%)"


def test_the_web_responses_go_through_the_filter():
    text = (Path(__file__).resolve().parents[1] / "builder" / "web" / "app.py").read_text(encoding="utf-8")
    assert text.count("return for_display(record.view(") == 4 and "for_display(record.view()) if record" in text
    assert "    return for_display(result)\n" in text and "for_display(result_card(p))" in text
    assert "return record.view()" not in text.replace("for_display(record.view())", "")
