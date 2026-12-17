"""Image preview / PreviewGroup / fallback / on_error 测试。"""

import base64
from typing import Iterator

from tiny_gui.platform.headless import HeadlessRunner
from tiny_gui.ui import CloseButton, Image, PreviewGroup, Text, Window
from tiny_gui.ui._metrics import resolve_component_tokens
from tiny_gui.ui.display.image import _PreviewActionButton

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _mount(root, width=600, height=420):
    win = Window(title="t", width=width, height=height, children=[root])
    runner = HeadlessRunner(win)
    runner.setup()
    runner.pump_frame()
    return win, runner


def _walk(component) -> Iterator[object]:
    yield component
    for child in list(component._children):
        yield from _walk(child)


def _find_control(root, key: str):
    return next(
        (
            c
            for c in _walk(root)
            if isinstance(c, (_PreviewActionButton, CloseButton))
            and c.key is not None
            and c.key.value == key
        ),
        None,
    )


def _open_preview(win, runner, image):
    runner.click(int(image.x + image.width / 2), int(image.y + image.height / 2))
    runner.pump_frame()
    assert len(win.overlays) == 1
    return win.overlays[-1]


class TestImagePreview:
    def test_preview_click_opens_mask(self):
        image = Image(src=PNG_1X1, width=120, height=90, preview=True)
        win, runner = _mount(image)
        try:
            runner.click(60, 45)
            runner.pump_frame()
            assert len(win.overlays) >= 1
            mask = win.overlays[-1]
            assert mask.visible
            mask.hide()
        finally:
            runner.teardown()

    def test_preview_disabled_no_overlay(self):
        image = Image(src=PNG_1X1, width=120, height=90)
        win, runner = _mount(image)
        try:
            runner.click(60, 45)
            assert len(win.overlays) == 0
        finally:
            runner.teardown()

    def test_click_preview_content_does_not_stack_masks(self):
        """预览浮层内的点击沿 logical_parent 冒泡回缩略图，不得再开一层遮罩。"""
        image = Image(src=PNG_1X1, width=120, height=90, preview=True)
        win, runner = _mount(image)
        try:
            mask = _open_preview(win, runner, image)
            # 预览图片上的点击不能叠加新预览：
            # 每次叠加都会多一层 0.45 黑遮罩，表现为「越点越黑」。
            for x, y in ((300, 210), (280, 200), (320, 220)):
                runner.click(x, y)
                runner.pump_frame()
                assert win.overlays == (mask,)
                assert mask.visible is True
        finally:
            runner.teardown()

    def test_click_close_button_closes_without_reopen(self):
        """关闭按钮的 CLICK 冒泡回缩略图时不得重开预览。"""
        image = Image(src=PNG_1X1, width=120, height=90, preview=True)
        win, runner = _mount(image)
        try:
            mask = _open_preview(win, runner, image)
            close_btn = _find_control(mask, "preview-close")
            assert close_btn is not None
            runner.click(
                int(close_btn.get_absolute_position()[0] + close_btn.width / 2),
                int(close_btn.get_absolute_position()[1] + close_btn.height / 2),
            )
            runner.pump_frame()
            assert win.overlays == ()
        finally:
            runner.teardown()

    def test_click_preview_backdrop_closes_like_antd_mask(self):
        """预览透明 backdrop 等价 antd mask：点击关闭（默认 mask.closable=true）。"""
        image = Image(src=PNG_1X1, width=120, height=90, preview=True)
        win, runner = _mount(image)
        try:
            _open_preview(win, runner, image)
            # 面板内、图片外的空白区域：视觉上是遮罩，应关闭预览。
            runner.click(30, 30)
            runner.pump_frame()
            assert win.overlays == ()
        finally:
            runner.teardown()

    def test_click_preview_letterbox_closes_like_antd_mask(self):
        """contain 留白也是视觉遮罩：点黑边关闭，而不是交给预览图片消费。"""
        image = Image(src=PNG_1X1, width=120, height=90, preview=True)
        win, runner = _mount(image)
        try:
            _open_preview(win, runner, image)
            # 1x1 图片 contain 在 450x315 的预览框内，左右各有约 67px 黑边。
            runner.click(100, 200)
            runner.pump_frame()
            assert win.overlays == ()
        finally:
            runner.teardown()


