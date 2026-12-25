"""DComp 进程级设备链（T4.3 拆分）

D3D11 设备（硬件优先、WARP 回退）→ IDXGIDevice → ID2D1Device →
IDCompositionDesktopDevice；进程内共享，支持设备丢失后重建。
"""

from ctypes import POINTER, byref, c_long, c_void_p
from typing import Optional, Tuple

from ...core.logger import logger
from . import d2d_renderer as _d2d_module
from .d2d_com import _call_com, com_release
from .dcomp_com import (
    _FACTORY1_CREATE_DEVICE,
    D3D11_AVAILABLE,
    D3D11_CREATE_DEVICE_BGRA_SUPPORT,
    D3D11_SDK_VERSION,
    D3D_DRIVER_TYPE_HARDWARE,
    D3D_DRIVER_TYPE_WARP,
    IID_ID2D1Factory1,
    IID_IDCompositionDesktopDevice,
    IID_IDXGIDevice,
    _query_interface,
    d3d11,
    dcomp,
    is_dcomp_available,
)


class _DCompDeviceBundle:
    """进程级 DirectComposition 设备链（窗口间共享，仅主线程使用）"""

    __slots__ = ("d3d_device", "dxgi_device", "d2d_device", "dcomp_device")

    def __init__(self):
        self.d3d_device = None
        self.dxgi_device = None
        self.d2d_device = None
        self.dcomp_device = None




# ==================== 设备链创建 ====================


def _create_d3d_device() -> Optional[Tuple[c_void_p, c_void_p]]:
    """创建 D3D11 设备并查询 IDXGIDevice（硬件优先，失败回退 WARP）

    Returns:
        (d3d_device, dxgi_device) 或 None
    """
    if not D3D11_AVAILABLE:
        return None
    for driver_type in (D3D_DRIVER_TYPE_HARDWARE, D3D_DRIVER_TYPE_WARP):
        d3d_device = c_void_p()
        hr = d3d11.D3D11CreateDevice(
            None,
            driver_type,
            None,
            D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            None,
            0,
            D3D11_SDK_VERSION,
            byref(d3d_device),
            None,
            None,
        )
        if hr != 0 or not d3d_device:
            logger.debug("[DComp] D3D11CreateDevice(driver=%s) failed: 0x%08X", driver_type, hr & 0xFFFFFFFF)
            continue
        dxgi_device = _query_interface(d3d_device, IID_IDXGIDevice)
        if dxgi_device is None:
            logger.debug("[DComp] IDXGIDevice query failed (driver=%s)", driver_type)
            com_release(d3d_device)
            continue
        return d3d_device, dxgi_device
    return None


# 进程级共享设备链：DComp 设备可服务多个窗口（每窗口一个 target），
# 大量 DCompRenderer 实例（测试/重建场景）共享同一设备，避免重复分配
# D3D11/D2D 设备耗尽进程资源（32 位进程地址空间尤为敏感）。
_shared_device_bundle: Optional[_DCompDeviceBundle] = None


def _acquire_composition_device() -> Optional[_DCompDeviceBundle]:
    """获取进程级共享 DirectComposition 设备链（懒创建；失败返回 None 并允许重试）"""
    global _shared_device_bundle
    if _shared_device_bundle is not None:
        return _shared_device_bundle
    _shared_device_bundle = _create_composition_device()
    return _shared_device_bundle


def _release_device_bundle(bundle: _DCompDeviceBundle) -> None:
    """释放设备链上的全部 COM 对象。"""
    com_release(bundle.dcomp_device)
    com_release(bundle.d2d_device)
    com_release(bundle.dxgi_device)
    com_release(bundle.d3d_device)
    logger.info("[DComp] Shared DirectComposition device released")


def shutdown_dcomp_shared():
    """释放进程级共享 DirectComposition 设备链（进程退出清理钩子调用；幂等）"""
    global _shared_device_bundle
    bundle = _shared_device_bundle
    if bundle is None:
        return
    _shared_device_bundle = None
    _release_device_bundle(bundle)


def invalidate_shared_device_bundle(bundle) -> bool:
    """设备丢失时丢弃进程级共享设备链（仅当全局仍指向该 bundle）

    下一个 DCompRenderer 帧经 ``_acquire_composition_device()`` 重建。
    返回是否真正释放（若其他实例已替换/释放该 bundle 则为 False）。

    Note:
        单窗口架构下每进程通常只有一个 DCompRenderer；若存在多个实例，
        其他实例在下一帧 ``_ensure_device_bundle`` 中会发现全局 bundle 已变更，
        丢弃自身失效的合成资源并重新获取新设备链。
    """
    global _shared_device_bundle
    if bundle is None or _shared_device_bundle is not bundle:
        return False
    _shared_device_bundle = None
    _release_device_bundle(bundle)
    return True


def _shared_device_bundle_ref() -> Optional[_DCompDeviceBundle]:
    """当前进程级共享设备链（仅供渲染器校验自身引用是否已失效）"""
    return _shared_device_bundle


def _create_composition_device() -> Optional[_DCompDeviceBundle]:
    """创建 DirectComposition 设备链（不绑定窗口）

    链路：ID2D1Factory → ID2D1Factory1 → CreateDevice(IDXGIDevice) → ID2D1Device
          → DCompositionCreateDevice2 → IDCompositionDesktopDevice
    """
    if not is_dcomp_available():
        return None
    # 共享 D2D 工厂可能被 shutdown_direct2d 释放过，此处确保已初始化
    _d2d_module.initialize_direct2d()
    factory = _d2d_module._d2d_factory
    if not factory:
        logger.error("[DComp] Direct2D factory not initialized")
        return None

    factory1 = _query_interface(factory, IID_ID2D1Factory1)
    if factory1 is None:
        logger.warning("[DComp] ID2D1Factory1 not available")
        return None

    d3d_devices = _create_d3d_device()
    if d3d_devices is None:
        com_release(factory1)
        logger.warning("[DComp] No usable D3D11 device (hardware/WARP both failed)")
        return None
    d3d_device, dxgi_device = d3d_devices

    d2d_device = c_void_p()
    hr = 0
    try:
        hr = _call_com(
            factory1,
            _FACTORY1_CREATE_DEVICE,
            [c_long, c_void_p, POINTER(c_void_p)],
            dxgi_device,
            byref(d2d_device),
        )
    finally:
        com_release(factory1)
    if hr != 0 or not d2d_device:
        com_release(dxgi_device)
        com_release(d3d_device)
        logger.warning("[DComp] ID2D1Factory1::CreateDevice failed: 0x%08X", hr & 0xFFFFFFFF)
        return None

    dcomp_device = c_void_p()
    hr = dcomp.DCompositionCreateDevice2(d2d_device, byref(IID_IDCompositionDesktopDevice), byref(dcomp_device))
    if hr != 0 or not dcomp_device:
        com_release(d2d_device)
        com_release(dxgi_device)
        com_release(d3d_device)
        logger.warning("[DComp] DCompositionCreateDevice2 failed: 0x%08X", hr & 0xFFFFFFFF)
        return None

    bundle = _DCompDeviceBundle()
    bundle.d3d_device = d3d_device
    bundle.dxgi_device = dxgi_device
    bundle.d2d_device = d2d_device
    bundle.dcomp_device = dcomp_device
    return bundle


