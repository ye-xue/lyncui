"""Direct2D / DirectWrite / WIC COM 绑定与进程级工厂管理（T4.3 拆分）

包含：DLL 加载、GUID/结构体/vtable 偏移、COM 调用封装、D2D/DWrite/WIC
扁平 API、DXGI 错误码、进程级工厂引用计数。纯绑定层，不含绘制逻辑。

``d2d_renderer`` 仍是公开入口（兼容门面）；测试对 ``d2d_renderer.<name>``
的 monkeypatch 会转发到本模块（见 ``d2d_renderer._D2DFacadeModule``）。
"""

import ctypes
import sys
import threading
from ctypes import (
    POINTER,
    WINFUNCTYPE,
    Structure,
    byref,
    c_double,
    c_float,
    c_int,
    c_long,
    c_ubyte,
    c_uint,
    c_ulong,
    c_ulonglong,
    c_ushort,
    c_void_p,
    create_unicode_buffer,
    windll,
    wintypes,
)
from ctypes import (
    cast as ctypes_cast,
)
from typing import Final

from ...core import Font
from ...core.logger import logger
from ...libs.lru_cache import LruCache

# ==================== 全局常量 ====================
_WIN81_PLUS = sys.getwindowsversion()[:2] >= (6, 3)

# DWrite font weight 映射表（缓存 int→DWRITE_FONT_WEIGHT 转换）
# key: font.weight, value: DWRITE_FONT_WEIGHT_xxx
_DWRITE_WEIGHT_MAP = {
    w: (400 if w < 500 else 500 if w < 600 else 600 if w < 700 else 700 if w < 900 else 900) for w in range(0, 1001)
}

# ==================== 文本测量缓存 ====================
_MEASURE_CACHE_MAX = 2048
_measure_cache = LruCache(max_size=_MEASURE_CACHE_MAX)


def _make_measure_key(text: str, font: Font) -> tuple:
    """生成文本测量缓存 key"""
    return (
        text,
        font.family,
        font.size,
        font.weight,
        font.italic,
        font.underline,
        font.strikeout,
        font.tabular,
    )


# ==================== Windows DLL加载 ====================

user32 = windll.user32
gdi32 = windll.gdi32

# 64位兼容：BeginPaint/EndPaint 的 argtypes 和 restype
user32.BeginPaint.argtypes = [wintypes.HWND, c_void_p]
user32.BeginPaint.restype = wintypes.HDC
user32.EndPaint.argtypes = [wintypes.HWND, c_void_p]
user32.EndPaint.restype = wintypes.BOOL

try:
    d2d1 = windll.d2d1
    D2D1_AVAILABLE = True
except Exception:
    D2D1_AVAILABLE = False
    logger.warning("Direct2D DLL not available")

try:
    dwrite = windll.dwrite
    DWRITE_AVAILABLE = True
except Exception:
    DWRITE_AVAILABLE = False
    logger.warning("DirectWrite DLL not available")

DIRECT2D_AVAILABLE = D2D1_AVAILABLE and DWRITE_AVAILABLE


# ==================== COM 基础设施 ====================


class GUID(Structure):
    _fields_ = [
        ("Data1", c_ulong),
        ("Data2", c_ushort),
        ("Data3", c_ushort),
        ("Data4", c_ubyte * 8),
    ]

    @classmethod
    def from_string(cls, s):
        s = s.strip("{}")
        parts = s.split("-")
        data1 = int(parts[0], 16)
        data2 = int(parts[1], 16)
        data3 = int(parts[2], 16)
        data4_bytes = bytes.fromhex(parts[3] + parts[4])
        data4_arr = (c_ubyte * 8)(*data4_bytes)
        return cls(data1, data2, data3, data4_arr)


IID_ID2D1Factory = GUID.from_string("{06152247-6f50-465a-9245-118bfd3b6007}")
IID_IDWriteFactory = GUID.from_string("{b859ee5a-d838-4b5b-a2e8-1adc7d93db48}")

# WIC（Windows Imaging Component）：用于 PNG/JPEG/BMP/GIF/TIFF 等图像解码
CLSID_WICImagingFactory = GUID.from_string("{CACAF262-9370-4615-A13B-9F5539DA4C0A}")
IID_IWICImagingFactory = GUID.from_string("{EC5EC8A9-C395-4314-9C77-54D7A935FF70}")
# 预乘 alpha 的 32bpp BGRA（与 D2D1_ALPHA_MODE_PREMULTIPLIED 位图属性匹配）
GUID_WICPixelFormat32bppPBGRA = GUID.from_string("{6FDDC324-4E03-4BFE-B185-3D77768DC910}")

if D2D1_AVAILABLE:
    d2d1.D2D1CreateFactory.argtypes = [c_uint, POINTER(GUID), c_void_p, POINTER(c_void_p)]
    d2d1.D2D1CreateFactory.restype = c_long

if DWRITE_AVAILABLE:
    dwrite.DWriteCreateFactory.argtypes = [c_uint, POINTER(GUID), POINTER(c_void_p)]
    dwrite.DWriteCreateFactory.restype = c_long


def _get_vtable(com_obj, offset):
    """获取 COM 对象 vtable 中的函数指针

    COM 对象内存布局：
    [vtable_ptr] → [func0, func1, func2, ...]

    Args:
        com_obj: COM 对象指针 (c_void_p)
        offset: vtable 中的偏移（从0开始，每个槽位占8字节 x64 / 4字节 x86）

    Returns:
        函数指针 (c_void_p)
    """
    if not com_obj:
        return None
    vtable_ptr = ctypes.cast(com_obj, POINTER(c_void_p))[0]
    func_ptr = ctypes.cast(vtable_ptr, POINTER(c_void_p))[offset]
    return func_ptr


# ==================== COM 方法调用缓存 ====================
# 缓存 WINFUNCTYPE 类型对象和 cast 后的可调用对象，避免每次 _call_com
# 都重建类型和 cast wrapper（这是 ctypes 中最昂贵的操作之一）。
#
# 安全性说明：
# - _com_func_type_cache 按 argtypes 签名缓存 WINFUNCTYPE 类型，永久有效
# - _com_func_cache 按 (函数指针值, argtypes 签名) 缓存已 cast 的可调用对象
# - vtable 函数指针是 per-class 的（同一 COM 类的所有实例共享同一 vtable），
#   只要 DLL 未卸载就有效，因此按函数指针值缓存是安全的
# - COM 对象释放后其 vtable 内存也释放，但不会影响其他对象的 vtable 查找
_com_func_type_cache: dict = {}
_com_func_cache: dict = {}


def _get_com_func_type(argtypes_key: tuple):
    """获取或创建缓存的 WINFUNCTYPE 类型对象"""
    ft = _com_func_type_cache.get(argtypes_key)
    if ft is None:
        argtypes_list = list(argtypes_key)
        if argtypes_list[0] == c_void_p:
            argtypes_list[0] = HRESULT
        argtypes_list = [argtypes_list[0], c_void_p] + argtypes_list[1:]
        ft = WINFUNCTYPE(*argtypes_list)
        _com_func_type_cache[argtypes_key] = ft
    return ft


