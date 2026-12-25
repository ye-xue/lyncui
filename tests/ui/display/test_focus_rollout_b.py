"""P1-A 展示组件焦点 / 键盘 / 命中外扩回归（Upload / Carousel / Collapse）。

覆盖审计：
- F-DB-03：Upload 删除件视觉 16×16、命中 <24，且无焦点 / 键盘删除；
- F-DB-04：Carousel 圆点视觉 10×10、命中 <24，且无焦点 / 键盘切换；
- F-DB-01：Collapse 表头无焦点 / 键盘展开；
- F-DB-06：Upload disabled 未接（删除件 / 拖放区的鼠标守卫）。

验证口径（与 tests/ui/navigation/test_focus_rollout_nav.py 一致）：
- 挂载注册 / 卸载注销 FocusManager；
- focus-visible 统一焦点环（外侧 2px 描边），未聚焦零绘制；
- Enter / Space 触发删除 / 切换 / 展开，禁用不响应；
- 视觉外 2–6px 点击仍命中（24 命中区），布局尺寸不变。
"""

from lyncui.core.events import EventType
from lyncui.platform.headless import HeadlessRunner
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Carousel, Collapse, Text, Upload, UploadFile, Window
from lyncui.ui._focus_ring import FOCUS_RING_SPREAD
from lyncui.ui._hit_area import HIT_MIN_SIZE
from lyncui.ui.display.collapse import CollapseItem
from tests.ui._focus_ring_helpers import ring_calls

_KEY_CODES = {
    "ArrowLeft": 37,
    "ArrowUp": 38,
    "ArrowRight": 39,
    "ArrowDown": 40,
    "Enter": 13,
    "Space": 32,
}


# ==================== 公共辅助 ====================


def _mount(*children, width=640, height=420):
    window = Window(title="T", width=width, height=height, children=list(children))
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return window, runner


def _ring_calls(ctx):
    """取出焦点环外环绘制调用（统一 helper：alpha == FOCUS_RING_ALPHA 的描边）。"""
    return ring_calls(ctx.calls)


def _press(runner, name: str):
    runner.press_key(_KEY_CODES[name])


def _mouse_local(runner, event_type, component, x: float, y: float):
    abs_x, abs_y = component.get_absolute_position()
    runner.dispatch_mouse(event_type, int(abs_x + x), int(abs_y + y))


def _upload_with_files(*names):
    return Upload(file_list=[UploadFile(name=name, path=f"C:/tmp/{name}") for name in names])


def _remove_visual_rect(upload, index=0):
    return upload._remove_rects[index]


def _remove_center(upload, index=0):
    x, y, w, h = _remove_visual_rect(upload, index)
    return x + w / 2, y + h / 2


# ==================== Upload：焦点 / 键盘 / 命中 ====================


class TestUploadFocus:
    def test_registers_only_with_removable_rows(self):
        upload = _upload_with_files("a.txt")
        window, runner = _mount(upload)
        try:
            assert upload in window.focus_manager._focusable_components
            assert upload in window.focus_manager.focus_order()
        finally:
            runner.teardown()
        assert upload not in window.focus_manager._focusable_components

        empty = Upload()
        window, runner = _mount(empty)
        try:
            assert empty not in window.focus_manager._focusable_components
        finally:
            runner.teardown()

    def test_runtime_file_add_remove_syncs_registration(self):
        upload = Upload()
        window, runner = _mount(upload)
        try:
            assert upload not in window.focus_manager._focusable_components
            upload.add_files(["C:/tmp/a.txt"])
            runner.pump_frame()
            assert upload in window.focus_manager._focusable_components
            upload.file_list = []
            runner.pump_frame()
            assert upload not in window.focus_manager._focusable_components
        finally:
            runner.teardown()

    def test_focus_ring_only_when_focused(self):
        upload = _upload_with_files("a.txt")
        window, runner = _mount(upload)
        try:
            assert _ring_calls(runner.pump_frame()) == []
            window.focus_manager.request_focus(upload)
            rings = _ring_calls(runner.pump_frame())
            assert len(rings) == 1
            window.focus_manager.clear_focus()
            assert _ring_calls(runner.pump_frame()) == []
        finally:
            runner.teardown()

    def test_keyboard_delete_moves_focus(self):
        upload = _upload_with_files("a.txt", "b.txt")
        window, runner = _mount(upload)
        try:
            window.focus_manager.request_focus(upload)
            assert upload._focus_remove_index == 0
            _press(runner, "ArrowRight")
            assert upload._focus_remove_index == 1
            _press(runner, "Enter")
            assert [entry.name for entry in upload.file_list] == ["a.txt"]
            _press(runner, "Space")
            assert upload.file_list == []
        finally:
            runner.teardown()

    def test_disabled_upload_does_not_delete(self):
        upload = _upload_with_files("a.txt")
        upload.disabled = True
        window, runner = _mount(upload)
        try:
            window.focus_manager.request_focus(upload)
            _press(runner, "Enter")
            assert len(upload.file_list) == 1
        finally:
            runner.teardown()

    def test_paint_bounds_expands_for_focus_ring(self):
        upload = _upload_with_files("a.txt")
        _window, runner = _mount(upload)
        try:
            x, y, w, h = upload.paint_bounds()
            assert (x, y) == (-FOCUS_RING_SPREAD, -FOCUS_RING_SPREAD)
            assert (w, h) == (upload.width + FOCUS_RING_SPREAD * 2, upload.height + FOCUS_RING_SPREAD * 2)
        finally:
            runner.teardown()


