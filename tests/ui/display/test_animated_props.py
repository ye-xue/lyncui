"""测试 AnimatedProps 属性驱动隐式动画组件"""

from unittest.mock import MagicMock

import pytest

from lyncui.core import Color
from lyncui.core.animation import (
    Animation,
    AnimationController,
    AnimationFrame,
    ColorTween,
    CurvedAnimation,
    Curves,
    EaseInCurve,
    Tween,
)
from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.display.animated_props import AnimatedProps


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.focus_manager = MagicMock()
        self.wm = MagicMock()
        self.hwnd = 12345

    def __bool__(self):
        return True


class _MockChild(Component):
    """带可动画 property 的 mock 子组件"""

    def __init__(self, opacity=1.0, color="#409EFF", padding=(0, 0, 0, 0), text="hello", pref_w=50, pref_h=50):
        super().__init__()
        self._opacity = opacity
        self._color = color
        self._padding = padding
        self._text = text
        self._pref_w = pref_w
        self._pref_h = pref_h
        self.assigned = {}

    @property
    def opacity(self):
        return self._opacity

    @opacity.setter
    def opacity(self, value):
        self._opacity = value
        self.assigned["opacity"] = value

    @property
    def color(self):
        return self._color

    @color.setter
    def color(self, value):
        self._color = value
        self.assigned["color"] = value

    @property
    def padding(self):
        return self._padding

    @padding.setter
    def padding(self, value):
        self._padding = value
        self.assigned["padding"] = value

    @property
    def text(self):
        return self._text

    @text.setter
    def text(self, value):
        self._text = value
        self.assigned["text"] = value

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints: BoxConstraints):
        size = constraints.constrain(self._pref_w, self._pref_h)
        self.width, self.height = size
        return size


def _ease_out(t: float) -> float:
    return 1 - (1 - t) * (1 - t)


class TestConstruction:
    def test_initial_targets_snapshot_to_child(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, child=child)
        assert child.opacity == 0.2
        assert anim._targets == {"opacity": 0.2}
        assert anim._anim_map == {}
        assert anim._controller.is_running is False

    def test_multiple_initial_targets(self):
        child = _MockChild(opacity=1.0, padding=(0, 0, 0, 0))
        anim = AnimatedProps(opacity=0.2, padding=(4, 4, 4, 4), child=child)
        assert child.opacity == 0.2
        assert child.padding == (4, 4, 4, 4)
        assert anim._targets == {"opacity": 0.2, "padding": (4, 4, 4, 4)}

    def test_initial_controller_state(self):
        anim = AnimatedProps(opacity=0.5, child=_MockChild())
        assert anim._duration == 0.3
        assert isinstance(anim._controller, AnimationController)
        assert isinstance(anim._curved, CurvedAnimation)
        assert anim._controller.is_animation_active() is False
        assert anim._controller.value == pytest.approx(1.0)

    def test_child_hooked(self):
        child = _MockChild()
        anim = AnimatedProps(opacity=0.5, child=child)
        assert anim._child is child
        assert child.parent is anim
        assert child in anim._children

    def test_no_child_no_targets_ok(self):
        anim = AnimatedProps()
        assert anim._child is None
        assert anim.get_preferred_size() == (0, 0)

    def test_targets_without_child_raises(self):
        with pytest.raises(ValueError):
            AnimatedProps(opacity=0.5)

    def test_missing_property_raises(self):
        with pytest.raises(ValueError):
            AnimatedProps(unknown_attr=1.0, child=_MockChild())

    def test_bool_target_raises(self):
        with pytest.raises(ValueError):
            AnimatedProps(enabled=True, child=_MockChild())

    def test_non_color_string_raises(self):
        with pytest.raises(ValueError):
            AnimatedProps(text="world", child=_MockChild())

    def test_key_and_id_passthrough(self):
        anim = AnimatedProps(opacity=0.5, child=_MockChild(), id="anim1")
        assert anim.id == "anim1"

    def test_duration_property(self):
        anim = AnimatedProps(opacity=0.5, child=_MockChild())
        anim.duration = 1.5
        assert anim._duration == 1.5
        assert anim._controller.duration == 1.5

    def test_targets_view(self):
        anim = AnimatedProps(opacity=0.5, child=_MockChild())
        assert anim.targets == {"opacity": 0.5}

    def test_custom_curve(self):
        anim = AnimatedProps(opacity=0.5, curve=EaseInCurve(), child=_MockChild())
        assert isinstance(anim._curve, EaseInCurve)


