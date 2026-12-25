#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Console 控制台组件完整功能演示
展示不同格式文字写入、选择复制、滚动条、自动滚动等效果，
并演示超大数据量写入（1 万 / 10 万行，虚拟化后不卡）。
"""

import time

from lyncui.core import Color
from lyncui.ui import Button, Column, Console, ConsoleLine, Container, Divider, Row, SizedBox, Text, Window
from lyncui.ui.enums import ConsoleType, ScrollbarMode


def create_demo_window():
    # max_lines=None：不裁剪缓冲，用于演示虚拟化后 10 万行仍可流式追加 / 滚动
    # 不覆盖 bg_color / border / border_radius：与浏览器控制台一致，底色跟随主题容器
    # 底色，边框与圆角默认取主题 token（theme.border / theme.border_radius）。
    console = Console(
        max_lines=None,
        selectable=True,
        scrollbar_mode=ScrollbarMode.THUMB_ONLY,
    )

    auto_writing_state = {"running": False, "timer_id": None, "count": 0}

    def do_auto_write():
        auto_writing_state["count"] += 1
        idx = auto_writing_state["count"]
        colors = [Color.from_hex("#409EFF"), Color.from_hex("#67C23A"), Color.from_hex("#E6A23C"), Color.from_hex("#F56C6C"), Color.from_hex("#909399"), Color.from_hex("#FF6B9D"), Color.from_hex("#00D4AA")]
        color = colors[idx % len(colors)]
        console.write(
            text=f"[{idx}] 这是第 {idx} 条自动写入的日志消息，颜色随机变化，支持选择复制和滚动查看",
            color=color,
            bold=(idx % 3 == 0),
        )

    def start_auto_write():
        if auto_writing_state["running"]:
            return
        auto_writing_state["running"] = True
        auto_writing_state["count"] = 0

        def schedule_next():
            if not auto_writing_state["running"]:
                return
            do_auto_write()
            auto_writing_state["timer_id"] = window.timer_manager.set_timer(
                callback=schedule_next,
                interval_ms=200,
            )

        auto_writing_state["timer_id"] = window.timer_manager.set_timer(
            callback=schedule_next,
            interval_ms=500,
        )

    def stop_auto_write():
        auto_writing_state["running"] = False
        if auto_writing_state["timer_id"]:
            window.timer_manager.kill_timer(auto_writing_state["timer_id"])
            auto_writing_state["timer_id"] = None

    def write_success_log():
        console.write(text="[SUCCESS] 操作执行成功！", type="success", bold=True)

    def write_warning_log():
        console.write(text="[WARNING] 磁盘空间不足，请及时清理", type="warning")

    def write_danger_log():
        console.write(text="[DANGER] 连接失败：ConnectionRefusedError: [Errno 61]", type="danger", bold=True)

    def write_info_log():
        console.write(text="[INFO] 服务已启动，监听端口 8080", type="info")

    def write_primary_log():
        console.write(text="[PRIMARY] 正在加载配置...", type="primary", bold=True)

    def write_custom_color_log():
        console.write(text="[CUSTOM] 自定义紫色文字", color=Color.from_hex("#9B59B6"), bold=True, font_size=16)

    def write_mixed_batch():
        console.write(text="─── 批量写入开始 ───", type="info", bold=True)
        console.write(text="  > 正在初始化环境...", type="default")
        console.write(text="  > 检查依赖项...", type="default")
        console.write(text="  > 依赖项检查通过", type="success")
        console.write(text="  > 下载资源包 (1/3)...", type="primary")
        console.write(text="  > 下载资源包 (2/3)...", type="primary")
        console.write(text="  > 下载资源包 (3/3)...", type="primary")
        console.write(text="  > 所有资源包下载完成", type="success", bold=True)
        console.write(text="─── 批量写入完成 ───", type="info", bold=True)

    def clear_console():
        console.clear()
        status_text.text = ""

    def scroll_to_end():
        console.scroll_to_bottom()

    # ── 超大数据量：批量生成日志行（虚拟化后首屏只物化可见区） ──
    stress_types = (ConsoleType.INFO, ConsoleType.WARNING, ConsoleType.DANGER, ConsoleType.DEFAULT)
    stress_levels = ("INFO", "WARN", "ERROR", "DEBUG")

    def make_lines(count, start=0):
        lines = []
        for i in range(start, start + count):
            sec = i % 60
            level = stress_levels[i % 4]
            req = i * 2654435761 % 0xFFFFFFFF
            ms = (i % 900) / 10.0
            kind = i % 3
            if kind == 0:
                text = "[12:00:%02d] %s req=%08x GET /api/v1/users/%d 200 %.1fms" % (sec, level, req, i, ms)
            elif kind == 1:
                text = "[12:00:%02d] %s 连接远端服务失败 err=0x%04x 已重试 %d 次，等待 %.1f 秒后继续" % (
                    sec,
                    level,
                    req,
                    i % 5,
                    ms,
                )
            else:
                text = "[12:00:%02d] %s worker-%d job=import:batch:%d 推送数据到下游节点完成，耗时 %.1fms" % (
                    sec,
                    level,
                    i,
                    i,
                    ms,
                )
            lines.append(ConsoleLine(text=text, type=stress_types[i % 4]))
        return lines

    def stress_write(count):
        console.clear()
        start = time.perf_counter()
        console.write_lines(make_lines(count))
        elapsed_ms = (time.perf_counter() - start) * 1000
        console.scroll_to_bottom()
        status_text.text = "已生成 {:,} 行，用时 {:.0f} ms（缓冲 {:,} 行，首屏只渲染可见区）".format(
            count, elapsed_ms, len(console.lines)
        )

    def stress_append(count=10000):
        start = len(console.lines)
        begin = time.perf_counter()
        console.write_lines(make_lines(count, start=start))
        elapsed_ms = (time.perf_counter() - begin) * 1000
        console.scroll_to_bottom()
        status_text.text = "追加 {:,} 行，用时 {:.0f} ms（缓冲 {:,} 行）".format(
            count, elapsed_ms, len(console.lines)
        )

    status_text = Text(text="", color="info", font_size=12)

    controls = Column(
        children=[
            Text(text="Console 控制台组件演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="模拟控制台风格的文字输出 | 支持不同格式混排 | 选择复制 | 自动滚动", color="info", font_size=12),
            Text(text="初始为空态（无行）；点击下方按钮或「批量写入」查看样本日志", color="info", font_size=12),
            SizedBox(height=15),
            Row(
                children=[
                    Button(text="启动自动写入", type="primary", on_click=lambda e: start_auto_write()),
                    SizedBox(width=8),
                    Button(color='warning', variant='solid', text="停止自动写入", on_click=lambda e: stop_auto_write()),
                    SizedBox(width=20),
                    Button(color='danger', variant='solid', text="清空", on_click=lambda e: clear_console()),
                    SizedBox(width=8),
                    Button(color='info', variant='solid', text="滚到底部", on_click=lambda e: scroll_to_end()),
                ]
            ),
            SizedBox(height=15),
            Divider(),
            SizedBox(height=12),
            Text(text="手动写入日志（不同格式）", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    Button(color='success', variant='solid', text="SUCCESS", on_click=lambda e: write_success_log()),
                    SizedBox(width=6),
                    Button(color='warning', variant='solid', text="WARNING", on_click=lambda e: write_warning_log()),
                    SizedBox(width=6),
                    Button(color='danger', variant='solid', text="DANGER", on_click=lambda e: write_danger_log()),
                    SizedBox(width=6),
                    Button(color='info', variant='solid', text="INFO", on_click=lambda e: write_info_log()),
                    SizedBox(width=6),
                    Button(text="PRIMARY", type="primary", on_click=lambda e: write_primary_log()),
                    SizedBox(width=6),
                    Button(text="自定义颜色", type="default", on_click=lambda e: write_custom_color_log()),
                ]
            ),
            SizedBox(height=10),
            Row(
                children=[
                    Button(text="批量写入多条日志", type="primary", on_click=lambda e: write_mixed_batch()),
                ]
            ),
            SizedBox(height=15),
            Divider(),
            SizedBox(height=12),
            Text(text="超大数据量（虚拟化：首屏只渲染可见区，滚动不随行数退化）", font_size=14, strong=True),
            SizedBox(height=8),
            Row(
                children=[
                    Button(color='info', variant='solid', text="写入 1 万条", on_click=lambda e: stress_write(10000)),
                    SizedBox(width=8),
                    Button(color='warning', variant='solid', text="写入 10 万条", on_click=lambda e: stress_write(100000)),
                    SizedBox(width=8),
                    Button(color='success', variant='solid', text="继续追加 1 万条", on_click=lambda e: stress_append(10000)),
                    SizedBox(width=20),
                    Button(text="清空", on_click=lambda e: clear_console()),
                ]
            ),
            SizedBox(height=6),
            status_text,
        ],
        spacing=0,
    )

    content = Column(
        children=[
            controls,
            SizedBox(height=15),
            Container(
                child=console,
                width=750,
                height=400,
            ),
            SizedBox(height=10),
            Text(text="提示：INFO 与 PRIMARY 同色（AntD 默认 colorInfo = colorPrimary）| 鼠标选择文字后 Ctrl+C 可复制 | 点击/选择/滚动可暂停自动滚动 | 滚到底部恢复自动跟踪 | 写入 10 万行后仍可流畅滚动", color="info", font_size=12),
        ],
        spacing=0,
        padding=20,
    )

    window = Window(
        title="Console 控制台组件演示",
        width=820,
        height=900,
        children=[
            content,
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Console 控制台组件演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 自动滚动 - 新内容自动滚到底部")
    print("  2. 手动滚动 - 点击/选择/滚轮暂停自动跟踪")
    print("  3. 不同格式写入 - 颜色/粗体/字体大小混排")
    print("  4. 文本选择 - 鼠标拖选 + Ctrl+C 复制")
    print("  5. 批量写入 - 一次性写入多条日志")
    print("  6. 超大数据量 - 1 万 / 10 万行写入与追加，虚拟化后滚动不卡")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
