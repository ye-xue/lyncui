"""Segmented 分段控制器测试。"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.core.events import EventType, KeyEvent, KeyInputEvent, MouseEvent, MouseInputEvent
from lyncui.platform.headless import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Segmented, SegmentedOption, Text
from lyncui.ui._metrics import segmented_metrics
from lyncui.ui.enums import ComponentSize


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.focus_manager = MagicMock()
        self.wm = MagicMock()
        self.hwnd = None

    def __bool__(self):
        return True


def _click(seg, x, y=10):
    evt = MouseInputEvent(EventType.MOUSE_CLICK, MouseEvent(int(x), int(y)))
    evt.target = seg
    evt.current_target = seg
    seg._handle_mouse_click(evt)


def _key(seg, key_code, event_type=EventType.KEY_DOWN):
    evt = KeyInputEvent(event_type, KeyEvent(key_code))
    evt.target = seg
    evt.current_target = seg
    seg._handle_key_down(evt)


class TestSegmentedOptions:
    def test_normalize(self):
        seg = Segmented(options=["日", "周", 1])
        assert [o.value for o in seg.options] == ["日", "周", 1]
        assert [o.label for o in seg.options] == ["日", "周", 1]

    def test_dict_options(self):
        seg = Segmented(options=[{"label": "列表", "value": "list", "disabled": True}])
        assert seg.options[0].label == "列表"
        assert seg.options[0].value == "list"
        assert seg.options[0].disabled is True

    def test_dataclass_option(self):
        opt = SegmentedOption(label="卡片", value="card")
        seg = Segmented(options=[opt])
        assert seg.options[0] is opt

    def test_invalid_options(self):
        with pytest.raises(ValueError):
            Segmented(options=[{"value": "x"}])
        with pytest.raises(ValueError):
            Segmented(options=[{"label": "x", "value": "x", "bogus": 1}])
        with pytest.raises(ValueError):
            Segmented(options=[SegmentedOption(label="a", value=None)])
        with pytest.raises(ValueError):
            Segmented(options=[3.5])

    def test_duplicate_value(self):
        with pytest.raises(ValueError):
            Segmented(options=["a", "a"])

    def test_label_component(self):
        label = Text(text="标签")
        seg = Segmented(options=[SegmentedOption(label=label, value="x")])
        assert label.parent is seg


class TestSegmentedValue:
    def test_default_none(self):
        seg = Segmented(options=["a", "b"])
        assert seg.value is None

    def test_set_value(self):
        seg = Segmented(options=["a", "b"], value="a")
        assert seg.value == "a"

    def test_unknown_value(self):
        with pytest.raises(ValueError):
            Segmented(options=["a"], value="z")

    def test_runtime_unknown(self):
        seg = Segmented(options=["a"])
        with pytest.raises(ValueError):
            seg.value = "z"

    def test_options_change_resets_missing(self):
        seg = Segmented(options=["a", "b"], value="b")
        seg.options = ["a"]
        assert seg.value is None

    def test_on_change_only_user(self):
        calls = []
        seg = Segmented(options=["a", "b"], value="a", on_change=calls.append)
        seg.value = "b"  # 程序赋值不触发
        assert calls == []
        seg.layout(BoxConstraints(0, 300, 0, 300))
        _click(seg, 10)
        assert calls == ["a"]

    def test_click_selected_noop(self):
        calls = []
        seg = Segmented(options=["a", "b"], value="a", on_change=calls.append)
        seg.layout(BoxConstraints(0, 300, 0, 300))
        _click(seg, 5)
        assert calls == []

    def test_click_disabled_item(self):
        calls = []
        seg = Segmented(
            options=[
                SegmentedOption(label="a", value="a"),
                SegmentedOption(label="b", value="b", disabled=True),
            ],
            value="a",
            on_change=calls.append,
        )
        seg.layout(BoxConstraints(0, 300, 0, 300))
        rect = seg._item_rects[1]
        _click(seg, rect[0] + rect[2] / 2)
        assert calls == []
        assert seg.value == "a"

    def test_disabled_control(self):
        calls = []
        seg = Segmented(options=["a", "b"], value="a", on_change=calls.append, disabled=True)
        seg.layout(BoxConstraints(0, 300, 0, 300))
        rect = seg._item_rects[1]
        _click(seg, rect[0] + rect[2] / 2)
        assert calls == []


class TestSegmentedLayout:
    def test_natural_width(self):
        seg = Segmented(options=["日", "周", "月"], size="small")
        w, h = seg.layout(BoxConstraints(0, 500, 0, 500))
        assert w > 0
        assert h == segmented_metrics(ComponentSize.SMALL)["height"]

    def test_block_equal_width(self):
        seg = Segmented(options=["a", "b", "c"], block=True)
        w, h = seg.layout(BoxConstraints(0, 300, 0, 300))
        assert w == 300
        widths = {round(rect[2], 2) for rect in seg._item_rects}
        assert len(widths) == 1
        # 每项等宽且填满轨道
        assert abs(sum(r[2] for r in seg._item_rects) + 4 - 300) < 0.01

    def test_empty_options(self):
        seg = Segmented()
        assert seg.layout(BoxConstraints(0, 300, 0, 300)) == (0, 0)

    def test_size_heights(self):
        for size, expected in (("small", 24), ("medium", 32), ("large", 40)):
            seg = Segmented(options=["a"], size=size)
            _, h = seg.layout(BoxConstraints(0, 300, 0, 300))
            assert h == expected

    def test_thumb_matches_selection(self):
        seg = Segmented(options=["a", "b"], value="b")
        seg.layout(BoxConstraints(0, 300, 0, 300))
        thumb = seg._current_thumb()
        rect = seg._item_rects[1]
        assert thumb == pytest.approx((rect[0], rect[2]))

    def test_no_selection_hides_thumb(self):
        seg = Segmented(options=["a", "b"])
        seg.layout(BoxConstraints(0, 300, 0, 300))
        assert seg._current_thumb() is None


class TestSegmentedKeyboard:
    def test_arrow_right(self):
        calls = []
        seg = Segmented(options=["a", "b", "c"], value="a", on_change=calls.append)
        seg.layout(BoxConstraints(0, 300, 0, 300))
        _key(seg, 39)
        assert seg.value == "b"
        assert calls == ["b"]

    def test_arrow_left_wraps(self):
        seg = Segmented(options=["a", "b"], value="a")
        seg.layout(BoxConstraints(0, 300, 0, 300))
        _key(seg, 37)
        assert seg.value == "b"

    def test_skip_disabled(self):
        seg = Segmented(
            options=[
                SegmentedOption(label="a", value="a"),
                SegmentedOption(label="b", value="b", disabled=True),
                SegmentedOption(label="c", value="c"),
            ],
            value="a",
        )
        seg.layout(BoxConstraints(0, 300, 0, 300))
        _key(seg, 39)
        assert seg.value == "c"

    def test_enter_selects_first_when_none(self):
        seg = Segmented(options=["a", "b"])
        seg.layout(BoxConstraints(0, 300, 0, 300))
        _key(seg, 13)
        assert seg.value == "a"

    def test_disabled_ignores_keys(self):
        seg = Segmented(options=["a", "b"], value="a", disabled=True)
        seg.layout(BoxConstraints(0, 300, 0, 300))
        _key(seg, 39)
        assert seg.value == "a"


class TestSegmentedAnimation:
    def test_slide_registers_and_repaints(self):
        root = _MockRoot()
        seg = Segmented(options=["a", "b"], value="a")
        seg.parent = root
        seg.layout(BoxConstraints(0, 300, 0, 300))

        seg.request_repaint = MagicMock()
        seg.value = "b"
        root.animation_manager.register.assert_called_with(seg._ctrl)
        seg._ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.05))
        assert seg.request_repaint.called

        seg._ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.2))
        rect = seg._item_rects[1]
        assert seg._current_thumb() == pytest.approx((rect[0], rect[2]))

    def test_unmount_stops(self):
        root = _MockRoot()
        seg = Segmented(options=["a", "b"], value="a")
        seg.parent = root
        seg.layout(BoxConstraints(0, 300, 0, 300))
        seg.request_repaint = MagicMock()
        seg.value = "b"
        seg.on_unmount()
        assert seg._slide_x is None
        # 滑块与文字色过渡两条 controller 都必须注销（卸载后不得残留动画帧）
        unregistered = [call.args[0] for call in root.animation_manager.unregister.call_args_list]
        assert seg._ctrl in unregistered
        assert seg._text_ctrl in unregistered


class TestSegmentedTheme:
    def test_theme_change_updates_colors(self):
        seg = Segmented(options=["a", "b"], value="a")
        seg.layout(BoxConstraints(0, 300, 0, 300))
        seg._on_theme_changed("light")
        t = theme_manager.current_theme
        assert seg._items[0]["label"].color == t.text
        assert seg._items[1]["label"].color == t.text_secondary

    def test_disabled_label_color(self):
        seg = Segmented(
            options=[SegmentedOption(label="a", value="a", disabled=True)],
            value=None,
        )
        t = theme_manager.current_theme
        assert seg._items[0]["label"].color == t.text_disabled


class TestSegmentedAntdRadius:
    def test_radius_follows_antd_size_scale(self):
        """antd 6.7.2：轨道 sm/md/lg = borderRadiusSM/BorderRadiusLG，选项低一档。"""
        t = theme_manager.current_theme
        cases = (
            (ComponentSize.SMALL, t.border_radius_sm, t.border_radius_xs),
            (ComponentSize.MEDIUM, t.border_radius, t.border_radius_sm),
            (ComponentSize.LARGE, t.border_radius_lg, t.border_radius),
        )
        for size, track_expected, item_expected in cases:
            seg = Segmented(options=["a", "b"], value="a", size=size)
            seg.layout(BoxConstraints(0, 300, 0, 40))
            ctx = HeadlessGraphicsContext()
            seg.render(ctx)
            rects = [call for call in ctx.calls if call["method"] == "draw_rectangle"]
            assert rects[0]["radius"] == track_expected
            thumb_rects = [call for call in rects if call.get("fill") == t.bg_elevated]
            assert thumb_rects and thumb_rects[-1]["radius"] == item_expected


class TestSegmentedAntdSurfaces:
    """antd 6.7.2 Segmented：trackBg=colorBgLayout，itemSelectedBg=colorBgElevated。"""

    def _fills(self, seg):
        seg.layout(BoxConstraints(0, 300, 0, 40))
        ctx = HeadlessGraphicsContext()
        seg.render(ctx)
        return [call["fill"] for call in ctx.calls if call["method"] == "draw_rectangle"]

    def test_track_uses_bg_layout(self):
        t = theme_manager.current_theme
        fills = self._fills(Segmented(options=["a", "b"], value="a"))
        assert fills[0] == t.bg_layout

    def test_selected_thumb_uses_bg_elevated(self):
        t = theme_manager.current_theme
        fills = self._fills(Segmented(options=["a", "b"], value="a"))
        assert t.bg_elevated in fills

    def test_hover_bg_uses_fill_secondary(self):
        t = theme_manager.current_theme
        seg = Segmented(options=["a", "b"], value="a")
        seg.layout(BoxConstraints(0, 300, 0, 40))
        seg._hover_index = 1
        ctx = HeadlessGraphicsContext()
        seg.render(ctx)
        fills = [call["fill"] for call in ctx.calls if call["method"] == "draw_rectangle"]
        assert t.fill_secondary in fills


class TestSegmentedLabelColorTransition:
    """antd：未选中项 hover 文字色过渡（`transition: color .2s`）。"""

    def test_hover_changes_target_color(self):
        t = theme_manager.current_theme
        seg = Segmented(options=["a", "b"], value="a")
        seg.parent = _MockRoot()
        seg.layout(BoxConstraints(0, 300, 0, 40))
        assert seg._items[1]["text_target"] == t.text_secondary

        seg._hover_index = 1
        seg._apply_colors()
        # antd itemHoverColor = colorText
        assert seg._items[1]["text_target"] == t.text

    def test_motion_off_snaps(self, monkeypatch):
        t = theme_manager.current_theme
        monkeypatch.setattr("lyncui.ui.form.segmented.motion_duration", lambda spec: 0.0)
        seg = Segmented(options=["a", "b"], value="a")
        seg.parent = _MockRoot()
        seg.layout(BoxConstraints(0, 300, 0, 40))
        seg._hover_index = 1
        seg._apply_colors()
        # 动效关闭：直接落位，不留插值中间态
        assert seg._items[1]["label"].color == t.text
        assert seg._items[1]["text_current"] == t.text

    def test_animation_frames_never_request_layout(self, monkeypatch):
        seg = Segmented(options=["a", "b"], value="a")
        seg.parent = _MockRoot()
        seg.layout(BoxConstraints(0, 300, 0, 40))
        seg.request_repaint = MagicMock()
        seg.request_layout = MagicMock()
        seg._hover_index = 1
        seg._apply_colors()
        assert seg._text_ctrl.is_animation_active()
        seg._text_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.05))
        assert seg.request_repaint.called
        assert not seg.request_layout.called