class TestUpdate:
    def test_update_creates_tween_from_current(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=1.0, duration=0.3, child=child)
        anim.update(opacity=0.5)
        anim_obj = anim._anim_map["opacity"]
        assert isinstance(anim_obj, Animation)
        assert anim_obj._tween.begin == pytest.approx(1.0)
        assert anim_obj._tween.end == pytest.approx(0.5)
        assert anim._controller.is_running is True

    def test_update_from_intermediate(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=1.0, duration=0.5, curve=Curves.linear, child=child)
        anim.update(opacity=0.0)
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.25))
        current = anim._anim_map["opacity"].value
        assert current == pytest.approx(0.5)
        anim.update(opacity=0.2)
        assert anim._anim_map["opacity"]._tween.begin == pytest.approx(0.5)
        assert anim._anim_map["opacity"]._tween.end == pytest.approx(0.2)

    def test_equal_target_is_noop(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=1.0, child=child)
        anim.update(opacity=1.0)
        assert anim._anim_map == {}
        assert anim._controller.is_running is False

    def test_equal_target_while_animating_is_noop(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=1.0, duration=0.3, child=child)
        anim.update(opacity=0.0)
        original = anim._anim_map["opacity"]
        anim.update(opacity=0.0)
        assert anim._anim_map["opacity"] is original

    def test_update_multiple_properties(self):
        child = _MockChild(opacity=1.0, padding=(0, 0, 0, 0))
        anim = AnimatedProps(opacity=1.0, padding=(0, 0, 0, 0), duration=0.3, child=child)
        anim.update(opacity=0.0, padding=(10, 10, 10, 10))
        assert set(anim._anim_map) == {"opacity", "padding"}

    def test_update_without_child_raises(self):
        anim = AnimatedProps()
        with pytest.raises(ValueError):
            anim.update(opacity=0.5)

    def test_update_missing_property_raises(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=1.0, child=child)
        with pytest.raises(ValueError):
            anim.update(unknown_attr=1.0)

    def test_update_bool_raises(self):
        child = _MockChild()
        anim = AnimatedProps(opacity=1.0, child=child)
        with pytest.raises(ValueError):
            anim.update(enabled=False)

    def test_new_property_via_update_uses_child_current_value(self):
        child = _MockChild(opacity=1.0, padding=(0, 0, 0, 0))
        anim = AnimatedProps(opacity=1.0, duration=0.3, child=child)
        anim.update(padding=(4, 4, 4, 4))
        anim_obj = anim._anim_map["padding"]
        assert anim_obj._tween.begin == (0, 0, 0, 0)
        assert anim_obj._tween.end == (4, 4, 4, 4)


class TestFrameDriven:
    def test_frame_updates_child_property_linear(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=1.0, duration=0.5, curve=Curves.linear, child=child)
        anim.update(opacity=0.0)
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.25))
        assert child.opacity == pytest.approx(0.5)

    def test_frame_updates_child_property_ease_out(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=1.0, duration=0.5, child=child)
        anim.update(opacity=0.0)
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.25))
        # 默认曲线已由构造期 EaseOutCurve 快照迁移到 motion token
        # （motion_curve("default") = 当前主题 easing_default）。
        from lyncui.ui.motion import motion_curve

        expected = Tween(1.0, 0.0).lerp(motion_curve("default").transform(0.5))
        assert child.opacity == pytest.approx(expected)

    def test_completion_snaps_to_end(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=1.0, duration=0.5, curve=Curves.linear, child=child)
        anim.update(opacity=0.0)
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.5))
        assert child.opacity == pytest.approx(0.0)
        assert anim._controller.is_completed is True

    def test_color_tween_interpolates(self):
        child = _MockChild(color="#409EFF")
        anim = AnimatedProps(color="#409EFF", duration=0.5, curve=Curves.linear, child=child)
        anim.update(color=Color(255, 0, 0))
        anim_obj = anim._anim_map["color"]
        assert isinstance(anim_obj._tween, ColorTween)
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.25))
        value = anim_obj.value
        assert isinstance(value, Color)
        assert value.r == pytest.approx(int(64 + (255 - 64) * 0.5))
        assert value.g == pytest.approx(int(158 * 0.5))

    def test_tuple_tween_interpolates_per_component(self):
        child = _MockChild(padding=(0, 0, 0, 0))
        anim = AnimatedProps(padding=(0, 0, 0, 0), duration=0.5, curve=Curves.linear, child=child)
        anim.update(padding=(10, 20, 30, 40))
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.25))
        assert child.padding == pytest.approx((5.0, 10.0, 15.0, 20.0))

    def test_multiple_properties_animate_simultaneously(self):
        child = _MockChild(opacity=1.0, padding=(0, 0, 0, 0))
        anim = AnimatedProps(
            opacity=1.0, padding=(0, 0, 0, 0), duration=0.5, curve=Curves.linear, child=child
        )
        anim.update(opacity=0.0, padding=(10, 10, 10, 10))
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.25))
        assert child.opacity == pytest.approx(0.5)
        assert child.padding == pytest.approx((5.0, 5.0, 5.0, 5.0))


