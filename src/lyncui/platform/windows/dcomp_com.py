"""DirectComposition COM 绑定（T4.3 拆分）

dcomp/d3d11 DLL 加载、IID、vtable 槽位、能力探测与 QueryInterface 辅助。
"""

from ctypes import POINTER, byref, c_long, c_uint, c_void_p, windll
from typing import Optional

from ...core.logger import logger
from .d2d_com import _WIN81_PLUS, GUID, _call_com

# ==================== DLL 加载 ====================

try:
    dcomp = windll.dcomp
    DCOMP_AVAILABLE = True
except Exception:
    dcomp = None  # type: ignore[assignment]
    DCOMP_AVAILABLE = False
    logger.warning("DirectComposition DLL (dcomp.dll) not available")

try:
    d3d11 = windll.d3d11
    D3D11_AVAILABLE = True
except Exception:
    d3d11 = None  # type: ignore[assignment]
    D3D11_AVAILABLE = False
    logger.warning("D3D11 DLL (d3d11.dll) not available")

# ==================== IID（dcomp.h / d2d1_1.h） ====================

IID_IDCompositionDesktopDevice = GUID.from_string("{5F4633FE-1E08-4CB8-8C75-CE24333F5602}")
IID_ID2D1RenderTarget = GUID.from_string("{2cd90694-12e2-11dc-9fed-001143a055f9}")
IID_ID2D1DeviceContext = GUID.from_string("{e8f7fe7a-191c-466d-ad95-975678bda998}")
IID_ID2D1Factory1 = GUID.from_string("{bb12d362-daee-4b9a-aa1d-14ba401cfa1f}")
IID_IDXGIDevice = GUID.from_string("{54ec77fa-1377-44e6-8c32-88fd5f44c84c}")

if DCOMP_AVAILABLE:
    dcomp.DCompositionCreateDevice2.argtypes = [c_void_p, POINTER(GUID), POINTER(c_void_p)]
    dcomp.DCompositionCreateDevice2.restype = c_long

if D3D11_AVAILABLE:
    d3d11.D3D11CreateDevice.argtypes = [
        c_void_p,  # IDXGIAdapter*
        c_uint,  # D3D_DRIVER_TYPE
        c_void_p,  # HMODULE Software
        c_uint,  # UINT Flags
        c_void_p,  # const D3D_FEATURE_LEVEL*
        c_uint,  # UINT FeatureLevels
        c_uint,  # UINT SDKVersion
        POINTER(c_void_p),  # ID3D11Device**
        c_void_p,  # D3D_FEATURE_LEVEL*
        c_void_p,  # ID3D11DeviceContext**
    ]
    d3d11.D3D11CreateDevice.restype = c_long

# ==================== 常量 ====================

D3D_DRIVER_TYPE_HARDWARE = 1
D3D_DRIVER_TYPE_WARP = 5
D3D11_SDK_VERSION = 7
D3D11_CREATE_DEVICE_BGRA_SUPPORT = 0x20

# 脏区部分更新策略（渲染器内部）：
_DAMAGE_PAD_PX = 3  # updateRect 外扩（物理像素，抗锯齿边缘补偿）
_DAMAGE_FULL_THRESHOLD = 0.6  # 脏区覆盖 ≥ 该比例时退化为整表面更新

# 设备丢失恢复上限：时间窗内超过该次数则永久降级到 D2D 单层渲染，
# 避免 GPU 持续失效时每帧无限重建设备链。
_DEVICE_LOST_MAX_RECOVERIES = 3
_DEVICE_LOST_RECOVERY_WINDOW = 10.0

# ==================== COM vtable 槽位 ====================
# 槽位 = IUnknown(0~2) 之后的顺序号，来源见注释所指头文件。

# IDCompositionDevice2（dcomp.h）
_DC2_COMMIT = 3
_DC2_CREATE_VISUAL = 6
_DC2_CREATE_SURFACE = 8
# IDCompositionDesktopDevice（dcomp.h，附加槽位从 24 起）
_DCD_CREATE_TARGET_FOR_HWND = 24
# IDCompositionVisual（dcomp.h）
_VISUAL_SET_CONTENT = 15
_VISUAL_ADD_VISUAL = 16
_VISUAL_REMOVE_ALL_VISUALS = 18
# IDCompositionTarget（dcomp.h）
_TARGET_SET_ROOT = 3
# IDCompositionSurface（dcomp.h）
_SURFACE_BEGIN_DRAW = 3
_SURFACE_END_DRAW = 4
# ID2D1Factory1（d2d1_1.h，附加槽位从 17 起）
_FACTORY1_CREATE_DEVICE = 17
# IUnknown
_IUNKNOWN_QUERY_INTERFACE = 0


def is_dcomp_available() -> bool:
    """DirectComposition 分层合成在当前系统是否可用（Win8.1+ 且依赖 DLL 可加载）"""
    return _WIN81_PLUS and DCOMP_AVAILABLE and D3D11_AVAILABLE


def _query_interface(com_obj, iid: GUID) -> Optional[c_void_p]:
    """COM QueryInterface 辅助：成功返回接口指针，失败返回 None"""
    out = c_void_p()
    hr = _call_com(
        com_obj,
        _IUNKNOWN_QUERY_INTERFACE,
        [c_long, POINTER(GUID), POINTER(c_void_p)],
        byref(iid),
        byref(out),
    )
    if hr != 0 or not out:
        return None
    return out