def _get_com_func(func_ptr, argtypes_key: tuple):
    """获取或创建缓存的 COM 方法可调用对象"""
    cache_key = (func_ptr, argtypes_key)
    func = _com_func_cache.get(cache_key)
    if func is None:
        func_type = _get_com_func_type(argtypes_key)
        func = ctypes_cast(func_ptr, func_type)
        _com_func_cache[cache_key] = func
    return func


def _call_com(com_obj, vtable_offset, argtypes, *args):
    """调用 COM 方法

    Args:
        com_obj: COM 对象指针
        vtable_offset: vtable 偏移
        argtypes: 函数类型列表 [返回类型, 参数1类型, 参数2类型, ...]
                  不包含 this 指针类型，会自动插入
                  返回类型若为 c_void_p 会自动修正为 HRESULT
        *args: 实际参数（不含 this，会自动添加）
    """
    func_ptr = _get_vtable(com_obj, vtable_offset)
    if not func_ptr:
        raise RuntimeError(f"COM vtable entry {vtable_offset} is null")
    argtypes_key = tuple(argtypes)
    func = _get_com_func(func_ptr, argtypes_key)
    result = func(com_obj, *args)
    return result


# ==================== Direct2D 常量 ====================

D2D1_FACTORY_TYPE_SINGLE_THREADED: Final[int] = 0
D2D1_RENDER_TARGET_TYPE_DEFAULT: Final[int] = 0
D2D1_RENDER_TARGET_TYPE_SOFTWARE: Final[int] = 1
D2D1_RENDER_TARGET_USAGE_GDI_COMPATIBLE: Final[int] = 2
D2D1_FEATURE_LEVEL_DEFAULT: Final[int] = 0
D2D1_ANTIALIAS_MODE_PER_PRIMITIVE: Final[int] = 0
D2D1_TEXT_ANTIALIAS_MODE_CLEARTYPE: Final[int] = 1
D2D1_PRESENT_OPTIONS_NONE: Final[int] = 0
D2D1_PRESENT_OPTIONS_RETAIN_CONTENTS: Final[int] = 1
D2D1_PRESENT_OPTIONS_IMMEDIATELY: Final[int] = 2
DXGI_FORMAT_UNKNOWN: Final[int] = 0
DXGI_FORMAT_B8G8R8A8_UNORM: Final[int] = 87
D2D1_ALPHA_MODE_IGNORE: Final[int] = 3
D2D1_ALPHA_MODE_PREMULTIPLIED: Final[int] = 1
D2D1_ALPHA_MODE_STRAIGHT: Final[int] = 2
D2D1_EXTEND_MODE_CLAMP: Final[int] = 0
D2D1_GAMMA_2_2: Final[int] = 0
D2D1_FILL_MODE_WINDING: Final[int] = 1
D2D1_FILL_MODE_ALTERNATE: Final[int] = 0
D2D1_FIGURE_BEGIN_FILLED: Final[int] = 0
D2D1_FIGURE_END_OPEN: Final[int] = 0
D2D1_FIGURE_END_CLOSED: Final[int] = 1
D2D1_SWEEP_DIRECTION_CLOCKWISE: Final[int] = 1
D2D1_SWEEP_DIRECTION_COUNTER_CLOCKWISE: Final[int] = 0
D2D1_ARC_SIZE_SMALL: Final[int] = 0
D2D1_ARC_SIZE_LARGE: Final[int] = 1
D2D1_CAP_STYLE_FLAT: Final[int] = 0
D2D1_CAP_STYLE_SQUARE: Final[int] = 1
D2D1_CAP_STYLE_ROUND: Final[int] = 2
D2D1_LINE_JOIN_MITER: Final[int] = 0
D2D1_LINE_JOIN_BEVEL: Final[int] = 1
D2D1_LINE_JOIN_ROUND: Final[int] = 2
D2D1_DASH_STYLE_SOLID: Final[int] = 0
D2D1_DASH_STYLE_DASH: Final[int] = 1
D2D1_DRAW_TEXT_OPTIONS_ENABLE_COLOR_FONT: Final[int] = 4
D2D1_LAYER_OPTIONS_NONE: Final[int] = 0
#: 层初始化时清空为目标透明黑。几何蒙版（geometricMask）层的必要选项：
#: 未设置时层内容与下层的 ClearType 文本会被 D2D 的 alpha 合成规则吞掉
#: （见 ``D2DGraphicsContext.clip_path``）。
D2D1_LAYER_OPTIONS_INITIALIZE_FOR_CLEARTYPE: Final[int] = 1
D2D1_BITMAP_INTERPOLATION_MODE_NEAREST: Final[int] = 0
D2D1_BITMAP_INTERPOLATION_MODE_LINEAR: Final[int] = 1
DXGI_FORMAT_B8G8R8X8_UNORM: Final[int] = 88
DWRITE_FACTORY_TYPE_SHARED: Final[int] = 0
DWRITE_FONT_WEIGHT_NORMAL: Final[int] = 400
DWRITE_FONT_STRETCH_NORMAL: Final[int] = 5
DWRITE_FONT_WEIGHT_MEDIUM: Final[int] = 500
DWRITE_FONT_WEIGHT_SEMI_BOLD: Final[int] = 600
DWRITE_FONT_WEIGHT_BOLD: Final[int] = 700
DWRITE_FONT_WEIGHT_BLACK: Final[int] = 900
DWRITE_FONT_STYLE_NORMAL: Final[int] = 0
DWRITE_FONT_STYLE_ITALIC: Final[int] = 2
DWRITE_TEXT_ALIGNMENT_LEADING: Final[int] = 0
DWRITE_PARAGRAPH_ALIGNMENT_NEAR: Final[int] = 0
DWRITE_WORD_WRAPPING_WRAP: Final[int] = 0
DWRITE_WORD_WRAPPING_NO_WRAP: Final[int] = 1
DWRITE_MEASURING_MODE_NATURAL: Final[int] = 0

# Direct2D 错误码（EndDraw 返回值，unsigned 形式）
# D2DERR_RECREATE_TARGET：底层表面变化（窗口缩放/DPI 变化），需重建 RT 后重绘
# D2DERR_WRONG_RESOURCE_DOMAIN：资源（bitmap/brush）绑定到已重建的 RT 域，需重建 RT 并重绘
# 两者均为窗口调整尺寸期间的预期状态，不视为错误
D2DERR_RECREATE_TARGET: Final[int] = 0x8899000C
D2DERR_WRONG_RESOURCE_DOMAIN: Final[int] = 0x88990015

# DXGI 设备丢失错误码（GPU 重置 / TDR / 驱动升级）：设备链与全部表面失效，
# 必须释放并按新设备重建（与窗口缩放导致的 D2DERR_RECREATE_TARGET 不同）。
DXGI_ERROR_DEVICE_REMOVED: Final[int] = 0x887A0005
DXGI_ERROR_DEVICE_HUNG: Final[int] = 0x887A0006
DXGI_ERROR_DEVICE_RESET: Final[int] = 0x887A0007
DXGI_ERROR_DRIVER_INTERNAL_ERROR: Final[int] = 0x887A0020

