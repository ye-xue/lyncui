"""Upload 进度条过渡（审计批次 2，P1）。

覆盖：
- set_progress 绘制期 0.3s（theme.duration_slow）/ easeInOutCirc 条宽过渡；
- 动效关闭 / 无 animation_manager 直接落终值；
- 动画帧只 request_repaint，绝不 request_layout；
- 多条目并发过渡、卸载注销、分层渲染只重绘 BASE_LAYER。

列表增删的 appear/leave 属批次 3，不在本文件覆盖范围。
"""

from typing import List
from unittest.mock import MagicMock

import pytest

from lyncui.platform.headless.context import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import Upload, UploadFile, Window
from lyncui.ui._metrics import upload_metrics
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from tests.ui._layered import BASE_LAYER, make_layered_window


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _mount(headless_runner, upload=None):
    upload = upload or Upload()
    win = Window(title="t", width=600, height=420, children=[upload])
    runner = headless_runner(win)
    runner.pump_frame()
    return upload, win, runner


def _make_file(tmp_path, name="a.txt"):
    path = tmp_path / name
    path.write_bytes(b"x")
    return str(path)


def _render(upload) -> HeadlessGraphicsContext:
    ctx = HeadlessGraphicsContext()
    upload.render(ctx)
    return ctx


def _display(upload, entry) -> float:
    return upload._display_progress.get(id(entry), entry.progress)


class TestProgressTransition:
    def test_set_progress_registers_and_interpolates(self, headless_runner, tmp_path):
        upload, win, _runner = _mount(headless_runner)
        upload.add_files([_make_file(tmp_path)])
        entry = upload.file_list[0]
        upload.set_progress(entry, 40)
        assert upload._progress_ctrl.is_animation_active() is True
        assert _display(upload, entry) == pytest.approx(0.0)

        win.animation_manager._process_frame(1 / 60)
        win.animation_manager._process_frame(1 / 60)
        assert 0.0 < _display(upload, entry) < 40.0

        bar_width = float(upload_metrics()["bar_width"])
        ctx = _render(upload)
        theme = theme_manager.current_theme
        fills = [
            call
            for call in ctx.find_calls("draw_rectangle")
            if call["fill"] == theme.primary and call["rect"].width > 0
        ]
        assert fills
        assert fills[-1]["rect"].width == pytest.approx(
            bar_width * _display(upload, entry) / 100.0, abs=0.5
        )

        for _ in range(25):
            win.animation_manager._process_frame(1 / 60)
        assert _display(upload, entry) == pytest.approx(40.0)
        assert id(entry) not in upload._progress_tweens

    def test_multiple_entries_transition_independently(self, headless_runner, tmp_path):
        upload, win, _runner = _mount(headless_runner)
        upload.add_files([_make_file(tmp_path, "a.txt"), _make_file(tmp_path, "b.txt")])
        first, second = upload.file_list
        upload.set_progress(first, 30)
        win.animation_manager._process_frame(1 / 60)
        upload.set_progress(second, 90)
        win.animation_manager._process_frame(1 / 60)
        assert 0.0 < _display(upload, first) < 30.0
        assert 0.0 < _display(upload, second) < 90.0
        for _ in range(25):
            win.animation_manager._process_frame(1 / 60)
        assert _display(upload, first) == pytest.approx(30.0)
        assert _display(upload, second) == pytest.approx(90.0)

    def test_animation_frames_never_request_layout(self, headless_runner, tmp_path):
        upload, win, _runner = _mount(headless_runner)
        upload.add_files([_make_file(tmp_path)])
        upload.set_progress(upload.file_list[0], 60)
        upload.request_layout = MagicMock()
        request_repaint = upload.request_repaint
        repaints: List[int] = []
        upload.request_repaint = lambda: (repaints.append(1), request_repaint())[1]
        for _ in range(10):
            win.animation_manager._process_frame(1 / 60)
        assert repaints
        assert not upload.request_layout.called

    def test_motion_off_snaps_to_target(self, headless_runner, tmp_path):
        upload, win, _runner = _mount(headless_runner)
        upload.add_files([_make_file(tmp_path)])
        entry = upload.file_list[0]
        set_motion_tier("off")
        upload.set_progress(entry, 50)
        assert _display(upload, entry) == pytest.approx(50.0)
        assert upload._progress_tweens == {}
        assert win.animation_manager.has_active_animations() is False

    def test_no_manager_snaps_to_target(self):
        upload = Upload()
        entry = UploadFile(name="a.txt", path="C:/a.txt", progress=0)
        upload.file_list = [entry]
        upload.set_progress(entry, 75)
        assert _display(upload, entry) == pytest.approx(75.0)
        assert upload._progress_tweens == {}

    def test_removed_entry_state_pruned_on_render(self, headless_runner, tmp_path):
        upload, win, _runner = _mount(headless_runner)
        upload.add_files([_make_file(tmp_path)])
        entry = upload.file_list[0]
        upload.set_progress(entry, 50)
        assert id(entry) in upload._display_progress
        upload.clear()
        _render(upload)
        assert id(entry) not in upload._display_progress
        assert id(entry) not in upload._progress_tweens

    def test_unmount_unregisters_controller(self, headless_runner, tmp_path):
        upload, win, _runner = _mount(headless_runner)
        upload.add_files([_make_file(tmp_path)])
        upload.set_progress(upload.file_list[0], 50)
        assert upload._progress_ctrl.is_animation_active() is True
        upload.on_unmount()
        assert upload._progress_ctrl.is_animation_active() is False
        assert win.animation_manager.has_active_animations() is False


class TestLayeredProgressFrames:
    def test_progress_transition_repaints_base_layer_only(self, headless_runner, tmp_path):
        upload = Upload()
        win, runner, renderer = make_layered_window(
            headless_runner, children=[upload], width=600, height=420
        )
        runner.pump_frame()
        upload.add_files([_make_file(tmp_path)])
        entry = upload.file_list[0]
        upload.set_progress(entry, 60)
        runner.pump_frame()  # 渲染帧同步目标并启动过渡
        assert upload._progress_ctrl.is_animation_active() is True

        renderer.reset_recording()
        for _ in range(2):
            win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()
        assert renderer.frames
        for frame in renderer.frames:
            assert frame in ([], [BASE_LAYER])
        assert renderer.all_dirty_calls == 0
