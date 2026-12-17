"""
自定义GUI框架 - 基于ctypes的Windows原生GUI

架构说明:
├── core/          - 核心功能（响应式、事件循环、路由等）
├── ui/            - UI组件系统
│   ├── core.py    - Component基类 + BoxConstraints
│   ├── enums.py   - 枚举定义
│   ├── layouts/   - 布局组件 (Column, Row, Stack, ListView等)
│   ├── form/      - 表单组件 (Input, Checkbox, Select等)
│   ├── display/   - 展示组件 (Button, Text, Table等)
│   ├── feedback/  - 反馈组件 (Dialog, Message, Tooltip等)
│   ├── navigation/- 导航组件 (Menu, Tabs, Breadcrumb等)
│   └── control_flow/ - 控制流 (Show, Switch, Match, For)
├── theme/         - 主题系统
└── platform/      - 平台抽象层

不使用第三方库，直接调用Windows API
支持响应式更新、自动布局、Flutter风格布局

导入约定:
- 顶层 tiny_gui 导出常用且核心的 API（Solid 风格：响应式原语 / store /
  控制流组件 + 常用组件 + render() 一行启动）
- 完整组件与枚举: from tiny_gui.ui import ...（具体组件按层级导入）
- 主题令牌: from tiny_gui.theme import ...
- 功能/内部 API: from tiny_gui.core import ...
- 平台接口: from tiny_gui.platform import ...
- 重名说明: 顶层 Switch 是表单开关组件（与 tiny_gui.ui.Switch 一致）；
  控制流 Switch / Match 仅从 tiny_gui.ui.control_flow 成对导入（顶层不导出）
"""

from typing import Any, Callable, Union

from .core import (
    BackgroundTask,
    Color,
    Router,
    TaskPriority,
    batch,
    create_context,
    create_effect,
    create_memo,
    create_root,
    create_selector,
    create_signal,
    create_store,
    is_reactive,
    on,
    on_cleanup,
    produce,
    reconcile,
    run_in_background,
    untrack,
    unwrap,
    use_context,
)
from .theme import SeedTokens, Theme, theme_manager
from .ui import (
    App,
    Button,
    Center,
    Checkbox,
    CloseButton,
    Column,
    Component,
    Container,
    Expanded,
    FormList,
    Input,
    ListView,
    Message,
    Modal,
    Overlay,
    OverlayHandle,
    OverlayHost,
    Padding,
    Popconfirm,
    Result,
    RouterView,
    Row,
    ScrollView,
    Segmented,
    SizedBox,
    Splitter,
    SplitterPanel,
    Stack,
    Switch,
    Text,
    Window,
)
from .ui.control_flow import (
    ErrorBoundary,
    For,
    Index,
    Provider,
    Show,
    ThemeScope,
)


def render(
    root: Union[Component, Callable[[], Component]],
    *,
    title: str = "Tiny GUI",
    width: int = 800,
    height: int = 600,
    **window_kwargs: Any,
) -> int:
    """一行启动：创建 Window 并运行主循环（便利层，不引入新机制）

    Args:
        root: Component 实例或无参工厂（工厂在 Window 创建后调用一次）
        title / width / height: 窗口参数
        **window_kwargs: 其余 Window 构造参数（icon_path / on_ready 等）

    Returns:
        退出码（正常退出为 0）

    使用示例：
        render(lambda: Counter(), title="计数", width=600, height=400)

    注意：Window 先于 root 工厂创建，工厂返回的组件随后挂载为 Window 子组件。
    """
    if not isinstance(root, Component) and not callable(root):
        raise TypeError(
            f"render 的 root 必须是 Component 实例或无参工厂，收到 {type(root).__name__}"
        )
    window = Window(title=title, width=width, height=height, **window_kwargs)
    content = root() if callable(root) else root
    if not isinstance(content, Component):
        raise TypeError(
            f"render 的 root 工厂必须返回 Component 实例，收到 {type(content).__name__}"
        )
    window.add_child(content)
    window.run()
    return 0


__all__ = [
    # 响应式系统
    "create_signal",
    "create_memo",
    "create_effect",
    "create_selector",
    "create_context",
    "use_context",
    "on",
    # 生命周期 / 批处理
    "create_root",
    "on_cleanup",
    "batch",
    "untrack",
    "is_reactive",
    # store
    "create_store",
    "produce",
    "reconcile",
    "unwrap",
    # 后台任务
    "run_in_background",
    "BackgroundTask",
    "TaskPriority",
    # 路由系统
    "Router",
    # 主题系统
    "theme_manager",
    "Theme",
    "SeedTokens",
    # 图形基础类型
    "Color",
    # 控制流组件
    "Show",
    "For",
    "Index",
    "Provider",
    "ErrorBoundary",
    "ThemeScope",
    # 核心组件
    "App",
    "Window",
    "Overlay",
    "OverlayHandle",
    "OverlayHost",
    "Component",
    # 常用布局组件
    "Column",
    "Row",
    "Container",
    "Stack",
    "Center",
    "Padding",
    "SizedBox",
    "Expanded",
    "ListView",
    "ScrollView",
    "Splitter",
    "SplitterPanel",
    # 常用展示组件
    "Text",
    "Button",
    "CloseButton",
    # 常用表单组件
    "FormList",
    "Input",
    "Checkbox",
    "Switch",
    "Segmented",
    # 常用反馈组件
    "Modal",
    "Message",
    "Result",
    "Popconfirm",
    # 路由视图
    "RouterView",
    # 一行启动
    "render",
]