_DEVICE_LOST_HRESULTS = frozenset(
    {
        DXGI_ERROR_DEVICE_REMOVED,
        DXGI_ERROR_DEVICE_HUNG,
        DXGI_ERROR_DEVICE_RESET,
        DXGI_ERROR_DRIVER_INTERNAL_ERROR,
    }
)


def is_device_lost_hresult(hr: int) -> bool:
    """是否为设备丢失类 HRESULT（需要重建设备链，而非仅重建渲染目标）"""
    return (hr & 0xFFFFFFFF) in _DEVICE_LOST_HRESULTS


# ==================== Direct2D 结构体 ====================


class D2D1_SIZE_U(Structure):
    _fields_ = [("width", c_uint), ("height", c_uint)]


class D2D1_SIZE_F(Structure):
    _fields_ = [("width", c_float), ("height", c_float)]


class D2D1_POINT_2F(Structure):
    _fields_ = [("x", c_float), ("y", c_float)]


class D2D1_RECT_F(Structure):
    _fields_ = [("left", c_float), ("top", c_float), ("right", c_float), ("bottom", c_float)]


class D2D1_COLOR_F(Structure):
    _fields_ = [("r", c_float), ("g", c_float), ("b", c_float), ("a", c_float)]


class D2D1_PIXEL_FORMAT(Structure):
    _fields_ = [("format", c_uint), ("alphaMode", c_uint)]


class D2D1_BITMAP_PROPERTIES(Structure):
    _fields_ = [
        ("pixelFormat", D2D1_PIXEL_FORMAT),
        ("dpiX", c_float),
        ("dpiY", c_float),
    ]


class D2D1_RECT_U(Structure):
    _fields_ = [("left", c_uint), ("top", c_uint), ("right", c_uint), ("bottom", c_uint)]


class D2D1_RENDER_TARGET_PROPERTIES(Structure):
    _fields_ = [
        ("type", c_uint),
        ("pixelFormat", D2D1_PIXEL_FORMAT),
        ("dpiX", c_float),
        ("dpiY", c_float),
        ("usage", c_uint),
        ("minLevel", c_uint),
    ]


class D2D1_HWND_RENDER_TARGET_PROPERTIES(Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("pixelSize", D2D1_SIZE_U),
        ("presentOptions", c_uint),
    ]


class D2D1_MATRIX_3X2_F(Structure):
    _fields_ = [
        ("_11", c_float),
        ("_12", c_float),
        ("_21", c_float),
        ("_22", c_float),
        ("_31", c_float),
        ("_32", c_float),
    ]


class D2D1_GRADIENT_STOP(Structure):
    _fields_ = [("position", c_float), ("color", D2D1_COLOR_F)]


class D2D1_STROKE_STYLE_PROPERTIES(Structure):
    _fields_ = [
        ("startCap", c_uint),
        ("endCap", c_uint),
        ("dashCap", c_uint),
        ("lineJoin", c_uint),
        ("miterLimit", c_float),
        ("dashStyle", c_uint),
        ("dashOffset", c_float),
    ]


class D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES(Structure):
    _fields_ = [("startPoint", D2D1_POINT_2F), ("endPoint", D2D1_POINT_2F)]


class D2D1_RADIAL_GRADIENT_BRUSH_PROPERTIES(Structure):
    _fields_ = [
        ("center", D2D1_POINT_2F),
        ("gradientOriginOffset", D2D1_POINT_2F),
        ("radiusX", c_float),
        ("radiusY", c_float),
    ]


class D2D1_LAYER_PARAMETERS(Structure):
    _fields_ = [
        ("contentBounds", D2D1_RECT_F),
        ("geometricMask", c_void_p),
        ("maskAntialiasMode", c_uint),
        ("maskTransform", D2D1_MATRIX_3X2_F),
        ("opacity", c_float),
        ("opacityBrush", c_void_p),
        ("layerOptions", c_uint),
    ]


class D2D1_ARC_SEGMENT(Structure):
    _fields_ = [
        ("point", D2D1_POINT_2F),
        ("size", D2D1_SIZE_F),
        ("rotationAngle", c_float),
        ("sweepDirection", c_uint),
        ("arcSize", c_uint),
    ]


class D2D1_BEZIER_SEGMENT(Structure):
    _fields_ = [
        ("point1", D2D1_POINT_2F),
        ("point2", D2D1_POINT_2F),
        ("point3", D2D1_POINT_2F),
    ]


class DWRITE_TEXT_METRICS(Structure):
    _fields_ = [
        ("left", c_float),
        ("top", c_float),
        ("width", c_float),
        ("widthIncludingTrailingWhitespace", c_float),
        ("height", c_float),
        ("layoutWidth", c_float),
        ("layoutHeight", c_float),
        ("maxBidiReorderingDepth", c_uint),
        ("lineCount", c_uint),
    ]


class DWRITE_TEXT_RANGE(Structure):
    """DWrite 文本区间（用于 SetUnderline / SetStrikethrough 等区间属性）"""

    _fields_ = [
        ("startPosition", c_uint),
        ("length", c_uint),
    ]


#: OpenType feature tag：等宽数字（``'t' | 'n'<<8 | 'u'<<16 | 'm'<<24``）
DWRITE_FONT_FEATURE_TAG_TABULAR_FIGURES = 0x6D756E74


class DWRITE_FONT_FEATURE(Structure):
    """DWrite 字体特性（IDWriteTypography.AddFontFeature 入参）"""

    _fields_ = [
        ("nameTag", c_uint),
        ("parameter", c_uint),
    ]


class DWRITE_LINE_METRICS(Structure):
    _fields_ = [
        ("length", c_uint),
        ("trailingWhitespaceLength", c_uint),
        ("newlineLength", c_uint),
        ("height", c_float),
        ("baseline", c_float),
        ("isTrimmed", c_int),
    ]


class DWRITE_CLUSTER_METRICS(Structure):
    """DWrite 簇度量结构体

    每个簇（cluster）是文本中不可分割的最小单位，
    可能包含多个字符（如 emoji 序列、连字）。

    位域布局（共 16 位）:
    - canWrapLineAfter: 1 bit
    - isWhitespace: 1 bit
    - isNewline: 1 bit
    - isSoftHyphen: 1 bit
    - isShaped: 1 bit
    - reserved: 11 bits
    """

    _fields_ = [
        ("width", c_float),
        ("length", c_ushort),
        ("_bitfield", c_ushort),
    ]


class PAINTSTRUCT_D2D(Structure):
    _fields_ = [
        ("hdc", wintypes.HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", wintypes.RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", wintypes.BYTE * 32),
    ]


# ==================== COM vtable 偏移量 ====================


