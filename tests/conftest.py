import os
import sys

import pytest

_src_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
_src_path = os.path.normpath(_src_path)
if _src_path not in sys.path:
    sys.path.insert(0, _src_path)

from tests._baseline_permissions import require_full_permissions  # noqa: E402

# 非 Windows 平台默认使用 headless 后端：后端解析虽是惰性的，但测试会构造
# Window（默认创建平台渲染器），需要可用的后端；headless 在任意平台可用。
if sys.platform != "win32":
    os.environ.setdefault("TINY_GUI_BACKEND", "headless")


def pytest_addoption(parser):
    parser.addoption(
        "--windows-gui",
        action="store_true",
        default=False,
        help="运行标记为 windows_gui 的真实 Windows 后端测试（需交互式桌面）",
    )


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    """测试基线硬门禁：在创建缓存、临时目录和收集用例之前拒绝受限令牌。"""
    require_full_permissions()


def pytest_collection_modifyitems(config, items):
    """``windows_gui`` 标记默认跳过；CI 只跑 headless 测试。"""
    if config.getoption("--windows-gui") or os.environ.get("TINY_GUI_REAL_WINDOW_TESTS") == "1":
        return
    skip_marker = pytest.mark.skip(
        reason="真实 Windows 后端测试需交互式桌面：--windows-gui 或 TINY_GUI_REAL_WINDOW_TESTS=1 启用"
    )
    for item in items:
        if "windows_gui" in item.keywords:
            item.add_marker(skip_marker)



@pytest.fixture(autouse=True)
def _prevent_browser_launch(monkeypatch):
    """测试期间禁止真实拉起浏览器。

    ``Button(href=...)`` 点击会经 ``ISystem.open_url`` → ``webbrowser.open``
    打开系统默认浏览器；示例点击 smoke 会逐个点击演示按钮（如 demo_button 的
    “访问官网”），在 Windows 后端下会弹出真实浏览器窗口。
    """
    import webbrowser

    monkeypatch.setattr(webbrowser, "open", lambda *args, **kwargs: True)


@pytest.fixture(autouse=True)
def _reset_global_state():
    """每个测试前后清理进程级全局状态，避免测试间泄漏。

    - 当前活动窗口 / 当前 App；
    - 后端 system 单例（托盘/隐藏窗口/COM 套间）及其进程级资源；
    - Direct2D 文本测量缓存（DPI/字体配置变化后防止跨测试命中旧值）。
    """
    from tiny_gui.core import get_current_app, set_active_window, set_current_app

    def _reset_runtime_context():
        app = get_current_app()
        set_active_window(None)
        set_current_app(None)
        if app is not None and not app.is_shutdown:
            try:
                app.shutdown()
            except Exception:
                pass

    _reset_runtime_context()
    yield
    _reset_runtime_context()

    # 释放测试期间创建的 system 单例（cleanup 幂等；未解析后端时零开销）
    try:
        from tiny_gui import platform as platform_module

        if getattr(platform_module, "_system_instance", None) is not None:
            platform_module.shutdown_system()
    except Exception:
        pass

    # 动效策略全局状态：程序化档位 / 系统 reduced-motion 缓存。系统偏好随
    # ``platform.get_system()`` 单例释放而失效，必须每用例重查，否则真实 Windows
    # 「关闭动画」偏好会跨用例泄漏、让后续动画断言（Modal 淡入标脏等）失效。
    try:
        from tiny_gui.ui.motion import reset_motion_state

        reset_motion_state()
    except Exception:
        pass

    # Direct2D 测量缓存是进程级 LruCache；测试间清理保证测量断言独立
    if sys.platform == "win32":
        try:
            from tiny_gui.platform.windows import d2d_com

            d2d_com._measure_cache.clear()
        except Exception:
            pass


# ==================== 无头（Headless）测试后端 fixtures ====================
#
# 提供 ``headless_runner`` 与 ``headless_window`` 两个 pytest fixture，方便测试代码
# 在无 GUI 环境下驱动 ``Window`` 渲染与事件。底层使用 ``tiny_gui.platform.headless``
# 子包（纯 Python 桩实现，不依赖 Direct2D / Win32 / X11）。
#
# 用法::
#
#     def test_something(headless_runner):
#         win = Window(title="T", width=400, height=300, child=Text("hi"))
#         runner = headless_runner(win)
#         ctx = runner.pump_frame()
#         assert "hi" in ctx.texts()
#


@pytest.fixture
def headless_runner():
    """工厂 fixture：返回一个 ``_make(window, **kwargs) -> HeadlessRunner`` 闭包。

    调用方传入待测试的 ``Window`` 实例，fixture 自动 ``setup()``；测试结束后自动
    ``teardown()``，恢复原 renderer / platform_window。

    用法::

        def test_x(headless_runner):
            win = Window(title="T", width=400, height=300, child=Text("hi"))
            runner = headless_runner(win)
            ctx = runner.pump_frame()
            ...
    """
    from tiny_gui.platform.headless import HeadlessRunner

    holder = {}

    def _make(window, **kwargs):
        runner = HeadlessRunner(window, **kwargs)
        runner.setup()
        holder["runner"] = runner
        return runner

    yield _make

    runner = holder.get("runner")
    if runner is not None:
        runner.teardown()


@pytest.fixture
def headless_window():
    """便捷 fixture：创建一个最小 ``Window`` 并注入 HeadlessRunner。

    yield ``(win, runner)`` 元组，窗口尺寸 400x300，无子组件（测试可在 pump_frame 前
    通过 ``win.add_child(...)`` 动态添加）。测试结束自动 teardown。
    """
    from tiny_gui.platform.headless import HeadlessRunner
    from tiny_gui.ui import Window

    win = Window(title="Test", width=400, height=300)
    runner = HeadlessRunner(win)
    runner.setup()
    yield win, runner
    runner.teardown()


@pytest.fixture
def layered_window(headless_runner):
    """工厂 fixture：创建带分层测试渲染器的 ``Window``（§5 测试基建）。

    返回 ``(win, runner, renderer)``；``renderer`` 是
    ``tests.ui._layered.LayeredHeadlessRenderer``，记录声明 token / 绘制帧 /
    ``mark_all_layers_dirty`` 计数 / ``mark_layer_dirty`` 明细。

    用法::

        def test_x(layered_window):
            win, runner, renderer = layered_window(child=Text("hi"))
            runner.pump_frame()
            assert renderer.frames[-1] == [BASE_LAYER]
    """
    from tests.ui._layered import make_layered_window

    def _make(**kwargs):
        return make_layered_window(headless_runner, **kwargs)

    return _make
