"""GEMR38 (FIXUP10 (4), a wrong offer): a tool gem is added only while PoB's dump has neither its name nor its skill id
(1.0's Polar Sparks = the 0.5 stand-in 'Empowered Sparks II', id SupportEmpoweredSparksPlayerTwo). Pure."""
import builder.data as data


def _view(dump, tools, monkeypatch):
    view = data.GameData.__new__(data.GameData)
    monkeypatch.setattr(data.GameData, "_part", lambda self, name: {"gems": dump})
    monkeypatch.setattr(data, "tool_gems", lambda: tools)
    return view


def test_a_renamed_gem_with_the_same_id_drops_the_stand_in(monkeypatch):
    tools = [{"name": "Empowered Sparks II", "grantedEffectId": "SupportEmpoweredSparksPlayerTwo", "sources": []},
             {"name": "Untether", "grantedEffectId": "AbyssalLivingBomb", "sources": []}]
    dump = [{"name": "Polar Sparks", "grantedEffectId": "SupportEmpoweredSparksPlayerTwo"}]
    names = [g["name"] for g in _view(dump, tools, monkeypatch).gems]
    assert names == ["Polar Sparks", "Untether"]  # (Untether's id isn't in this dump: still added)
    assert all("sources" not in g for g in _view(dump, tools, monkeypatch).gems)


def test_the_05_dump_keeps_the_stand_in(monkeypatch):
    tools = [{"name": "Empowered Sparks II", "grantedEffectId": "SupportEmpoweredSparksPlayerTwo"}]
    dump = [{"name": "Empowered Sparks I", "grantedEffectId": "SupportEmpoweredSparksPlayer"}]
    assert [g["name"] for g in _view(dump, tools, monkeypatch).gems] == ["Empowered Sparks I", "Empowered Sparks II"]