class VTable:
    """COM 接口 vtable 偏移量定义

    每个 COM 接口继承自 IUnknown (3个方法: QueryInterface, AddRef, Release)
    vtable 偏移从 0 开始，每个方法占一个槽位
    """

    class IUnknown:
        QueryInterface = 0
        AddRef = 1
        Release = 2

    class ID2D1Resource:
        GetFactory = 3

    class ID2D1Factory:
        ReloadSystemMetrics = 3
        GetDesktopDpi = 4
        CreateRectangleGeometry = 5
        CreateRoundedRectangleGeometry = 6
        CreateEllipseGeometry = 7
        CreateGeometryGroup = 8
        CreateTransformedGeometry = 9
        CreatePathGeometry = 10
        CreateStrokeStyle = 11
        CreateDrawingStateBlock = 12
        CreateWicBitmapRenderTarget = 13
        CreateHwndRenderTarget = 14
        CreateDxgiSurfaceRenderTarget = 15
        CreateDCRenderTarget = 16

    class ID2D1RenderTarget:
        CreateBitmap = 4
        CreateBitmapFromWicBitmap = 5
        CreateSharedBitmap = 6
        CreateBitmapBrush = 7
        CreateSolidColorBrush = 8
        CreateGradientStopCollection = 9
        CreateLinearGradientBrush = 10
        CreateRadialGradientBrush = 11
        CreateCompatibleRenderTarget = 12
        CreateLayer = 13
        CreateMesh = 14
        DrawLine = 15
        DrawRectangle = 16
        FillRectangle = 17
        DrawRoundedRectangle = 18
        FillRoundedRectangle = 19
        DrawEllipse = 20
        FillEllipse = 21
        DrawGeometry = 22
        FillGeometry = 23
        FillMesh = 24
        FillOpacityMask = 25
        DrawBitmap = 26
        DrawText = 27
        DrawTextLayout = 28
        DrawGlyphRun = 29
        SetTransform = 30
        GetTransform = 31
        SetAntialiasMode = 32
        GetAntialiasMode = 33
        SetTextAntialiasMode = 34
        GetTextAntialiasMode = 35
        SetTextRenderingParams = 36
        GetTextRenderingParams = 37
        SetTags = 38
        GetTags = 39
        PushLayer = 40
        PopLayer = 41
        Flush = 42
        SaveDrawingState = 43
        RestoreDrawingState = 44
        PushAxisAlignedClip = 45
        PopAxisAlignedClip = 46
        Clear = 47
        BeginDraw = 48
        EndDraw = 49
        GetPixelFormat = 50
        SetDpi = 51
        GetDpi = 52
        GetSize = 53
        GetPixelSize = 54
        GetMaximumBitmapSize = 55
        IsSupported = 56

    class ID2D1DCRenderTarget:
        BindDC = 57

    class ID2D1Geometry:
        GetBounds = 4
        GetWidenedBounds = 5
        StrokeContainsPoint = 6
        FillContainsPoint = 7
        CompareWithGeometry = 8
        Simplify = 9
        Tessellate = 10
        CombineWithGeometry = 11
        Outline = 12
        ComputeArea = 13
        ComputeLength = 14
        ComputePointAtLength = 15
        Widen = 16

    class ID2D1PathGeometry:
        Open = 17
        Stream = 18
        GetSegmentCount = 19
        GetFigureCount = 20

    class ID2D1SimplifiedGeometrySink:
        SetFillMode = 3
        SetSegmentFlags = 4
        BeginFigure = 5
        AddLines = 6
        AddBeziers = 7
        EndFigure = 8
        Close = 9

    class ID2D1GeometrySink:
        AddLine = 10
        AddBezier = 11
        AddQuadraticBezier = 12
        AddQuadraticBeziers = 13
        AddArc = 14

    class ID2D1Brush:
        SetOpacity = 4
        SetTransform = 5
        GetOpacity = 6
        GetTransform = 7

    class ID2D1SolidColorBrush:
        SetColor = 8
        GetColor = 9

    class ID2D1StrokeStyle:
        GetStartCap = 4
        GetEndCap = 5
        GetDashCap = 6
        GetMiterLimit = 7
        GetLineJoin = 8
        GetDashOffset = 9
        GetDashStyle = 10
        GetDashesCount = 11
        GetDashes = 12

    class ID2D1GradientStopCollection:
        GetGradientStopCount = 4
        GetGradientStops = 5
        GetColorInterpolationGamma = 6
        GetExtendMode = 7

    class ID2D1HwndRenderTarget:
        CheckWindowState = 57
        ResizeValue = 58  # Resize(UINT32, UINT32)
        Resize = 59  # Resize(const D2D1_SIZE_U&)
        GetHwnd = 60

    class IDWriteFactory:
        GetSystemFontCollection = 3
        CreateCustomFontCollection = 4
        RegisterFontCollectionLoader = 5
        UnregisterFontCollectionLoader = 6
        CreateFontFileReference = 7
        CreateCustomFontFileReference = 8
        CreateFontFace = 9
        CreateRenderingParams = 10
        CreateMonitorRenderingParams = 11
        CreateCustomRenderingParams = 12
        RegisterFontFileLoader = 13
        UnregisterFontFileLoader = 14
        CreateTextFormat = 15
        CreateTypography = 16
        GetGdiInterop = 17
        CreateTextLayout = 18
        CreateGdiCompatibleTextLayout = 19
        CreateEllipsisTrimmingSign = 20
        CreateTextAnalyzer = 21
        CreateNumberSubstitution = 22
        CreateGlyphRunAnalysis = 23

    class IDWriteTextFormat:
        SetTextAlignment = 3
        SetParagraphAlignment = 4
        SetWordWrapping = 5
        SetReadingDirection = 6
        SetFlowDirection = 7
        SetIncrementalTabStop = 8
        SetTrimming = 9
        SetLineSpacing = 10
        GetTextAlignment = 11
        GetParagraphAlignment = 12
        GetWordWrapping = 13
        GetReadingDirection = 14
        GetFlowDirection = 15
        GetIncrementalTabStop = 16
        GetTrimming = 17
        GetLineSpacing = 18
        GetFontCollection = 19
        GetFontFamilyNameLength = 20
        GetFontFamilyName = 21
        GetFontWeight = 22
        GetFontStyle = 23
        GetFontStretch = 24
        GetFontSize = 25
        GetLocaleNameLength = 26
        GetLocaleName = 27

    class IDWriteTextLayout:
        SetMaxWidth = 28
        SetMaxHeight = 29
        SetFontCollection = 30
        SetFontFamilyName = 31
        SetFontWeight = 32
        SetFontStyle = 33
        SetFontStretch = 34
        SetFontSize = 35
        SetUnderline = 36
        SetStrikethrough = 37
        SetDrawingEffect = 38
        SetInlineObject = 39
        SetTypography = 40
        SetLocaleName = 41
        GetMaxWidth = 42
        GetMaxHeight = 43
        GetFontCollection = 44
        GetFontFamilyNameLength = 45
        GetFontFamilyName = 46
        GetFontWeight = 47
        GetFontStyle = 48
        GetFontStretch = 49
        GetFontSize = 50
        GetUnderline = 51
        GetStrikethrough = 52
        GetDrawingEffect = 53
        GetInlineObject = 54
        GetTypography = 55
        GetLocaleNameLength = 56
        GetLocaleName = 57
        Draw = 58
        GetLineMetrics = 59
        GetMetrics = 60
        GetOverhangMetrics = 61
        GetClusterMetrics = 62

    class IDWriteTypography:
        AddFontFeature = 3
        GetFontFeature = 4
        GetFontFeatureCount = 5

    class IWICImagingFactory:
        CreateDecoderFromFilename = 3
        CreateDecoderFromStream = 4
        CreateDecoderFromFileHandle = 5
        CreateComponentInfo = 6
        CreateDecoder = 7
        CreateEncoder = 8
        CreatePalette = 9
        CreateFormatConverter = 10
        CreateBitmapScaler = 11
        CreateBitmapClipper = 12
        CreateBitmapFlipRotator = 13
        CreateStream = 14

    class IWICBitmapDecoder:
        # 注意：IDL 中 QueryCapability/Initialize 位于 GetContainerFormat 之前
        QueryCapability = 3
        Initialize = 4
        GetContainerFormat = 5
        GetDecoderInfo = 6
        CopyPalette = 7
        GetMetadataQueryReader = 8
        GetPreview = 9
        GetColorContexts = 10
        GetThumbnail = 11
        GetFrameCount = 12
        GetFrame = 13

    class IWICBitmapSource:
        GetSize = 3
        GetPixelFormat = 4
        GetResolution = 5
        CopyPalette = 6
        CopyPixels = 7

    class IWICFormatConverter:
        # 继承 IWICBitmapSource（vtable 3~7 同上）
        Initialize = 8
        CanConvert = 9

    class IWICStream:
        # IWICStream 继承 IStream（IUnknown 3 + IStream 11 个方法）
        InitializeFromIStream = 14
        InitializeFromFilename = 15
        InitializeFromMemory = 16
        InitializeFromIStreamRegion = 17


