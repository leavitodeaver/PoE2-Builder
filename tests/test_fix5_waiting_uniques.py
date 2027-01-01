"""FIX5, U830: a 1.0 unique the game doesn't drop yet (Echo of Kalandra) is not offered; the page says why."""
import pytest

from builder.search import context


@pytest.fixture(autouse=True)
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


def _offered(**request):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    ctx = Context(make_payload(BuildRequest(level=95, class_name="Warrior", main_skill="Boneshatter", **request)))
    return {o.name for o in ctx.item_options.get("Two Hand Sword", []) if o.unique}


def test_the_sword_nobody_can_have_is_not_offered(monkeypatch):
    assert "Echo of Kalandra" not in _offered(budget={"ssf": True})
    monkeypatch.setattr(context, "WAITING_UNIQUES_10", {})  # (the switch: as before)
    assert "Echo of Kalandra" in _offered(budget={"ssf": True})


def test_only_the_1_0_rules_know_it(monkeypatch):
    assert context.gone_unique("Echo of Kalandra", None) and "can't drop yet" in context.waiting_unique("Echo of Kalandra")
    assert not context.gone_unique("Oro's Sacrifice", None) and context.waiting_unique("Oro's Sacrifice") is None
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert context.waiting_unique("Echo of Kalandra") is None


def test_the_page_says_why():
    from builder.web import app

    gone = app.unobtainable_names()["uniques"]
    assert "can't drop yet" in gone.get("Echo of Kalandra", "") and "no longer" in gone["Infernoclasp"]