class TestImageFallback:
    def test_invalid_src_uses_fallback_src(self):
        errors = []
        image = Image(src=b"not-an-image", fallback=PNG_1X1, width=80, height=60, on_error=errors.append)
        _, runner = _mount(image)
        try:
            runner.pump_frame()
            assert image._load_failed is True
            assert errors and errors[0] == b"not-an-image"
            assert image._natural_width >= 1
        finally:
            runner.teardown()

    def test_invalid_src_uses_fallback_component(self):
        fallback = Text("加载失败")
        image = Image(src=b"broken", fallback=fallback, width=120, height=80)
        _, runner = _mount(image)
        try:
            runner.pump_frame()
            assert image._load_failed is True
            assert fallback.parent is image
            ctx = runner.pump_frame()
            assert "加载失败" in ctx.texts()
        finally:
            runner.teardown()

    def test_on_error_called_once(self):
        errors = []
        image = Image(src=b"broken", on_error=lambda src: errors.append(src), width=80, height=60)
        _, runner = _mount(image)
        try:
            runner.pump_frame()
            runner.pump_frame()
            assert len(errors) == 1
        finally:
            runner.teardown()

    def test_src_change_resets_failure(self):
        image = Image(src=b"broken", width=80, height=60)
        _, runner = _mount(image)
        try:
            runner.pump_frame()
            assert image._load_failed is True
            image.src = PNG_1X1
            runner.pump_frame()
            assert image._load_failed is False
        finally:
            runner.teardown()