# ==================== COM 方法调用封装 ====================

HRESULT = c_long


def com_release(obj):
    if obj:
        try:
            _call_com(obj, VTable.IUnknown.Release, [c_ulong])
        except Exception:
            pass


def d2d_factory_create_hwnd_render_target(factory, rt_props, hwnd_props, /):
    rt = c_void_p()
    hr = _call_com(
        factory,
        VTable.ID2D1Factory.CreateHwndRenderTarget,
        [
            c_void_p,
            POINTER(D2D1_RENDER_TARGET_PROPERTIES),
            POINTER(D2D1_HWND_RENDER_TARGET_PROPERTIES),
            POINTER(c_void_p),
        ],
        byref(rt_props),
        byref(hwnd_props),
        byref(rt),
    )
    return hr, rt


def d2d_factory_create_dc_render_target(factory, rt_props, /):
    """Create a DC render target for GDI interop (works on Win7+)"""
    rt = c_void_p()
    hr = _call_com(
        factory,
        VTable.ID2D1Factory.CreateDCRenderTarget,
        [c_void_p, POINTER(D2D1_RENDER_TARGET_PROPERTIES), POINTER(c_void_p)],
        byref(rt_props),
        byref(rt),
    )
    return hr, rt


def d2d_dc_rt_bind_dc(rt, hdc, rect, /):
    """Bind a DC render target to a GDI HDC for the given rect"""
    return _call_com(
        rt, VTable.ID2D1DCRenderTarget.BindDC, [c_void_p, c_void_p, POINTER(wintypes.RECT)], hdc, byref(rect)
    )


def d2d_factory_create_path_geometry(factory, /):
    geo = c_void_p()
    hr = _call_com(factory, VTable.ID2D1Factory.CreatePathGeometry, [c_void_p, POINTER(c_void_p)], byref(geo))
    return hr, geo


def d2d_factory_create_stroke_style(factory, props, dashes, dash_count, /):
    ss = c_void_p()
    hr = _call_com(
        factory,
        VTable.ID2D1Factory.CreateStrokeStyle,
        [c_void_p, POINTER(D2D1_STROKE_STYLE_PROPERTIES), POINTER(c_float), c_uint, POINTER(c_void_p)],
        byref(props),
        dashes,
        dash_count,
        byref(ss),
    )
    return hr, ss


def d2d_path_open(path_geo, /):
    sink = c_void_p()
    hr = _call_com(path_geo, VTable.ID2D1PathGeometry.Open, [c_void_p, POINTER(c_void_p)], byref(sink))
    return hr, sink


def d2d_sink_set_fill_mode(sink, mode, /):
    _call_com(sink, VTable.ID2D1SimplifiedGeometrySink.SetFillMode, [c_void_p, c_uint], mode)


def d2d_sink_begin_figure(sink, point, begin, /):
    _call_com(sink, VTable.ID2D1SimplifiedGeometrySink.BeginFigure, [c_void_p, D2D1_POINT_2F, c_uint], point, begin)


def d2d_sink_end_figure(sink, end, /):
    _call_com(sink, VTable.ID2D1SimplifiedGeometrySink.EndFigure, [c_void_p, c_uint], end)


def d2d_sink_add_line(sink, point, /):
    _call_com(sink, VTable.ID2D1GeometrySink.AddLine, [c_void_p, D2D1_POINT_2F], point)


def d2d_sink_add_arc(sink, arc, /):
    _call_com(sink, VTable.ID2D1GeometrySink.AddArc, [c_void_p, POINTER(D2D1_ARC_SEGMENT)], byref(arc))


def d2d_sink_add_bezier(sink, bezier, /):
    _call_com(sink, VTable.ID2D1GeometrySink.AddBezier, [c_void_p, POINTER(D2D1_BEZIER_SEGMENT)], byref(bezier))


def d2d_sink_close(sink, /):
    return _call_com(sink, VTable.ID2D1SimplifiedGeometrySink.Close, [c_void_p])


def d2d_rt_begin_draw(rt, /):
    # BeginDraw 返回 void（MSDN: "void BeginDraw();" — 返回值 None）
    # 错误由 EndDraw 报告，此处不检查返回值
    func_ptr = _get_vtable(rt, VTable.ID2D1RenderTarget.BeginDraw)
    if not func_ptr:
        raise RuntimeError(f"COM vtable entry {VTable.ID2D1RenderTarget.BeginDraw} is null")
    proto = WINFUNCTYPE(None, c_void_p)
    func = ctypes_cast(func_ptr, proto)
    func(rt)


def d2d_rt_end_draw(rt, /):
    tag1 = c_ulonglong()
    tag2 = c_ulonglong()
    hr = _call_com(
        rt,
        VTable.ID2D1RenderTarget.EndDraw,
        [c_void_p, POINTER(c_ulonglong), POINTER(c_ulonglong)],
        byref(tag1),
        byref(tag2),
    )
    return hr


def d2d_rt_clear(rt, color, /):
    _call_com(rt, VTable.ID2D1RenderTarget.Clear, [c_void_p, POINTER(D2D1_COLOR_F)], byref(color))


def d2d_rt_set_antialias_mode(rt, mode, /):
    _call_com(rt, VTable.ID2D1RenderTarget.SetAntialiasMode, [c_void_p, c_uint], mode)


def d2d_rt_set_text_antialias_mode(rt, mode, /):
    _call_com(rt, VTable.ID2D1RenderTarget.SetTextAntialiasMode, [c_void_p, c_uint], mode)


