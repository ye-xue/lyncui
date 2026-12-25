"""顶层 lyncui API 测试

覆盖：常用且核心导出完整性（对照清单）/ 具体组件不进入顶层（按层级导入）/
导入不产生循环依赖（子进程 star-import 冒烟）/ render() 参数校验。
"""

import os
import subprocess
import sys

import pytest


def test_top_level_exports_core_names():
    """顶层导出对照清单：响应式原语 / store / 控制流 / render"""
    import lyncui

    expected_core = [
        "create_signal",
        "create_memo",
        "create_effect",
        "create_root",
        "on_cleanup",
        "on",
        "batch",
        "untrack",
        "is_reactive",
        "create_store",
        "produce",
        "reconcile",
        "unwrap",
        "create_selector",
        "create_context",
        "use_context",
        "run_in_background",
        "BackgroundTask",
    ]
    expected_control_flow = [
        "Show",
        "For",
        "Index",
        "ErrorBoundary",
        "Provider",
    ]
    expected_component = ["render", "Overlay"]

    missing = [
        name
        for name in expected_core + expected_control_flow + expected_component
        if not hasattr(lyncui, name)
    ]
    assert missing == [], f"顶层缺少导出: {missing}"

    for name in expected_core + expected_control_flow + expected_component:
        assert name in lyncui.__all__, f"{name} 不在 __all__ 中"


def test_specific_widgets_not_reexported():
    """具体组件不进入顶层（按层级从 lyncui.ui 导入）"""
    import lyncui
    import lyncui.ui as ui

    for name in ("Tag", "Select", "Tabs", "Tree", "Table", "Slider", "Spin", "Progress"):
        assert name not in lyncui.__all__, f"具体组件 {name} 不应在顶层 __all__"
        assert not hasattr(lyncui, name), f"具体组件 {name} 不应在顶层可访问"
        assert hasattr(ui, name), f"{name} 应在 lyncui.ui 中提供"


def test_top_level_overlay_and_portal_removed():
    """顶层 Overlay 可用；Portal 已删除（A1）"""
    import lyncui
    import lyncui.ui as ui

    assert lyncui.Overlay is ui.Overlay
    assert "Overlay" in lyncui.__all__
    assert not hasattr(lyncui, "Portal")
    assert "Portal" not in lyncui.__all__


def test_top_level_switch_is_form_switch():
    """顶层 Switch 与 lyncui.ui.Switch 一致（表单开关）；控制流 Switch 单独导入"""
    import lyncui
    import lyncui.ui as ui
    from lyncui.ui.control_flow import Switch as ControlFlowSwitch

    assert lyncui.Switch is ui.Switch
    assert lyncui.Switch.__module__.endswith("form.switch")
    assert ControlFlowSwitch is not lyncui.Switch
    assert ControlFlowSwitch.__module__.endswith("control_flow.switch")
    assert "Switch" in lyncui.__all__


def test_top_level_match_not_reexported():
    """控制流 Match 不进入顶层：Switch + Match 成对从 control_flow 导入"""
    import lyncui
    from lyncui.ui.control_flow import Match
    from lyncui.ui.control_flow import Switch as ControlFlowSwitch

    assert "Match" not in lyncui.__all__
    assert not hasattr(lyncui, "Match")
    assert Match.__module__.endswith("control_flow.match")
    assert ControlFlowSwitch.__module__.endswith("control_flow.switch")


def test_top_level_import_in_subprocess_has_no_cycle():
    """子进程 star-import 冒烟：顶层导入不产生循环依赖，具体组件按层级可用"""
    env = dict(os.environ)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from lyncui import *; from lyncui.ui import Tag; print('ok')",
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_render_validates_root():
    """render 的 root 必须是 Component 或无参工厂（校验先于 Window 创建）"""
    import lyncui

    with pytest.raises(TypeError, match="render"):
        lyncui.render("not a component")  # type: ignore[arg-type]

    def bad_factory():
        return "not a component"

    with pytest.raises(TypeError, match="render"):
        lyncui.render(bad_factory)


def test_top_level_demo_style_usage():
    """顶层 API 组合冒烟（memo + For + Show 构造，不启动窗口）"""
    from lyncui import For, Row, Show, Text, create_memo, create_signal

    items, set_items = create_signal(["A", "B"])
    is_empty = create_memo(lambda: len(items()) == 0)

    root = Row(
        children=[
            For(each=items, builder=lambda item: Text(text=item)),
            Show(when=is_empty, builder=lambda: Text(text="空")),
        ]
    )
    root.mount()
    assert len(root._children[0].children) == 2

    set_items([])
    assert len(root._children[0].children) == 0
    assert root._children[1].children[0].text == "空"
