"""SEARCHB30 (the manager 12 Dec 10:26): every saved result records what made it (inner.made_with), so a reload can say
it was made by an older version. Pure."""
import json

from builder.search import inner


def test_made_with_names_code_rules_tree_and_data():
    out = inner.made_with()
    assert set(out) >= {"commit", "dirty", "rules", "tree", "tree_switch", "game_data", "pob_data"}
    assert out["rules"] in ("1.0", "0.5")
    assert out["commit"] is None or len(out["commit"]) == 10
    assert out["game_data"] is None or out["game_data"].startswith("game-")
    assert out["pob_data"] is None or set(out["pob_data"]) >= {"pob_commit", "overlay", "overlay_folder", "overlay_stamp"}
    json.dumps(out)  # (saved with the result)


def test_the_rules_switch_is_read(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert inner.made_with()["rules"] == "0.5"


def test_a_part_that_cant_be_read_is_none_not_a_failure(monkeypatch):
    from builder import rules10

    def broken():
        raise RuntimeError("no rules")

    monkeypatch.setattr(rules10, "on", broken)
    assert inner.made_with()["rules"] is None


def test_the_result_dict_carries_it():
    import inspect

    assert '"made_with": made_with()' in inspect.getsource(inner)


def test_the_saved_result_keeps_it_or_reads_it_now():
    import inspect

    from builder.search import run

    assert '"made_with": final.get("made_with") or made_with_now()' in inspect.getsource(run)
    assert run.made_with_now()["rules"] in ("1.0", "0.5")