def d2d_rt_create_solid_brush(rt, color, /):
    brush = c_void_p()
    hr = _call_com(
        rt,
        VTable.ID2D1RenderTarget.CreateSolidColorBrush,
        [c_void_p, POINTER(D2D1_COLOR_F), c_void_p, POINTER(c_void_p)],
        byref(color),
        None,
        byref(brush),
    )
    return hr, brush


def d2d_rt_fill_rectangle(rt, rect, brush, /):
    _call_com(
        rt, VTable.ID2D1RenderTarget.FillRectangle, [c_void_p, POINTER(D2D1_RECT_F), c_void_p], byref(rect), brush
    )


def d2d_rt_draw_rectangle(rt, rect, brush, stroke_width, stroke_style, /):
    _call_com(
        rt,
        VTable.ID2D1RenderTarget.DrawRectangle,
        [c_void_p, POINTER(D2D1_RECT_F), c_void_p, c_float, c_void_p],
        byref(rect),
        brush,
        c_float(stroke_width),
        stroke_style,
    )


def d2d_rt_fill_geometry(rt, geometry, brush, transform, /):
    _call_com(
        rt, VTable.ID2D1RenderTarget.FillGeometry, [c_void_p, c_void_p, c_void_p, c_void_p], geometry, brush, transform
    )


def d2d_rt_draw_geometry(rt, geometry, brush, stroke_width, stroke_style, /):
    _call_com(
        rt,
        VTable.ID2D1RenderTarget.DrawGeometry,
        [c_void_p, c_void_p, c_void_p, c_float, c_void_p],
        geometry,
        brush,
        c_float(stroke_width),
        stroke_style,
    )


def d2d_rt_fill_ellipse(rt, center_x, center_y, radius_x, radius_y, brush, /):
    ellipse = D2D1_ELLIPSE(D2D1_POINT_2F(center_x, center_y), radius_x, radius_y)
    _call_com(
        rt, VTable.ID2D1RenderTarget.FillEllipse, [c_void_p, POINTER(D2D1_ELLIPSE), c_void_p], byref(ellipse), brush
    )


def d2d_rt_draw_ellipse(rt, center_x, center_y, radius_x, radius_y, brush, stroke_width, stroke_style, /):
    ellipse = D2D1_ELLIPSE(D2D1_POINT_2F(center_x, center_y), radius_x, radius_y)
    _call_com(
        rt,
        VTable.ID2D1RenderTarget.DrawEllipse,
        [c_void_p, POINTER(D2D1_ELLIPSE), c_void_p, c_float, c_void_p],
        byref(ellipse),
        brush,
        c_float(stroke_width),
        stroke_style,
    )


def d2d_rt_draw_line(rt, p0, p1, brush, stroke_width, stroke_style, /):
    _call_com(
        rt,
        VTable.ID2D1RenderTarget.DrawLine,
        [c_void_p, D2D1_POINT_2F, D2D1_POINT_2F, c_void_p, c_float, c_void_p],
        p0,
        p1,
        brush,
        c_float(stroke_width),
        stroke_style,
    )


def d2d_rt_draw_text_layout(rt, origin, text_layout, brush, options, /):
    _call_com(
        rt,
        VTable.ID2D1RenderTarget.DrawTextLayout,
        [c_void_p, D2D1_POINT_2F, c_void_p, c_void_p, c_uint],
        origin,
        text_layout,
        brush,
        options,
    )


def d2d_rt_set_transform(rt, matrix, /):
    _call_com(rt, VTable.ID2D1RenderTarget.SetTransform, [c_void_p, POINTER(D2D1_MATRIX_3X2_F)], byref(matrix))


def d2d_rt_get_transform(rt, /):
    matrix = D2D1_MATRIX_3X2_F()
    _call_com(rt, VTable.ID2D1RenderTarget.GetTransform, [c_void_p, POINTER(D2D1_MATRIX_3X2_F)], byref(matrix))
    return matrix


def d2d_rt_push_clip(rt, rect, mode, /):
    _call_com(
        rt, VTable.ID2D1RenderTarget.PushAxisAlignedClip, [c_void_p, POINTER(D2D1_RECT_F), c_uint], byref(rect), mode
    )


def d2d_rt_pop_clip(rt, /):
    _call_com(rt, VTable.ID2D1RenderTarget.PopAxisAlignedClip, [c_void_p])


def d2d_rt_create_layer(rt, size_ptr, /):
    layer = c_void_p()
    _call_com(
        rt,
        VTable.ID2D1RenderTarget.CreateLayer,
        [c_void_p, POINTER(D2D1_SIZE_F), POINTER(c_void_p)],
        size_ptr,
        byref(layer),
    )
    return layer


def d2d_rt_push_layer(rt, params, layer, /):
    _call_com(
        rt,
        VTable.ID2D1RenderTarget.PushLayer,
        [c_void_p, POINTER(D2D1_LAYER_PARAMETERS), c_void_p],
        byref(params),
        layer,
    )


def d2d_rt_pop_layer(rt, /):
    _call_com(rt, VTable.ID2D1RenderTarget.PopLayer, [c_void_p])


def d2d_rt_create_bitmap(rt, width, height, pixel_data, pitch, props, /):
    bitmap = c_void_p()
    hr = _call_com(
        rt,
        VTable.ID2D1RenderTarget.CreateBitmap,
        [c_void_p, D2D1_SIZE_U, c_void_p, c_uint, POINTER(D2D1_BITMAP_PROPERTIES), POINTER(c_void_p)],
        D2D1_SIZE_U(width, height),
        pixel_data,
        pitch,
        byref(props),
        byref(bitmap),
    )
    return hr, bitmap


def d2d_rt_draw_bitmap(rt, bitmap, dst_rect, opacity, interp_mode, src_rect, /):
    _call_com(
        rt,
        VTable.ID2D1RenderTarget.DrawBitmap,
        [c_void_p, c_void_p, POINTER(D2D1_RECT_F), c_float, c_uint, POINTER(D2D1_RECT_F)],
        bitmap,
        byref(dst_rect),
        c_float(opacity),
        interp_mode,
        byref(src_rect),
    )


def d2d_rt_create_compatible_render_target(rt, width, height, /):
    bitmap_rt = c_void_p()
    desired_size = D2D1_SIZE_F(width, height)
    hr = _call_com(
        rt,
        VTable.ID2D1RenderTarget.CreateCompatibleRenderTarget,
        [c_void_p, POINTER(D2D1_SIZE_F), c_void_p, c_void_p, c_uint, POINTER(c_void_p)],
        byref(desired_size),
        None,
        None,
        0,
        byref(bitmap_rt),
    )
    return hr, bitmap_rt


def d2d_brt_get_bitmap(bitmap_rt, /):
    bitmap = c_void_p()
    hr = _call_com(bitmap_rt, 57, [c_void_p, POINTER(c_void_p)], byref(bitmap))
    return hr, bitmap


def d2d_rt_create_gradient_stop_collection(rt, stops, count, gamma, extend_mode, /):
    collection = c_void_p()
    hr = _call_com(
        rt,
        VTable.ID2D1RenderTarget.CreateGradientStopCollection,
        [c_void_p, POINTER(D2D1_GRADIENT_STOP), c_uint, c_uint, c_uint, POINTER(c_void_p)],
        stops,
        count,
        gamma,
        extend_mode,
        byref(collection),
    )
    return hr, collection


