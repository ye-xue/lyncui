#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ContextMenu 右键菜单演示

演示内容：
1. 区域右键 - 在区域内任意位置右键，菜单以鼠标点为锚弹出
2. 指定位置 - 按钮在自身下方 / 窗口右下角打开菜单（边缘自动翻转、夹取）
3. 菜单项状态 - 图标、禁用项、分割线、级联子菜单、子菜单标题点击回调（on_title_click）
4. 交互关闭 - 点击外部 / 滚轮 / Esc 关闭，↑ ↓ + Enter 键盘选择
"""

from tiny_gui import create_memo, create_signal
from tiny_gui.theme import theme_manager
from tiny_gui.ui import (
    Button,
    Column,
    Container,
    ListView,
    MenuItem,
    Row,
    SizedBox,
    Text,
    Window,
)

MENU_ITEMS = [
    MenuItem("view", "查看详情", icon="🔍"),
    MenuItem("copy", "复制", icon="📋"),
    MenuItem(
        "export",
        "导出",
        icon="📤",
        children=[
            MenuItem("export_csv", "导出 CSV"),
            MenuItem("export_json", "导出 JSON"),
        ],
    ),
    MenuItem("rename", "重命名", icon="✏"),
    MenuItem("", "", divided=True),
    MenuItem("archive", "归档（禁用项）", disabled=True),
    MenuItem("delete", "删除", icon="🗑"),
]

ITEM_LABELS = {
    "view": "查看详情",
    "copy": "复制",
    "export": "导出",
    "export_csv": "导出 CSV",
    "export_json": "导出 JSON",
    "rename": "重命名",
    "delete": "删除",
}


def create_demo_window():
    last_selected, set_last_selected = create_signal("（尚未选择）")
    last_title_click, set_last_title_click = create_signal("（尚未点击子菜单标题）")

    def on_select(info: dict):
        # on_select 接收 info（key / selected_keys / key_path / event）
        key = info["key"]
        set_last_selected(ITEM_LABELS.get(key, key))
        print(f"[ContextMenu] 选中: {key}")

    def on_title_click(info: dict):
        # on_title_click 接收 info（key / item / key_path / event，含级联层子菜单标题）
        key = info["key"]
        set_last_title_click(ITEM_LABELS.get(key, key))
        print(f"[ContextMenu] 子菜单标题: {key}")

    window = Window(title="ContextMenu 右键菜单演示", width=820, height=680)

    def show_at(x: float, y: float):
        window.context_menu.show(
            MENU_ITEMS,
            x=x,
            y=y,
            on_select=on_select,
            on_title_click=on_title_click,
            owner=window,
        )

    def handle_area_context(event):
        mouse = getattr(event, "mouse", None)
        if mouse is not None:
            show_at(mouse.x, mouse.y)

    theme = theme_manager.current_theme

    area = Container(
        width=760,
        height=180,
        color=theme.bg_elevated,
        border_color=theme.border_secondary,
        border_width=1,
        border_radius=theme.border_radius,
        alignment="center",
        on_context_menu=handle_area_context,
        child=Column(
            spacing=8,
            children=[
                Text(text="在这个区域内点击右键", font_size=18, strong=True),
                Text(text="菜单以鼠标位置为锚点；靠近窗口边缘会自动翻转 / 夹取", color="info", font_size=12),
                Text(text="点击外部 / 滚轮 / Esc 关闭；↑ ↓ 选择，→ 展开子菜单", color="info", font_size=12),
                Text(text="点击子菜单标题触发 on_title_click；鼠标移出菜单后延迟关闭", color="info", font_size=12),
            ],
        ),
    )

    def open_near(button: Button):
        ax, ay = button.get_absolute_position()
        show_at(ax + button.width / 2, ay + button.height + 4)

    btn_near = Button(text="在按钮下方打开", type="primary", on_click=lambda e: open_near(btn_near))
    btn_corner = Button(
        text="窗口右下角打开（翻转）",
        on_click=lambda e: show_at(window.width - 12, window.height - 12),
    )

    content = Column(
        spacing=18,
        children=[
            Text(text="ContextMenu 右键菜单组件演示", font_size=24, strong=True),
            Text(text="统一入口：window.context_menu.show(items, x=..., y=..., on_select=...)", color="info", font_size=12),
            SizedBox(height=4),
            area,
            Text(text="1  指定位置打开", font_size=18, strong=True),
            Text(text="按钮下方打开；窗口右下角打开时菜单自动上翻并左移", color="info", font_size=12),
            Row(children=[btn_near, SizedBox(width=12), btn_corner]),
            SizedBox(height=4),
            Text(text="2  菜单项状态", font_size=18, strong=True),
            Text(text="支持图标、禁用项、分割线，悬停 / → 展开子菜单，点击子菜单标题触发 on_title_click", color="info", font_size=12),
            SizedBox(height=8),
            Text(text=create_memo(lambda: f"最近选择：{last_selected()}"), type="success", font_size=13),
            Text(text=create_memo(lambda: f"最近点击子菜单标题：{last_title_click()}"), color="info", font_size=13),
        ],
    )

    window.add_child(ListView(padding=24, child=content))
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("ContextMenu 右键菜单演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 区域内右键：菜单以鼠标点为锚弹出")
    print("  2. 按钮下方 / 窗口右下角打开：边缘自动翻转与夹取")
    print("  3. 菜单项：图标 / 禁用项 / 分割线 / 级联子菜单 / 点击子菜单标题触发 on_title_click")
    print("  4. 关闭与键盘：外点 / 滚轮 / Esc 关闭，↑ ↓ 选择，→ 展开子菜单")
    print("  5. 展示：阴影圆角弹层 / hover 灰底、子菜单缩放淡入，鼠标移出后延迟关闭")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
