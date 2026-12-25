"""
Align 对齐布局组件（Flutter Align）

支持 9 个预设对齐点和任意浮点坐标对齐（Alignment(x, y)）。
"""

from typing import Optional, Tuple, Union

from ...platform.rendering import IGraphicsContext
from ..attributes import reactive_attr
from ..core import BoxConstraints, Component
from ..enums import ContainerAlignment
from ._overflow import children_paint_bounds, paint_children


class Alignment:
    """对齐坐标（Flutter Alignment）

    使用 (-1, -1) 到 (1, 1) 的坐标系：
        (-1, -1) = 左上角
        (0, 0)  = 正中心
        (1, 1)  = 右下角

    也支持超出 [-1, 1] 范围的值，子组件会被定位到容器外部。

    预设常量：
        Alignment.TOP_LEFT, Alignment.CENTER, Alignment.BOTTOM_RIGHT 等
    """

    def __init__(self, x: float = 0.0, y: float = 0.0):
        self.x = x
        self.y = y

    def resolve(self, child_w: float, child_h: float, container_w: float, container_h: float) -> Tuple[float, float]:
        """根据对齐坐标计算子组件位置

        Returns:
            (pos_x, pos_y) 子组件左上角坐标
        """
        # 中心偏移 + 对齐偏移
        pos_x = (container_w - child_w) / 2 + self.x * (container_w - child_w) / 2
        pos_y = (container_h - child_h) / 2 + self.y * (container_h - child_h) / 2
        return (pos_x, pos_y)

    def __eq__(self, other):
        if isinstance(other, Alignment):
            return self.x == other.x and self.y == other.y
        return NotImplemented

    def __repr__(self):
        return f"Alignment({self.x}, {self.y})"

    # 预设常量
    TOP_LEFT: "Alignment" = None  # type: ignore[assignment]
    TOP_CENTER: "Alignment" = None  # type: ignore[assignment]
    TOP_RIGHT: "Alignment" = None  # type: ignore[assignment]
    CENTER_LEFT: "Alignment" = None  # type: ignore[assignment]
    CENTER: "Alignment" = None  # type: ignore[assignment]
    CENTER_RIGHT: "Alignment" = None  # type: ignore[assignment]
    BOTTOM_LEFT: "Alignment" = None  # type: ignore[assignment]
    BOTTOM_CENTER: "Alignment" = None  # type: ignore[assignment]
    BOTTOM_RIGHT: "Alignment" = None  # type: ignore[assignment]


# 初始化预设常量
Alignment.TOP_LEFT = Alignment(-1, -1)
Alignment.TOP_CENTER = Alignment(0, -1)
Alignment.TOP_RIGHT = Alignment(1, -1)
Alignment.CENTER_LEFT = Alignment(-1, 0)
Alignment.CENTER = Alignment(0, 0)
Alignment.CENTER_RIGHT = Alignment(1, 0)
Alignment.BOTTOM_LEFT = Alignment(-1, 1)
Alignment.BOTTOM_CENTER = Alignment(0, 1)
Alignment.BOTTOM_RIGHT = Alignment(1, 1)

# ContainerAlignment 到 Alignment 的映射
_CONTAINER_TO_ALIGNMENT = {
    ContainerAlignment.TOP_LEFT: Alignment.TOP_LEFT,
    ContainerAlignment.TOP_CENTER: Alignment.TOP_CENTER,
    ContainerAlignment.TOP_RIGHT: Alignment.TOP_RIGHT,
    ContainerAlignment.CENTER_LEFT: Alignment.CENTER_LEFT,
    ContainerAlignment.CENTER: Alignment.CENTER,
    ContainerAlignment.CENTER_RIGHT: Alignment.CENTER_RIGHT,
    ContainerAlignment.BOTTOM_LEFT: Alignment.BOTTOM_LEFT,
    ContainerAlignment.BOTTOM_CENTER: Alignment.BOTTOM_CENTER,
    ContainerAlignment.BOTTOM_RIGHT: Alignment.BOTTOM_RIGHT,
}