class TestAlignment:
    def test_alignment_tween_interpolates(self):
        from lyncui.ui.layouts.align import Align, Alignment

        child = Align(alignment=Alignment(0.0, 0.0))
        anim = AnimatedProps(
            alignment=Alignment(0.0, 0.0), duration=0.5, curve=Curves.linear, child=child
        )
        anim.update(alignment=Alignment(1.0, 1.0))
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.25))
        assert child.alignment == Alignment(0.5, 0.5)

    def test_alignment_targets_compare(self):
        from lyncui.ui.layouts.align import Align, Alignment

        child = Align(alignment=Alignment(0.0, 0.0))
        anim = AnimatedProps(
            alignment=Alignment(0.0, 0.0), duration=0.3, child=child
        )
        anim.update(alignment=Alignment(0.0, 0.0))
        assert anim._anim_map == {}


class TestLifecycle:
    def test_mount_registers_with_animation_manager(self):
        root = _MockRoot()
        anim = AnimatedProps(opacity=0.5, child=_MockChild())
        anim.parent = root
        anim.mount()
        assert root.animation_manager.register.called

    def test_unmount_unregisters_from_animation_manager(self):
        root = _MockRoot()
        anim = AnimatedProps(opacity=0.5, child=_MockChild())
        anim.parent = root
        anim.mount()
        anim.unmount()
        assert root.animation_manager.unregister.called

    def test_mount_without_window_does_not_crash(self):
        anim = AnimatedProps(opacity=0.5, child=_MockChild())
        anim.mount()

    def test_unmount_without_window_does_not_crash(self):
        anim = AnimatedProps(opacity=0.5, child=_MockChild())
        anim.unmount()

    def test_update_registers_controller(self):
        root = _MockRoot()
        anim = AnimatedProps(opacity=1.0, child=_MockChild())
        anim.parent = root
        anim.mount()
        anim.update(opacity=0.5)
        assert anim._controller.is_running is True

    def test_render_paints_child(self):
        child = _MockChild()
        anim = AnimatedProps(opacity=0.5, child=child)
        child.paint = MagicMock()
        ctx = MagicMock()
        anim.render(ctx)
        child.paint.assert_called_once_with(ctx)


class TestLayout:
    def test_get_preferred_size_from_child(self):
        child = _MockChild(pref_w=100, pref_h=60)
        anim = AnimatedProps(opacity=0.5, child=child)
        assert anim.get_preferred_size() == (100, 60)

    def test_get_preferred_size_no_child(self):
        anim = AnimatedProps()
        assert anim.get_preferred_size() == (0, 0)

    def test_layout_delegates_to_child(self):
        child = _MockChild(pref_w=100, pref_h=60)
        anim = AnimatedProps(opacity=0.5, child=child)
        constraints = BoxConstraints(min_width=0, max_width=150, min_height=0, max_height=150)
        anim.layout(constraints)
        assert child.width == 100
        assert child.height == 60

    def test_layout_constrains_child(self):
        child = _MockChild(pref_w=200, pref_h=200)
        anim = AnimatedProps(opacity=0.5, child=child)
        constraints = BoxConstraints(min_width=0, max_width=150, min_height=0, max_height=150)
        anim.layout(constraints)
        assert child.width == 150
        assert child.height == 150

    def test_layout_passes_constraints_through_to_fill_child(self):
        from lyncui.ui.layouts.align import Align, Alignment

        box = _MockChild(pref_w=20, pref_h=10)
        align = Align(alignment=Alignment.TOP_LEFT, child=box)
        anim = AnimatedProps(alignment=Alignment.TOP_LEFT, child=align)
        w, h = anim.layout(BoxConstraints.loose(120, 50))
        assert (w, h) == (120, 50)
        assert (align.width, align.height) == (120, 50)
        assert (box.offset_x, box.offset_y) == (0, 0)

        align.alignment = Alignment.BOTTOM_RIGHT
        anim.layout(BoxConstraints.loose(120, 50))
        assert (box.offset_x, box.offset_y) == (100, 40)


