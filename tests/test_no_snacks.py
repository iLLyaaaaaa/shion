"""3.6.0：喂零食已移除；旧存档（版本 5）里的零食字段只做兼容透传。"""
import json
from datetime import timedelta

import pytest
from PySide6.QtWidgets import QPushButton

from shion.affection import AFFECTION_PATH, load_rules
from shion.lines import LINES_DIR
from shion.state import PetState, SaveData, load, save
from tests.test_controller import Env, T0, qapp  # noqa: F401

TODAY = T0.date().isoformat()
OLD_SNACKS = {"date": TODAY, "count": 4}


def old_save_dict():
    return {
        "schema_version": 5, "affection": 120, "affection_level": 2,
        "affection_daily": {"date": TODAY, "pat": 3, "snack": 4, "open": 1, "talks": []},
        "snacks": dict(OLD_SNACKS),
        "stats": {"date": TODAY, "pats": 3, "claude_tasks": 0},
        "weekly_stats": {TODAY: {"tasks": 2, "seconds": 60, "approvals": 1, "denials": 0, "pats": 3, "snacks": 4}},
    }


def test_old_v5_save_loads_keeps_points_and_writes_snacks_back_unchanged(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps(old_save_dict()), encoding="utf-8")
    data = load(path)
    state = PetState(data, T0, affection=load_rules())
    state.tick(T0)
    assert data.affection == 120 and data.affection_level == 2
    assert state.affection_level == 2
    assert data.snacks == OLD_SNACKS
    save(path, data)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["snacks"] == OLD_SNACKS
    assert raw["schema_version"] == 5
    assert "snack" not in raw["affection_daily"]
    assert raw["weekly_stats"][TODAY] == {"tasks": 2, "seconds": 60, "approvals": 1, "denials": 0, "pats": 3}  # 周报里的旧 snacks 读档时忽略


def test_next_day_has_no_snack_key_and_leaves_the_legacy_field_alone():
    data = SaveData.from_dict(old_save_dict())
    state = PetState(data, T0, affection=load_rules())
    tomorrow = T0 + timedelta(days=1)
    state.tick(tomorrow)
    assert set(data.affection_daily) == {"date", "pat", "open", "talks"}
    assert data.affection_daily["date"] == tomorrow.date().isoformat()
    assert data.snacks == OLD_SNACKS  # 不再跨日清零
    assert state.affection_remaining(tomorrow, []) == 20 + 2
    assert state.affection_remaining(tomorrow, ["a", "b"]) == 20 + 2 + 2


def test_daily_remaining_counts_only_pat_talk_and_open():
    state = PetState(SaveData(), T0, affection=load_rules())
    assert set(state.affection.daily) == {"pat", "talk", "open"}
    assert state.affection_remaining(T0, ["a"]) == 20 + 2 + 1
    state.gain_affection("open", T0)
    state.gain_affection("talk", T0, "a")
    assert state.affection_remaining(T0, ["a"]) == 20


@pytest.mark.parametrize("snack", [
    {"amount": 2, "limit": 5}, {"amount": -2, "limit": "x"}, "junk", None, [],
])
def test_extra_snack_key_in_affection_config_is_ignored(tmp_path, snack):
    raw = json.loads(AFFECTION_PATH.read_text(encoding="utf-8"))
    raw["daily"]["snack"] = snack
    path = tmp_path / "affection.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    rules = load_rules(path)
    assert rules is not None and set(rules.daily) == {"pat", "talk", "open"}


def test_bundled_content_has_no_snack_assets_or_lines():
    assert not (AFFECTION_PATH.parent / "menu" / "snacks.json").exists()
    assert "snack" not in json.loads(AFFECTION_PATH.read_text(encoding="utf-8"))["daily"]
    for lang in ("zh", "en", "ja"):
        text = (LINES_DIR / f"{lang}.json").read_text(encoding="utf-8")
        for key in ("dialogue_snacks", "dialogue_eating", "dialogue_back"):
            assert f'"{key}"' not in text


def test_dialogue_home_numbers_from_one_without_a_snack_entry(qapp, tmp_path):  # noqa: F811
    env = Env(tmp_path, SaveData(), affection=load_rules())
    try:
        env.ctl.open_dialogue()
        panel = env.ctl._dialogue
        visible = env.ctl.menu_content.visible("talks", 1)
        assert visible and len(visible) < len(env.ctl.menu_content.talks)  # 有等级限制的照旧隐藏
        assert sorted(panel._choices) == list(range(1, len(visible) + 1))
        labels = [b.text() for b in panel.findChildren(QPushButton) if not b.isHidden()]
        assert labels[0].startswith("1. ") and "零食" not in " ".join(labels)
        assert {ident for _, ident in panel._choices.values()} == {i.id for i in visible}
        env.ctl.choose_dialogue("snacks", "cookie")  # 旧入口不再有任何效果
        assert env.data.affection == 0 and not env.said
    finally:
        env.close()


def test_old_weekly_stats_with_snacks_load_report_and_drop_the_counter():
    from datetime import date
    from shion.weekly import clean_stats, report
    day = date(2026, 10, 26)
    raw = {str(day): {"tasks": 3, "pats": 2, "snacks": 9}, str(day + timedelta(days=1)): {"snacks": 5}}
    cleaned = clean_stats(raw)
    assert cleaned[str(day)] == {"tasks": 3, "pats": 2} and cleaned[str(day + timedelta(days=1))] == {}
    data = report(day, raw, {"days": {}, "activity": {}}, "zh", False, today=date(2026, 11, 3))
    assert "snacks" not in data["totals"] and data["has_stats"]
    only_snacks = report(day, {str(day): {"snacks": 9}}, {"days": {}, "activity": {}}, "zh", False, today=date(2026, 11, 3))
    assert not only_snacks["has_stats"]  # 只剩旧零食计数时不显示计数小块
    assert "snacks" not in SaveData.from_dict({"weekly_stats": raw}).to_dict()["weekly_stats"][str(day)]