class Align(Component):
    """对齐布局容器（Flutter Align）

    将子组件按指定方式对齐到可用空间中。
    支持 Alignment 浮点坐标对齐和 ContainerAlignment 预设对齐。

    Args:
        alignment: 对齐方式，可以是 Alignment(x, y) 或 ContainerAlignment 枚举/字符串
        width_factor: 宽度因子，Align 自身宽度 = 子组件宽度 * width_factor，None 表示填满父约束
        height_factor: 高度因子，Align 自身高度 = 子组件高度 * height_factor，None 表示填满父约束
    """

    # ── 声明式属性（reactive_attr）──
    width_factor: Optional[float] = reactive_attr(default=None, invalidates="layout")
    height_factor: Optional[float] = reactive_attr(default=None, invalidates="layout")
    # 默认不裁剪：子组件外溢绘制保留；需要裁到自身布局矩形时显式传 True。
    clip_content = reactive_attr(default=False, invalidates="repaint")

    def __init__(
        self,
        child: Optional[Component] = None,
        alignment: Union[Alignment, ContainerAlignment, str] = Alignment.CENTER,
        width_factor: Optional[float] = None,
        height_factor: Optional[float] = None,
        clip_content: bool = False,
        key=None,
    ):
        super().__init__(key=key)
        self.alignment = self._resolve_alignment(alignment)
        self.width_factor = width_factor
        self.height_factor = height_factor
        self.clip_content = bool(clip_content)
        if child:
            self.add_child(child)

    def _resolve_alignment(self, value) -> Alignment:
        """将各种对齐参数统一转为 Alignment 对象"""
        if isinstance(value, Alignment):
            return value
        if isinstance(value, ContainerAlignment):
            return _CONTAINER_TO_ALIGNMENT.get(value, Alignment.CENTER)
        if isinstance(value, str):
            # 尝试作为 ContainerAlignment 字符串
            try:
                ca = ContainerAlignment(value)
                return _CONTAINER_TO_ALIGNMENT.get(ca, Alignment.CENTER)
            except ValueError:
                pass
        return Alignment.CENTER

    @property
    def alignment(self) -> Alignment:
        return self._alignment_obj

    @alignment.setter
    def alignment(self, value: Union[Alignment, ContainerAlignment, str]):
        resolved = self._resolve_alignment(value)
        if getattr(self, "_alignment_obj", None) == resolved:
            return
        self._alignment_obj = resolved
        self.request_layout()

    def get_preferred_size(self) -> Tuple[float, float]:
        if not self._children or not self._children[0].visible:
            return (0.0, 0.0)

        child_w, child_h = self._children[0].get_preferred_size()

        w = child_w * self.width_factor if self.width_factor is not None else child_w
        h = child_h * self.height_factor if self.height_factor is not None else child_h

        return (w, h)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if not self._children or not self._children[0].visible:
            # 子组件隐藏时收缩为 0 尺寸
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        child = self._children[0]

        # 子组件获得宽松约束
        child_constraints = BoxConstraints(
            min_width=0,
            max_width=constraints.max_width if constraints.max_width != float("inf") else float("inf"),
            min_height=0,
            max_height=constraints.max_height if constraints.max_height != float("inf") else float("inf"),
        )

        child_w, child_h = child.layout(child_constraints)

        if child_w == float("inf"):
            child_w = constraints.max_width if constraints.max_width != float("inf") else 100
        if child_h == float("inf"):
            child_h = constraints.max_height if constraints.max_height != float("inf") else 50

        # 计算可用空间
        if self.width_factor is not None:
            available_w = child_w * self.width_factor
        else:
            available_w = constraints.max_width if constraints.max_width != float("inf") else child_w

        if self.height_factor is not None:
            available_h = child_h * self.height_factor
        else:
            available_h = constraints.max_height if constraints.max_height != float("inf") else child_h

        # 使用 Alignment 计算位置
        pos_x, pos_y = self._alignment_obj.resolve(child_w, child_h, available_w, available_h)

        child.set_bounds_internal(int(pos_x), int(pos_y), int(child_w), int(child_h))

        self.width, self.height = constraints.constrain(available_w, available_h)
        return (self.width, self.height)

    def paint_bounds(self) -> Tuple[float, float, float, float]:
        """绘制边界：不裁剪时并入可见子组件的外溢绘制（AGENTS §18）。"""
        if self.clip_content:
            return super().paint_bounds()
        return children_paint_bounds(self._children, self.width, self.height)

    def render(self, context: IGraphicsContext):
        paint_children(self, context)
