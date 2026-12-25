"""Shortcuts 冲突诊断（F-INFRA-04）回归。

覆盖 ``docs/AUDIT_design_2026-11-30.md`` F-INFRA-04 / ``GUIDE_design`` §4.11
「冲突可诊断」：

- 同一作用域内同一 key 的多条绑定（序列格式显式表达）→ ``conflicts()`` 返回条目；
- 声明作用域链（祖先 / 后代 Shortcuts）同一 key 绑定 → 内层屏蔽外层，可诊断；
- 注册 / 更新 ``shortcuts`` 时用 ``logger.warning`` 列出与自身相关的冲突，
  **不抛错、不改变快捷键行为**（后者覆盖前者 / 内层优先）；
- 无冲突返回空列表；映射格式保持原有 dict 折叠语义。
"""

import logging

import pytest

from lyncui.core.events import EventType, KeyEvent, KeyInputEvent
from lyncui.ui import Column
from lyncui.ui.shortcuts import (
    Actions,
    Shortcut,
    ShortcutBinding,
    ShortcutConflict,
    Shortcuts,
)

CTRL_S = Shortcut(key="ctrl+s")
CTRL_O = Shortcut(key="ctrl+o")


# ==================== 辅助 ====================


def _key_event(key_code: int = 83, ctrl: bool = True) -> KeyInputEvent:
    """构造真实 ``KeyInputEvent``（Shortcut.matches 按类型判定）。"""
    return KeyInputEvent(EventType.KEY_DOWN, KeyEvent(key_code=key_code, ctrl=ctrl))


def _warnings(caplog):
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING and record.name == "lyncui"
    ]


# ==================== 无冲突 / 映射语义不变 ====================


def test_no_conflicts_returns_empty_list():
    shortcuts = Shortcuts(shortcuts={CTRL_S: "save"})
    assert shortcuts.conflicts() == []
    assert Shortcuts().conflicts() == []


def test_mapping_input_keeps_dict_collapse_semantics():
    """映射格式与 dict 一致：同 key 只保留最后一次，无法事后诊断（文档化限制）。"""
    shortcuts = Shortcuts(
        shortcuts={
            Shortcut(key="ctrl+s"): "save",
            Shortcut(ctrl=True, key="S"): "save_as",
        }
    )
    assert shortcuts.shortcuts == {CTRL_S: "save_as"}
    assert shortcuts.conflicts() == []


def test_sequence_input_preserves_last_wins_behavior():
    """序列格式只是让多绑定可见：生效映射仍是后者覆盖前者（不改变原行为）。"""
    shortcuts = Shortcuts(
        shortcuts=[
            (Shortcut(key="ctrl+s"), "save"),
            (Shortcut(ctrl=True, key="S"), "save_as"),
        ]
    )
    assert shortcuts.shortcuts == {CTRL_S: "save_as"}


# ==================== 同作用域多绑定 ====================


def test_same_scope_multiple_bindings_are_reported():
    shortcuts = Shortcuts(
        shortcuts=[
            (Shortcut(key="ctrl+s"), "save"),
            (Shortcut(ctrl=True, key="S"), "save_as"),
        ]
    )
    conflicts = shortcuts.conflicts()
    assert len(conflicts) == 1
    conflict = conflicts[0]
    assert isinstance(conflict, ShortcutConflict)
    assert conflict.shortcut == CTRL_S
    assert conflict.actions == ("save", "save_as")
    assert conflict.sources == ("Shortcuts", "Shortcuts")
    assert all(isinstance(binding, ShortcutBinding) for binding in conflict.bindings)
    described = conflict.describe()
    assert "save" in described and "save_as" in described


# ==================== 声明作用域链（祖先 / 后代）====================


def test_nested_scope_conflict_detected_from_outer_and_inner():
    inner = Shortcuts(key="inner", shortcuts={CTRL_O: "open_inner"})
    outer = Shortcuts(key="outer", shortcuts={CTRL_O: "open_outer"}, child=inner)

    outer_conflicts = outer.conflicts()
    assert len(outer_conflicts) == 1
    assert outer_conflicts[0].actions == ("open_outer", "open_inner")
    assert outer_conflicts[0].sources == (
        "Shortcuts(key='outer')",
        "Shortcuts(key='inner')",
    )

    # 内层视角同样可诊断（祖先作用域会屏蔽自己）
    inner_conflicts = inner.conflicts()
    assert len(inner_conflicts) == 1
    assert set(inner_conflicts[0].actions) == {"open_outer", "open_inner"}


