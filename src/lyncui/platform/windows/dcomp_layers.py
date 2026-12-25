"""DComp 层与窗口合成状态（T4.3 拆分）

``_LayerState``（单视觉组表面/视觉节点 + 帧调度/脏区）与
``_WindowComposition``（单窗口合成目标、根视觉与层集合）。
"""

from typing import Tuple

from ...core.graphics import Rect


def _union_rect(a: Rect, b: Rect) -> Rect:
    """两个逻辑像素矩形的保守并集"""
    x0 = min(a.x, b.x)
    y0 = min(a.y, b.y)
    x1 = max(a.x + a.width, b.x + b.width)
    y1 = max(a.y + a.height, b.y + b.height)
    return Rect(x0, y0, x1 - x0, y1 - y0)


class _LayerState:
    """单个视觉组的注册状态（表面 + 视觉节点 + 渲染器内部调度/脏区状态）"""

    __slots__ = (
        "surface",
        "visual",
        "content_set",
        "pending",
        "pending_full",
        "pending_rect",
        "dirty",
        "dirty_full",
        "dirty_rect",
    )

    def __init__(self):
        self.surface = None
        self.visual = None
        # 表面首次更新完成后才 SetContent（对齐官方示例：先建立初始像素再挂内容）
        self.content_set = False
        # 本帧调度：pending = 需要重绘；pending_full = 必须整表面更新；
        # pending_rect = 部分更新区域（逻辑像素，仅待重绘期间有效）
        self.pending = True
        self.pending_full = True  # 新建表面首绘必须覆盖全表面
        self.pending_rect = None
        # 帧间累计（bind 语义）：帧首快照并入 pending 系列后清零
        self.dirty = False
        self.dirty_full = False
        self.dirty_rect = None


class _WindowComposition:
    """单窗口的合成目标、根视觉与层集合"""

    __slots__ = ("target", "root_visual", "layers", "layer_order", "surface_size")

    def __init__(self):
        self.target = None
        self.root_visual = None
        self.layers: dict = {}
        self.layer_order: list = []
        self.surface_size: Tuple[int, int] = (0, 0)