class TestAnimateOnMount:
    def test_no_snapshot_and_records_begin(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, animate_on_mount=True, child=child)
        assert child.opacity == 1.0  # 保持初值，不快照
        assert anim._targets == {"opacity": 0.2}
        assert anim._mount_begins == {"opacity": 1.0}
        assert anim._anim_map == {}
        assert anim._controller.is_animation_active() is False

    def test_mount_plays_from_begin_to_target(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, duration=0.5, curve=Curves.linear, animate_on_mount=True, child=child)
        anim.mount()
        anim_obj = anim._anim_map["opacity"]
        assert anim_obj._tween.begin == pytest.approx(1.0)
        assert anim_obj._tween.end == pytest.approx(0.2)
        assert anim._controller.is_animation_active() is True

    def test_mount_frame_updates_child(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, duration=0.5, curve=Curves.linear, animate_on_mount=True, child=child)
        anim.mount()
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.25))
        assert child.opacity == pytest.approx(0.6)

    def test_mount_skips_equal_begin_end(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=1.0, animate_on_mount=True, child=child)
        anim.mount()
        assert anim._anim_map == {}
        assert anim._controller.is_animation_active() is False

    def test_default_still_snapshots(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, child=child)
        assert child.opacity == 0.2
        anim.mount()
        assert anim._anim_map == {}

    def test_multiple_properties_mount_animation(self):
        child = _MockChild(opacity=1.0, padding=(0, 0, 0, 0))
        anim = AnimatedProps(
            opacity=0.2, padding=(4, 4, 4, 4), animate_on_mount=True, child=child
        )
        anim.mount()
        assert set(anim._anim_map) == {"opacity", "padding"}

    def test_update_before_mount_wins(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, animate_on_mount=True, child=child)
        anim.update(opacity=0.5)
        anim.mount()
        anim_obj = anim._anim_map["opacity"]
        assert anim_obj._tween.end == pytest.approx(0.5)
        assert anim_obj._tween.begin == pytest.approx(1.0)


class TestRepeat:
    def test_repeat_implies_mount(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, repeat=0, auto_reverse=True, child=child)
        assert child.opacity == 1.0  # 不快照（隐含挂载动画）
        assert anim._animate_on_mount is True
        assert anim._mount_begins == {"opacity": 1.0}
        anim.mount()
        assert anim._controller.is_animation_active() is True

    def test_repeat_auto_reverse_oscillates(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(
            opacity=0.2, duration=0.5, curve=Curves.linear, repeat=0, auto_reverse=True, child=child
        )
        anim.mount()
        # 第一遍：1.0 → 0.2
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.5))
        assert child.opacity == pytest.approx(0.2)
        assert anim._controller.is_animation_active() is True  # 仍在循环
        # 往返第二遍：0.2 → 1.0
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.5))
        assert child.opacity == pytest.approx(1.0)
        assert anim._controller.is_animation_active() is True

    def test_repeat_finite_stops(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(
            opacity=0.2, duration=0.5, curve=Curves.linear, repeat=1, auto_reverse=False, child=child
        )
        anim.mount()
        # 第 1 遍
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.5))
        assert anim._controller.is_animation_active() is True
        # 重复 1 遍（共 2 遍）后停止
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.5))
        assert anim._controller.is_animation_active() is False
        assert anim._controller.is_completed is True

    def test_update_keeps_repeat_by_default(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, duration=0.5, repeat=0, auto_reverse=True, child=child)
        anim.mount()
        anim.update(opacity=0.8)
        assert anim._controller._repeat_enabled is True
        # 更新后仍循环：播完一遍继续 active
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.5))
        assert anim._controller.is_animation_active() is True

    def test_keep_repeat_on_update_false_clears_loop(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(
            opacity=0.2, duration=0.5, repeat=0, auto_reverse=True,
            keep_repeat_on_update=False, child=child,
        )
        anim.mount()
        anim.update(opacity=0.8)
        assert anim._controller._repeat_enabled is False
        anim._controller.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.5))
        assert anim._controller.is_animation_active() is False

    def test_stop_stops_animation(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, duration=0.5, repeat=0, auto_reverse=True, child=child)
        anim.mount()
        anim.stop()
        assert anim._controller.is_animation_active() is False
        assert anim.is_animating is False

    def test_is_animating_property(self):
        child = _MockChild(opacity=1.0)
        anim = AnimatedProps(opacity=0.2, child=child)
        assert anim.is_animating is False
        anim.update(opacity=0.5)
        assert anim.is_animating is True
