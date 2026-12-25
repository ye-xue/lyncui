"""
系统托盘功能演示
展示 Window 组件的托盘和自启动功能

功能演示：
1. 关闭窗口时隐藏到托盘（通过 win.bind_tray() 绑定）
2. 双击托盘图标恢复窗口
3. 右键托盘菜单（显示窗口/发送通知/开机自启/退出）
4. 气泡通知
5. 开机自启动注册/取消
6. 内存图标（无需 .ico 文件）

用法：
  python demo_system.py              # 正常启动，显示窗口
  python demo_system.py --minimized  # 启动后最小化到托盘
"""

import sys

from lyncui import Button, Column, Row, Text, Window, create_signal
from lyncui.platform.system import NotificationIcon, TrayMenuItem

# ---- 状态信号 ----
autostart_text, set_autostart_text = create_signal("开机自启: 检查中...")
tray_status_text, set_tray_status_text = create_signal("托盘状态: 未初始化")
notification_count, set_notification_count = create_signal(0)
icon_status_text, set_icon_status_text = create_signal("图标: 默认")


def generate_icon_default(size=32):
    """生成默认图标：白底蓝色 L 字母（BGRA 格式）"""
    data = bytearray(size * size * 4)

    # 白色背景（带圆角效果）
    margin = 1
    for y in range(size):
        for x in range(size):
            idx = (y * size + x) * 4
            if margin <= x < size - margin and margin <= y < size - margin:
                data[idx] = 255  # B
                data[idx + 1] = 255  # G
                data[idx + 2] = 255  # R
                data[idx + 3] = 255  # A

    # 绘制蓝色 "L" 字母
    # L = 竖线 + 底部横线
    blue_b, blue_g, blue_r = 200, 80, 30  # 蓝色 (B=200, G=80, R=30)
    l_top = size // 5
    l_bottom = size * 4 // 5
    l_left = size // 3
    stem_w = max(size // 5, 3)
    bar_h = max(size // 5, 3)
    bar_right = size * 4 // 5

    for y in range(l_top, l_bottom + bar_h):
        for x in range(l_left, bar_right):
            idx = (y * size + x) * 4
            # 竖线
            if y < l_bottom and x < l_left + stem_w:
                data[idx] = blue_b
                data[idx + 1] = blue_g
                data[idx + 2] = blue_r
                data[idx + 3] = 255
            # 底部横线
            elif y >= l_bottom and y < l_bottom + bar_h:
                data[idx] = blue_b
                data[idx + 1] = blue_g
                data[idx + 2] = blue_r
                data[idx + 3] = 255

    return bytes(data)


def generate_icon_red(size=32):
    """生成红色圆形图标（BGRA 格式）"""
    data = bytearray(size * size * 4)
    cx, cy, r = size // 2, size // 2, size // 2 - 2
    for y in range(size):
        for x in range(size):
            dx, dy = x - cx, y - cy
            if dx * dx + dy * dy <= r * r:
                idx = (y * size + x) * 4
                data[idx] = 0  # B
                data[idx + 1] = 0  # G
                data[idx + 2] = 255  # R
                data[idx + 3] = 255  # A
    return bytes(data)


def generate_icon_green(size=32):
    """生成绿色圆形图标（BGRA 格式）"""
    data = bytearray(size * size * 4)
    cx, cy, r = size // 2, size // 2, size // 2 - 2
    for y in range(size):
        for x in range(size):
            dx, dy = x - cx, y - cy
            if dx * dx + dy * dy <= r * r:
                idx = (y * size + x) * 4
                data[idx] = 0  # B
                data[idx + 1] = 200  # G
                data[idx + 2] = 0  # R
                data[idx + 3] = 255  # A
    return bytes(data)


def generate_icon_star(size=32):
    """生成蓝色五角星图标（BGRA 格式）"""
    import math

    data = bytearray(size * size * 4)
    cx, cy = size // 2, size // 2
    outer_r = size // 2 - 2
    inner_r = outer_r * 0.38

    # 生成五角星顶点
    points = []
    for i in range(10):
        angle = math.pi / 2 + i * math.pi / 5
        r = outer_r if i % 2 == 0 else inner_r
        points.append((cx + r * math.cos(angle), cy - r * math.sin(angle)))

    def point_in_star(px, py):
        """射线法判断点是否在五角星内"""
        n = len(points)
        inside = False
        j = n - 1
        for i in range(n):
            xi, yi = points[i]
            xj, yj = points[j]
            if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi) + xi):
                inside = not inside
            j = i
        return inside

    for y in range(size):
        for x in range(size):
            if point_in_star(x, y):
                idx = (y * size + x) * 4
                data[idx] = 255  # B
                data[idx + 1] = 100  # G
                data[idx + 2] = 0  # R
                data[idx + 3] = 255  # A
    return bytes(data)


