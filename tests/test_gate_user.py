"""The user-style benchmark requests (benchmarks/user_requests) stay valid as the game data changes."""
import importlib.util

from builder import ROOT


def test_every_user_benchmark_request_compiles():
    spec = importlib.util.spec_from_file_location("gate_user", ROOT / "benchmarks" / "gate_user.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    found = dict(module.load_requests([]))  # raises SystemExit on any request the compiler rejects
    # (SEARCHB49, POE2T37373: Little Minions no longer waits: its search gave 33,683 DPS, 26,087 of it from Kelari's Deception, nothing missed)
    assert set(found) == {"et_acolyte_shaman", "ice_shot_gemling", "little_minions_varashta", "lowlife_infernalist_fireball"}
    assert all(r.seed_code is None and r.max_buttons for r in found.values())  # requests as the user writes them
    assert all(r.budget.divines == 150 for r in found.values())  # the user, 12 Nov: "around 100-200div"
    assert found["et_acolyte_shaman"].floors.life_es == 5000 and found["et_acolyte_shaman"].max_buttons == 3


def test_a_waiting_request_is_left_out_unless_asked_for(tmp_path, monkeypatch):
    import json

    spec = importlib.util.spec_from_file_location("gate_user", ROOT / "benchmarks" / "gate_user.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    body = json.loads((ROOT / "benchmarks" / "user_requests" / "ice_shot_gemling.json").read_text(encoding="utf-8"))
    (tmp_path / "waiting.json").write_text(json.dumps(body | {"waits_for": "a model"}), encoding="utf-8")
    monkeypatch.setattr(module, "REQUEST_DIR", tmp_path)
    assert module.load_requests([]) == []
    assert [name for name, _ in module.load_requests([], include_waiting=True)] == ["waiting"]


def test_little_minions_asks_for_its_command_first():
    import json

    body = json.loads((ROOT / "benchmarks" / "user_requests" / "little_minions_varashta.json").read_text(encoding="utf-8"))
    from builder.request.schema import BuildRequest

    request = BuildRequest.model_validate(body)
    # (MAINRULE5, FIX FOR TRAIN188 (f)) its main_skill folds into the required skills, first (MAINRULE2; THE USER 19 Dec)
    assert request.main_skill is None and request.require.skills[:1] == ["Kelari's Deception"]
    assert request.max_buttons == 2


def test_a_request_needing_a_1_0_preview_unique_compiles(tmp_path, monkeypatch):
    """SEARCHB30 (BUILDTEST10's F25): gate_user checks requests against the data the request sees, as the web form and
    the search do, so a required 1.0 preview unique (Benevolence) is no longer 'Unknown unique'."""
    import json

    spec = importlib.util.spec_from_file_location("gate_user", ROOT / "benchmarks" / "gate_user.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    body = json.loads((ROOT / "benchmarks" / "user_requests" / "ice_shot_gemling.json").read_text(encoding="utf-8"))
    body.setdefault("require", {}).setdefault("uniques", []).append("Benevolence")
    (tmp_path / "needs_benevolence.json").write_text(json.dumps(body), encoding="utf-8")
    monkeypatch.setattr(module, "REQUEST_DIR", tmp_path)
    monkeypatch.delenv("POE2_RULES", raising=False)  # (the 1.0 rules: the preview content is on)
    found = dict(module.load_requests([]))
    assert "Benevolence" in found["needs_benevolence"].require.uniques
