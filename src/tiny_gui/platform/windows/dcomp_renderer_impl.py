"""DirectComposition 分层合成渲染器（T4.3 拆分后主体）

设备链/层状态/COM 绑定分别在 ``dcomp_device`` / ``dcomp_layers`` /
``dcomp_com``；本模块保留 ``DCompRenderer`` 实现。

公开入口仍是 ``dcomp_renderer``（兼容门面，转发私有状态读写）。
"""

import ctypes
import math
import time
from ctypes import POINTER, byref, c_long, c_uint, c_void_p, wintypes
from typing import Optional, Tuple

from ...core.graphics import Rect
from ...core.logger import logger
from ..rendering import IGraphicsContext
from . import d2d_renderer as _d2d_module
from .d2d_renderer import (
    _WIN81_PLUS,
    D2D1_ALPHA_MODE_PREMULTIPLIED,
    D2D1_MATRIX_3X2_F,
    DXGI_FORMAT_B8G8R8A8_UNORM,
    GUID,
    PAINTSTRUCT_D2D,
    D2DGraphicsContext,
    D2DRenderer,
    _call_com,
    com_release,
    d2d_rt_set_transform,
    is_device_lost_hresult,
    user32,
)
from .dcomp_com import (
    _DAMAGE_FULL_THRESHOLD,
    _DAMAGE_PAD_PX,
    _DC2_COMMIT,
    _DC2_CREATE_SURFACE,
    _DC2_CREATE_VISUAL,
    _DCD_CREATE_TARGET_FOR_HWND,
    _DEVICE_LOST_MAX_RECOVERIES,
    _DEVICE_LOST_RECOVERY_WINDOW,
    _SURFACE_BEGIN_DRAW,
    _SURFACE_END_DRAW,
    _TARGET_SET_ROOT,
    _VISUAL_ADD_VISUAL,
    _VISUAL_REMOVE_ALL_VISUALS,
    _VISUAL_SET_CONTENT,
    IID_ID2D1DeviceContext,
    IID_ID2D1RenderTarget,
    is_dcomp_available,
)
from .dcomp_device import (
    _acquire_composition_device,
    _shared_device_bundle_ref,
    invalidate_shared_device_bundle,
)
from .dcomp_layers import _LayerState, _union_rect, _WindowComposition
from .threading_support import assert_ui_thread

# ==================== 渲染器 ====================