def demo_system_tray():
    # 检查是否以最小化模式启动
    start_minimized = "--minimized" in sys.argv

    # ★ 默认图标已内嵌在 Window 中（白底蓝L），无需手动设置
    win = Window(
        title="System Tray Demo",
        width=500,
        height=550,
    )
    set_icon_status_text("图标: 默认 (白底蓝L)")

    # ---- 确认对话框 ----
    def show_confirm_info(event):
        result = win.system_dialogs.show_confirm("确认操作", "这是一个信息确认框，是否继续？", NotificationIcon.INFORMATION)
        set_tray_status_text(f"确认框结果: {'确认' if result else '取消'}")

    def show_confirm_warning(event):
        result = win.system_dialogs.show_confirm("警告", "此操作有风险，是否继续？", NotificationIcon.WARNING)
        set_tray_status_text(f"确认框结果: {'确认' if result else '取消'}")

    def show_confirm_error(event):
        result = win.system_dialogs.show_confirm("严重错误", "数据可能丢失，是否继续？", NotificationIcon.CRITICAL)
        set_tray_status_text(f"确认框结果: {'确认' if result else '取消'}")

    # ---- 自启动控制 ----
    def enable_autostart():
        """启用开机自启动（封装脚本路径处理逻辑）"""
        args = "--minimized"
        if sys.argv and sys.argv[0]:
            args = f'"{sys.argv[0]}" {args}'
        return win.system.autostart.enable(win.title, sys.executable, args)

    # ---- 更新自启动状态 ----
    def update_autostart_status():
        enabled = win.system.autostart.is_enabled(win.title)
        set_autostart_text(f"开机自启: {'已启用' if enabled else '未启用'}")

    # ---- 更新托盘状态 ----
    def update_tray_status():
        hidden = win.is_hidden_to_tray()
        set_tray_status_text(f"托盘状态: {'已隐藏' if hidden else '窗口可见'}")

    # ---- 发送通知 ----
    def send_info_notification(event=None):
        count = notification_count() + 1
        set_notification_count(count)
        win.system.tray.show_notification(
            title="系统通知",
            message=f"这是一条信息通知 (第{count}条)",
            icon=NotificationIcon.INFORMATION,
        )

    def send_warning_notification(event):
        win.system.tray.show_notification(
            title="警告通知",
            message="这是一条警告通知",
            icon=NotificationIcon.WARNING,
        )

    def send_error_notification(event):
        win.system.tray.show_notification(
            title="错误通知",
            message="这是一条错误通知",
            icon=NotificationIcon.CRITICAL,
        )

    # ---- 自启动控制 ----
    def toggle_autostart():
        if win.system.autostart.is_enabled(win.title):
            win.system.autostart.disable(win.title)
        else:
            enable_autostart()
        update_autostart_status()

    # ---- 内存图标切换 ----
    def set_icon_red(event=None):
        data = generate_icon_red(32)
        win.set_icon(data, 32, 32)
        set_icon_status_text("图标: 红色圆形 (内存)")

    def set_icon_green(event=None):
        data = generate_icon_green(32)
        win.set_icon(data, 32, 32)
        set_icon_status_text("图标: 绿色圆形 (内存)")

    def set_icon_star(event=None):
        data = generate_icon_star(32)
        win.set_icon(data, 32, 32)
        set_icon_status_text("图标: 蓝色五角星 (内存)")

    # ---- 动态更新托盘菜单 ----
    def update_tray_menu():
        """根据当前状态更新托盘右键菜单"""
        is_enabled = win.system.autostart.is_enabled(win.title)
        is_hidden = win.is_hidden_to_tray()

        menu_items = [
            TrayMenuItem(
                text="显示主窗口" if is_hidden else "隐藏到托盘",
                callback=win.show_from_tray if is_hidden else win.hide_to_tray,
            ),
            TrayMenuItem(separator=True),
            TrayMenuItem(text="红色图标", callback=set_icon_red),
            TrayMenuItem(text="绿色图标", callback=set_icon_green),
            TrayMenuItem(text="星形图标", callback=set_icon_star),
            TrayMenuItem(separator=True),
            TrayMenuItem(text="发送信息通知", callback=send_info_notification),
            TrayMenuItem(separator=True),
            TrayMenuItem(
                text=f"开机自启 {'✓' if is_enabled else ''}",
                callback=toggle_autostart,
                checked=is_enabled,
            ),
            TrayMenuItem(separator=True),
            TrayMenuItem(text="退出", callback=win.close),
        ]
        if win.system:
            win.system.tray.set_menu(menu_items)

    # ---- 构建界面 ----
    tray_section = Column(
        children=[
            Text("系统托盘", font_size=18, strong=True),
            Text(tray_status_text, font_size=14),
            Text("关闭窗口将隐藏到托盘，双击托盘图标恢复", font_size=12),
            Row(
                children=[
                    Button(text="隐藏到托盘", on_click=lambda e: (win.hide_to_tray(), update_tray_status())),
                    Button(text="从托盘恢复", on_click=lambda e: (win.show_from_tray(), update_tray_status())),
                ],
                spacing=8,
            ),
        ],
        spacing=8,
        padding=16,
    )

    icon_section = Column(
        children=[
            Text("内存图标 (无需 .ico 文件)", font_size=18, strong=True),
            Text(icon_status_text, font_size=14),
            Text("使用 set_icon_from_data 从 BGRA 像素数据创建图标", font_size=12),
            Row(
                children=[
                    Button(text="红色圆形", on_click=set_icon_red),
                    Button(text="绿色圆形", on_click=set_icon_green),
                    Button(text="蓝色五角星", on_click=set_icon_star),
                ],
                spacing=8,
            ),
        ],
        spacing=8,
        padding=16,
    )

    notification_section = Column(
        children=[
            Text("气泡通知", font_size=18, strong=True),
            Row(
                children=[
                    Button(text="信息通知", on_click=send_info_notification),
                    Button(text="警告通知", on_click=send_warning_notification),
                    Button(text="错误通知", on_click=send_error_notification),
                ],
                spacing=8,
            ),
        ],
        spacing=8,
        padding=16,
    )

    confirm_section = Column(
        children=[
            Text("确认对话框", font_size=18, strong=True),
            Text(tray_status_text, font_size=14),
            Row(
                children=[
                    Button(text="信息确认", on_click=show_confirm_info),
                    Button(text="警告确认", on_click=show_confirm_warning),
                    Button(text="错误确认", on_click=show_confirm_error),
                ],
                spacing=8,
            ),
        ],
        spacing=8,
        padding=16,
    )

    autostart_section = Column(
        children=[
            Text("开机自启动", font_size=18, strong=True),
            Text(autostart_text, font_size=14),
            Text("启用后系统启动时自动运行程序并最小化到托盘", font_size=12),
            Row(
                children=[
                    Button(
                        text="启用自启动",
                        on_click=lambda e: (enable_autostart(), update_autostart_status(), update_tray_menu()),
                    ),
                    Button(
                        text="禁用自启动",
                        on_click=lambda e: (win.system.autostart.disable(win.title), update_autostart_status(), update_tray_menu()),
                    ),
                ],
                spacing=8,
            ),
        ],
        spacing=8,
        padding=16,
    )

    help_section = Column(
        children=[
            Text("使用说明", font_size=18, strong=True),
            Text("1. 点击关闭按钮 → 窗口隐藏到托盘", font_size=12),
            Text("2. 双击托盘图标 → 恢复窗口", font_size=12),
            Text("3. 右键托盘图标 → 显示菜单（含图标切换）", font_size=12),
            Text("4. 内存图标: set_icon(BGRA数据, w, h)", font_size=12),
            Text("5. 命令行 --minimized → 启动时最小化到托盘", font_size=12),
        ],
        spacing=6,
        padding=16,
    )

    content = Column(
        children=[
            tray_section,
            icon_section,
            notification_section,
            confirm_section,
            autostart_section,
            help_section,
        ],
        spacing=4,
        padding=20,
    )

    win.add_child(content)

    # ---- 绑定托盘（启用关闭窗口到托盘流程）----
    # bind_tray 一次性配置 tooltip/icon/菜单/回调并显示托盘图标。
    # start_minimized=True 时窗口不显示，仅托盘可见。
    win.bind_tray(start_minimized=start_minimized)

    # ---- 初始化状态并替换为自定义动态菜单 ----
    update_autostart_status()
    update_tray_status()
    update_tray_menu()

    win.run()


if __name__ == "__main__":
    demo_system_tray()