def d2d_rt_create_linear_gradient_brush(rt, props, brush_props, stops, brush_out, /):
    hr = _call_com(
        rt,
        VTable.ID2D1RenderTarget.CreateLinearGradientBrush,
        [c_void_p, POINTER(D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES), c_void_p, c_void_p, POINTER(c_void_p)],
        byref(props),
        brush_props,
        stops,
        byref(brush_out),
    )
    return hr


def d2d_rt_create_radial_gradient_brush(rt, props, brush_props, stops, brush_out, /):
    hr = _call_com(
        rt,
        VTable.ID2D1RenderTarget.CreateRadialGradientBrush,
        [c_void_p, POINTER(D2D1_RADIAL_GRADIENT_BRUSH_PROPERTIES), c_void_p, c_void_p, POINTER(c_void_p)],
        byref(props),
        brush_props,
        stops,
        byref(brush_out),
    )
    return hr


def dw_factory_create_text_format(factory, family, collection, weight, style, stretch, size, locale, out, /):
    family_buf = create_unicode_buffer(family) if family else None
    locale_buf = create_unicode_buffer(locale if locale else "en-US")
    hr = _call_com(
        factory,
        VTable.IDWriteFactory.CreateTextFormat,
        [c_void_p, c_void_p, c_void_p, c_uint, c_uint, c_uint, c_float, c_void_p, POINTER(c_void_p)],
        family_buf,
        collection,
        weight,
        style,
        stretch,
        c_float(size),
        locale_buf,
        byref(out),
    )
    return hr


def dw_factory_create_text_layout(factory, text, length, format, max_width, max_height, out, /):
    text_buf = create_unicode_buffer(text)
    hr = _call_com(
        factory,
        VTable.IDWriteFactory.CreateTextLayout,
        [c_void_p, c_void_p, c_uint, c_void_p, c_float, c_float, POINTER(c_void_p)],
        text_buf,
        length,
        format,
        c_float(max_width),
        c_float(max_height),
        byref(out),
    )
    return hr


def dw_text_format_set_text_alignment(format_obj, alignment, /):
    _call_com(format_obj, VTable.IDWriteTextFormat.SetTextAlignment, [c_void_p, c_uint], alignment)


def dw_text_format_set_paragraph_alignment(format_obj, alignment, /):
    _call_com(format_obj, VTable.IDWriteTextFormat.SetParagraphAlignment, [c_void_p, c_uint], alignment)


def dw_text_format_set_word_wrapping(format_obj, wrapping, /):
    _call_com(format_obj, VTable.IDWriteTextFormat.SetWordWrapping, [c_void_p, c_uint], wrapping)


def dw_text_layout_get_metrics(layout, /):
    metrics = DWRITE_TEXT_METRICS()
    _call_com(layout, VTable.IDWriteTextLayout.GetMetrics, [c_void_p, POINTER(DWRITE_TEXT_METRICS)], byref(metrics))
    return metrics


def dw_text_layout_set_underline(layout, enabled: bool, start: int, length: int, /):
    text_range = DWRITE_TEXT_RANGE(start, length)
    hr = _call_com(
        layout,
        VTable.IDWriteTextLayout.SetUnderline,
        [c_void_p, c_int, DWRITE_TEXT_RANGE],
        c_int(1 if enabled else 0),
        text_range,
    )
    return hr


def dw_text_layout_set_strikethrough(layout, enabled: bool, start: int, length: int, /):
    text_range = DWRITE_TEXT_RANGE(start, length)
    hr = _call_com(
        layout,
        VTable.IDWriteTextLayout.SetStrikethrough,
        [c_void_p, c_int, DWRITE_TEXT_RANGE],
        c_int(1 if enabled else 0),
        text_range,
    )
    return hr


def dw_factory_create_typography(factory, out, /):
    """创建 ``IDWriteTypography``（字体特性容器）。"""
    return _call_com(
        factory,
        VTable.IDWriteFactory.CreateTypography,
        [c_void_p, POINTER(c_void_p)],
        byref(out),
    )


def dw_typography_add_font_feature(typography, name_tag: int, parameter: int = 1, /):
    """向 ``IDWriteTypography`` 追加一个 OpenType 字体特性。"""
    feature = DWRITE_FONT_FEATURE(name_tag, parameter)
    return _call_com(
        typography,
        VTable.IDWriteTypography.AddFontFeature,
        [c_void_p, DWRITE_FONT_FEATURE],
        feature,
    )


def dw_text_layout_set_typography(layout, typography, start: int, length: int, /):
    """把字体特性应用到文本区间（用于 tabular-nums）。"""
    text_range = DWRITE_TEXT_RANGE(start, length)
    return _call_com(
        layout,
        VTable.IDWriteTextLayout.SetTypography,
        [c_void_p, c_void_p, DWRITE_TEXT_RANGE],
        typography,
        text_range,
    )


# ==================== WIC（Windows Imaging Component）绑定 ====================
# 用于解码 PNG / JPEG / BMP / GIF / TIFF 等格式（Direct2D 本身不提供解码器）。
# WIC 为 Windows 7+ 系统组件（windowscodecs.dll），无需第三方依赖。

_WIC_GENERIC_READ = 0x80000000
_WIC_DECODE_METADATA_CACHE_ON_LOAD = 1
_WIC_BITMAP_DITHER_TYPE_NONE = 0
_WIC_BITMAP_PALETTE_TYPE_CUSTOM = 0


def _wic_create_decoder_from_filename(factory, path: str, /):
    decoder = c_void_p()
    hr = _call_com(
        factory,
        VTable.IWICImagingFactory.CreateDecoderFromFilename,
        [c_void_p, c_void_p, c_void_p, c_uint, c_uint, POINTER(c_void_p)],
        create_unicode_buffer(path),
        None,
        _WIC_GENERIC_READ,
        _WIC_DECODE_METADATA_CACHE_ON_LOAD,
        byref(decoder),
    )
    return hr, decoder


def _wic_create_decoder_from_stream(factory, stream, /):
    decoder = c_void_p()
    hr = _call_com(
        factory,
        VTable.IWICImagingFactory.CreateDecoderFromStream,
        [c_void_p, c_void_p, c_void_p, c_uint, POINTER(c_void_p)],
        stream,
        None,
        _WIC_DECODE_METADATA_CACHE_ON_LOAD,
        byref(decoder),
    )
    return hr, decoder


def _wic_decoder_get_frame(decoder, index: int = 0, /):
    frame = c_void_p()
    hr = _call_com(
        decoder,
        VTable.IWICBitmapDecoder.GetFrame,
        [c_void_p, c_uint, POINTER(c_void_p)],
        index,
        byref(frame),
    )
    return hr, frame


def _wic_source_get_size(source, /):
    width = c_uint()
    height = c_uint()
    hr = _call_com(
        source,
        VTable.IWICBitmapSource.GetSize,
        [c_void_p, POINTER(c_uint), POINTER(c_uint)],
        byref(width),
        byref(height),
    )
    return hr, width.value, height.value


