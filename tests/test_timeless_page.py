"""(SEEDS1, part D) A Timeless jewel's number and name on the page, in headless Edge (no window): the boxes beside a required one, and
the lists of the best seeds in the result. No Path of Building; the seeds are made up. With POE2_LOOK=<folder> it leaves pictures there."""

import json
import os

from builder.data.trade_links import with_links
from builder.request.schema import BuildRequest
from test_ui10_page import drive  # noqa: F401 (the fixture)

LOOK = os.environ.get("POE2_LOOK")


def shot(name: str, clip: str) -> list[dict]:
    return [{"shot": os.path.join(LOOK, name), "clip": clip}] if LOOK else []


def test_the_number_and_the_name_go_into_the_request_and_come_back(drive):  # noqa: F811
    asked = BuildRequest(name="seeds", require={"uniques": ["Heroic Tragedy", "Undying Hate"]},
                         timeless_seeds=[{"name": "Heroic Tragedy", "seed": 4242, "conqueror": "Medved"}]).model_dump(mode="json")
    box = "document.querySelectorAll('.seed-box')"
    said = drive([
        {"eval": f"writeForm({json.dumps(asked)}), 'BOXES ' + {box}.length"},
        {"eval": f"'READS ' + [...{box}].map((b) => b.querySelector('input').value + '/' + b.querySelector('select').value).join(' ')"},
        {"eval": "'BACK ' + JSON.stringify(readForm().timeless_seeds)"},
        *shot("form.png", ".chip:has(.seed-box)"),
        {"eval": f"(() => {{ const b = {box}[1]; const [n, s] = [b.querySelector('input'), b.querySelector('select')]; n.value = '12321'; "
                 "n.dispatchEvent(new Event('change', { bubbles: true })); s.value = 'Kurgal'; "
                 "s.dispatchEvent(new Event('change', { bubbles: true })); return 'TYPED ' + JSON.stringify(readForm().timeless_seeds); })()"},
        {"eval": "'WIDE ' + JSON.stringify([...document.querySelectorAll('.seed-box input')].map((b) => b.getBoundingClientRect().width))"},
    ])
    assert said["BOXES"] == "2" and said["READS"] == "4242/Medved /", said
    assert json.loads(said["BACK"]) == [{"name": "Heroic Tragedy", "seed": 4242, "conqueror": "Medved"}]
    assert json.loads(said["TYPED"])[1] == {"name": "Undying Hate", "seed": 12321, "conqueror": "Kurgal"}, said
    assert all(width > 60 for width in json.loads(said["WIDE"])), said


def test_the_result_lists_the_best_seeds(drive):  # noqa: F811
    lists = with_links([
        {"jewel": "Heroic Tragedy", "version": 6, "socket": 61834, "worn": None, "instead_of": ["Voices"], "price": 1.5, "listed": 1.2, "dps": 1000.0,
         "conquerors": ["Vorana", "Medved", "Olroth"], "notables": {"11": "Heavy Buffer", "12": "Eldritch Will"},
         "rows": [{"seed": 4242, "gain": 0.0312, "dps": 1042.0, "changes": {"11": "Runic Fury", "12": "Ice Storm"}},
                  {"seed": 777, "gain": -0.002, "dps": 990.0, "changes": {"11": "Runic Fury", "12": "Runic Fury"}}]},
        {"jewel": "Undying Hate", "version": 7, "socket": 61834, "worn": 12321, "instead_of": [], "price": None, "dps": 1000.0,
         "conquerors": ["Kurgal"], "notables": {"11": "Heavy Buffer"}, "rows": [{"seed": 12321, "gain": 0.0, "dps": 1000.0, "changes": {"11": "Refutation"}}]},
        {"jewel": "Undying Hate", "version": 7, "socket": 61834, "worn": None, "instead_of": [], "price": None, "dps": 1000.0,
         "conquerors": ["Kurgal"], "notables": {"11": "Heavy Buffer"}, "rows": [{"seed": 777, "gain": 0.1, "dps": 1100.0, "changes": {"11": "Refutation"}}]},
    ], "Some League")
    text = "s.innerText.replace(/\\s+/g, ' ')"
    show = ("(() => {{ const s = seedSection({found}, {{ shopping: {{ ssf: {ssf} }} }}); s.id = 'seeds-{n}'; document.querySelector('main').prepend(s); "
            "return '{word} ' + JSON.stringify([" + text + ", [...s.querySelectorAll('a')].map((a) => a.href)]); }})()")
    said = drive([
        {"eval": show.format(found=json.dumps(lists[0]), ssf="false", n=1, word="FIRST")}, *shot("list.png", "#seeds-1"),
        {"eval": show.format(found=json.dumps(lists[1]), ssf="false", n=2, word="SECOND")}, *shot("worn.png", "#seeds-2"),
        {"eval": show.format(found=json.dumps(lists[0]), ssf="true", n=3, word="SSF")},
        {"eval": show.format(found=json.dumps(lists[2]), ssf="false", n=4, word="AVERAGE")},
    ])
    first, links = json.loads(said["FIRST"])
    assert "for sale about 70 times in 100" in first and "any number costs about 1.5 divine" in first, first
    assert "if you find it" in first and "place of Voices" in first and "makes no difference" in first and "1.5" in first
    assert "4242 +4.2% +0.031 Heavy Buffer → Runic Fury · Eldritch Will → Ice Storm" in first and "777 -1.0% -0.002" in first, first
    assert links == [r["link"] for r in lists[0]["rows"]] + [x["link"] for x in lists[0]["links"]]
    second, _ = json.loads(said["SECOND"])
    assert "Whether anybody sells one of these isn't known" in second and "divine" not in second
    assert "has seed 12321 in it now" in second and "by Kurgal" in second
    assert "counted as the average of them all" in json.loads(said["AVERAGE"])[0]
    without, none = json.loads(said["SSF"])
    assert "4242" in without and none == [] and "trade site" not in without.lower()
