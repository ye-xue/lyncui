#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
OverlayHost / show_overlay 高级示例

展示嵌套宿主、自定义层与命令式浮层的核心用法：

1. 自定义浮层就是普通 Component：由命名语义层承载，参与布局 / 命中 / 卸载
2. window.show_overlay(...) 返回 OverlayHandle：close() 隐藏复用，dispose() 销毁
3. barrier=True / False 的交互差异（非模态提示点击外部会穿透）
4. 内置 Select 的下拉浮层与 host / layer 模型共存
5. 窗口服务（message / notification / loading / dialog）与自定义浮层共享宿主；
   后触发的浮层在上（message / notification 可互相覆盖）
6. 嵌套 OverlayHost + 声明式 Overlay（Show 控制创建/销毁）
7. 高级：OverlayPlacement 锚定（翻转 / 夹取）、dismiss_on_outside_click、全局 to_front / to_back

运行：
    python examples/feedback/demo_overlay_host.py
"""

from lyncui.core import Color, Rect, create_signal
from lyncui.theme import theme_manager
from lyncui.ui import (
    BoxConstraints,
    Button,
    Column,
    Component,
    Container,
    ListView,
    Overlay,
    OverlayHost,
    OverlayPlacement,
    OverlaySide,
    Row,
    Select,
    Show,
    SizedBox,
    Text,
    Window,
)


class DemoOverlay(Component):
    """自定义浮层：全窗口绘制遮罩 + 居中卡片。

    它没有继承任何浮层基类，只是一个普通 Component；入栈后由独立的
    OverlayLayer 持有（layer 与自身都在 (0,0)，layer 收到 tight 窗口约束，
    自身收到 loose 窗口约束）：
    - `layout()` 按窗口约束自行决定遮罩与卡片位置
    - `find_component_at()` 只命中卡片内部；卡片外返回 None（是否拦截由 barrier 决定）
    - `render()` 画遮罩与卡片
    """

    def __init__(
        self,
        title: str,
        message: str,
        *,
        on_close=None,
        width: int = 420,
        height: int = 230,
        mask_alpha: int = 130,
    ):
        super().__init__()
        self._mask_alpha = mask_alpha
        self._card = Container(
            width=width,
            height=height,
            color=theme_manager.current_theme.bg_elevated,
            border_color=theme_manager.current_theme.border_secondary,
            border_width=1,
            border_radius=theme_manager.current_theme.border_radius,
            padding=24,
            child=Column(
                children=[
                    Text(text=title, font_size=18, strong=True),
                    SizedBox(height=10),
                    Text(text=message, color="info", font_size=14),
                    SizedBox(height=20),
                    Button(text="关闭", type="primary", on_click=on_close),
                ],
                spacing=0,
                cross_axis_align="center",
            ),
        )
        self.add_child(self._card)

    def layout(self, constraints: BoxConstraints):
        self.width = constraints.max_width
        self.height = constraints.max_height
        card_w, card_h = self._card.layout(BoxConstraints.loose(self.width, self.height))
        self._card.set_bounds_internal(
            (self.width - card_w) / 2,
            (self.height - card_h) / 2,
            card_w,
            card_h,
        )
        return (self.width, self.height)

    def render(self, context):
        # 遮罩（非模态提示可用 mask_alpha=0）
        if self._mask_alpha > 0:
            context.draw_rectangle(
                Rect(0, 0, self.width, self.height),
                fill_color=Color(0, 0, 0, self._mask_alpha),
            )
        self._card.paint(context)

    def find_component_at(self, x: float, y: float):
        if not self.visible or not self.contains_point(x, y):
            return None
        local_x = x - self._card.offset_x
        local_y = y - self._card.offset_y
        if self._card.contains_point(local_x, local_y):
            return self._card.find_component_at(local_x, local_y) or self._card
        # 卡片外不命中：barrier=True 时由浮层栈拦截下层；False 时穿透到页面
        return None


def create_demo_window():
    status, set_status = create_signal("尚未显示浮层")
    holder = {}

    def _new_notice():
        return DemoOverlay(
            "命令式浮层（modal / barrier=True）",
            "这是通过 window.show_overlay() 打开的自定义浮层。\n"
            "它和普通组件一样参与布局、命中和卸载；点击卡片外不会穿透。",
            on_close=close_overlay,
        )

    def _new_tip():
        return DemoOverlay(
            "非模态提示（tooltip / barrier=False）",
            "点击卡片外部会穿透到页面，不会阻断下层交互。\n"
            "同一实例关闭后可再次 show，dispose 后才真正卸载。",
            on_close=close_overlay,
            width=360,
            height=190,
            mask_alpha=0,
        )

    def _overlay_for(kind):
        # dispose 是终态：销毁后 holder 不再保留实例，下次显示重新创建
        over = holder.get(kind)
        if over is None:
            over = _new_notice() if kind == "notice" else _new_tip()
            holder[kind] = over
        return over

    def close_overlay(event):
        handle = holder.get("handle")
        if handle is not None and handle.is_open:
            handle.close()
            set_status("浮层已隐藏（实例保留，可再次 show）")

    def _hide_current():
        handle = holder.get("handle")
        if handle is not None and handle.is_open:
            handle.close()

    def dispose_overlay(event):
        handle = holder.get("handle")
        if handle is not None:
            handle.dispose()
            holder.pop("handle", None)
            holder.pop("notice", None)
            holder.pop("tip", None)
            set_status("浮层已销毁（终态；下次显示会创建新实例）")

    def open_modal_layer(event):
        # 入栈即为该条目创建/复用 OverlayLayer；再次调用会把条目移到栈顶
        _hide_current()
        holder["handle"] = window.show_overlay(_overlay_for("notice"), layer="modal", barrier=True)
        set_status("已显示 modal：barrier=True，阻止下层交互")

    def show_tip(event):
        _hide_current()
        holder["handle"] = window.show_overlay(_overlay_for("tip"), layer="tooltip", barrier=False)
        set_status("已显示 tooltip：barrier=False，卡片外可穿透")

    # ── 嵌套宿主：内层浮层只在内层 host 作用域绘制/命中 ──
    inner_host = OverlayHost(layers=["popover", "tooltip"])

    def show_inner(event):
        inner_host.adopt(
            Container(
                width=240,
                height=86,
                color=theme_manager.current_theme.bg_elevated,
                border_color=theme_manager.current_theme.border_secondary,
                border_width=1,
                border_radius=theme_manager.current_theme.border_radius,
                padding=12,
                child=Text("内层浮层：只在内层 host 范围命中", font_size=13),
            ),
            layer="tooltip",
        )

    # ── 声明式 Overlay：Show 控制创建/销毁 ──
    decl_open, set_decl_open = create_signal(False)

    def toggle_declarative(event):
        set_decl_open(not decl_open())

    # ── 高级：锚定浮层（placement）+ 外部点击关闭 + 全局 z 序 ──
    side, set_side = create_signal(OverlaySide.BOTTOM)
    anchored_handles = {}
    anchored_panels = {}

    def _side_label():
        return side().value

    def _anchored_panel(key):
        panel = anchored_panels.get(key)
        if panel is None:
            panel = Container(
                width=240,
                height=92,
                color=theme_manager.current_theme.bg_elevated,
                border_color=theme_manager.current_theme.border_secondary,
                border_width=1,
                border_radius=theme_manager.current_theme.border_radius,
                padding=10,
                child=Column(
                    children=[
                        Text(text=f"锚定浮层 {key.upper()}", font_size=13, strong=True),
                        SizedBox(height=4),
                        Text(text="点击面板外任意位置自动关闭", color="info", font_size=12),
                    ],
                    spacing=0,
                ),
            )
            anchored_panels[key] = panel
        return panel

    def show_anchored(key):
        # 面板按 anchor 按钮的窗口矩形解析；空间不足时 flip 翻转，clamp 夹取到窗口内
        offset = (0, 8) if key == "a" else (28, -22)
        anchored_handles[key] = window.show_overlay(
            _anchored_panel(key),
            layer="popover",
            placement=OverlayPlacement(
                anchor=anchor_btn,
                preferred_side=side(),
                offset=offset,
                flip=True,
                clamp=True,
                cross_axis_align="start",
            ),
            barrier=False,
            dismiss_on_outside_click=True,
        )
        set_status(
            f"锚定浮层 {key.upper()} 已显示（side={_side_label()}，flip/clamp 生效；点击面板外关闭）"
        )

    def cycle_side(event):
        sides = [OverlaySide.BOTTOM, OverlaySide.TOP, OverlaySide.RIGHT, OverlaySide.LEFT]
        set_side(sides[(sides.index(side()) + 1) % len(sides)])
        # 已显示时按新方向重新解析 placement；未显示则等下次 show 生效
        if "a" in anchored_handles and anchored_handles["a"].is_adopted:
            show_anchored("a")
        else:
            set_status(f"锚定方向已切换为 {_side_label()}（下次显示生效）")

    def move_anchored(key, to_front):
        handle = anchored_handles.get(key)
        if handle is None or not handle.is_adopted:
            set_status(f"锚定浮层 {key.upper()} 尚未显示")
            return
        if to_front:
            handle.to_front()
            set_status(f"锚定浮层 {key.upper()} 全局置顶（后绘制 = 最上层）")
        else:
            handle.to_back()
            set_status(f"锚定浮层 {key.upper()} 全局置底（沉到所有浮层之下，仍在内容区之上）")

    anchor_btn = Button(
        text="显示锚定浮层 A（placement）",
        type="primary",
        on_click=lambda e: show_anchored("a"),
    )

    # ── 窗口服务：与自定义浮层共享同一宿主与插入序 z 序 ──
    def show_service_message(event):
        window.message.success("来自 window.message 的服务提示")

    def show_service_notification(event):
        window.notification.open(title="构建完成", description="产物已写入 dist/")

    def show_service_dialog(event):
        window.modal.confirm(
            "确认删除这条记录？",
            on_ok=lambda event: window.message.info("已删除"),
        )

    def toggle_loading(event):
        if holder.get("loading"):
            window.loading.hide()
            holder.pop("loading", None)
        else:
            # 非阻塞：服务演示按钮需保持可点击
            window.loading.show("加载中…", blocking=False)
            holder["loading"] = True

    content = Column(
        children=[
            Text(text="OverlayHost 浮层宿主演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="浮层由命名语义层承载（层只提供预设）；show_overlay 返回 OverlayHandle", color="info", font_size=14),
            SizedBox(height=24),
            Text(text="1  命令式浮层", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="close() 隐藏复用；dispose() 是终态，再次显示会创建新实例", color="info", font_size=12),
            SizedBox(height=12),
            Button(text="显示模态浮层（barrier=True）", type="primary", on_click=open_modal_layer),
            SizedBox(height=10),
            Button(type='primary', variant='filled', text="显示非模态提示（barrier=False）", on_click=show_tip),
            SizedBox(height=10),
            Button(text="关闭当前浮层（close）", on_click=close_overlay),
            SizedBox(height=10),
            Button(color='danger', variant='filled', text="销毁当前浮层（dispose）", on_click=dispose_overlay),
            SizedBox(height=16),
            Text(text=status, color="info"),
            SizedBox(height=28),
            Text(text="2  内置浮层共存", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="Select 下拉、Modal、Tooltip 等仍走同一浮层宿主", color="info", font_size=12),
            SizedBox(height=12),
            Select(
                options=[{"label": "选项 A", "value": "选项 A"}, {"label": "选项 B", "value": "选项 B"}, {"label": "选项 C", "value": "选项 C"}],
                placeholder="展开 Select 下拉（dropdown 浮层）",
            ),
            SizedBox(height=28),
            Text(text="3  生命周期", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="show → close（隐藏保留）→ show（同一实例）→ dispose（终态，下次显示重建）", color="info", font_size=12),
            SizedBox(height=28),
            Text(text="4  窗口服务（共享宿主与 z 序）", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="服务是 per-window facade，条目落到对应命名层；后触发的浮层在上（message / notification 可互相覆盖）", color="info", font_size=12),
            SizedBox(height=12),
            Row(
                children=[
                    Button(color='success', variant='solid', text="message.success", on_click=show_service_message),
                    SizedBox(width=10),
                    Button(text="notification.open", on_click=show_service_notification),
                ]
            ),
            SizedBox(height=10),
            Row(
                children=[
                    Button(text="dialog.confirm", on_click=show_service_dialog),
                    SizedBox(width=10),
                    Button(text="loading.show/hide", on_click=toggle_loading),
                ]
            ),
            SizedBox(height=28),
            Text(text="5  嵌套宿主与声明式 Overlay", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="内层 host 的浮层只在内层范围命中；Show 控制 Overlay 生命周期", color="info", font_size=12),
            SizedBox(height=12),
            SizedBox(width=520, height=150, child=inner_host),
            SizedBox(height=10),
            Row(
                children=[
                    Button(text="内层 host 显示浮层", on_click=show_inner),
                    SizedBox(width=10),
                    Button(text="切换声明式 Overlay", on_click=toggle_declarative),
                ]
            ),
            Show(
                when=decl_open,
                builder=lambda: Overlay(
                    layer="tooltip",
                    child=Container(
                        width=220,
                        height=44,
                        color=theme_manager.current_theme.bg_elevated,
                        border_color=theme_manager.current_theme.border_secondary,
                        border_width=1,
                        border_radius=theme_manager.current_theme.border_radius,
                        padding=8,
                        child=Text("声明式 Overlay", font_size=13),
                    ),
                ),
            ),
            SizedBox(height=28),
            Text(text="6  锚定浮层 / 外部点击关闭 / 全局 z 序", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="OverlayPlacement(anchor=...) 按锚点解析：空间不足 flip 翻转、clamp 夹取", color="info", font_size=12),
            SizedBox(height=12),
            anchor_btn,
            SizedBox(height=10),
            Row(
                children=[
                    Button(text="显示锚定浮层 B（偏移叠加）", on_click=lambda e: show_anchored("b")),
                    SizedBox(width=10),
                    Button(text="切换锚定方向（top/right/bottom/left）", on_click=cycle_side),
                ]
            ),
            SizedBox(height=10),
            Row(
                children=[
                    Button(text="浮层 A 置顶（to_front）", on_click=lambda e: move_anchored("a", True)),
                    SizedBox(width=10),
                    Button(text="浮层 A 置底（to_back）", on_click=lambda e: move_anchored("a", False)),
                ]
            ),
            SizedBox(height=8),
            Text(text="两块面板锚定同一按钮、偏移叠加，便于观察 z 序；点击面板外自动关闭（dismiss_on_outside_click=True）", color="info", font_size=12),
            SizedBox(height=20),
        ],
        spacing=0,
        cross_axis_align="start",
    )

    window = Window(
        title="OverlayHost 浮层宿主演示",
        width=860,
        height=620,
        children=[ListView(padding=20, child=content)],
    )
    # 内置 Select 的 dropdown 浮层会在点击时由宿主 adopt 到 dropdown 命名层
    return window


if __name__ == "__main__":
    print("=" * 72)
    print("OverlayHost / show_overlay 演示")
    print("=" * 72)
    print("演示内容：")
    print("  1. 自定义浮层 + OverlayHandle.close()（复用）/ dispose()（终态）")
    print("  2. barrier=True / False 的交互差异")
    print("  3. Select 下拉浮层与新模型共存")
    print("  4. OverlayPlacement 锚定浮层（flip / clamp）+ 外部点击关闭 + 全局 z 序")
    print("=" * 72)

    window = create_demo_window()
    window.run()
