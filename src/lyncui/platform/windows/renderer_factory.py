"""Windows 渲染器工厂（延迟加载 D2D / DComp）

``platform/__init__.py`` 通过 ``PlatformRenderer`` 别名指向本工厂，供 UI 层
``Window`` 构造时调用。延迟到首次实例化才导入渲染器模块，允许用户在
``import lyncui`` 后、创建 Window 前进行配置。

渲染器选择（环境变量 ``LYNCUI_RENDERER``，须在创建 Window 前设置）：

- 未设置 / ``auto``：Win8.1+ 且 DComp 设备探测成功 → ``DCompRenderer``
  （DirectComposition 分层合成，按脏层局部重绘）；否则回退 ``D2DRenderer``
  （DC Render Target，Win7 兼容，单层整窗重绘）。
- ``dcomp``：强制 DirectComposition 分层渲染；不可用/初始化失败时显式报错。
- ``d2d``：强制 Direct2D DC 渲染器（单层路径，用于排查合成相关问题）。

两个渲染器共享同一套 Direct2D 文本测量 / 图像解码基础设施，输出效果一致；
分层合成的收益集中在浮层隔离场景（浮层内动画/光标闪烁不触发 base 层重绘）。
"""

from ...core.logger import logger
from ..hints import RENDERER, get_choice


class WindowsRendererFactory:
    """延迟加载的渲染器代理

    在首次实例化时选择渲染后端：
    分层合成（DCompRenderer）优先，失败按策略回退 DC 渲染器（D2DRenderer）。
    """

    def __new__(cls, *args, **kwargs):
        from .d2d_renderer import DIRECT2D_AVAILABLE, D2DRenderer

        if not DIRECT2D_AVAILABLE:
            raise RuntimeError(
                "Direct2D is not available on this system. "
                "lyncui requires Direct2D (Windows 7+ with Platform Update)."
            )

        mode = get_choice(RENDERER, ("auto", "dcomp", "d2d"), "auto")

        if mode in ("auto", "dcomp"):
            unavailable_reason = ""
            try:
                from .dcomp_renderer import DCompRenderer, is_dcomp_available

                if is_dcomp_available():
                    return DCompRenderer(*args, **kwargs)
                unavailable_reason = "requires Windows 8.1+ with dcomp.dll / D3D11"
            except Exception as e:
                # dcomp 强制模式：显式报错（便于定位配置问题）
                if mode == "dcomp":
                    raise
                logger.warning(
                    "[Renderer] DirectComposition renderer unavailable (%s), falling back to Direct2D DC renderer",
                    e,
                )
                return D2DRenderer(*args, **kwargs)

            if mode == "dcomp":
                raise RuntimeError(f"DirectComposition is not available ({unavailable_reason})")
            logger.info(
                "[Renderer] DirectComposition not available (%s), using Direct2D DC renderer",
                unavailable_reason,
            )

        return D2DRenderer(*args, **kwargs)
