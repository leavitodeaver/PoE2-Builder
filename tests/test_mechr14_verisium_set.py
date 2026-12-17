"""(MECHR14, the manager 17 Dec 02:06 row 2) Skyfall's "Verisium-Infused" stat set goes through the chooser's Infusion
gate at the share of casts finding a Verisium Infusion (assumptions.VERISIUM_ELEMENT's note), not offered ungated."""
from types import SimpleNamespace

from builder.search import assumptions as A, models


class _Build:
    def __init__(self, speed):
        self.speed = speed

    def call(self, name, **_):
        if name == "stats":
            return {"Speed": self.speed}
        if name == "sourceLines":
            return {"lines": [{"text": "Every 5 seconds, gain a Verisium Infusion"}]}
        if name == "groups":
            return {"groups": [], "mainSocketGroup": 1}
        raise AssertionError(name)


def _stub(speed, glory):
    seen = {}

    def skyfall_infused(uses, texts):
        seen["uses"], seen["texts"] = uses, texts
        return 0.4, "stub"
    stub = SimpleNamespace(build=_Build(speed), glory_caps=lambda: glory, skyfall_infused=skyfall_infused,
                           main_skill=lambda: models.SKYFALL)
    stub.verisium_set_share = lambda casts=None: A.Assumptions.verisium_set_share(stub, casts)
    return stub, seen


def test_the_verisium_label_is_an_infused_set_of_its_own_element():
    m = A.INFUSED_ELEMENT.search("Verisium-Infused")
    assert m is not None and m.group(1).capitalize() == A.VERISIUM_ELEMENT
    assert A.INFUSED_ELEMENT.search("Skyfall") is None
    assert A.INFUSED_ELEMENT.search("Cold-Infused").group(1).capitalize() == "Cold"


def test_the_share_is_skyfalls_own_over_the_casts_its_glory_pays_for():
    stub, seen = _stub(2.0, {models.SKYFALL: (0.5, "glory")})
    assert A.Assumptions.infusion_share(stub, A.VERISIUM_ELEMENT, set()) == (0.4, "stub")
    assert seen["uses"] == 0.5 and seen["texts"] == ["Every 5 seconds, gain a Verisium Infusion"]
    stub, seen = _stub(0.3, {models.SKYFALL: (0.5, "glory")})
    A.Assumptions.verisium_set_share(stub)
    assert seen["uses"] == 0.3
    stub, seen = _stub(2.0, {})  # (no Glory reading: PoB's casts)
    A.Assumptions.verisium_set_share(stub, 1.5)
    assert seen["uses"] == 1.5


def test_no_casts_no_share_and_the_set_is_not_offered():
    stub, seen = _stub(2.0, {models.SKYFALL: (0.0, "no Glory")})
    share, how = A.Assumptions.verisium_set_share(stub)
    assert share == 0.0 and "no Glory" in how and "uses" not in seen


def test_the_chosen_verisium_set_gets_its_share_factor_and_no_resolver_pass():
    from builder.search import conditions as C
    # (assumptions' Infused factor line reads conditions.INFUSED_SET; Conditions.allows never passes it on its own)
    assert C.INFUSED_SET.search("Verisium-Infused") is not None
    assert C.stat_set_needs("Verisium-Infused") == [None]
