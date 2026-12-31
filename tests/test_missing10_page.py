"""(MISSING10) MISSING9's O10 on the page itself, in headless Edge (no window), against a server in this process: a required item
dearer than the whole budget counts as already owned (THE USER, 24 Dec 2026), and the form and the shopping list both say so.
No PoB. With POE2_LOOK=<folder> it also leaves pictures of both there."""

import json
import os

from builder.request.schema import BuildRequest
from builder.web import app as web
from items30_help import game_data
from test_ui10_page import drive  # noqa: F401 (the fixture)

BOW = "The Flame of Hope"
LOOK = os.environ.get("POE2_LOOK")


def shot(name: str, clip: str) -> list[dict]:
    return [{"shot": os.path.join(LOOK, name), "clip": clip}] if LOOK else []


def test_the_form_and_the_shopping_list_say_what_a_dear_required_item_costs(drive, monkeypatch):  # noqa: F811
    from builder.report.shopping import shopping_list

    monkeypatch.setattr(web, "market_prices", lambda table=None: {
        "unique_prices": {BOW: [9.16, 100]}, "gem_prices": {}, "augment_prices": {}, "unique_versions": {}})
    asked = BuildRequest(name="dear", require={"uniques": [BOW]}, budget={"divines": 5}).model_dump(mode="json")
    fits = BuildRequest(name="fits", require={"uniques": [BOW]}, budget={"divines": 20}).model_dump(mode="json")
    bow = next(u for u in game_data().uniques if u["name"] == BOW)
    shop = shopping_list({
        "request": {"budget": {"divines": 5}},
        "beyond_budget": {"total": 9.16, "items": [{"kind": "uniques", "name": BOW, "price": 9.16, "copies": 1, "why": ""}]},
        "gear": {"Weapon 1": {"name": BOW, "base": bow["base"], "type": "Bow", "unique": True, "price": 0.0, "confidence": "owned",
                              "owned": True, "market_price": 9.16}},
        "groups": []}, game_data(), {}, {})
    box = "(() => { const b = document.getElementById('request-problems'); return b.hidden ? 'nothing' : b.innerText; })()"
    write = lambda request: (f"(() => {{ writeForm({json.dumps(request)}); return checkRequest(); }})()"
                             ".then(() => 'CHECKED it')")
    # (the page checks half a second after a change, and the first check loads the game data: up to 20 s, on a busy PC longer)
    until = lambda what: ("new Promise((done) => { const end = Date.now() + 40000, t = setInterval(() => { const b = "
                          f"document.getElementById('request-problems'); if (({what}) || Date.now() > end) "
                          "{ clearInterval(t); done('WAITED it'); } }, 200); })")
    said = drive([
        {"eval": write(asked)}, {"eval": until("!b.hidden")}, {"eval": f"'DEAR ' + {box}"},
        {"eval": "document.getElementById('request-problems').scrollIntoView({block: 'center'}), 'SEEN ' + "
                 "!!document.getElementById('request-problems').getClientRects().length"},
        {"eval": "'WIDTH ' + JSON.stringify((() => { const b = document.getElementById('request-problems'); "
                 "return [b.scrollWidth, b.clientWidth]; })())"},
        *shot("form.png", "#request-problems"),
        {"eval": write(fits)}, {"eval": until("b.hidden")}, {"eval": f"'FITS ' + {box}"},
        {"eval": f"(() => {{ const s = shoppingSection({json.dumps(shop)}); s.id = 'm10-shop'; document.querySelector('main').prepend(s); "
                 "return 'LIST ' + [...s.querySelectorAll('tbody tr')].map((r) => r.innerText.replace(/\\s+/g, ' ')).join(' || '); })()"},
        *shot("shopping.png", "#m10-shop"),
    ])
    assert BOW in said["DEAR"] and "9.16" in said["DEAR"] and "full 5 divines" in said["DEAR"], said
    assert said["SEEN"] == "true"
    wide, room = json.loads(said["WIDTH"])
    assert wide <= room + 1, "the note runs out of its box"
    assert said["FITS"] == "nothing", said
    rows = said["LIST"].split(" || ")
    assert any(BOW in r and "on top: 9.2" in r for r in rows), rows  # (the list rounds its prices)
    assert rows[-1].startswith("On top") and "9.2 divine" in rows[-1] and "already yours" in rows[-1], rows


def test_the_form_and_the_shopping_list_mark_a_support_nobody_offers(drive):  # noqa: F811
    from builder.report.shopping import shopping_list

    shop = shopping_list({"request": {}, "gear": {}, "groups": [{"gems": [{"name": "Boneshatter"}, {"name": "Dazzle", "support": True}]}]},
                         game_data(), {}, {})
    said = drive([
        {"eval": "'NOTES ' + JSON.stringify(Object.fromEntries(pickerItems('supports').filter((x) => "
                 "['Dazzle', 'Rime', 'Rapid Attacks I', 'Tumult', 'Bloodlust'].includes(x.name)).map((x) => [x.name, x.note || ''])))"},
        {"eval": f"(() => {{ const s = shoppingSection({json.dumps(shop)}); s.id = 'm10-shop'; document.querySelector('main').prepend(s); "
                 "return 'LIST ' + [...s.querySelectorAll('tbody tr')].map((r) => r.innerText.replace(/\\s+/g, ' ')).join(' || '); })()"},
        *shot("unlisted.png", "#m10-shop"),
    ])
    mark = "nobody offers it in the league"
    assert json.loads(said["NOTES"]) == {"Dazzle": mark, "Rime": mark, "Rapid Attacks I": "", "Tumult": mark}, said  # (Bloodlust: a legacy gem; Tumult: 0 since 25 Dec)
    (row,) = [r for r in said["LIST"].split(" || ") if "Dazzle" in r]
    assert mark in row and "0 listings" in row and "\u2013" in row, row  # (no price)
