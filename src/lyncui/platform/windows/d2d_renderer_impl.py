"""D2DRenderer 实现（T4.3 拆分）

DC Render Target（GDI 互操作）渲染器：BeginPaint → BindDC → BeginDraw →
EndDraw → EndPaint，硬件优先、BindDC 失败回退 WARP；RT/brush/位图缓存
的生命周期与设备丢失处理。进程级工厂由 ``d2d_com`` 管理。
"""

import time
from ctypes import byref, wintypes
from typing import Optional, Tuple

from ...core import Font, Rect
from ...core.logger import logger
from ...libs.lru_cache import LruCache
from ..rendering import IGraphicsContext, IRenderer
from . import d2d_com as _com
from .d2d_com import (
    D2D1_ALPHA_MODE_IGNORE,
    D2D1_FEATURE_LEVEL_DEFAULT,
    D2D1_PIXEL_FORMAT,
    D2D1_RENDER_TARGET_PROPERTIES,
    D2D1_RENDER_TARGET_TYPE_DEFAULT,
    D2D1_RENDER_TARGET_TYPE_SOFTWARE,
    D2DERR_RECREATE_TARGET,
    D2DERR_WRONG_RESOURCE_DOMAIN,
    DIRECT2D_AVAILABLE,
    DXGI_FORMAT_B8G8R8A8_UNORM,
    PAINTSTRUCT_D2D,
    acquire_direct2d_factories,
    com_release,
    d2d_dc_rt_bind_dc,
    d2d_factory_create_dc_render_target,
    d2d_rt_begin_draw,
    d2d_rt_end_draw,
    gdi32,
    is_device_lost_hresult,
    release_direct2d_factories,
    user32,
)
from .d2d_context import D2DGraphicsContext
from .d2d_image import _ImageKeyCache, _read_image_size
from .threading_support import assert_ui_thread, current_thread_id