class TestUploadHitArea:
    def test_remove_hit_rect_expanded_to_at_least_24(self):
        upload = _upload_with_files("a.txt")
        _window, runner = _mount(upload)
        try:
            visual = _remove_visual_rect(upload)
            hit = upload._remove_hit_rects[0]
            assert visual[2] < HIT_MIN_SIZE and visual[3] < HIT_MIN_SIZE
            assert hit[2] >= HIT_MIN_SIZE and hit[3] >= HIT_MIN_SIZE
            # 中心不变（以中心为基准外扩）
            assert hit[0] + hit[2] / 2 == visual[0] + visual[2] / 2
            assert hit[1] + hit[3] / 2 == visual[1] + visual[3] / 2
        finally:
            runner.teardown()

    def test_click_outside_visual_remove_still_deletes(self):
        upload = _upload_with_files("a.txt")
        _window, runner = _mount(upload)
        try:
            x, y, w, h = _remove_visual_rect(upload)
            # 视觉矩形左外 3px（仍在 ≥24 命中区）
            _mouse_local(runner, EventType.MOUSE_DOWN, upload, x - 3, y + h / 2)
            _mouse_local(runner, EventType.MOUSE_UP, upload, x - 3, y + h / 2)
            assert upload.file_list == []
        finally:
            runner.teardown()

    def test_far_outside_does_not_delete(self):
        upload = _upload_with_files("a.txt")
        _window, runner = _mount(upload)
        try:
            x, y, w, h = _remove_visual_rect(upload)
            _mouse_local(runner, EventType.MOUSE_DOWN, upload, x - 20, y + h / 2)
            _mouse_local(runner, EventType.MOUSE_UP, upload, x - 20, y + h / 2)
            assert len(upload.file_list) == 1
        finally:
            runner.teardown()

    def test_layout_size_unchanged_by_hit_expansion(self):
        upload = _upload_with_files("a.txt")
        _window, runner = _mount(upload)
        try:
            before = (upload.width, upload.height)
            runner.pump_frame()
            assert (upload.width, upload.height) == before
        finally:
            runner.teardown()

    def test_hover_and_pressed_states_follow_theme_tokens(self):
        upload = _upload_with_files("a.txt")
        _window, runner = _mount(upload)
        try:
            cx, cy = _remove_center(upload)
            _mouse_local(runner, EventType.MOUSE_MOVE, upload, cx, cy)
            assert upload._remove_hovered == 0
            hover_ctx = runner.pump_frame()
            assert theme_manager.current_theme.fill_tertiary in [
                call["fill"] for call in hover_ctx.calls if call["method"] == "draw_rectangle"
            ]

            _mouse_local(runner, EventType.MOUSE_DOWN, upload, cx, cy)
            assert upload._remove_pressed == 0
            # 按下只记录反馈，释放时才删除（对齐按钮点击语义）
            assert len(upload.file_list) == 1
            pressed_ctx = runner.pump_frame()
            assert theme_manager.current_theme.fill_secondary in [
                call["fill"] for call in pressed_ctx.calls if call["method"] == "draw_rectangle"
            ]

            _mouse_local(runner, EventType.MOUSE_UP, upload, cx, cy)
            assert upload.file_list == []
        finally:
            runner.teardown()


# ==================== Carousel：焦点 / 键盘 / 命中 ====================


def _carousel(n=3):
    return Carousel(children=[Text(text=f"item{i}") for i in range(n)], dots=True)


