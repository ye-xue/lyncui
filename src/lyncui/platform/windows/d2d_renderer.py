"""Direct2D 渲染器公开入口（T4.3 拆分后的兼容门面）

实现按职责拆分为：

- ``d2d_com``：DLL 加载、GUID/结构体/vtable、COM 调用封装、D2D/DWrite/WIC
  扁平 API、DXGI 错误码、进程级工厂引用计数；
- ``d2d_path``：``D2DPath``；
- ``d2d_image``：WIC 图像解码、BMP 回退与 ``_ImageKeyCache``；
- ``d2d_context``：``D2DGraphicsContext``（绘制/测量/缓存/变换）；
- ``d2d_renderer_impl``：``D2DRenderer``（DC Render Target 生命周期）。

本模块保持原有导入面（``from lyncui.platform.windows.d2d_renderer import X``）
不变：公开名字通过显式导入或 ``__getattr__`` 从子模块解析；对模块属性的
写入（测试 monkeypatch 私有函数/可变状态）会同步转发到包含同名属性的
所有子模块，确保内部实现读取到补丁值。
"""

import sys
from types import ModuleType

from . import d2d_com, d2d_context, d2d_image, d2d_path, d2d_renderer_impl
from .d2d_com import (
    DIRECT2D_AVAILABLE,
    acquire_direct2d_factories,
    initialize_direct2d,
    is_device_lost_hresult,
    release_direct2d_factories,
    shutdown_direct2d,
)
from .d2d_context import D2DGraphicsContext
from .d2d_path import D2DPath
from .d2d_renderer_impl import D2DRenderer

_SUBMODULES = (d2d_com, d2d_image, d2d_path, d2d_context, d2d_renderer_impl)


class _D2DFacadeModule(ModuleType):
    """兼容门面：读取回退到子模块，写入同步到所有持有同名属性的子模块。"""

    def __getattr__(self, name):
        for module in _SUBMODULES:
            try:
                return getattr(module, name)
            except AttributeError:
                continue
        raise AttributeError(f"module {self.__name__!r} has no attribute {name!r}")

    def __setattr__(self, name, value):
        forwarded = False
        for module in _SUBMODULES:
            if name in vars(module):
                setattr(module, name, value)
                forwarded = True
        if forwarded:
            # 不保留门面自身副本：内部实现更新可变状态后，读取仍能看到最新值
            self.__dict__.pop(name, None)
        else:
            super().__setattr__(name, value)


sys.modules[__name__].__class__ = _D2DFacadeModule

__all__ = [
    "DIRECT2D_AVAILABLE",
    "D2DGraphicsContext",
    "D2DPath",
    "D2DRenderer",
    "acquire_direct2d_factories",
    "initialize_direct2d",
    "is_device_lost_hresult",
    "release_direct2d_factories",
    "shutdown_direct2d",
]