class D2DRenderer(IRenderer):
    """Direct2D 渲染器实现

    使用 DC Render Target（GDI 互操作），兼容 Windows 7/8/10/11。
    通过 BeginPaint → BindDC → BeginDraw → EndDraw → EndPaint 流程，
    不依赖 DXGI swap chain，在禁用 Aero / 远程桌面等场景下均正常。
    """

    def __init__(self):
        if not DIRECT2D_AVAILABLE:
            raise RuntimeError("Direct2D is not available on this system")

        if not acquire_direct2d_factories():
            raise RuntimeError("Failed to initialize Direct2D")
        # 进程级工厂由本实例持有一份引用，shutdown 时归还（见 _release_process_factories）
        self._factories_acquired = True
        self._shutdown_done = False
        # UI 线程亲和性（debug 构建下关键绘制/生命周期方法会校验）
        self._ui_thread_id = current_thread_id()

        self._render_targets = {}
        self._last_size = {}
        self._paint_structs = {}
        self._bitmap_cache = {}

        # 图像位图缓存（cache_key -> (w, h, bitmap)）：位图绑定到当前 RT 的资源域，
        # RT 重建时必须与位图缓存一同清空（见 _clear_bitmap_cache）。
        self._image_bitmap_cache: dict = {}
        # 图像 key 生成器：路径按 (abspath, mtime) 失效，bytes 按内容指纹（持有强引用防 id 复用）
        self._image_key_cache = _ImageKeyCache()
        # 图像尺寸缓存（布局阶段 measure_image 使用，与 RT 无关，可跨 RT 复用）
        self._image_size_cache: LruCache = LruCache(max_size=256)

        # COM 资源缓存（跨帧复用，避免每帧重建）：
        # - _per_hwnd_brushes: 按窗口存储 brush（绑定到该窗口的 RT），
        #   RT 重建（尺寸变化/BindDC 失败/EndDraw 失败）时必须清空
        # - _shared_strokes: 工厂级 stroke style，跨窗口/跨 RT 共享
        # - _shared_text_formats: 工厂级 text format，跨窗口/跨 RT 共享
        # - _shared_text_layouts: 工厂级 text layout，跨窗口/跨 RT 共享
        #   LRU 限制条目数，淘汰时调用 com_release 释放
        self._per_hwnd_brushes: dict = {}
        self._shared_strokes: dict = {}
        self._shared_text_formats: dict = {}
        self._shared_text_layouts: LruCache = LruCache(max_size=1024, on_evict=com_release)

        # 测量专用上下文（无 RT）：text_format/text_layout 走工厂级共享缓存，
        # measure_text 直接委托，保证测量与绘制使用同一字重映射（_DWRITE_WEIGHT_MAP）。
        self._measure_context = D2DGraphicsContext(
            None,
            1.0,
            None,
            0,
            0,
            text_formats_cache=self._shared_text_formats,
            text_layouts_cache=self._shared_text_layouts,
        )

        self._frame_start_time = 0
        self._last_frame_time = 0
        self._draw_calls = 0
        self._fps = 0.0

        self._window_scales = {}

        # 按窗口记录渲染目标类型：True=软件(WARP), False=硬件(DEFAULT)
        # Win7 的 WARP 软件渲染不支持 DC Render Target 的 BindDC，
        # 因此不全局强制 WARP，而是按窗口动态选择（硬件优先，BindDC 失败则切换）
        self._rt_software = {}

    def set_window_scale_factor(self, window_handle, scale: float):
        self._window_scales[window_handle] = scale

    def _clear_bitmap_cache(self):
        for bmp in self._bitmap_cache.values():
            com_release(bmp)
        self._bitmap_cache.clear()
        # 图像位图同样绑定到旧 RT 的资源域，必须一并释放
        for _w, _h, bmp in self._image_bitmap_cache.values():
            com_release(bmp)
        self._image_bitmap_cache.clear()

    def _release_brushes_for_hwnd(self, window_handle):
        """释放指定窗口的 brush 缓存（绑定到该窗口的 RT，RT 重建时必须调用）"""
        brushes = self._per_hwnd_brushes.pop(window_handle, None)
        if brushes:
            for b in brushes.values():
                com_release(b)

    def _get_brushes_for_hwnd(self, window_handle) -> dict:
        """获取或创建指定窗口的 brush 缓存字典"""
        brushes = self._per_hwnd_brushes.get(window_handle)
        if brushes is None:
            brushes = {}
            self._per_hwnd_brushes[window_handle] = brushes
        return brushes

    def _create_render_target(self, dpi_scale, software=False):
        """创建 DC Render Target（GDI 互操作）

        所有平台统一策略：硬件优先，创建失败则回退 WARP。
        Win7 的 WARP 不支持 BindDC，因此硬件路径是首选。
        """
        actual_dpi = 96.0 * dpi_scale
        rt_type = D2D1_RENDER_TARGET_TYPE_SOFTWARE if software else D2D1_RENDER_TARGET_TYPE_DEFAULT
        rt_props = D2D1_RENDER_TARGET_PROPERTIES(
            rt_type,
            D2D1_PIXEL_FORMAT(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_IGNORE),
            actual_dpi,
            actual_dpi,
            0,
            D2D1_FEATURE_LEVEL_DEFAULT,
        )

        hr, rt = d2d_factory_create_dc_render_target(_com._d2d_factory, rt_props)
        if hr != 0 and not software:
            logger.warning("[D2D] DC hardware target failed (0x%08X), trying WARP", hr & 0xFFFFFFFF)
            rt_props.type = D2D1_RENDER_TARGET_TYPE_SOFTWARE
            hr, rt = d2d_factory_create_dc_render_target(_com._d2d_factory, rt_props)
        if hr != 0:
            raise RuntimeError(f"CreateDCRenderTarget failed: 0x{hr & 0xFFFFFFFF:08X}")
        return rt

    def begin_paint(self, window_handle) -> IGraphicsContext:
        assert_ui_thread(self, "begin_paint")
        self._frame_start_time = time.perf_counter()
        self._draw_calls = 0

        ps = PAINTSTRUCT_D2D()
        hdc = user32.BeginPaint(window_handle, byref(ps))
        self._paint_structs[window_handle] = ps

        # 所有返回路径共享的上下文资源参数（避免各错误分支漏参/缩进漂移）
        context_kwargs = {
            "bitmap_cache": self._bitmap_cache,
            "strokes_cache": self._shared_strokes,
            "text_formats_cache": self._shared_text_formats,
            "text_layouts_cache": self._shared_text_layouts,
            "image_cache": self._image_bitmap_cache,
            "image_key_cache": self._image_key_cache,
        }

        client_rect = wintypes.RECT()
        user32.GetClientRect(window_handle, byref(client_rect))
        width = client_rect.right - client_rect.left
        height = client_rect.bottom - client_rect.top

        if width <= 0 or height <= 0:
            self._abort_paint(window_handle, ps)
            return D2DGraphicsContext(None, 1.0, window_handle, 0, 0, **context_kwargs)

        system_dpi_scale = self._get_system_dpi_scale(window_handle)
        custom_scale = self._window_scales.get(window_handle, 1.0)
        final_scale = system_dpi_scale * custom_scale

        _current_key = (width, height, system_dpi_scale)
        last_key = self._last_size.get(window_handle)
        if last_key != _current_key:
            if rt := self._render_targets.pop(window_handle, None):
                com_release(rt)
            # RT 重建：旧 brush 绑定到已销毁的 RT，必须释放
            self._release_brushes_for_hwnd(window_handle)
            # RT 重建：位图缓存绑定到旧 RT 的资源域，绘制到新 RT 会报
            # D2DERR_WRONG_RESOURCE_DOMAIN (0x88990015)，必须一并清空
            self._clear_bitmap_cache()
            self._last_size[window_handle] = _current_key

        if window_handle not in self._render_targets:
            software = self._rt_software.get(window_handle, False)
            try:
                rt = self._create_render_target(system_dpi_scale, software=software)
                self._render_targets[window_handle] = rt
            except Exception as e:
                logger.error("[D2D] Create render target failed: %s", e)
                self._abort_paint(window_handle, ps)
                return D2DGraphicsContext(None, final_scale, window_handle, width, height, **context_kwargs)

        rt = self._render_targets[window_handle]

        hr_bind = d2d_dc_rt_bind_dc(rt, hdc, client_rect)
        if hr_bind != 0:
            # BindDC 失败：释放当前 RT，切换渲染类型后重试
            current_sw = self._rt_software.get(window_handle, False)
            next_sw = not current_sw
            logger.warning(
                "[D2D] BindDC failed (0x%08X) with %s, trying %s",
                hr_bind & 0xFFFFFFFF,
                "WARP" if current_sw else "hardware",
                "hardware" if current_sw else "WARP",
            )
            try:
                d2d_rt_end_draw(rt)
            except Exception:
                pass
            self._render_targets.pop(window_handle, None)
            com_release(rt)
            # RT 即将重建：释放旧 brush 与位图缓存（绑定到旧 RT 的资源域）
            self._release_brushes_for_hwnd(window_handle)
            self._clear_bitmap_cache()

            # 用另一种渲染类型重试
            try:
                rt = self._create_render_target(system_dpi_scale, software=next_sw)
                hr_bind2 = d2d_dc_rt_bind_dc(rt, hdc, client_rect)
                if hr_bind2 != 0:
                    logger.error(
                        "[D2D] BindDC still failed (0x%08X) after switching render type", hr_bind2 & 0xFFFFFFFF
                    )
                    com_release(rt)
                    self._abort_paint(window_handle, ps)
                    return D2DGraphicsContext(None, final_scale, window_handle, width, height, **context_kwargs)
                # 切换成功，记录新的渲染类型
                self._rt_software[window_handle] = next_sw
                self._render_targets[window_handle] = rt
                logger.info(
                    "[D2D] Switched to %s render target for window %s", "WARP" if next_sw else "hardware", window_handle
                )
            except Exception as e:
                logger.error("[D2D] Create render target failed after switching: %s", e)
                self._abort_paint(window_handle, ps)
                return D2DGraphicsContext(None, final_scale, window_handle, width, height, **context_kwargs)

        d2d_rt_begin_draw(rt)  # void, 不检查返回值；错误由 EndDraw 报告

        return D2DGraphicsContext(
            rt, final_scale, window_handle, width, height, custom_scale=custom_scale,
            brushes_cache=self._get_brushes_for_hwnd(window_handle),
            **context_kwargs,
        )

    def _abort_paint(self, window_handle, ps) -> None:
        """结束本次 BeginPaint 会话并移除 paint struct（绘制准备失败时使用）。"""
        user32.EndPaint(window_handle, byref(ps))
        self._paint_structs.pop(window_handle, None)

    def end_paint(self, window_handle, context: IGraphicsContext):
        assert_ui_thread(self, "end_paint")
        current_time = time.perf_counter()
        if self._frame_start_time > 0:
            self._last_frame_time = current_time - self._frame_start_time
            if self._last_frame_time > 0:
                self._fps = 1.0 / self._last_frame_time

        if isinstance(context, D2DGraphicsContext) and context.render_target:
            try:
                hr = d2d_rt_end_draw(context.render_target)
                if hr != 0:
                    err_code = hr & 0xFFFFFFFF
                    # 先恢复：RT/brush/位图缓存均绑定到失效的表面，必须重建
                    self._clear_bitmap_cache()
                    if rt := self._render_targets.pop(window_handle, None):
                        com_release(rt)
                    # RT 已销毁：旧 brush 失效，必须释放
                    self._release_brushes_for_hwnd(window_handle)

                    if err_code in (D2DERR_RECREATE_TARGET, D2DERR_WRONG_RESOURCE_DOMAIN):
                        # 窗口缩放/DPI 变化期间的预期状态：RT 表面已更换，
                        # 重建后立即重绘即可恢复，无需告警刷屏
                        logger.debug("[D2D] EndDraw returned 0x%08X (expected during resize), recreating RT", err_code)
                        # 异步标记脏区域（不用 UpdateWindow，避免 paint 期间重入 WM_PAINT），
                        # 下一帧用新 RT 重绘
                        user32.InvalidateRect(window_handle, None, False)
                    elif is_device_lost_hresult(err_code):
                        # 设备丢失：RT 已随设备失效，下一帧重建（硬件失败会自动回退 WARP）
                        logger.error(
                            "[D2D] Device lost (0x%08X); dropping render target and requesting full repaint",
                            err_code,
                        )
                        user32.InvalidateRect(window_handle, None, False)
                    else:
                        logger.warning("[D2D] EndDraw returned 0x%08X", err_code)
            except Exception as e:
                logger.error("[D2D] EndDraw exception: %s", e)

            context.dispose()

        if window_handle in self._paint_structs:
            ps = self._paint_structs.pop(window_handle)
            user32.EndPaint(window_handle, byref(ps))

    def invalidate(self, window_handle, rect: Optional[Rect] = None):
        """异步请求重绘（仅 InvalidateRect，不调用 UpdateWindow 绕过帧调度）"""
        assert_ui_thread(self, "invalidate")
        if rect:
            win_rect = wintypes.RECT(int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
            user32.InvalidateRect(window_handle, byref(win_rect), False)
        else:
            user32.InvalidateRect(window_handle, None, False)

    def get_client_rect(self, window_handle) -> Rect:
        win_rect = wintypes.RECT()
        user32.GetClientRect(window_handle, byref(win_rect))
        return Rect(
            x=win_rect.left, y=win_rect.top, width=win_rect.right - win_rect.left, height=win_rect.bottom - win_rect.top
        )

    def cleanup(self, window_handle):
        assert_ui_thread(self, "cleanup")
        if rt := self._render_targets.pop(window_handle, None):
            com_release(rt)
        # 释放该窗口的 brush 缓存（绑定到已销毁的 RT）
        self._release_brushes_for_hwnd(window_handle)
        self._last_size.pop(window_handle, None)
        self._paint_structs.pop(window_handle, None)
        self._rt_software.pop(window_handle, None)

    @staticmethod
    def _get_system_dpi_scale(window_handle):
        try:
            dpi = user32.GetDpiForWindow(window_handle)
            return dpi / 96.0
        except Exception:
            screen_hdc = user32.GetDC(None)
            try:
                dpi = gdi32.GetDeviceCaps(screen_hdc, 88)
                return dpi / 96.0 if dpi > 0 else 1.0
            finally:
                user32.ReleaseDC(None, screen_hdc)

    def create_measure_context(self, window_handle) -> IGraphicsContext:
        if rt := self._render_targets.get(window_handle):
            system_dpi_scale = self._get_system_dpi_scale(window_handle)
            custom_scale = self._window_scales.get(window_handle, 1.0)
            final_scale = system_dpi_scale * custom_scale
            return D2DGraphicsContext(
                rt, final_scale, window_handle, 0, 0, custom_scale=custom_scale, bitmap_cache=self._bitmap_cache,
                brushes_cache=self._get_brushes_for_hwnd(window_handle),
                strokes_cache=self._shared_strokes, text_formats_cache=self._shared_text_formats,
                text_layouts_cache=self._shared_text_layouts,
                image_cache=self._image_bitmap_cache, image_key_cache=self._image_key_cache,
            )
        # 无 RT 的 measure context 仍可复用工厂级 stroke/text_format 缓存
        return D2DGraphicsContext(
            None, 1.0, window_handle, 0, 0, bitmap_cache=self._bitmap_cache,
            strokes_cache=self._shared_strokes, text_formats_cache=self._shared_text_formats,
            text_layouts_cache=self._shared_text_layouts,
            image_cache=self._image_bitmap_cache, image_key_cache=self._image_key_cache,
        )

    def release_measure_context(self, window_handle, context: IGraphicsContext):
        if isinstance(context, D2DGraphicsContext):
            context.dispose()

    def get_performance_stats(self) -> dict:
        return {"fps": self._fps, "frame_time_ms": self._last_frame_time * 1000, "draw_calls": self._draw_calls}

    def _release_process_factories(self):
        """归还本实例持有的进程级工厂引用（幂等，可安全重复调用）。"""
        if getattr(self, "_factories_acquired", False):
            self._factories_acquired = False
            release_direct2d_factories()

    def shutdown(self):
        """释放本实例资源并归还进程级工厂引用（幂等）。

        工厂由进程内全部渲染器实例共享：只有最后一个实例调用 shutdown 时
        才真正释放（``release_direct2d_factories`` 内部引用计数）。
        """
        assert_ui_thread(self, "shutdown")
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True

        self._clear_bitmap_cache()
        # 释放所有窗口的 brush 缓存
        for hwnd in list(self._per_hwnd_brushes.keys()):
            self._release_brushes_for_hwnd(hwnd)
        # 释放共享的 stroke / text_format / text_layout 缓存（工厂级对象）
        for ss in self._shared_strokes.values():
            com_release(ss)
        self._shared_strokes.clear()
        for tf in self._shared_text_formats.values():
            com_release(tf)
        self._shared_text_formats.clear()
        # LruCache.clear() 会调用 on_evict(com_release) 释放每个 TextLayout
        self._shared_text_layouts.clear()
        for hwnd in list(self._render_targets.keys()):
            com_release(self._render_targets[hwnd])
        self._render_targets.clear()
        self._last_size.clear()
        self._release_process_factories()
        logger.info("[D2D] Direct2D renderer shutdown complete")

    def measure_text(self, text: str, font: Font) -> Tuple[float, float]:
        """测量文本尺寸（委托测量专用上下文；共享测量缓存与字重映射）"""
        return self._measure_context.measure_text(text, font)

    def measure_image(self, image_data) -> Tuple[float, float]:
        """测量图像自然尺寸（WIC 优先，BMP 头回退；结果按 key 缓存，与 RT 无关）"""
        cache_key = self._image_key_cache.key_for(image_data)
        if cache_key is not None:
            cached = self._image_size_cache.get(cache_key)
            if cached is not None:
                return cached

        result = _read_image_size(image_data)
        if cache_key is not None and result[0] > 0 and result[1] > 0:
            self._image_size_cache.set(cache_key, result)
        return result