def test_three_level_scope_chain_reports_all_bindings():
    innermost = Shortcuts(key="L3", shortcuts={CTRL_S: "L3"})
    middle = Shortcuts(key="L2", shortcuts={CTRL_S: "L2"}, child=innermost)
    Shortcuts(key="L1", shortcuts={CTRL_S: "L1"}, child=middle)

    conflicts = innermost.conflicts()
    assert len(conflicts) == 1
    assert set(conflicts[0].actions) == {"L1", "L2", "L3"}
    assert len(conflicts[0].bindings) == 3


def test_nested_scopes_with_different_keys_are_not_conflicts():
    outer = Shortcuts(key="outer", shortcuts={CTRL_S: "save"}, child=Shortcuts(key="inner", shortcuts={CTRL_O: "open"}))
    assert outer.conflicts() == []


def test_sibling_scopes_are_not_conflicts():
    """兄弟 Shortcuts 不在同一条声明作用域链上，不算冲突。"""
    left = Shortcuts(key="left", shortcuts={CTRL_S: "left"})
    right = Shortcuts(key="right", shortcuts={CTRL_S: "right"})
    Column(children=[left, right])
    assert left.conflicts() == []
    assert right.conflicts() == []


# ==================== logger.warning 注册诊断 ====================


def test_registration_warns_for_same_scope_conflict(caplog):
    with caplog.at_level(logging.WARNING, logger="lyncui"):
        Shortcuts(
            shortcuts=[
                (Shortcut(key="ctrl+s"), "save"),
                (Shortcut(key="ctrl+s"), "save_as"),
            ]
        )
    messages = _warnings(caplog)
    assert any("save_as" in message for message in messages)
    assert any("Ctrl+S" in message for message in messages)


def test_registration_warns_for_nested_scope_conflict(caplog):
    with caplog.at_level(logging.WARNING, logger="lyncui"):
        inner = Shortcuts(key="inner", shortcuts={CTRL_O: "open_inner"})
        Shortcuts(key="outer", shortcuts={CTRL_O: "open_outer"}, child=inner)
    messages = _warnings(caplog)
    assert any("open_outer" in message and "open_inner" in message for message in messages)


def test_no_warning_without_conflicts(caplog):
    with caplog.at_level(logging.WARNING, logger="lyncui"):
        Shortcuts(
            shortcuts={CTRL_S: "save"},
            child=Shortcuts(shortcuts={CTRL_O: "open"}),
        )
    assert _warnings(caplog) == []


def test_runtime_update_diagnoses_conflict_without_raising(caplog):
    shortcuts = Shortcuts(shortcuts={CTRL_S: "save"})
    with caplog.at_level(logging.WARNING, logger="lyncui"):
        # 运行期更新为同 key 多绑定：只 warning，不抛错
        shortcuts.shortcuts = [
            (Shortcut(key="ctrl+s"), "save"),
            (Shortcut(key="ctrl+s"), "save_as"),
        ]
    assert shortcuts.shortcuts == {CTRL_S: "save_as"}
    assert shortcuts.conflicts()[0].actions == ("save", "save_as")
    assert _warnings(caplog)


# ==================== 冲突不影响原有匹配 / 执行行为 ====================


def test_sequence_input_still_dispatches_last_binding_action():
    calls = []
    shortcuts = Shortcuts(
        shortcuts=[
            (Shortcut(key="ctrl+s"), "save"),
            (Shortcut(key="ctrl+s"), "save_as"),
        ]
    )
    Actions(
        actions={
            "save": lambda: calls.append("save"),
            "save_as": lambda: calls.append("save_as"),
        },
        child=shortcuts,
    )

    event = _key_event()
    shortcuts._handle_event(event)

    assert calls == ["save_as"]
    assert event.is_stopped is True


def test_mapping_input_dispatch_behavior_unchanged():
    calls = []
    shortcuts = Shortcuts(shortcuts={CTRL_S: "save"})
    Actions(actions={"save": lambda: calls.append("save")}, child=shortcuts)

    event = _key_event()
    shortcuts._handle_event(event)

    assert calls == ["save"]


# ==================== 输入校验（保持原有 ValueError 契约）====================


def test_invalid_inputs_still_raise_value_error():
    with pytest.raises(ValueError):
        Shortcuts(shortcuts={"ctrl+s": "save"})  # type: ignore[dict-item]
    with pytest.raises(ValueError):
        Shortcuts(shortcuts="ctrl+s")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Shortcuts(shortcuts=[(Shortcut(key="S"), "")])  # type: ignore[list-item]
    with pytest.raises(ValueError):
        Shortcuts(shortcuts=[(Shortcut(key="S"), "save", "extra")])  # type: ignore[list-item]
