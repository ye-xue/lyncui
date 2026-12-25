"""D2D 几何蒙版层选项回归（Table 表体文字整体消失）。

背景：``D2DGraphicsContext.clip_path`` 用 ``ID2D1Layer`` + ``geometricMask``
实现任意形状裁剪。层表面必须用 ``D2D1_LAYER_OPTIONS_INITIALIZE_FOR_CLEARTYPE``
初始化，否则层内 ClearType 文本被 alpha 合成规则吞掉。Table 默认绘制圆角表面
并把它内部的表头 / 数据行整体裁进层里，于是画面上只剩底色与分割线（表头文字、
文字单元格全消失，但图元与线条仍在）——用户可见症状即「表体一片空白」。

失败模式极隐蔽：headless 后端只记录 ``clip_path`` 调用，不涉及 alpha 合成，
因此该缺陷只有真实 D2D 后端才暴露。本用例在不创建渲染目标 / 不依赖 GPU 的
前提下锁住推层参数，防止再次退化成 ``D2D1_LAYER_OPTIONS_NONE``。
"""

import sys

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows Direct2D only",
)


def _make_context():
    """跳过 ``__init__`` 的最小上下文：只具备 clip_path 需要的两个字段。"""
    from lyncui.platform.windows.d2d_context import D2DGraphicsContext

    ctx = object.__new__(D2DGraphicsContext)
    ctx.render_target = object()  # 仅用于 ``if not self.render_target`` 守卫
    ctx._clip_stack = []
    return ctx


def _make_path():
    """真实 ``D2DPath`` 实例（通过 isinstance 校验），几何用哨兵指针代替。

    用 ``object.__new__`` 绕开 ``__init__``：不触碰 Direct2D 工厂，因此用例
    在无 GPU / 无渲染目标的 CI 环境同样可跑。``_geometry`` 必须是 ``c_void_p``
    ——``D2D1_LAYER_PARAMETERS.geometricMask`` 是 ``c_void_p`` 字段。
    """
    from ctypes import c_void_p

    from lyncui.platform.windows.d2d_path import D2DPath

    path = object.__new__(D2DPath)
    path._sink = None
    path._geometry = c_void_p(1)
    path._disposed = False
    return path


class TestClipPathLayerOptions:
    def test_clip_path_pushes_layer_initialized_for_cleartype(self, monkeypatch):
        from lyncui.platform.windows import d2d_com, d2d_context

        pushed = []

        monkeypatch.setattr(d2d_context, "d2d_rt_create_layer", lambda rt, size: object())
        monkeypatch.setattr(
            d2d_context, "d2d_rt_push_layer", lambda rt, params, layer: pushed.append(params)
        )

        ctx = _make_context()
        ctx.clip_path(_make_path())

        assert len(pushed) == 1
        assert pushed[0].layerOptions == d2d_com.D2D1_LAYER_OPTIONS_INITIALIZE_FOR_CLEARTYPE
        assert pushed[0].layerOptions != d2d_com.D2D1_LAYER_OPTIONS_NONE
        # 层对象必须入栈，否则 restore_clip 无法 PopLayer（层泄漏会污染后续绘制）
        assert len(ctx._clip_stack) == 1

    def test_layer_option_constant_value(self):
        """D2D 枚举值锁死：1 = INITIALIZE_FOR_CLEARTYPE（误改成 2 会静默失效）。"""
        from lyncui.platform.windows import d2d_com

        assert d2d_com.D2D1_LAYER_OPTIONS_INITIALIZE_FOR_CLEARTYPE == 1
        assert d2d_com.D2D1_LAYER_OPTIONS_NONE == 0