class TestCarouselFocus:
    def test_registers_and_unregisters(self):
        carousel = _carousel()
        window, runner = _mount(carousel)
        try:
            assert carousel in window.focus_manager._focusable_components
        finally:
            runner.teardown()
        assert carousel not in window.focus_manager._focusable_components

    def test_focus_ring_only_when_focused(self):
        carousel = _carousel()
        window, runner = _mount(carousel)
        try:
            assert _ring_calls(runner.pump_frame()) == []
            window.focus_manager.request_focus(carousel)
            assert len(_ring_calls(runner.pump_frame())) == 1
            window.focus_manager.clear_focus()
            assert _ring_calls(runner.pump_frame()) == []
        finally:
            runner.teardown()

    def test_arrows_and_enter_switch_slides(self):
        carousel = _carousel()
        window, runner = _mount(carousel)
        try:
            window.focus_manager.request_focus(carousel)
            _press(runner, "ArrowRight")
            assert carousel._focus_dot_index == 1
            _press(runner, "Enter")
            assert carousel._current_index == 1
            _press(runner, "ArrowLeft")
            _press(runner, "Space")
            assert carousel._current_index == 0
        finally:
            runner.teardown()

    def test_disabled_carousel_does_not_respond(self):
        carousel = _carousel()
        carousel.disabled = True
        window, runner = _mount(carousel)
        try:
            window.focus_manager.request_focus(carousel)
            _press(runner, "ArrowRight")
            _press(runner, "Enter")
            assert carousel._current_index == 0
        finally:
            runner.teardown()


class TestCarouselDotHitArea:
    def test_dot_hit_expanded_to_24(self):
        carousel = _carousel()
        _window, runner = _mount(carousel)
        try:
            dot_index, rect = carousel._dot_visual_rects()[1]
            assert dot_index == 1
            assert rect.width < HIT_MIN_SIZE
            assert carousel._dot_index_at(rect.x + rect.width / 2, rect.y + rect.height / 2) == 1
        finally:
            runner.teardown()

    def test_press_outside_visual_dot_switches_slide(self):
        carousel = _carousel()
        _window, runner = _mount(carousel)
        try:
            _index, rect = carousel._dot_visual_rects()[2]
            cx = rect.x + rect.width / 2
            cy = rect.y + rect.height / 2
            # 视觉点视觉尺寸 10，向左外 3px 仍在 ≥24 命中区
            _mouse_local(runner, EventType.MOUSE_DOWN, carousel, cx - 3, cy)
            assert carousel._current_index == 2
        finally:
            runner.teardown()


# ==================== Collapse：焦点 / 键盘 ====================


def _collapse():
    return Collapse(
        items=[
            CollapseItem(key="a", label="A", children=Text(text="panel-a")),
            CollapseItem(key="b", label="B", children=Text(text="panel-b")),
        ]
    )


class TestCollapseFocus:
    def test_registers_and_unregisters(self):
        collapse = _collapse()
        window, runner = _mount(collapse)
        try:
            assert collapse in window.focus_manager._focusable_components
        finally:
            runner.teardown()
        assert collapse not in window.focus_manager._focusable_components

    def test_focus_ring_only_when_focused(self):
        collapse = _collapse()
        window, runner = _mount(collapse)
        try:
            assert _ring_calls(runner.pump_frame()) == []
            window.focus_manager.request_focus(collapse)
            assert len(_ring_calls(runner.pump_frame())) == 1
            window.focus_manager.clear_focus()
            assert _ring_calls(runner.pump_frame()) == []
        finally:
            runner.teardown()

    def test_enter_and_space_toggle_focused_header(self):
        collapse = _collapse()
        window, runner = _mount(collapse)
        try:
            window.focus_manager.request_focus(collapse)
            _press(runner, "Enter")
            assert collapse._active_keys == ["a"]
            _press(runner, "ArrowDown")
            _press(runner, "Space")
            assert collapse._active_keys == ["a", "b"]
        finally:
            runner.teardown()

    def test_disabled_collapse_does_not_respond(self):
        collapse = _collapse()
        collapse.disabled = True
        window, runner = _mount(collapse)
        try:
            window.focus_manager.request_focus(collapse)
            _press(runner, "Enter")
            assert collapse._active_keys == []
        finally:
            runner.teardown()

    def test_paint_bounds_expands_for_focus_ring(self):
        collapse = _collapse()
        _window, runner = _mount(collapse)
        try:
            collapse.layout(BoxConstraints.tight(300, 200))
            x, y, w, h = collapse.paint_bounds()
            assert (x, y) == (-FOCUS_RING_SPREAD, -FOCUS_RING_SPREAD)
        finally:
            runner.teardown()
