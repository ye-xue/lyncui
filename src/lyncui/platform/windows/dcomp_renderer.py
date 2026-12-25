"""DirectComposition 分层合成渲染器公开入口（T4.3 拆分后的兼容门面）

实现按职责拆分为：

- ``dcomp_com``：dcomp/d3d11 DLL、IID、vtable 槽位与 QueryInterface；
- ``dcomp_device``：进程级 D3D11/D2D/DComp 设备链（共享 + 设备丢失重建）；
- ``dcomp_layers``：``_LayerState`` / ``_WindowComposition``；
- ``dcomp_renderer_impl``：``DCompRenderer``（分层协议与合成提交）。

本模块保持原有导入面（``DCompRenderer`` / ``is_dcomp_available`` /
``_WindowComposition`` / ``_shared_device_bundle`` 等）；对模块属性的写入
（测试 monkeypatch 私有状态/函数）会同步转发到持有同名属性的子模块。
"""

import sys
import time  # noqa: F401  （测试通过 dcomp.time.monotonic 注入时钟）
from types import ModuleType

from . import dcomp_com, dcomp_device, dcomp_layers, dcomp_renderer_impl
from .d2d_renderer import (  # noqa: F401  （保持原有 re-export 面）
    PAINTSTRUCT_D2D,
    D2DGraphicsContext,
    D2DRenderer,
    com_release,
    user32,
)
from .dcomp_com import D3D11_AVAILABLE, DCOMP_AVAILABLE, is_dcomp_available
from .dcomp_device import (
    _acquire_composition_device,
    _create_composition_device,
    _DCompDeviceBundle,
    _shared_device_bundle_ref,
    invalidate_shared_device_bundle,
    shutdown_dcomp_shared,
)
from .dcomp_layers import _LayerState, _union_rect, _WindowComposition
from .dcomp_renderer_impl import DCompRenderer

_SUBMODULES = (dcomp_com, dcomp_device, dcomp_layers, dcomp_renderer_impl)


class _DCompFacadeModule(ModuleType):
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


sys.modules[__name__].__class__ = _DCompFacadeModule

__all__ = [
    "DCOMP_AVAILABLE",
    "D3D11_AVAILABLE",
    "DCompRenderer",
    "is_dcomp_available",
    "shutdown_dcomp_shared",
]
