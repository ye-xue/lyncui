"""P2-2: 死代码/死状态清理守卫测试

防止已删除的死状态被重新引入：
- `_reactive_props`（只写不读）
- `children_list`（仅 getattr 兜底，无组件定义）
- `handle_timer_event`（无调用方的死方法）
- `_SIZE_CONFIG` / `_TYPE_PREFIX`（已迁移到 `ui/_metrics.py` / `ui/_semantic_colors.py`）
"""

from pathlib import Path

import lyncui

_FORBIDDEN = ("_reactive_props", "children_list", "handle_timer_event", "_SIZE_CONFIG", "_TYPE_PREFIX")


def test_no_dead_state_names_in_src():
    src_dir = Path(lyncui.__file__).parent
    offenders = []
    for path in src_dir.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        for name in _FORBIDDEN:
            if name in source:
                offenders.append(f"{path.name}:{name}")
    assert offenders == [], f"死状态/死代码名称重新出现: {offenders}"


def test_component_key_is_documented_metadata():
    """key 作为用户侧标识元数据保留（由 For 自身的 key= 驱动复用）"""
    from lyncui.ui import Component

    comp = Component(key="my_key")
    assert comp.key is not None
    assert comp.key.value == "my_key"
