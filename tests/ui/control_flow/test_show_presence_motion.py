"""Show 可选 appear / leave 过渡（审计批次 3，通用 Presence 接入控制流）。

审计 §3.6：控制流 ``Show`` 条件变假时瞬时卸载，没有「退出中」状态。批次 3 为
``Show`` 增加 ``transition``（默认 False = 保持既有立即卸载语义）：

- 开启后条件变假：子组件在离场过渡期间继续挂载 / 参与布局 / 绘制（不可交互），
  ``Presence`` 收尾回调里才真正卸载并释放 child owner；
- 条件恢复为真：从当前进度中断续播淡入，复用同一子组件实例；
- 动画帧只 ``request_repaint`` + 绘制期 opacity，绝不 ``request_layout``；
- 动效关闭 / 无窗口：同步落终值并立即卸载（``Presence`` 降级路径）；
- 与 ``keep_alive`` / ``fallback`` 互斥（构造期与运行期都校验）。
"""

import pytest

from lyncui import Component, create_signal
from lyncui.ui import BoxConstraints, Show, Text, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier

FRAME = 1.0 / 60.0


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


class _Probe(Component):
    """记录卸载次数的探针组件。"""

    def __init__(self, width: float = 60.0, height: float = 40.0):
        super().__init__()
        self.width = width
        self.height = height
        self.unmount_count = 0

    def layout(self, constraints):
        return constraints.constrain(self.width, self.height)

    def unmount(self):
        self.unmount_count += 1
        super().unmount()


def _advance(win, frames: int = 1) -> None:
    for _ in range(frames):
        win.animation_manager._process_frame(FRAME)


def _settle(win, frames: int = 80) -> None:
    for _ in range(frames):
        if not win.animation_manager.has_active_animations():
            return
        _advance(win, 1)
    raise AssertionError("过渡动画未在预期帧数内收尾")


def _mount_show(headless_runner, *, when=True, transition=True, builder=None, keyed=False):
    flag, set_flag = create_signal(when)
    probe = _Probe()
    show = Show(
        when=flag,
        transition=transition,
        keyed=keyed,
        builder=builder if builder is not None else (lambda: probe),
    )
    window = Window(title="T", width=400, height=300, child=show)
    runner = headless_runner(window)
    runner.pump_frame()
    _settle(window)
    runner.pump_frame()
    return show, probe, flag, set_flag, window, runner


