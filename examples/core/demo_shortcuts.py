#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Shortcut / Shortcuts / Actions 快捷键系统完整演示

演示内容：
1. 基本快捷键绑定 - Shortcut + Shortcuts + Actions
2. 快捷键字符串形式 - "ctrl+s" vs Shortcut(ctrl=True, key="S")
3. 实际应用 - 文本编辑器快捷键
4. 文件对话框 + 快捷键 - Ctrl+O / Ctrl+D / Ctrl+S

组件树层级：Actions(外层) → Shortcuts(内层) → Content
Shortcuts 沿组件树向上查找 Actions 执行回调
"""

from lyncui.core import Color, create_signal
from lyncui.ui import (
    Actions,
    Button,
    Column,
    Console,
    Container,
    Divider,
    ListView,
    Row,
    Shortcut,
    Shortcuts,
    SizedBox,
    Text,
    Window,
)
from lyncui.ui.enums import ScrollbarMode

_console = None
_window = None


def _log(msg: str, type=None):
    global _console
    if _console:
        _console.write(text=msg, type=type or "default")


def create_demo_window():
    global _console

    _console = Console(
        max_lines=200,
        selectable=True,
        scrollbar_mode=ScrollbarMode.THUMB_ONLY,
        bg_color=Color.from_hex("#1E1E1E"),
        border_radius=4,
    )
    _console.write(text="按下快捷键试试...", type="info")

    result_text, set_result_text = create_signal("等待操作...")

    # ===== Action 回调 =====
    def on_save():
        _log("[Ctrl+S] 保存文件", "primary")

    def on_undo():
        _log("[Ctrl+Z] 撤销操作", "warning")

    def on_redo():
        _log("[Ctrl+Y] 重做操作", "warning")

    def on_escape():
        _log("[Escape] 取消/关闭", "error")

    def on_delete():
        _log("[Delete] 删除选中", "error")

    def on_copy():
        _log("[Ctrl+C] 复制", "success")

    def on_paste():
        _log("[Ctrl+V] 粘贴", "success")

    def on_open_file():
        _log("[Ctrl+O] 打开文件对话框", "primary")
        path = window.system_dialogs.open_file(title="打开文件")
        if path:
            _log(f"[Ctrl+O] 选择了文件: {path}", "success")
            set_result_text(f"选择了文件: {path}")
        else:
            _log("[Ctrl+O] 取消了选择", "warning")
            set_result_text("取消了选择")

    def on_open_folder():
        _log("[Ctrl+D] 打开文件夹对话框", "primary")
        path = window.system_dialogs.open_folder(title="选择文件夹")
        if path:
            _log(f"[Ctrl+D] 选择了文件夹: {path}", "success")
            set_result_text(f"选择了文件夹: {path}")
        else:
            _log("[Ctrl+D] 取消了选择", "warning")
            set_result_text("取消了选择")

    def on_save_as():
        _log("[Ctrl+Shift+S] 另存为", "primary")
        path = window.system_dialogs.save_file(title="保存文件")
        if path:
            _log(f"[Ctrl+Shift+S] 保存到: {path}", "success")
            set_result_text(f"保存到: {path}")
        else:
            _log("[Ctrl+Shift+S] 取消了保存", "warning")
            set_result_text("取消了保存")

    # ===== 文件对话框按钮回调 =====
    def _on_open_file_btn(event):
        _log("[按钮] 打开文件", "primary")
        path = window.system_dialogs.open_file(title="打开文件")
        if path:
            _log(f"[按钮] 选择了文件: {path}", "success")
            set_result_text(f"选择了文件: {path}")
        else:
            _log("[按钮] 取消了选择", "warning")
            set_result_text("取消了选择")

    def _on_open_files_btn(event):
        _log("[按钮] 多文件选择", "primary")
        paths = window.system_dialogs.open_file(title="选择多个文件", multi_select=True)
        if paths:
            _log(f"[按钮] 选择了 {len(paths)} 个文件", "success")
            for p in paths:
                _log(f"  - {p}", "info")
            set_result_text(f"选择了 {len(paths)} 个文件")
        else:
            _log("[按钮] 取消了选择", "warning")
            set_result_text("取消了选择")

    def _on_open_folder_btn(event):
        _log("[按钮] 选择文件夹", "primary")
        path = window.system_dialogs.open_folder(title="选择文件夹")
        if path:
            _log(f"[按钮] 选择了文件夹: {path}", "success")
            set_result_text(f"选择了文件夹: {path}")
        else:
            _log("[按钮] 取消了选择", "warning")
            set_result_text("取消了选择")

    def _on_save_file_btn(event):
        _log("[按钮] 保存文件", "primary")
        path = window.system_dialogs.save_file(title="保存文件")
        if path:
            _log(f"[按钮] 保存到: {path}", "success")
            set_result_text(f"保存到: {path}")
        else:
            _log("[按钮] 取消了保存", "warning")
            set_result_text("取消了保存")

    content = Column(
        children=[
            Text(text="Shortcut / Shortcuts / Actions 快捷键系统演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="Flutter 风格的快捷键系统：Shortcuts 定义映射，Actions 定义回调", color="info", font_size=14),
            SizedBox(height=30),
            # ===== 1. 基本快捷键绑定 =====
            Text(text="1  基本快捷键绑定", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Shortcut 定义快捷键，Shortcuts 绑定映射，Actions 执行回调", color="info", font_size=12),
            SizedBox(height=5),
            Text(text="组件树层级：Actions(外层) → Shortcuts(内层) → Content", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=15,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    children=[
                        Text(text="可用快捷键：", font_size=14, strong=True),
                        SizedBox(height=10),
                        Row(
                            children=[
                                Container(
                                    padding=6,
                                    color=Color.from_hex("#409EFF"),
                                    border_radius=4,
                                    child=Text(text="Ctrl+S", font_size=12, color="primary"),
                                ),
                                SizedBox(width=8),
                                Text(text="保存", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(
                                    padding=6,
                                    color=Color.from_hex("#67C23A"),
                                    border_radius=4,
                                    child=Text(text="Ctrl+Z", font_size=12, color="primary"),
                                ),
                                SizedBox(width=8),
                                Text(text="撤销", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(
                                    padding=6,
                                    color=Color.from_hex("#E6A23C"),
                                    border_radius=4,
                                    child=Text(text="Ctrl+Y", font_size=12, color="primary"),
                                ),
                                SizedBox(width=8),
                                Text(text="重做", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(
                                    padding=6,
                                    color=Color.from_hex("#F56C6C"),
                                    border_radius=4,
                                    child=Text(text="Escape", font_size=12, color="primary"),
                                ),
                                SizedBox(width=8),
                                Text(text="取消", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(
                                    padding=6,
                                    color=Color.from_hex("#909399"),
                                    border_radius=4,
                                    child=Text(text="Delete", font_size=12, color="primary"),
                                ),
                                SizedBox(width=8),
                                Text(text="删除", font_size=14),
                            ]
                        ),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=30),
            # ===== 2. Shortcut 构造方式 =====
            Text(text="2  Shortcut 构造方式", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="两种等价写法：结构化 vs 字符串", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=15,
                color=Color.from_hex("#FAFAFA"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    children=[
                        Text(text="结构化写法：", font_size=14, strong=True),
                        SizedBox(height=5),
                        Text(text='Shortcut(ctrl=True, shift=False, key="S")', font_size=12, color="info"),
                        SizedBox(height=10),
                        Text(text="字符串写法：", font_size=14, strong=True),
                        SizedBox(height=5),
                        Text(text='Shortcut(key="ctrl+s")', font_size=12, color="info"),
                        SizedBox(height=10),
                        Divider(),
                        SizedBox(height=10),
                        Text(text="支持的修饰键：ctrl, shift, alt", font_size=14),
                        SizedBox(height=5),
                        Text(text="支持的按键：A-Z, 0-9, F1-F12, Enter, Escape, Tab, Space 等", font_size=12, color="info"),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=30),
            # ===== 3. 实际应用 - 文本编辑器快捷键 =====
            Text(text="3  实际应用 - 文本编辑器快捷键", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="点击窗口获取焦点，然后按下快捷键", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=15,
                color=Color.from_hex("#FAFAFA"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    children=[
                        Text(text="操作日志：", font_size=14, strong=True),
                        SizedBox(height=10),
                        Container(
                            width=500,
                            height=180,
                            child=_console,
                        ),
                        SizedBox(height=10),
                        Row(
                            children=[
                                Container(
                                    padding=6,
                                    color=Color.from_hex("#409EFF"),
                                    border_radius=4,
                                    child=Text(text="Ctrl+C", font_size=12, color="primary"),
                                ),
                                SizedBox(width=5),
                                Text(text="复制", font_size=12),
                                SizedBox(width=15),
                                Container(
                                    padding=6,
                                    color=Color.from_hex("#67C23A"),
                                    border_radius=4,
                                    child=Text(text="Ctrl+V", font_size=12, color="primary"),
                                ),
                                SizedBox(width=5),
                                Text(text="粘贴", font_size=12),
                                SizedBox(width=15),
                                Container(
                                    padding=6,
                                    color=Color.from_hex("#E6A23C"),
                                    border_radius=4,
                                    child=Text(text="Ctrl+S", font_size=12, color="primary"),
                                ),
                                SizedBox(width=5),
                                Text(text="保存", font_size=12),
                            ],
                        ),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=30),
            # ===== 4. 文件对话框 + 快捷键 =====
            Text(text="4  文件对话框 + 快捷键", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="快捷键与文件对话框的组合应用", color="info", font_size=12),
            SizedBox(height=15),
            Container(
                padding=15,
                color=Color.from_hex("#F5F7FA"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    children=[
                        Row(
                            children=[
                                Button(text="打开文件 (Ctrl+O)", on_click=_on_open_file_btn, type="primary"),
                                SizedBox(width=10),
                                Button(text="多文件 (Ctrl+Shift+O)", on_click=_on_open_files_btn),
                            ],
                            spacing=10,
                        ),
                        SizedBox(height=10),
                        Row(
                            children=[
                                Button(color='info', variant='solid', text="选择文件夹 (Ctrl+D)", on_click=_on_open_folder_btn),
                                SizedBox(width=10),
                                Button(color='success', variant='solid', text="保存文件 (Ctrl+Shift+S)", on_click=_on_save_file_btn),
                            ],
                            spacing=10,
                        ),
                        SizedBox(height=15),
                        Text(text="操作结果：", font_size=14, strong=True),
                        SizedBox(height=5),
                        Text(text=result_text, font_size=12, selectable=True),
                    ],
                    spacing=0,
                ),
            ),
            SizedBox(height=30),
            # ===== 参数总结 =====
            Text(text="参数总结", font_size=18, strong=True),
            SizedBox(height=10),
            Container(
                padding=15,
                color=Color.from_hex("#FAFAFA"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=Column(
                    children=[
                        Row(
                            children=[
                                Container(width=12, height=12, color=Color.from_hex("#409EFF"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="Shortcut(ctrl, shift, alt, key)  → 快捷键定义", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(width=12, height=12, color=Color.from_hex("#67C23A"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="Shortcuts(shortcuts, child)         → 快捷键绑定", font_size=14),
                            ]
                        ),
                        SizedBox(height=6),
                        Row(
                            children=[
                                Container(width=12, height=12, color=Color.from_hex("#E6A23C"), border_radius=2),
                                SizedBox(width=8),
                                Text(text="Actions(actions, child)              → Action 回调映射", font_size=14),
                            ]
                        ),
                    ],
                    spacing=0,
                ),
            ),
        ],
        spacing=0,
    )

    shortcuts = Shortcuts(
        shortcuts={
            Shortcut(key="ctrl+s"): "save",
            Shortcut(key="ctrl+z"): "undo",
            Shortcut(key="ctrl+y"): "redo",
            Shortcut(key="escape"): "cancel",
            Shortcut(key="delete"): "delete",
            Shortcut(key="ctrl+c"): "copy",
            Shortcut(key="ctrl+v"): "paste",
            Shortcut(key="ctrl+o"): "open_file",
            Shortcut(ctrl=True, shift=True, key="O"): "open_files",
            Shortcut(key="ctrl+d"): "open_folder",
            Shortcut(ctrl=True, shift=True, key="S"): "save_as",
        },
        child=ListView(padding=20, child=content),
    )

    actions = Actions(
        actions={
            "save": on_save,
            "undo": on_undo,
            "redo": on_redo,
            "cancel": on_escape,
            "delete": on_delete,
            "copy": on_copy,
            "paste": on_paste,
            "open_file": on_open_file,
            "open_files": on_open_file,
            "open_folder": on_open_folder,
            "save_as": on_save_as,
        },
        child=shortcuts,
    )

    window = Window(
        title="Shortcut / Shortcuts / Actions 快捷键系统演示",
        width=700,
        height=900,
        children=[actions],
    )

    global _window
    _window = window

    return window


if __name__ == "__main__":
    print("=" * 60)
    print("Shortcut / Shortcuts / Actions 快捷键系统演示")
    print("=" * 60)
    print()
    print("  1. 基本快捷键绑定")
    print("  2. Shortcut 构造方式")
    print("  3. 实际应用 - 文本编辑器快捷键")
    print("  4. 文件对话框 + 快捷键")
    print()
    print("  提示：点击窗口获取焦点后按快捷键")
    print("=" * 60)

    window = create_demo_window()
    window.run()
