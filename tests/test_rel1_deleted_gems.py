"""FROM GEM77 (1.0.0 lines 1205 / 1371): the 1.0 login deletes every Catharsis and Volatility gem, so under the 1.0 rules an
imported build still holding one is scored without it (switched off, with a note); POE2_RULES=0.5 keeps it."""
from __future__ import annotations

from types import SimpleNamespace

from builder import renames10
from builder.search.assumptions import Assumptions


class FakeBuild:
    def __init__(self):
        self.calls = []
        self._groups = [
            {"index": 1, "label": "", "gems": [
                {"name": "Fireball", "level": 20, "quality": 0, "support": False, "enabled": True, "skillId": "FireballPlayer"},
                {"name": "Volatility", "level": 1, "quality": 0, "support": True, "enabled": True},
                {"name": "Catharsis", "level": 1, "quality": 0, "support": True, "enabled": False}]},
            {"index": 2, "label": "Aura", "gems": [{"name": "Herald of Ice", "level": 20, "quality": 0,
                                                    "support": False, "enabled": True}]},
        ]

    def groups(self):
        return self._groups

    def set_group(self, **kwargs):
        self.calls.append(kwargs)
        return {}


def test_deleted_table():
    gone = renames10.deleted()
    assert set(gone) == {"Catharsis", "Volatility"}
    assert gone["Catharsis"]["line"] == 1205 and gone["Volatility"]["line"] == 1371
    assert not any(row["old"] in gone or row["new"] in gone for row in renames10.entries())


def test_import_drops_deleted_gems_under_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    fake = SimpleNamespace(build=FakeBuild())
    assert Assumptions.drop_deleted_10(fake)
    (call,) = fake.build.calls
    assert call["index"] == 1
    by_name = {g["name"]: g for g in call["gems"]}
    assert by_name["Volatility"]["enabled"] is False
    assert "enabled" not in by_name["Fireball"] and by_name["Fireball"]["skillId"] == "FireballPlayer"
    assert "enabled" not in by_name["Catharsis"]  # already off: left as it was (setGroup keeps a gem's own off switch)
    (note,) = fake.deleted_notes
    assert note["label"].startswith("Volatility: deleted at the 1.0 login") and "1.0.0 line 1371" in note["basis"]


def test_import_keeps_them_under_0_5(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    fake = SimpleNamespace(build=FakeBuild())
    assert not Assumptions.drop_deleted_10(fake)
    assert fake.build.calls == [] and fake.deleted_notes == []