class TestPreviewGroup:
    def test_group_builds_thumbnails(self):
        group = PreviewGroup(sources=[PNG_1X1, PNG_1X1], width=80, height=60)
        _, runner = _mount(group)
        try:
            assert len(group._sources) == 2
            assert group.get_preferred_size()[0] > 0
            runner.pump_frame()
            assert group.width > 0
        finally:
            runner.teardown()

    def test_group_click_opens_preview(self):
        group = PreviewGroup(sources=[PNG_1X1, PNG_1X1], width=80, height=60)
        win, runner = _mount(group)
        try:
            runner.click(20, 20)
            runner.pump_frame()
            assert len(win.overlays) >= 1
        finally:
            runner.teardown()

    def test_group_next_click_does_not_stack_previews(self):
        group = PreviewGroup(sources=[PNG_1X1, PNG_1X1], width=80, height=60)
        win, runner = _mount(group)
        try:
            runner.click(20, 20)
            runner.pump_frame()
            assert len(win.overlays) == 1
            mask = win.overlays[-1]
            next_btn = _find_control(mask, "preview-next")
            assert next_btn is not None
            runner.click(
                int(next_btn.get_absolute_position()[0] + next_btn.width / 2),
                int(next_btn.get_absolute_position()[1] + next_btn.height / 2),
            )
            runner.pump_frame()
            assert win.overlays == (mask,)
            texts = [c.text for c in _walk(mask) if isinstance(c, Text)]
            assert "2 / 2" in texts
        finally:
            runner.teardown()

    def test_group_preview_switches_follow_antd_layout(self):
        """预览浮层上一张 / 下一张 / 关闭按钮（圆形操作件）按 antd 布局可见。"""
        group = PreviewGroup(sources=[PNG_1X1, PNG_1X1, PNG_1X1], width=80, height=60)
        win, runner = _mount(group)
        try:
            runner.click(20, 20)
            runner.pump_frame()
            mask = win.overlays[-1]
            panel = mask.child
            assert panel is not None
            tokens = resolve_component_tokens("PreviewGroup")
            control_size = tokens["preview_control_size"]
            margin = tokens["preview_control_margin"]

            prev_btn = _find_control(mask, "preview-prev")
            next_btn = _find_control(mask, "preview-next")
            close_btn = _find_control(mask, "preview-close")
            assert prev_btn is not None and next_btn is not None and close_btn is not None
            assert prev_btn.visible and next_btn.visible and close_btn.visible
            for btn in (prev_btn, next_btn, close_btn):
                assert (btn.width, btn.height) == (control_size, control_size)

            # 上一张 / 下一张贴左右边缘垂直居中；关闭件贴右上角
            assert prev_btn.offset_x == margin
            assert next_btn.offset_x + next_btn.width == panel.width - margin
            assert prev_btn.offset_y == (panel.height - control_size) / 2
            assert next_btn.offset_y == prev_btn.offset_y
            assert close_btn.offset_x + close_btn.width == panel.width - margin
            assert close_btn.offset_y == margin

            # 图片居中，最大高 = 面板高 × 70%
            image = next(c for c in _walk(mask) if isinstance(c, Image))
            assert image.width == panel.width
            assert image.height == panel.height * tokens["preview_image_max_height_ratio"] / 100
            assert image.offset_y == (panel.height - image.height) / 2
        finally:
            runner.teardown()

    def test_group_preview_single_source_hides_switch_controls(self):
        group = PreviewGroup(sources=[PNG_1X1], width=80, height=60)
        win, runner = _mount(group)
        try:
            runner.click(20, 20)
            runner.pump_frame()
            mask = win.overlays[-1]
            prev_btn = _find_control(mask, "preview-prev")
            next_btn = _find_control(mask, "preview-next")
            close_btn = _find_control(mask, "preview-close")
            assert prev_btn is not None and next_btn is not None and close_btn is not None
            assert prev_btn.visible is False
            assert next_btn.visible is False
            assert close_btn.visible is True
        finally:
            runner.teardown()

    def test_group_preview_disabled_switch_ignores_click_and_boundaries(self):
        """首张禁用上一张 / 末张禁用下一张：点击无响应且不循环、不关闭预览。"""
        group = PreviewGroup(sources=[PNG_1X1, PNG_1X1], width=80, height=60)
        win, runner = _mount(group)
        try:
            runner.click(20, 20)
            runner.pump_frame()
            mask = win.overlays[-1]
            prev_btn = _find_control(mask, "preview-prev")
            next_btn = _find_control(mask, "preview-next")
            assert prev_btn is not None and next_btn is not None
            assert prev_btn.disabled is True and next_btn.disabled is False

            def click_control(control):
                x, y = control.get_absolute_position()
                runner.click(int(x + control.width / 2), int(y + control.height / 2))
                runner.pump_frame()

            click_control(prev_btn)
            assert win.overlays == (mask,)
            assert "1 / 2" in [c.text for c in _walk(mask) if isinstance(c, Text)]

            click_control(next_btn)
            assert win.overlays == (mask,)
            assert "2 / 2" in [c.text for c in _walk(mask) if isinstance(c, Text)]
            assert next_btn.disabled is True and prev_btn.disabled is False

            click_control(next_btn)
            assert win.overlays == (mask,)
            assert "2 / 2" in [c.text for c in _walk(mask) if isinstance(c, Text)]

            click_control(prev_btn)
            assert "1 / 2" in [c.text for c in _walk(mask) if isinstance(c, Text)]
        finally:
            runner.teardown()

    def test_group_preview_control_visuals_use_operation_tokens(self):
        group = PreviewGroup(sources=[PNG_1X1, PNG_1X1], width=80, height=60)
        win, runner = _mount(group)
        try:
            runner.click(20, 20)
            ctx = runner.pump_frame()
            tokens = resolve_component_tokens("PreviewGroup")
            prev_btn = _find_control(win.overlays[-1], "preview-prev")
            next_btn = _find_control(win.overlays[-1], "preview-next")
            close_btn = _find_control(win.overlays[-1], "preview-close")
            assert prev_btn is not None and next_btn is not None and close_btn is not None
            # 首张的上一张为禁用态：透明底 + 25% 白图标；可用按钮为实心白图标
            assert prev_btn._icon.color == tokens["preview_operation_color_disabled"]
            assert next_btn._icon.color == tokens["preview_operation_color"]
            assert close_btn._icon.color == tokens["preview_operation_color"]
            radius = tokens["preview_control_size"] / 2.0
            circles = [
                call
                for call in ctx.calls
                if call["method"] == "draw_rectangle"
                and call["fill"] == tokens["preview_operation_bg"]
                and call["radius"] == radius
            ]
            assert len(circles) == 2  # 下一张 + 关闭；禁用的上一张透明底
        finally:
            runner.teardown()

    def test_sources_update_rebuilds(self):
        group = PreviewGroup(sources=[PNG_1X1], width=60, height=40)
        group.sources = [PNG_1X1, PNG_1X1, PNG_1X1]
        assert len(group.sources) == 3
