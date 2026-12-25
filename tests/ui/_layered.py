"""分层渲染测试桩（§5 测试基建，多个测试模块共用）

``LayeredHeadlessRenderer`` 模拟渲染器内部层管理协议（声明帧 → 脏状态快照 →
按组绘制），用于断言窗口层的视觉组归因、布局帧脏区与逐帧失效行为：

- ``declared_tokens``：最近一帧声明/绘制的视觉组 token 列表（``BASE_LAYER`` + 条目）；
- ``frames``：每帧实际绘制的 token 列表（干净组不出现）；
- ``dirty_marks``：``mark_layer_dirty`` 调用记录 ``[(hwnd, token, rect)]``；
- ``all_dirty_calls``：``mark_all_layers_dirty`` 调用次数（整窗布局帧标记）。

用法::

    from tests.ui._layered import BASE_LAYER, LayeredHeadlessRenderer, make_layered_window

    win, runner, renderer = make_layered_window(headless_runner, child=Text("hi"))
    runner.pump_frame()
    assert renderer.frames[-1] == [BASE_LAYER]

    renderer.reset_recording()
    ...
    assert renderer.frames == [[entry]]
    assert renderer.all_dirty_calls == 0
"""

from typing import Any, List, Optional

from lyncui.platform.headless import HeadlessGraphicsContext, HeadlessRenderer

#: 便捷导入面：测试常同时需要 BASE_LAYER
from lyncui.platform.rendering import BASE_LAYER
from lyncui.ui import Window

__all__ = [
    "BASE_LAYER",
    "LayeredHeadlessRenderer",
    "make_layered_window",
]


class LayeredHeadlessRenderer(HeadlessRenderer):
    """分层协议测试桩：模拟渲染器内部层管理（帧首 diff + 脏状态快照）。"""

    supports_layers = True

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.declared_tokens: List[Any] = []  # 最近一次 begin_layered_frame 收到的 token
        self.frames: List[List[Any]] = []  # 每帧实际绘制的 token 列表
        self.present_count = 0
        self.dirty_marks: List[tuple] = []  # mark_layer_dirty 调用记录 [(hwnd, token, rect)]
        self.all_dirty_calls = 0
        self._known = set()
        self._pending = {}
        self._dirty = set()
        self._all_dirty = False
        self._frame_tokens: List[Any] = []
        self._layer_contexts = {}

    # ==================== 记录 ====================

    def reset_recording(self) -> None:
        """清空帧/脏标记记录（保留层表面内容与已声明组，避免首绘噪声）。"""
        self.frames.clear()
        self.dirty_marks.clear()
        self.all_dirty_calls = 0

    # ==================== 渲染器协议 ====================

    def mark_layer_dirty(self, window_handle, layer_token, rect=None):
        self.dirty_marks.append((window_handle, layer_token, rect))
        self._dirty.add(layer_token)

    def mark_all_layers_dirty(self, window_handle):
        self.all_dirty_calls += 1
        self._all_dirty = True

    def begin_layered_frame(self, window_handle, layer_tokens):
        tokens = list(layer_tokens)
        self.declared_tokens = tokens
        for token in tokens:
            if token not in self._known:
                self._pending[token] = True  # 新建组首绘
        self._known = set(tokens)
        for token in list(self._pending):
            if token not in self._known:
                del self._pending[token]  # 已移除组
        if self._all_dirty:
            for token in tokens:
                self._pending[token] = True
            self._all_dirty = False
        for token in self._dirty:
            if token in self._known:
                self._pending[token] = True
        self._dirty.clear()

    def should_paint_layer(self, window_handle, layer_token):
        return bool(self._pending.get(layer_token, False))

    def begin_paint_layer(self, window_handle, layer_token):
        self._frame_tokens.append(layer_token)
        context = self._layer_contexts.get(layer_token)
        if context is None:
            context = HeadlessGraphicsContext()
            self._layer_contexts[layer_token] = context
        context.reset()
        return context

    def end_paint_layer(self, window_handle, layer_token, context):
        self._pending[layer_token] = False

    def end_layered_frame(self, window_handle):
        self.present_count += 1
        self.frames.append(list(self._frame_tokens))
        self._frame_tokens = []

    def layer_context(self, layer_token) -> HeadlessGraphicsContext:
        return self._layer_contexts[layer_token]


def make_layered_window(
    headless_runner,
    *,
    width: int = 320,
    height: int = 240,
    child=None,
    children=None,
    title: str = "layers",
):
    """构造带分层测试渲染器的 Window 并返回 ``(win, runner, renderer)``。

    ``headless_runner`` 是 ``tests/conftest.py`` 的工厂 fixture。
    """
    renderer = LayeredHeadlessRenderer(width=width, height=height)
    win = Window(
        title=title,
        width=width,
        height=height,
        child=child,
        children=children,
        renderer=renderer,
    )
    runner = headless_runner(win)
    return win, runner, renderer


def painted_tokens(renderer: LayeredHeadlessRenderer) -> List[Any]:
    """最后一帧实际绘制的 token 列表（语义别名，便于断言可读性）。"""
    return renderer.frames[-1] if renderer.frames else []


def dirty_tokens(renderer: LayeredHeadlessRenderer) -> List[Any]:
    """全部 ``mark_layer_dirty`` 的 token（按上报顺序）。"""
    return [token for _hwnd, token, _rect in renderer.dirty_marks]


def find_dirty_rect(
    renderer: LayeredHeadlessRenderer, token: Any
) -> Optional[Any]:
    """最近一次针对 ``token`` 的脏区提示（None = 整组）。"""
    rect: Optional[Any] = None
    for _hwnd, mark_token, mark_rect in renderer.dirty_marks:
        if mark_token is token:
            rect = mark_rect
    return rect