class DCompRenderer(D2DRenderer):
    """DirectComposition 分层合成渲染器（Windows 8.1+）

    继承 ``D2DRenderer`` 的文本测量 / 图像解码 / 共享缓存等基础设施，
    以分层协议重写绘制路径。非分层调用（``begin_paint``/``end_paint``）
    仍走父类 DC 路径（仅用于兼容不感知分层的调用方）。
    """

    def __init__(self):
        super().__init__()
        try:
            if not is_dcomp_available():
                raise RuntimeError(
                    "DirectComposition is not available (requires Windows 8.1+ with dcomp.dll)"
                )
            # 进程级共享设备链（懒创建）：探测失败则抛错，由工厂回退 DC 渲染器
            self._device_bundle = _acquire_composition_device()
            if self._device_bundle is None:
                raise RuntimeError("DirectComposition device creation failed")

            # 每窗口合成状态与层 brush 缓存（brush 绑定层表面 RT 的资源域）
            self._compositions: dict = {}
            self._layer_brushes: dict = {}
            # 帧状态：BeginPaint 一次的窗口集合（帧首开始、present 结束）
            self._frame_active: set = set()
            # 设备丢失恢复状态：时间窗内的丢失时间戳 + 永久降级标志
            self._device_lost_timestamps: list = []
            self._layers_disabled: bool = False
        except Exception:
            # 构造失败：归还父类已持有的进程级工厂引用，避免引用计数泄漏
            self._release_process_factories()
            raise

    # ==================== 分层协议 ====================

    @property
    def supports_layers(self) -> bool:
        """设备丢失恢复耗尽后返回 False，Window 自动切到父类 D2D 单层路径。"""
        return not getattr(self, "_layers_disabled", False)

    def mark_layer_dirty(self, window_handle, layer_token, rect=None):
        """标记某视觉组内容变脏（可选脏区提示）

        对尚未建立的组调用是安全的 no-op（新建组首帧天然重绘）。
        rect=None 表示整组失效；提供 rect 时按并集累计，帧首统一快照。
        """
        assert_ui_thread(self, "mark_layer_dirty")
        comp = self._compositions.get(window_handle)
        if comp is None:
            return
        layer = comp.layers.get(layer_token)
        if layer is None:
            return
        if rect is None:
            layer.dirty_full = True
        elif layer.dirty_rect is None:
            layer.dirty_rect = rect
        else:
            layer.dirty_rect = _union_rect(layer.dirty_rect, rect)
        layer.dirty = True

    def mark_all_layers_dirty(self, window_handle):
        """标记全部视觉组变脏（布局变化/主题切换等全局失效场景）"""
        assert_ui_thread(self, "mark_all_layers_dirty")
        comp = self._compositions.get(window_handle)
        if comp is None:
            return
        for layer in comp.layers.values():
            layer.pending = True
            layer.pending_full = True
            layer.pending_rect = None

    def begin_layered_frame(self, window_handle, layer_tokens: list):
        """开始分层帧：声明本帧视觉组列表（自底向上）

        渲染器内部完成：帧级 BeginPaint + 窗口尺寸检查 + 视觉组集合 diff
        （新建/销毁/重排表面与视觉节点）+ 脏状态快照（dirty → pending；
        绘制期间产生的新脏标记进入下一帧）。
        """
        assert_ui_thread(self, "begin_layered_frame")
        hwnd = window_handle
        self._frame_start_time = time.perf_counter()
        self._draw_calls = 0
        ps = PAINTSTRUCT_D2D()
        user32.BeginPaint(hwnd, byref(ps))
        self._paint_structs[hwnd] = ps
        self._frame_active.add(hwnd)

        if not self._ensure_device_bundle(hwnd):
            # 设备链重建失败（已降级单层）：请求重绘，下一帧 Window 走 begin_paint
            user32.InvalidateRect(hwnd, None, False)
            return

        comp = self._ensure_composition(hwnd)
        if comp is None:
            return

        # 窗口尺寸变化：丢弃全部组表面，稍后按新尺寸重建（新建组天然 pending）
        self._check_size_change(hwnd, comp)

        self._reconcile_layers(hwnd, comp, list(layer_tokens))

        # 脏状态/脏区快照（bind 语义）：绘制期间新上报的标记留给下一帧。
        # 脏区按并集合并；整组失效时禁止部分更新（pending_rect 丢弃）
        for layer in comp.layers.values():
            if layer.dirty:
                layer.pending = True
            if layer.dirty_full:
                layer.pending_full = True
            if layer.dirty_rect is not None:
                if layer.pending_rect is None:
                    layer.pending_rect = layer.dirty_rect
                else:
                    layer.pending_rect = _union_rect(layer.pending_rect, layer.dirty_rect)
            layer.dirty = False
            layer.dirty_full = False
            layer.dirty_rect = None
            if layer.pending_full:
                layer.pending_rect = None

    def should_paint_layer(self, window_handle, layer_token) -> bool:
        """该视觉组本帧是否需要重绘（依据内部 pending 状态）"""
        comp = self._compositions.get(window_handle)
        if comp is None:
            return False
        layer = comp.layers.get(layer_token)
        return bool(layer is not None and layer.pending)

    def _reconcile_layers(self, window_handle, comp: _WindowComposition, desired: list):
        """视觉组集合 diff：新建/销毁/重排表面与视觉节点（幂等，未变化时早退）

        结构变更（``RemoveAllVisuals`` / 销毁 / 新建 / ``AddVisual``）只入队，
        由 ``end_layered_frame`` 的 Commit 与表面内容一并生效——绝不在此提交
        "空树/无内容树"（见模块 docstring「单帧单次提交不变量」）。
        """
        if desired == comp.layer_order and all(token in comp.layers for token in desired):
            return

        # 重建视觉树（对顺序变化幂等：RemoveAllVisuals 后按序重挂）。
        # 入队不提交：本帧绘制完成后由 end_layered_frame 统一 Commit，
        # 显示保持上一帧内容直至新树就绪（避免 resize 中间态闪白）
        if comp.layers:
            _call_com(comp.root_visual, _VISUAL_REMOVE_ALL_VISUALS, [c_long])

        # 移除不再声明的组
        for token in list(comp.layers.keys()):
            if token not in desired:
                self._destroy_layer(window_handle, comp, token)

        # 创建缺失组并按自底向上顺序挂到根视觉：
        # 显式链式叠加（新组放在前一组之上），不依赖 AddVisual(NULL) 的位置语义
        prev_visual = None
        for token in desired:
            layer = comp.layers.get(token)
            if layer is None:
                layer = self._create_layer(comp, token)
                if layer is None:
                    continue
                comp.layers[token] = layer
            hr = _call_com(
                comp.root_visual,
                _VISUAL_ADD_VISUAL,
                [c_long, c_void_p, wintypes.BOOL, c_void_p],
                layer.visual,
                True,
                prev_visual,
            )
            if hr != 0:
                logger.warning("[DComp] AddVisual failed (layer %s): 0x%08X", token, hr & 0xFFFFFFFF)
            prev_visual = layer.visual
        comp.layer_order = [
            token for token in desired if token in comp.layers and comp.layers[token].visual is not None
        ]

    def _destroy_layer(self, window_handle, comp: _WindowComposition, layer_token):
        """销毁单个视觉组资源（表面/视觉节点/brush 缓存）"""
        layer = comp.layers.pop(layer_token, None)
        if layer is None:
            return
        com_release(layer.visual)
        com_release(layer.surface)
        self._release_layer_brushes(window_handle, layer_token)

    def _drop_all_layers(self, window_handle, comp: _WindowComposition):
        """丢弃全部视觉组表面资源（token 由下一帧声明重建，重建后天然首绘）"""
        _call_com(comp.root_visual, _VISUAL_REMOVE_ALL_VISUALS, [c_long])
        for token in list(comp.layers.keys()):
            self._destroy_layer(window_handle, comp, token)
        comp.layer_order = []

    def begin_paint_layer(self, window_handle, layer_token) -> IGraphicsContext:
        """开始绘制指定视觉组（帧由 begin_layered_frame 开启，此处仅开启表面绘制）"""
        assert_ui_thread(self, "begin_paint_layer")
        hwnd = window_handle
        context_kwargs = {
            "bitmap_cache": self._bitmap_cache,
            "strokes_cache": self._shared_strokes,
            "text_formats_cache": self._shared_text_formats,
            "text_layouts_cache": self._shared_text_layouts,
            "image_cache": self._image_bitmap_cache,
            "image_key_cache": self._image_key_cache,
        }

        comp = self._compositions.get(hwnd)
        if comp is None or self._device_bundle is None:
            return D2DGraphicsContext(None, 1.0, hwnd, 0, 0, **context_kwargs)

        layer = comp.layers.get(layer_token)
        if layer is None:
            # 惰性兜底（begin_layered_frame 未声明的组）：挂到当前最高组之上
            layer = self._create_layer(comp, layer_token)
            if layer is None:
                return D2DGraphicsContext(None, 1.0, hwnd, 0, 0, **context_kwargs)
            prev_visual = None
            if comp.layer_order:
                top = comp.layers.get(comp.layer_order[-1])
                if top is not None:
                    prev_visual = top.visual
            hr = _call_com(
                comp.root_visual,
                _VISUAL_ADD_VISUAL,
                [c_long, c_void_p, wintypes.BOOL, c_void_p],
                layer.visual,
                True,
                prev_visual,
            )
            if hr != 0:
                logger.warning(
                    "[DComp] AddVisual (lazy, layer %s) failed: 0x%08X", layer_token, hr & 0xFFFFFFFF
                )
            comp.layers[layer_token] = layer
            if layer_token not in comp.layer_order:
                comp.layer_order.append(layer_token)

        system_dpi_scale = self._get_system_dpi_scale(hwnd)
        custom_scale = self._window_scales.get(hwnd, 1.0)
        final_scale = system_dpi_scale * custom_scale

        # 注意：不要对 DComp 表面 RT 调用 SetDpi（实测 Windows 10 19045 上
        # SetDpi 会导致该表面的后续更新不生效）。DComp 表面 RT 的默认
        # DIP==像素（96 DPI），因此把系统 DPI 缩放并入 custom_scale：
        # D2DGraphicsContext 会按 _scale 手工缩放坐标与字号（含文本），
        # 最终 = 逻辑坐标 × final_scale 像素，与 DC 路径视觉一致。
        client_rect = wintypes.RECT()
        user32.GetClientRect(hwnd, byref(client_rect))
        width = client_rect.right - client_rect.left
        height = client_rect.bottom - client_rect.top

        # ---- 更新区域决策（渲染器内部）----
        # 整表面更新：新建表面首绘 / 整组失效 / 内容尚未建立；
        # 部分更新：仅局部脏区（合并后的矩形，只写入该区域，其余表面内容保留）
        update_rect = None
        if not layer.pending_full and layer.content_set and layer.pending_rect is not None:
            update_rect = self._to_surface_update_rect(layer.pending_rect, final_scale, width, height)

        # BeginDraw 的 updateRect 仅限定 EndDraw 的写回区域，**不会裁剪**后续的
        # Direct2D 绘制；`_begin_surface_draw` 返回后 RT 变换已按 updateOffset 预置，
        # 此处一律以表面绝对坐标绘制。若不在上下文层显式裁剪到 updateRect，
        # 整棵组件树的半透明绘制（斑马纹 / hover 行背景等）会叠加到更新区域外
        # 保留的旧表面像素上，逐帧变深。
        rt = c_void_p()
        offset = wintypes.POINT(0, 0)
        hr = self._begin_surface_draw(layer.surface, update_rect, rt, offset)
        if (hr != 0 or not rt) and update_rect is not None:
            # 部分更新失败 → 回退整表面更新（整表面无需裁剪）
            update_rect = None
            rt = c_void_p()
            offset = wintypes.POINT(0, 0)
            hr = self._begin_surface_draw(layer.surface, None, rt, offset)
        if hr != 0 or not rt:
            logger.error("[DComp] BeginDraw failed (layer %s): 0x%08X", layer_token, hr & 0xFFFFFFFF)
            return D2DGraphicsContext(None, 1.0, hwnd, 0, 0, **context_kwargs)

        context = D2DGraphicsContext(
            rt,
            final_scale,
            hwnd,
            width,
            height,
            custom_scale=final_scale,
            brushes_cache=self._get_layer_brushes(hwnd, layer_token),
            **context_kwargs,
        )
        if update_rect is not None:
            self._clip_context_to_update_rect(context, update_rect, final_scale)
            context._dcomp_update_clipped = True
        return context

    @staticmethod
    def _clip_context_to_update_rect(context: D2DGraphicsContext, update_rect, scale: float) -> None:
        """把上下文裁剪到表面局部更新的 updateRect（物理像素）范围内。

        ``updateRect`` 是表面物理像素坐标；上下文绘制使用逻辑坐标（内部按
        ``scale`` 放大，再叠加 RT 的 ``updateOffset`` 平移），因此裁剪矩形按
        ``scale`` 换算回逻辑坐标。使用上下文自身裁剪栈（``save_clip`` /
        ``clip_rect``），由 ``end_paint_layer`` 对称 ``restore_clip``。
        """
        inv = 1.0 / scale if scale > 0 else 1.0
        x = update_rect.left * inv
        y = update_rect.top * inv
        w = (update_rect.right - update_rect.left) * inv
        h = (update_rect.bottom - update_rect.top) * inv
        context.save_clip()
        context.clip_rect(x, y, w, h)

    def _begin_surface_draw(self, surface, update_rect, rt: c_void_p, offset: wintypes.POINT):
        """开启表面绘制并返回 HRESULT（DeviceContext 优先，回退 RenderTarget）

        成功后立即按 BeginDraw 返回的 ``updateOffset`` 预置 RT 变换，调用方
        此后以**表面绝对坐标**绘制即可（见 ``_apply_update_offset``）。
        """
        update_ptr = None if update_rect is None else ctypes.cast(byref(update_rect), c_void_p)
        hr = _call_com(
            surface,
            _SURFACE_BEGIN_DRAW,
            [c_long, c_void_p, POINTER(GUID), POINTER(c_void_p), POINTER(wintypes.POINT)],
            update_ptr,
            byref(IID_ID2D1DeviceContext),
            byref(rt),
            byref(offset),
        )
        if hr != 0 or not rt:
            logger.debug("[DComp] BeginDraw(DeviceContext) hr=0x%08X, trying RenderTarget", hr & 0xFFFFFFFF)
            hr = _call_com(
                surface,
                _SURFACE_BEGIN_DRAW,
                [c_long, c_void_p, POINTER(GUID), POINTER(c_void_p), POINTER(wintypes.POINT)],
                update_ptr,
                byref(IID_ID2D1RenderTarget),
                byref(rt),
                byref(offset),
            )
        if hr == 0 and rt:
            self._apply_update_offset(rt, update_rect, offset)
        return hr

    @staticmethod
    def _apply_update_offset(rt, update_rect, offset: wintypes.POINT) -> None:
        """按 ``updateOffset`` 预置 RT 变换（表面绝对坐标绘制的前提）

        ``IDCompositionSurface::BeginDraw`` 文档约定：应用必须把渲染图元
        变换为在返回的 ``updateOffset`` 处绘制 update 矩形；该偏移不一定
        等于请求矩形的左上角（DComp 可能把更新纹理放到表面可视区之外的
        临时区域），因此绝不能忽略。渲染器全程使用表面绝对坐标，故预置
        变换为 ``translate(updateOffset − 请求矩形原点)``（updateRect=NULL
        的整表面更新请求原点取 (0,0)）。

        变换在 ``D2DGraphicsContext`` 构造前设置：构造器会读取 RT 实际
        变换作为镜像初值，保证 save/restore 栈与 RT 状态一致。
        """
        if update_rect is None:
            tx = float(offset.x)
            ty = float(offset.y)
        else:
            tx = float(offset.x - update_rect.left)
            ty = float(offset.y - update_rect.top)
        if tx == 0.0 and ty == 0.0:
            return
        d2d_rt_set_transform(rt, D2D1_MATRIX_3X2_F(1.0, 0.0, 0.0, 1.0, tx, ty))

    def _to_surface_update_rect(self, rect: Rect, scale: float, width: int, height: int):
        """逻辑脏区 → 表面 updateRect（物理像素，保守外扩 + 钳制）

        抗锯齿边缘补偿：外扩 ``_DAMAGE_PAD_PX`` 物理像素；近似覆盖整表面
        （≥ 60%）时返回 None（整表面更新更省，避免收益倒挂）。
        """
        if width <= 0 or height <= 0:
            return None
        pad = _DAMAGE_PAD_PX
        x0 = math.floor(rect.x * scale) - pad
        y0 = math.floor(rect.y * scale) - pad
        x1 = math.ceil((rect.x + rect.width) * scale) + pad
        y1 = math.ceil((rect.y + rect.height) * scale) + pad
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(width, x1)
        y1 = min(height, y1)
        if x1 <= x0 or y1 <= y0:
            return None
        if (x1 - x0) * (y1 - y0) >= _DAMAGE_FULL_THRESHOLD * width * height:
            return None
        return wintypes.RECT(x0, y0, x1, y1)

    def end_paint_layer(self, window_handle, layer_token, context: IGraphicsContext):
        """结束指定视觉组的表面绘制并清除其待重绘状态（提呈由 end_layered_frame 统一）"""
        assert_ui_thread(self, "end_paint_layer")
        comp = self._compositions.get(window_handle)
        if isinstance(context, D2DGraphicsContext):
            if getattr(context, "_dcomp_update_clipped", False):
                context._dcomp_update_clipped = False
                context.restore_clip()
            context.dispose()
        if comp is None:
            return
        layer = comp.layers.get(layer_token)
        if layer is None or not layer.surface:
            return
        hr = _call_com(layer.surface, _SURFACE_END_DRAW, [c_long])
        if is_device_lost_hresult(hr):
            # 设备丢失：单层资源无法单独恢复，整条设备链与全部表面下一帧重建
            logger.error("[DComp] EndDraw device lost (layer %s): 0x%08X", layer_token, hr & 0xFFFFFFFF)
            self._handle_device_lost(window_handle, f"EndDraw(layer={layer_token})")
            return
        if hr != 0:
            # 表面失效：丢弃该组资源（下一帧声明重建），不让错误累积
            logger.warning("[DComp] EndDraw failed (layer %s): 0x%08X", layer_token, hr & 0xFFFFFFFF)
            self._destroy_layer(window_handle, comp, layer_token)
            if layer_token in comp.layer_order:
                comp.layer_order.remove(layer_token)
            return

        if not layer.content_set:
            # 首次完整更新完成后才把表面挂到视觉节点（官方示例顺序：
            # CreateSurface → 初始 BeginDraw/EndDraw → SetContent → Commit）
            hr = _call_com(layer.visual, _VISUAL_SET_CONTENT, [c_long, c_void_p], layer.surface)
            if hr == 0:
                layer.content_set = True
            else:
                logger.warning("[DComp] SetContent (layer %s) failed: 0x%08X", layer_token, hr & 0xFFFFFFFF)

        layer.pending = False
        layer.pending_full = False
        layer.pending_rect = None

    def end_layered_frame(self, window_handle):
        """结束分层帧：Commit 合成 + EndPaint 验证重绘区域 + 帧统计

        本帧唯一一次 Commit：入队的视觉树结构变更与表面内容更新在此原子
        生效（「单帧单次提交不变量」，见模块 docstring）。
        """
        assert_ui_thread(self, "end_layered_frame")
        hwnd = window_handle

        current_time = time.perf_counter()
        if self._frame_start_time > 0:
            self._last_frame_time = current_time - self._frame_start_time
            if self._last_frame_time > 0:
                self._fps = 1.0 / self._last_frame_time

        device_lost = False
        try:
            if hwnd in self._compositions and self._device_bundle is not None:
                hr = _call_com(self._device_bundle.dcomp_device, _DC2_COMMIT, [c_long])
                if is_device_lost_hresult(hr):
                    logger.error("[DComp] Commit device lost: 0x%08X", hr & 0xFFFFFFFF)
                    device_lost = True
                elif hr != 0:
                    logger.warning("[DComp] Commit failed: 0x%08X", hr & 0xFFFFFFFF)
        finally:
            # EndPaint 必须执行：否则重绘区域无法验证，WM_PAINT 会反复触发
            if hwnd in self._frame_active:
                self._frame_active.discard(hwnd)
                ps = self._paint_structs.pop(hwnd, None)
                if ps is not None:
                    user32.EndPaint(hwnd, byref(ps))

        if device_lost:
            # 恢复必须在 EndPaint 之后：cleanup 会释放 paint struct 与合成资源
            self._handle_device_lost(hwnd, "Commit")

    # ==================== 资源管理 ====================

    def _ensure_composition(self, window_handle) -> Optional[_WindowComposition]:
        """获取/创建窗口的合成目标与根视觉（设备链进程级共享）"""
        comp = self._compositions.get(window_handle)
        if comp is not None:
            return comp

        if self._device_bundle is None:
            return None
        dcomp_device = self._device_bundle.dcomp_device
        target = c_void_p()
        hr = _call_com(
            dcomp_device,
            _DCD_CREATE_TARGET_FOR_HWND,
            [c_long, wintypes.HWND, wintypes.BOOL, POINTER(c_void_p)],
            window_handle,
            True,
            byref(target),
        )
        if hr != 0 or not target:
            logger.error("[DComp] CreateTargetForHwnd failed: 0x%08X", hr & 0xFFFFFFFF)
            return None

        root_visual = c_void_p()
        hr = _call_com(dcomp_device, _DC2_CREATE_VISUAL, [c_long, POINTER(c_void_p)], byref(root_visual))
        if hr != 0 or not root_visual:
            logger.error("[DComp] CreateVisual (root) failed: 0x%08X", hr & 0xFFFFFFFF)
            com_release(target)
            return None

        try:
            _call_com(target, _TARGET_SET_ROOT, [c_long, c_void_p], root_visual)
            # 根视觉单独提呈：结构建立与后续子视觉挂载分批提交，避免依赖
            # 同一未提交批次内的操作顺序语义
            _call_com(dcomp_device, _DC2_COMMIT, [c_long])
        except Exception as e:
            logger.error("[DComp] SetRoot failed: %s", e)
            com_release(root_visual)
            com_release(target)
            return None

        # 客户区物理尺寸
        client_rect = wintypes.RECT()
        user32.GetClientRect(window_handle, byref(client_rect))
        comp = _WindowComposition()
        comp.surface_size = (client_rect.right - client_rect.left, client_rect.bottom - client_rect.top)
        comp.target = target
        comp.root_visual = root_visual
        self._compositions[window_handle] = comp
        logger.info("[DComp] Composition target created for window %s", window_handle)
        return comp

    def _check_size_change(self, window_handle, comp: _WindowComposition) -> bool:
        """检查客户区尺寸变化；变化时丢弃全部组表面（下一帧声明按新尺寸重建）

        重建后的表面天然 pending（首绘），因此不会出现未重绘的空白组。
        丢弃只入队（``RemoveAllVisuals``），由 ``end_layered_frame`` 与新建
        表面内容一并单次提交——旧帧内容保持显示直至新表面就绪，避免 resize
        期间提交空树闪白（见模块 docstring「单帧单次提交不变量」）。
        """
        client_rect = wintypes.RECT()
        user32.GetClientRect(window_handle, byref(client_rect))
        size = (client_rect.right - client_rect.left, client_rect.bottom - client_rect.top)
        if size == comp.surface_size:
            return False
        comp.surface_size = size
        if comp.layers:
            self._drop_all_layers(window_handle, comp)
        return True

    def _create_layer(self, comp: _WindowComposition, layer_token) -> Optional[_LayerState]:
        """创建视觉组的表面 + 视觉节点（BGRA8 预乘 alpha，整窗尺寸）"""
        width, height = comp.surface_size
        if width <= 0 or height <= 0:
            # 窗口尚不可见（最小化/尺寸为零）：延迟到下次绘制
            return None
        if self._device_bundle is None:
            return None

        surface = c_void_p()
        hr = _call_com(
            self._device_bundle.dcomp_device,
            _DC2_CREATE_SURFACE,
            [c_long, c_uint, c_uint, c_uint, c_uint, POINTER(c_void_p)],
            width,
            height,
            DXGI_FORMAT_B8G8R8A8_UNORM,
            D2D1_ALPHA_MODE_PREMULTIPLIED,
            byref(surface),
        )
        if hr != 0 or not surface:
            logger.warning("[DComp] CreateSurface (layer %s) failed: 0x%08X", layer_token, hr & 0xFFFFFFFF)
            return None

        visual = c_void_p()
        hr = _call_com(
            self._device_bundle.dcomp_device, _DC2_CREATE_VISUAL, [c_long, POINTER(c_void_p)], byref(visual)
        )
        if hr != 0 or not visual:
            logger.warning("[DComp] CreateVisual (layer %s) failed: 0x%08X", layer_token, hr & 0xFFFFFFFF)
            com_release(surface)
            return None
        # SetContent 延迟到表面首次 BeginDraw/EndDraw 完成后（见 end_paint_layer），
        # 避免"内容引用先于初始像素建立"导致的视觉不显示
        layer = _LayerState()
        layer.surface = surface
        layer.visual = visual
        return layer

    def _get_layer_brushes(self, window_handle, layer_token) -> dict:
        """获取或创建指定视觉组的 brush 缓存字典（brush 绑定组表面 RT）"""
        per_window = self._layer_brushes.get(window_handle)
        if per_window is None:
            per_window = {}
            self._layer_brushes[window_handle] = per_window
        brushes = per_window.get(layer_token)
        if brushes is None:
            brushes = {}
            per_window[layer_token] = brushes
        return brushes

    def _release_layer_brushes(self, window_handle, layer_token):
        """释放指定视觉组的 brush 缓存（组表面重建/销毁时必须调用）"""
        per_window = self._layer_brushes.get(window_handle)
        if not per_window:
            return
        brushes = per_window.pop(layer_token, None)
        if brushes:
            for b in brushes.values():
                com_release(b)
        if not per_window:
            self._layer_brushes.pop(window_handle, None)

    def _release_composition_data(self, comp: _WindowComposition):
        """释放窗口合成目标与根视觉（设备链进程级共享，不在此释放）"""
        com_release(comp.root_visual)
        com_release(comp.target)
        comp.root_visual = None
        comp.target = None

    def _discard_composition(self, window_handle, *, preserve_paint_state: bool = False):
        """释放单窗口的分层资源与父类 DC 渲染资源

        Args:
            preserve_paint_state: 设备丢失恢复时为 True——当前帧的
                ``BeginPaint`` 尚未 ``EndPaint``，必须保留 paint struct 与
                ``_frame_active`` 标记，否则 ``end_layered_frame`` 无法收尾。
        """
        ps = None
        frame_active = False
        if preserve_paint_state:
            ps = self._paint_structs.get(window_handle)
            frame_active = window_handle in self._frame_active

        comp = self._compositions.pop(window_handle, None)
        if comp is not None:
            for token in list(comp.layers.keys()):
                self._destroy_layer(window_handle, comp, token)
            self._release_composition_data(comp)
        per_window = self._layer_brushes.pop(window_handle, None)
        if per_window:
            for brushes in per_window.values():
                for b in brushes.values():
                    com_release(b)
        self._frame_active.discard(window_handle)
        super().cleanup(window_handle)

        if preserve_paint_state:
            if ps is not None:
                self._paint_structs[window_handle] = ps
            if frame_active:
                self._frame_active.add(window_handle)

    def cleanup(self, window_handle):
        """清理指定窗口的全部分层资源（窗口销毁/渲染目标重建时调用）"""
        assert_ui_thread(self, "cleanup")
        self._discard_composition(window_handle)

    # ==================== 设备丢失恢复 ====================

    def _drop_all_compositions(self, preserve_hwnd=None):
        """丢弃全部窗口的合成资源（设备链失效时调用）

        Args:
            preserve_hwnd: 该窗口当前帧的 BeginPaint 尚未收尾，保留其 paint 状态
        """
        for hwnd in list(self._compositions.keys()):
            self._discard_composition(hwnd, preserve_paint_state=(hwnd == preserve_hwnd))

    def _disable_layers(self, reason: str, window_handle=None) -> None:
        """永久降级到父类 D2D 单层渲染（设备丢失恢复耗尽 / 重建失败）"""
        if getattr(self, "_layers_disabled", False):
            return
        self._layers_disabled = True
        self._drop_all_compositions(preserve_hwnd=window_handle)
        self._device_bundle = None
        # 位图缓存绑定已失效设备/表面资源域，降级后必须重新解码
        getattr(self, "_clear_bitmap_cache", lambda: None)()
        logger.error(
            "[DComp] Layered rendering disabled (%s); falling back to D2D single-layer rendering",
            reason,
        )

    def _ensure_device_bundle(self, window_handle=None) -> bool:
        """确保本实例持有有效的进程级设备链（丢失后下一帧重建）

        共享 bundle 被其他实例判定丢失并释放时（单窗口架构下罕见），
        本实例的合成资源同样失效：丢弃后重新获取新设备链。
        """
        if getattr(self, "_layers_disabled", False):
            return False

        shared = _shared_device_bundle_ref()
        if self._device_bundle is not None and self._device_bundle is not shared:
            logger.warning("[DComp] Shared device bundle was invalidated; dropping stale compositions")
            self._drop_all_compositions(preserve_hwnd=window_handle)
            self._device_bundle = None

        if self._device_bundle is None:
            bundle = _acquire_composition_device()
            if bundle is None:
                self._disable_layers("device bundle recreation failed", window_handle=window_handle)
                return False
            self._device_bundle = bundle
        return True

    def _handle_device_lost(self, window_handle, source: str) -> None:
        """设备丢失恢复：释放设备链与全部表面，下一帧重建并整窗重绘

        恢复频率受 ``_DEVICE_LOST_MAX_RECOVERIES`` / ``_DEVICE_LOST_RECOVERY_WINDOW``
        限制；超过后永久降级到 D2D 单层渲染，避免 GPU 持续失效时无限重建。
        """
        if getattr(self, "_layers_disabled", False):
            return

        logger.error(
            "[DComp] Device lost detected at %s; dropping device chain and all layered resources",
            source,
        )
        # 当前帧尚未 EndPaint：保留其 paint 状态，让 end_layered_frame 正常收尾
        self._drop_all_compositions(preserve_hwnd=window_handle)
        # 位图缓存绑定已失效的设备/表面资源域
        self._clear_bitmap_cache()

        bundle = self._device_bundle
        self._device_bundle = None
        if bundle is not None:
            invalidate_shared_device_bundle(bundle)

        now = time.monotonic()
        timestamps = [
            t
            for t in getattr(self, "_device_lost_timestamps", [])
            if now - t < _DEVICE_LOST_RECOVERY_WINDOW
        ]
        timestamps.append(now)
        self._device_lost_timestamps = timestamps

        if len(timestamps) > _DEVICE_LOST_MAX_RECOVERIES:
            self._disable_layers(
                f"device lost {len(timestamps)} times within {_DEVICE_LOST_RECOVERY_WINDOW:.0f}s"
            )
        # 异步请求整窗重绘（避免绘制期间重入 WM_PAINT）
        user32.InvalidateRect(window_handle, None, False)

    # ==================== 资源管理 ====================

    def shutdown(self):
        """释放本渲染器所有窗口的分层资源，然后归还父类持有的工厂引用

        进程级共享设备链不在此释放（可能被其他渲染器实例使用），
        由 ``shutdown_dcomp_shared()`` 在进程退出清理时统一释放。
        Direct2D/DirectWrite 工厂由 ``D2DRenderer.shutdown`` 按引用计数归还。
        """
        assert_ui_thread(self, "shutdown")
        if getattr(self, "_shutdown_done", False):
            return
        for hwnd in list(self._compositions.keys()):
            self.cleanup(hwnd)
        self._device_bundle = None
        super().shutdown()
        logger.info("[DComp] DirectComposition renderer shutdown complete")