def _wic_source_copy_pixels(source, buffer, stride: int, buffer_size: int, /):
    hr = _call_com(
        source,
        VTable.IWICBitmapSource.CopyPixels,
        [c_void_p, c_void_p, c_uint, c_uint, c_void_p],
        None,
        stride,
        buffer_size,
        buffer,
    )
    return hr


def _wic_factory_create_format_converter(factory, /):
    converter = c_void_p()
    hr = _call_com(
        factory,
        VTable.IWICImagingFactory.CreateFormatConverter,
        [c_void_p, POINTER(c_void_p)],
        byref(converter),
    )
    return hr, converter


def _wic_factory_create_stream(factory, /):
    stream = c_void_p()
    hr = _call_com(
        factory,
        VTable.IWICImagingFactory.CreateStream,
        [c_void_p, POINTER(c_void_p)],
        byref(stream),
    )
    return hr, stream


def _wic_stream_initialize_from_memory(stream, buffer, size: int, /):
    hr = _call_com(
        stream,
        VTable.IWICStream.InitializeFromMemory,
        [c_void_p, c_void_p, c_uint],
        buffer,
        size,
    )
    return hr


def _wic_converter_initialize(converter, source, pixel_format, /):
    hr = _call_com(
        converter,
        VTable.IWICFormatConverter.Initialize,
        [c_void_p, c_void_p, c_void_p, c_uint, c_void_p, c_double, c_uint],
        source,
        byref(pixel_format),
        _WIC_BITMAP_DITHER_TYPE_NONE,
        None,
        c_double(0.0),
        _WIC_BITMAP_PALETTE_TYPE_CUSTOM,
    )
    return hr


def dw_text_layout_get_cluster_metrics(layout, max_cluster_count: int, /):
    """获取文本的簇度量信息（单次 COM 调用获取所有簇的宽度）

    Args:
        layout: IDWriteTextLayout 指针
        max_cluster_count: 最大簇数量（通常等于文本长度）

    Returns:
        list[DWRITE_CLUSTER_METRICS]: 簇度量列表（长度为实际簇数）
    """
    actual_count = c_uint()
    if max_cluster_count <= 0:
        # 先查询实际簇数
        _call_com(
            layout,
            VTable.IDWriteTextLayout.GetClusterMetrics,
            [c_void_p, c_void_p, c_uint, POINTER(c_uint)],
            None,
            0,
            byref(actual_count),
        )
        max_cluster_count = actual_count.value
        if max_cluster_count == 0:
            return []

    cluster_metrics = (DWRITE_CLUSTER_METRICS * max_cluster_count)()
    _call_com(
        layout,
        VTable.IDWriteTextLayout.GetClusterMetrics,
        [c_void_p, POINTER(DWRITE_CLUSTER_METRICS), c_uint, POINTER(c_uint)],
        cluster_metrics,
        max_cluster_count,
        byref(actual_count),
    )
    return list(cluster_metrics[: actual_count.value])


class D2D1_ELLIPSE(Structure):
    _fields_ = [
        ("point", D2D1_POINT_2F),
        ("radiusX", c_float),
        ("radiusY", c_float),
    ]


# ==================== Direct2D 全局状态管理 ====================

_d2d_factory = None
_dwrite_factory = None
_d2d_initialized = False
# 进程级工厂引用计数：每个 D2DRenderer（含 DCompRenderer 基类部分）持有一份，
# 最后一个实例 release 时才真正释放工厂。避免多渲染器共存时，先销毁者释放
# 工厂导致后者持有悬空指针。
_d2d_factory_refcount = 0
_factory_lock = threading.Lock()


def _create_direct2d_factories_locked() -> bool:
    """创建进程级工厂（调用方必须持有 _factory_lock）；失败时回滚已创建对象。"""
    global _d2d_factory, _dwrite_factory, _d2d_initialized

    if not DIRECT2D_AVAILABLE:
        return False

    try:
        factory = c_void_p()
        hr = d2d1.D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, byref(IID_ID2D1Factory), None, byref(factory))
        if hr != 0:
            logger.error("[D2D] D2D1CreateFactory failed: 0x%08X", hr & 0xFFFFFFFF)
            return False

        dw_factory = c_void_p()
        hr = dwrite.DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, byref(IID_IDWriteFactory), byref(dw_factory))
        if hr != 0:
            logger.error("[D2D] DWriteCreateFactory failed: 0x%08X", hr & 0xFFFFFFFF)
            com_release(factory)
            return False

        _d2d_factory = factory
        _dwrite_factory = dw_factory
        _d2d_initialized = True
        logger.info("[D2D] Direct2D + DirectWrite initialized successfully")
        return True
    except Exception as e:
        logger.error("[D2D] Initialization failed: %s", e)
        return False


def _destroy_direct2d_factories_locked() -> None:
    """释放进程级工厂（调用方必须持有 _factory_lock）。"""
    global _d2d_factory, _dwrite_factory, _d2d_initialized

    if _d2d_factory:
        com_release(_d2d_factory)
        _d2d_factory = None
    if _dwrite_factory:
        com_release(_dwrite_factory)
        _dwrite_factory = None
    _d2d_initialized = False


def initialize_direct2d() -> bool:
    """确保进程级工厂已初始化（不持有引用）。

    兼容既有调用方（DComp 设备链创建、测试直接构造 `D2DPath` 等）。
    渲染器实例必须使用 ``acquire_direct2d_factories()`` /
    ``release_direct2d_factories()`` 配对持有生命周期引用。
    """
    with _factory_lock:
        if _d2d_initialized:
            return True
        return _create_direct2d_factories_locked()


def acquire_direct2d_factories() -> bool:
    """初始化并持有一次进程级工厂引用（引用计数 +1）。"""
    global _d2d_factory_refcount

    with _factory_lock:
        if not _d2d_initialized and not _create_direct2d_factories_locked():
            return False
        _d2d_factory_refcount += 1
        return True


def release_direct2d_factories() -> bool:
    """释放一次工厂引用；最后一个引用释放时才关闭工厂。

    Returns:
        True 表示本次调用真正关闭了工厂，False 表示仍有其他持有者
        （或计数已为 0，属于无配对 acquire 的误用，仅记录 warning）。
    """
    global _d2d_factory_refcount

    with _factory_lock:
        if _d2d_factory_refcount <= 0:
            logger.warning("[D2D] release_direct2d_factories without matching acquire; ignored")
            return False
        _d2d_factory_refcount -= 1
        if _d2d_factory_refcount > 0:
            return False
        _destroy_direct2d_factories_locked()
        logger.info("[D2D] Direct2D shutdown complete")
        return True


def shutdown_direct2d() -> None:
    """强制关闭进程级工厂（测试/进程退出兜底）。

    渲染器实例正常销毁必须走 ``release_direct2d_factories()``，否则会破坏
    其他存活实例持有的工厂引用。
    """
    global _d2d_factory_refcount

    with _factory_lock:
        _d2d_factory_refcount = 0
        _destroy_direct2d_factories_locked()




def _utf16_len(text: str) -> int:
    """返回文本的 UTF-16 代码单元数（DirectWrite 需要此值，不是 Python 的 len()）"""
    return len(text.encode("utf-16-le")) // 2