class TestShowTransitionOffByDefault:
    def test_default_still_unmounts_immediately(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(
            headless_runner, transition=False
        )
        assert show.transition is False
        assert show.children == [probe]

        set_flag(False)

        assert show.children == []
        assert show.visible is False
        assert window.animation_manager.has_active_animations() is False

    def test_transition_property_and_type_coercion(self):
        show = Show(when=True, builder=lambda: Text(text="x"))
        assert show.transition is False
        show.transition = 1
        assert show.transition is True
        show.transition = False
        assert show.transition is False

    def test_transition_conflicts_with_fallback_at_construction(self):
        with pytest.raises(ValueError, match="transition"):
            Show(
                when=True,
                transition=True,
                builder=lambda: Text(text="x"),
                fallback=lambda: Text(text="y"),
            )

    def test_transition_conflicts_with_keep_alive_at_construction(self):
        with pytest.raises(ValueError, match="transition"):
            Show(when=True, transition=True, keep_alive=True, builder=lambda: Text(text="x"))

    def test_runtime_transition_conflicts_rejected(self):
        with_fallback = Show(when=True, builder=lambda: Text(text="x"), fallback=lambda: Text(text="y"))
        with pytest.raises(ValueError, match="transition"):
            with_fallback.transition = True

        keep_alive_show = Show(when=True, keep_alive=True, builder=lambda: Text(text="x"))
        with pytest.raises(ValueError, match="transition"):
            keep_alive_show.transition = True

        with_transition = Show(when=True, transition=True, builder=lambda: Text(text="x"))
        with pytest.raises(ValueError, match="transition"):
            with_transition.fallback = lambda: Text(text="y")
        with pytest.raises(ValueError, match="transition"):
            with_transition.keep_alive = True


class TestShowLeaveTransition:
    def test_false_keeps_child_mounted_until_exit_done(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(headless_runner)
        assert show._presence.progress == pytest.approx(1.0)
        assert probe.unmount_count == 0

        set_flag(False)

        # 退出中：子组件仍挂载 / 参与布局 / 具有存在性，但不可交互
        assert show._presence.is_leaving is True
        assert show._presence.is_present is True
        assert show.children == [probe]
        assert show.visible is True
        assert probe.unmount_count == 0
        assert show.find_component_at(1, 1) is None, "退出中不参与命中"

        _advance(window, 3)
        pose = show._presence.pose
        assert 0.0 < pose.opacity < 1.0
        context = runner.pump_frame()
        opacity_calls = [c for c in context.calls if c["method"] == "set_opacity"]
        assert opacity_calls and opacity_calls[-1]["opacity"] < 1.0

        _settle(window)
        runner.pump_frame()
        assert show.children == []
        assert show.visible is False
        assert show._presence.is_present is False
        assert probe.unmount_count == 1, "退场收尾后子组件恰好卸载一次"
        assert show._child_owner is None, "退出后释放子树 owner（context / effect 清理）"

    def test_layout_keeps_space_while_leaving(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(headless_runner)
        constraints = BoxConstraints(0, 500, 0, 400)
        assert show.layout(constraints) == (60.0, 40.0)

        set_flag(False)
        # 退出中仍占布局（兄弟节点不立即让位），收尾后才收缩
        assert show.layout(constraints) == (60.0, 40.0)

        _settle(window)
        runner.pump_frame()
        assert show.layout(constraints) == (0.0, 0.0)
        assert probe.unmount_count == 1

    def test_exit_frames_only_repaint_not_relayout(self, headless_runner):
        show, _probe, _flag, set_flag, window, runner = _mount_show(headless_runner)

        layout_calls = []
        repaint_calls = []
        original_layout = window.request_layout_from
        original_repaint = window.request_repaint_from
        window.request_layout_from = lambda comp: layout_calls.append(comp)  # type: ignore[method-assign]
        window.request_repaint_from = lambda comp: repaint_calls.append(comp)  # type: ignore[method-assign]
        try:
            set_flag(False)
            for _ in range(4):
                _advance(window, 1)
        finally:
            window.request_layout_from = original_layout  # type: ignore[method-assign]
            window.request_repaint_from = original_repaint  # type: ignore[method-assign]

        assert layout_calls == [], "动画帧不得 request_layout（AGENTS §8.7）"
        assert repaint_calls, "动画帧必须逐帧 request_repaint"
        assert show._presence.is_leaving is True

    def test_interrupt_restores_same_child_without_unmount(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(headless_runner)

        set_flag(False)
        _advance(window, 3)
        mid = show._presence.progress
        assert 0.0 < mid < 1.0

        set_flag(True)  # 退场途中恢复：中断退场，从当前进度续播淡入
        assert show._presence.is_leaving is False
        assert show.children == [probe]
        assert probe.unmount_count == 0
        assert show.visible is True

        _settle(window)
        runner.pump_frame()
        assert show._presence.progress == pytest.approx(1.0)
        assert show.children == [probe]
        assert probe.unmount_count == 0

    def test_show_again_after_exit_builds_new_child(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(headless_runner)
        set_flag(False)
        _settle(window)
        runner.pump_frame()
        assert show.children == []
        assert probe.unmount_count == 1

        set_flag(True)
        runner.pump_frame()
        _settle(window)
        runner.pump_frame()
        # builder 返回同一实例：重新挂载复用，但上一轮卸载已发生
        assert show.children == [probe]
        assert show.visible is True

    def test_keyed_rebuilds_when_value_changes_during_leave(self, headless_runner):
        value, set_value = create_signal({"id": 1})
        built = []

        def build(v):
            child = _Probe()
            child.tag = v["id"]  # type: ignore[attr-defined]
            built.append(v["id"])
            return child

        show = Show(when=value, keyed=True, transition=True, builder=build)
        window = Window(title="T", width=400, height=300, child=show)
        runner = headless_runner(window)
        runner.pump_frame()
        _settle(window)
        assert built == [1]
        old_child = show.children[0]

        set_value(0)  # 假值 → 退场
        assert show._presence.is_leaving is True
        set_value({"id": 3})  # keyed truthy → 重建新子组件
        assert show.children and show.children[0] is not old_child
        assert built == [1, 3]

        _settle(window)
        runner.pump_frame()
        assert show.children and show.children[0].tag == 3  # type: ignore[attr-defined]
        assert show.visible is True

    def test_unmount_during_leave_cleans_up_without_callback(self, headless_runner):
        show, probe, _flag, set_flag, window, _runner = _mount_show(headless_runner)
        set_flag(False)
        _advance(window, 2)

        show.unmount()

        assert show.children == []
        assert probe.unmount_count == 1
        assert window.animation_manager.has_active_animations() is False


class TestShowAppearTransition:
    def test_initial_mount_fades_in(self, headless_runner):
        show, probe, _flag, _set_flag, window, runner = _mount_show(headless_runner)
        # _mount_show 已 settle，回到「刚挂载」的入场中途再断言一次
        assert show._presence.progress == pytest.approx(1.0)
        assert show.children == [probe]

        show2 = Show(when=True, transition=True, builder=lambda: _Probe())
        window2 = Window(title="T2", width=400, height=300, child=show2)
        runner2 = headless_runner(window2)
        context = runner2.pump_frame()
        assert 0.0 < show2._presence.progress < 1.0
        opacity_calls = [c for c in context.calls if c["method"] == "set_opacity"]
        assert opacity_calls and opacity_calls[-1]["opacity"] < 1.0

        _settle(window2)
        context = runner2.pump_frame()
        assert show2._presence.progress == pytest.approx(1.0)
        # 静止态零 pose 开销：不再设置透明度
        assert not [c for c in context.calls if c["method"] == "set_opacity"]

    def test_show_from_hidden_animates_in(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(headless_runner)
        set_flag(False)
        _settle(window)
        runner.pump_frame()

        set_flag(True)
        runner.pump_frame()
        assert 0.0 < show._presence.progress < 1.0
        _settle(window)
        runner.pump_frame()
        assert show._presence.progress == pytest.approx(1.0)
        assert probe.unmount_count == 1  # 上一轮退场已卸载
        # builder 返回同一实例：重新挂载复用
        assert show.children == [probe]


class TestShowTransitionDegrade:
    def test_motion_off_unmounts_synchronously(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(headless_runner)
        set_motion_tier("off")

        set_flag(False)

        assert show.children == []
        assert show.visible is False
        assert probe.unmount_count == 1
        assert window.animation_manager.has_active_animations() is False

    def test_motion_reduced_unmounts_synchronously(self, headless_runner):
        show, probe, _flag, set_flag, _window, _runner = _mount_show(headless_runner)
        set_motion_tier("reduced")
        set_flag(False)
        assert show.children == []
        assert probe.unmount_count == 1

    def test_no_window_unmounts_synchronously(self):
        flag, set_flag = create_signal(True)
        probe = _Probe()
        show = Show(when=flag, transition=True, builder=lambda: probe)
        show.mount()
        assert show.children == [probe]

        set_flag(False)

        assert show.children == []
        assert show.visible is False
        assert probe.unmount_count == 1

    def test_runtime_transition_disable_finishes_leave_immediately(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(headless_runner)
        set_flag(False)
        _advance(window, 2)
        assert show._presence.is_leaving is True

        show.transition = False  # 运行期关闭过渡：立即完成卸载

        assert show.children == []
        assert show.visible is False
        assert probe.unmount_count == 1
        assert window.animation_manager.has_active_animations() is False


class TestShowTransitionLayoutContract:
    def test_transition_does_not_break_child_owner_cleanup(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(headless_runner)
        owner = show._child_owner
        assert owner is not None

        set_flag(False)
        _settle(window)
        runner.pump_frame()

        assert show._child_owner is None
        assert probe.unmount_count == 1

    def test_context_flow_state_after_transition_cycles(self, headless_runner):
        show, probe, _flag, set_flag, window, runner = _mount_show(headless_runner)
        for _ in range(3):
            set_flag(False)
            _settle(window)
            runner.pump_frame()
            assert show.children == []
            set_flag(True)
            runner.pump_frame()
            _settle(window)
            runner.pump_frame()
            assert show.children and show.visible is True
        assert probe.unmount_count == 3

    def test_column_sibling_follows_after_exit(self, headless_runner):
        """退出期间兄弟节点不让位；收尾后一次性重排（Show 布局从子尺寸收缩为 0）。"""
        from lyncui.ui import Column

        flag, set_flag = create_signal(True)
        probe = _Probe(width=50, height=30)
        show = Show(when=flag, transition=True, builder=lambda: probe)
        below = _Probe(width=50, height=20)
        column = Column(children=[show, below], spacing=0, main_axis_size="min")
        window = Window(title="T", width=400, height=300, child=column)
        runner = headless_runner(window)
        runner.pump_frame()
        _settle(window)
        runner.pump_frame()
        assert column.height == pytest.approx(50.0)

        set_flag(False)
        runner.pump_frame()
        # 退出中仍占位：下方兄弟保持原位
        assert column.height == pytest.approx(50.0)
        assert below.offset_y == pytest.approx(30.0)

        _settle(window)
        runner.pump_frame()
        # 收尾后才收缩布局
        assert column.height == pytest.approx(20.0)
        assert below.offset_y == pytest.approx(0.0)
