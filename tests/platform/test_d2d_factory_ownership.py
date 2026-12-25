"""T3.2: 进程级 Direct2D / DirectWrite 工厂引用计数与所有权测试。

覆盖：
- 两个渲染器实例共存：先销毁一个，另一个仍可测量（工厂未被提前释放）
- 工厂引用计数按实例增减，最后一个实例释放时清零
- ``shutdown`` 幂等，重复调用不会重复归还引用
- ``initialize_direct2d()``（ensure-only）不改变引用计数
- 无配对 acquire 的 release 被安全忽略
- ``DCompRenderer`` 构造失败归还父类已持有的工厂引用
"""

import sys

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows Direct2D only",
)


@pytest.fixture
def d2d():
    from lyncui.platform.windows import d2d_renderer as mod

    if not mod.DIRECT2D_AVAILABLE:
        pytest.skip("Direct2D / DirectWrite 不可用")
    return mod


class TestFactoryRefcount:
    def test_two_renderers_first_shutdown_keeps_factories_alive(self, d2d):
        from lyncui.core import Font

        before = d2d._d2d_factory_refcount
        r1 = d2d.D2DRenderer()
        r2 = d2d.D2DRenderer()
        assert d2d._d2d_factory_refcount == before + 2

        try:
            r1.shutdown()
            assert d2d._d2d_factory_refcount == before + 1
            assert d2d._d2d_factory is not None
            assert d2d._dwrite_factory is not None

            width, height = r2.measure_text("LyncUI", Font(size=14))
            assert width > 0 and height > 0

            context = r2.create_measure_context(0)
            try:
                ctx_width, ctx_height = context.measure_text("LyncUI", Font(size=14))
                assert ctx_width > 0 and ctx_height > 0
                # 绘制路径仍可用（无 RT 时为安全 no-op，不触碰已释放工厂）
                from lyncui.core import Color, Rect

                context.draw_rectangle(Rect(0, 0, 10, 10), fill_color=Color(0, 0, 0))
            finally:
                r2.release_measure_context(0, context)
        finally:
            r1.shutdown()
            r2.shutdown()

        assert d2d._d2d_factory_refcount == before
        if before == 0:
            assert d2d._d2d_factory is None
            assert d2d._dwrite_factory is None
            assert d2d._d2d_initialized is False

    def test_shutdown_is_idempotent_and_releases_once(self, d2d):
        before = d2d._d2d_factory_refcount
        renderer = d2d.D2DRenderer()

        renderer.shutdown()
        assert d2d._d2d_factory_refcount == before

        renderer.shutdown()
        assert d2d._d2d_factory_refcount == before

    def test_initialize_does_not_take_reference(self, d2d):
        before = d2d._d2d_factory_refcount
        assert d2d.initialize_direct2d() is True
        assert d2d._d2d_factory_refcount == before

    def test_release_without_acquire_is_ignored(self, d2d, monkeypatch):
        monkeypatch.setattr(d2d, "_d2d_factory_refcount", 0)
        assert d2d.release_direct2d_factories() is False
        assert d2d._d2d_factory_refcount == 0

    def test_last_release_destroys_exactly_once(self, d2d, monkeypatch):
        """用假工厂隔离真实进程状态：两次 acquire 只触发一次销毁。"""
        monkeypatch.setattr(d2d, "_d2d_initialized", False)
        monkeypatch.setattr(d2d, "_d2d_factory_refcount", 0)
        destroyed = []

        def fake_create() -> bool:
            d2d._d2d_initialized = True
            return True

        def fake_destroy() -> None:
            destroyed.append(1)
            d2d._d2d_initialized = False

        monkeypatch.setattr(d2d, "_create_direct2d_factories_locked", fake_create)
        monkeypatch.setattr(d2d, "_destroy_direct2d_factories_locked", fake_destroy)

        assert d2d.acquire_direct2d_factories() is True
        assert d2d.acquire_direct2d_factories() is True
        assert d2d._d2d_factory_refcount == 2

        assert d2d.release_direct2d_factories() is False
        assert destroyed == []
        assert d2d.release_direct2d_factories() is True
        assert destroyed == [1]
        assert d2d._d2d_factory_refcount == 0


class TestDCompConstructionFailure:
    def test_failed_construction_releases_parent_factory_reference(self, d2d, monkeypatch):
        dcomp = pytest.importorskip("lyncui.platform.windows.dcomp_renderer")
        before = d2d._d2d_factory_refcount

        monkeypatch.setattr(dcomp, "is_dcomp_available", lambda: True)
        monkeypatch.setattr(dcomp, "_acquire_composition_device", lambda: None)

        with pytest.raises(RuntimeError, match="device creation failed"):
            dcomp.DCompRenderer()

        assert d2d._d2d_factory_refcount == before
