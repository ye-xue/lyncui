#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Upload 文件上传演示
点击 / 拖拽选择文件，类型与大小限制，模拟上传进度与状态
"""

from lyncui import create_signal
from lyncui.ui import Button, Column, ListView, SizedBox, Text, Upload, Window


def create_demo_window():
    status, set_status = create_signal("等待选择文件")
    timers = {}

    def simulate_upload(entry):
        window = upload.get_root_window()
        if window is None:
            return

        def tick():
            next_progress = entry.progress + 8
            if next_progress >= 100:
                upload.set_progress(entry, 100, status="done")
                timer_id = timers.pop(entry.path, None)
                if timer_id is not None:
                    window.timer_manager.kill_timer(timer_id)
                if all(item.status == "done" for item in upload.file_list):
                    set_status("全部上传完成")
                return
            upload.set_progress(entry, next_progress, status="uploading")
            set_status(f"{entry.name}: {int(next_progress)}%")

        timers[entry.path] = window.timer_manager.set_interval(tick, 180)

    def on_change(files):
        for entry in files:
            if entry.status == "ready" and entry.path not in timers:
                simulate_upload(entry)
        set_status(f"已选择 {len(files)} 个文件")

    def on_reject(path, reason):
        set_status(f"已拒绝 {path}：{reason}")

    upload = Upload(
        accept=".png,.jpg,.jpeg,.pdf,.txt",
        max_size=5 * 1024 * 1024,
        button_text="点击选择文件，或将文件拖拽到此处",
        on_change=on_change,
        on_reject=on_reject,
    )

    content = Column(
        children=[
            Text(text="Upload 文件上传", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="选择 / 拖放 · 类型与大小限制 · 文件列表 · 进度与状态", color="info", font_size=14),
            SizedBox(height=24),
            upload,
            SizedBox(height=12),
            Button(text="清空文件列表", on_click=lambda e: (upload.clear(), set_status("已清空"))),
            SizedBox(height=12),
            Text(text=status, color="info", font_size=12),
            SizedBox(height=30),
        ],
        spacing=8,
        cross_axis_align="stretch",
    )

    window = Window(
        title="Upload 文件上传",
        width=720,
        height=640,
        children=[ListView(padding=20, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Upload 文件上传演示")
    print("=" * 70)
    print("  1. 点击或拖拽选择文件")
    print("  2. 类型 / 大小限制与拒绝提示")
    print("  3. 文件列表、模拟进度与状态")
    print("=" * 70)
    create_demo_window().run()
