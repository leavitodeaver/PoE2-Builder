"""(MECHR27, the manager 17 Dec item 3) Falling Thunder and Bonestorm consume all their Power Charges a use (1.0:
"per Power Charge Consumed", the old 20% keep chance gone): CONSUMES_ALL, and Falling Thunder's charges a use come from
its spend / its presses."""
from types import SimpleNamespace

from builder.search import conditions


def test_ft_and_bonestorm_consume_all():
    for name in ("Flicker Strike", "Falling Thunder", "Bonestorm"):
        assert name in conditions.CONSUMES_ALL["Power"]
    split = conditions.consume_all_split({"Falling Thunder": 0.5, "Bonestorm": 0.0}, "Power", 1.2, 3.0)
    assert split["Falling Thunder"][0] == 1.2 and split["Falling Thunder"][1] == 0.5


def test_consume_all_per_use():
    build = SimpleNamespace(consume_all={"Power": {"Falling Thunder": (1.2, 0.5, "how")}})
    per, how = conditions.consume_all_per_use(build, "Power", "Falling Thunder", 3.0)
    assert abs(per - 2.4) < 1e-9 and "2.40 Power Charges a use" in how
    per, _ = conditions.consume_all_per_use(build, "Power", "Falling Thunder", 2.0)
    assert per == 2.0  # at most the maximum
    assert conditions.consume_all_per_use(build, "Power", "Bonestorm", 3.0) is None
    assert conditions.consume_all_per_use(SimpleNamespace(), "Power", "Falling Thunder", 3.0) is None
    none_pressed = SimpleNamespace(consume_all={"Power": {"Falling Thunder": (0.0, 0.0, "how")}})
    assert conditions.consume_all_per_use(none_pressed, "Power", "Falling Thunder", 3.0) is None
