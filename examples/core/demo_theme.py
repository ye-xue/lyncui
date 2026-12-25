#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
主题系统完整演示（原 demo_compact_theme 已并入）

演示内容：
1. 内置主题切换：light / dark / light-compact / dark-compact
2. 自定义主题：SeedTokens 全量种子（颜色 / 中性 / 圆角 / 字号 / 间距 / 控件高度）
   → Theme(seeds) → theme_manager.register → set_theme
3. 自定义暗色主题：SeedTokens(is_dark=True) 派生暗色中性基色
4. token 级最终覆盖：overrides（十六进制字符串自动转 Color，不重算派生 token）
5. 组件级覆盖：components 覆盖颜色与尺寸/间距；实例参数优先于组件覆盖
6. 非法覆盖校验：未知组件 / token 抛 ValueError
7. compact 紧凑主题：字号 10/12/14/16、三档高度 21/28/35，运行时对比组件密度
"""

from lyncui.core import create_signal
from lyncui.theme import SeedTokens, Theme, theme_manager
from lyncui.ui import (
    Alert,
    Button,
    Column,
    Container,
    Divider,
    Input,
    ListView,
    Menu,
    MenuItem,
    Row,
    SizedBox,
    TabItem,
    Table,
    Tabs,
    Tag,
    Text,
    Window,
    Wrap,
)
from lyncui.ui.display.virtual_table import TableColumn

CUSTOM_THEME_NAME = "demo-ocean"
CUSTOM_DARK_THEME_NAME = "demo-ocean-dark"
OVERRIDE_THEME_NAME = "demo-override"

_SWATCH_TOKENS = (
    "primary",
    "primary_bg",
    "primary_hover",
    "success",
    "warning",
    "error",
    "info",
    "text",
    "text_secondary",
    "border",
    "bg_layout",
    "bg_container",
    "bg_elevated",
    "bg_code",
)


def _ocean_seeds(name: str, *, is_dark: bool) -> SeedTokens:
    if is_dark:
        bg_base, text_base = "#0B1220", "#E2E8F0"
        container, secondary = "#111C2E", "#94A3B8"
        alert_bg, alert_border, alert_title = "#2E1065", "#7C3AED", "#C4B5FD"
    else:
        bg_base, text_base = "#F8FAFC", "#0F172A"
        container, secondary = "#F1F5F9", "#475569"
        alert_bg, alert_border, alert_title = "#F5F3FF", "#C4B5FD", "#6D28D9"
    return SeedTokens(
        name=name,
        is_dark=is_dark,
        color_primary="#0EA5E9",
        color_success="#10B981",
        color_warning="#F59E0B",
        color_error="#EF4444",
        color_info="#64748B",
        color_bg_base=bg_base,
        color_text_base=text_base,
        border_radius=10,
        font_size_base=16,
        spacing_unit=6,
        height_small=28,
        height_default=36,
        height_large=44,
        overrides={
            "bg_container": container,
            "text_secondary": secondary,
            "border_radius_sm": 8,
        },
        components={
            "Button": {"height": 38, "padding_x": 18},
            "Tag": {"height": 24, "close_size": 12},
            "Alert": {"bg": alert_bg, "border": alert_border, "title": alert_title},
        },
    )


def _register_themes():
    theme_manager.register(Theme(SeedTokens(name="light-compact", compact=True)))
    # 暗色中性基色 #000000 / #FFFFFF 由 is_dark=True 自动派生
    theme_manager.register(Theme(SeedTokens(name="dark-compact", is_dark=True, compact=True)))
    theme_manager.register(Theme(_ocean_seeds(CUSTOM_THEME_NAME, is_dark=False)))
    theme_manager.register(Theme(_ocean_seeds(CUSTOM_DARK_THEME_NAME, is_dark=True)))
    theme_manager.register(
        Theme(
            SeedTokens(
                name=OVERRIDE_THEME_NAME,
                color_primary="#0EA5E9",
                overrides={"primary": "#7C3AED"},
            )
        )
    )


def _fmt_color(color) -> str:
    if color.a == 255:
        return color.to_hex()
    return f"{color.to_hex()}@{color.a / 255:.2f}"


def create_demo_window():
    _register_themes()

    current, set_current = create_signal("")
    details, set_details = create_signal("")
    invalid, set_invalid = create_signal("")
    swatch_boxes = []

    def _sync_status():
        theme = theme_manager.current_theme
        mode = "暗色" if theme.is_dark else "亮色"
        density = "紧凑" if theme.compact else "默认密度"
        set_current(f"当前主题：{theme.name}（{mode} · {density}）")
        set_details(
            f"primary={_fmt_color(theme.primary)}  primary_bg={_fmt_color(theme.primary_bg)}  "
            f"bg_container={_fmt_color(theme.bg_container)}  text_secondary={_fmt_color(theme.text_secondary)}\n"
            f"圆角 xs/base/sm/lg/xl={theme.border_radius_xs}/{theme.border_radius}/"
            f"{theme.border_radius_sm}/{theme.border_radius_lg}/{theme.border_radius_xl}  "
            f"字号 xs/sm/base/lg/xl/xxl={theme.font_size_xs}/{theme.font_size_sm}/{theme.font_size_base}/"
            f"{theme.font_size_lg}/{theme.font_size_xl}/{theme.font_size_xxl}\n"
            f"控件高度 small/default/large={theme.height_small}/{theme.height_default}/{theme.height_large}  "
            f"spacing xxs/xs/sm/md/lg/xl={theme.spacing_xxs}/{theme.spacing_xs}/{theme.spacing_sm}/"
            f"{theme.spacing_md}/{theme.spacing_lg}/{theme.spacing_xl}"
        )
        for box, token in swatch_boxes:
            box.bg_color = getattr(theme, token)
            box.border_color = theme.border

    def _swatch(token: str):
        box = Container(width=58, height=22, border_width=1, border_radius=4)
        swatch_boxes.append((box, token))
        return Column(
            children=[box, Text(text=token, font_size=10)],
            spacing=4,
            cross_axis_align="center",
        )

    def _switch(name: str):
        def _handler(event):
            theme_manager.set_theme(name)
            set_invalid("")
            _sync_status()

        return _handler

    def _try_invalid(event):
        try:
            theme_manager.register(
                Theme(SeedTokens(name="demo-invalid", components={"Button": {"bogus": 1}}))
            )
        except ValueError as exc:
            message = str(exc)
            if len(message) > 140:
                message = message[:140] + "..."
            set_invalid(f"ValueError（预期，主题未注册）：{message}")
        else:
            set_invalid("未触发 ValueError：组件覆盖校验器未生效")

    theme_switch = Wrap(
        spacing=10,
        run_spacing=10,
        children=[
            Button(text="内置 light", on_click=_switch("light")),
            Button(text="内置 dark", on_click=_switch("dark")),
            Button(text="紧凑 light", on_click=_switch("light-compact")),
            Button(text="紧凑 dark", on_click=_switch("dark-compact")),
            Button(
                text="自定义海洋主题（全量种子）",
                type="primary",
                on_click=_switch(CUSTOM_THEME_NAME),
            ),
            Button(
                text="自定义暗色主题（is_dark）",
                on_click=_switch(CUSTOM_DARK_THEME_NAME),
            ),
            Button(
                text="overrides 陷阱（primary 不重算）",
                on_click=_switch(OVERRIDE_THEME_NAME),
            ),
            Button(text="非法覆盖 → ValueError", on_click=_try_invalid),
        ],
    )

    semantic_buttons = Row(
        children=[
            Button(text="primary", type="primary"),
            Button(text="success", color="success", variant="solid"),
            Button(text="warning", color="warning", variant="solid"),
            Button(text="danger", color="danger", variant="solid"),
            Button(text="info", color="info", variant="solid"),
        ],
        spacing=10,
    )
    semantic_tags = Row(
        children=[
            Tag(text="默认", closable=True),
            Tag(text="success", color="success"),
            Tag(text="warning", color="warning"),
            Tag(text="danger", color="danger"),
            Tag(text="info", color="info"),
        ],
        spacing=10,
    )
    swatches = Wrap(
        spacing=10,
        run_spacing=10,
        children=[_swatch(token) for token in _SWATCH_TOKENS],
    )

    component_buttons = Row(
        children=[
            Button(text="Button 组件覆盖 height=38"),
            Button(text="实例 height=50 优先", height=50),
        ],
        spacing=10,
    )
    component_tags = Row(
        children=[
            Tag(text="Tag 组件覆盖 height=24", closable=True),
            Tag(text="实例 height=36 优先", height=36),
        ],
        spacing=10,
    )
    component_alert = Alert(
        title="Alert 颜色来自 components 覆盖",
        description="海洋主题下 bg / border / title 使用组件色；内置主题恢复语义色。",
        type="info",
        show_icon=True,
    )

    density_row = Row(
        children=[
            Button(text="主要按钮", type="primary"),
            Button(text="默认按钮"),
            Tag(text="标签一"),
            Tag(text="标签二", color="success"),
            SizedBox(width=170, child=Input(placeholder="输入框")),
        ],
        spacing=12,
    )
    compact_switch = Row(
        children=[
            Button(text="切到紧凑 light", on_click=_switch("light-compact")),
            Button(text="切到紧凑 dark", on_click=_switch("dark-compact")),
            Button(text="切回内置 light", on_click=_switch("light")),
        ],
        spacing=10,
    )
    table = Table(
        columns=[
            TableColumn(data_index="name", title="名称", width=180),
            TableColumn(data_index="amount", title="数量", width=120, align="right"),
        ],
        data_source=[{"key": i, "name": f"条目 {i}", "amount": i * 10} for i in range(1, 6)],
    )

    _sync_status()

    return Window(
        title="主题系统完整演示",
        width=900,
        height=980,
        children=[
            ListView(
                padding=20,
                child=Column(
                    spacing=14,
                    cross_axis_align="start",
                    children=[
                        Text(text="主题系统完整演示", font_size=24, strong=True),
                        Text(
                            text="四层 token：SeedTokens → Map → Alias → Component；"
                            "Window 监听 set_theme，切换主题即整窗重布局 + 重绘",
                            color="secondary",
                            font_size=13,
                            wrap=True,
                        ),
                        SizedBox(height=4),
                        theme_switch,
                        Text(text=invalid, color="danger", font_size=12, wrap=True),
                        Divider(),
                        Text(text=current, font_size=16, strong=True),
                        Text(text=details, color="secondary", font_size=12, wrap=True),
                        Divider(),
                        Text(text="语义色（种子驱动）", font_size=16, strong=True),
                        Text(
                            text="Button / Tag 语义色来自 color_primary / color_success / color_warning / color_error / color_info 种子；"
                            "紧凑与自定义主题全部重算。",
                            color="secondary",
                            font_size=12,
                            wrap=True,
                        ),
                        semantic_buttons,
                        semantic_tags,
                        Text(
                            text="色板 token（含中性色）；App 可直接读取，组件只读 Alias + Component token",
                            color="secondary",
                            font_size=12,
                            wrap=True,
                        ),
                        swatches,
                        Text(
                            text="overrides 是派生后的最终覆盖：demo-override 把 primary 覆盖为 #7C3AED，"
                            "primary_bg 仍按 color_primary=#0EA5E9 派生，不重算。",
                            color="secondary",
                            font_size=12,
                            wrap=True,
                        ),
                        Divider(),
                        Text(text="组件级覆盖 components", font_size=16, strong=True),
                        Text(
                            text="海洋主题：Button height=38 / padding_x=18，Tag height=24 / close_size=12，"
                            "Alert 颜色覆写。优先级：实例参数 > 组件覆盖 > size 档位 / schema 默认。",
                            color="secondary",
                            font_size=12,
                            wrap=True,
                        ),
                        component_buttons,
                        component_tags,
                        component_alert,
                        Divider(),
                        Text(text="compact 紧凑主题", font_size=16, strong=True),
                        Text(
                            text="SeedTokens(compact=True)：字号 10/12/14/16，三档高度 21/28/35；与 is_dark 正交。"
                            "切换「紧凑 light / 紧凑 dark」对比 Button / Tag / Input / Tabs / Menu / Table 密度。",
                            color="secondary",
                            font_size=12,
                            wrap=True,
                        ),
                        compact_switch,
                        density_row,
                        Tabs(
                            items=[
                                TabItem(key="a", label="选项一", children=Text(text="内容一")),
                                TabItem(key="b", label="选项二", children=Text(text="内容二")),
                            ],
                            active_key="a",
                        ),
                        Menu(
                            items=[
                                MenuItem(key="m1", label="菜单项一"),
                                MenuItem(key="m2", label="菜单项二"),
                            ],
                            mode="inline",
                        ),
                        Text(text="Table 行密度", font_size=14, strong=True),
                        SizedBox(height=240, child=table),
                    ],
                ),
            )
        ],
    )


if __name__ == "__main__":
    print("=" * 70)
    print("主题系统完整演示")
    print("=" * 70)
    print("演示内容：")
    print("  1. 内置 light / dark / light-compact / dark-compact 切换")
    print("  2. SeedTokens 全量种子 -> Theme(seeds) -> register -> set_theme")
    print("  3. 自定义暗色主题（is_dark 自动派生中性基色）")
    print("  4. overrides 最终覆盖（不重算派生 token）")
    print("  5. components 组件级颜色与尺寸覆盖；实例参数优先")
    print("  6. 非法组件覆盖校验（ValueError）")
    print("  7. compact 紧凑主题的组件密度对比")
    print("=" * 70)
    create_demo_window().run()
