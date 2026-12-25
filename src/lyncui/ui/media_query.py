"""
MediaQuery 上下文感知机制（Flutter MediaQuery）

提供窗口尺寸、DPI 等信息的全局访问，组件可通过 MediaQuery.of() 获取。

使用方式：
    # 在组件中获取 MediaQuery 数据
    data = MediaQuery.of(self)
    if data.width < 768:
        # 移动端布局
        ...

    # 使用 LayoutBuilder 根据约束条件构建不同布局
    LayoutBuilder(
        builder=lambda constraints: (
            Row(children=[...]) if constraints.max_width >= 768
            else Column(children=[...])
        )
    )
"""

from typing import Callable, Optional, Tuple

from ..platform.rendering import IGraphicsContext
from ..theme import theme_manager
from .core import BoxConstraints, Component


class MediaQueryData:
    """媒体查询数据（不可变快照）

    存储当前窗口的尺寸、DPI 等信息。
    当窗口尺寸变化时，Window 会调用 update() 更新数据。
    """

    __slots__ = ("_width", "_height", "_dpi_scale")

    def __init__(self, width: int = 0, height: int = 0, dpi_scale: float = 1.0):
        """初始化媒体查询数据。

        Args:
            width: 窗口逻辑宽度（像素）
            height: 窗口逻辑高度（像素）
            dpi_scale: DPI 缩放因子
        """
        self._width = width
        self._height = height
        self._dpi_scale = dpi_scale

    def update(self, width: int, height: int, dpi_scale: Optional[float] = None):
        """更新尺寸数据（由 Window._notify_resize 调用）"""
        self._width = width
        self._height = height
        if dpi_scale is not None:
            self._dpi_scale = dpi_scale

    @property
    def width(self) -> int:
        """窗口逻辑宽度"""
        return self._width

    @property
    def height(self) -> int:
        """窗口逻辑高度"""
        return self._height

    @property
    def dpi_scale(self) -> float:
        """DPI 缩放因子"""
        return self._dpi_scale

    @property
    def breakpoint(self) -> str:
        """当前断点名称（B3-13：即时按当前主题断点计算，不缓存构造期快照）。"""
        return self._calc_breakpoint(self._width)

    @property
    def is_mobile(self) -> bool:
        """是否为移动端尺寸（< 768px）"""
        return self._width < theme_manager.current_theme.breakpoint_sm

    @property
    def is_tablet(self) -> bool:
        """是否为平板尺寸（768px ~ 992px）"""
        return theme_manager.current_theme.breakpoint_sm <= self._width < theme_manager.current_theme.breakpoint_md

    @property
    def is_desktop(self) -> bool:
        """是否为桌面尺寸（>= 992px）"""
        return self._width >= theme_manager.current_theme.breakpoint_md

    @property
    def is_large_desktop(self) -> bool:
        """是否为大桌面尺寸（>= 1200px）"""
        return self._width >= theme_manager.current_theme.breakpoint_lg

    @staticmethod
    def _calc_breakpoint(width: int) -> str:
        """根据宽度计算断点名称"""
        if width >= theme_manager.current_theme.breakpoint_xl:
            return "xl"
        elif width >= theme_manager.current_theme.breakpoint_lg:
            return "lg"
        elif width >= theme_manager.current_theme.breakpoint_md:
            return "md"
        elif width >= theme_manager.current_theme.breakpoint_sm:
            return "sm"
        else:
            return "xs"

    def __repr__(self):
        return (
            f"MediaQueryData(width={self._width}, height={self._height}, "
            f"dpi_scale={self._dpi_scale}, breakpoint='{self.breakpoint}')"
        )


class MediaQuery:
    """媒体查询访问器（静态工具类，类似 Flutter 的 MediaQuery.of()）

    通过组件树向上查找 Window，获取 MediaQueryData。

    用法：
        data = MediaQuery.of(component)
        print(data.width, data.height, data.breakpoint)
        if data.is_mobile:
            ...
    """

    @staticmethod
    def of(component: Component) -> MediaQueryData:
        """获取组件所属窗口的 MediaQueryData

        Args:
            component: 任意组件实例

        Returns:
            MediaQueryData 实例；组件不在窗口树中时返回默认实例（不抛异常）

        Raises:
            RuntimeError: 不会抛出（历史 docstring 曾声明会抛，实际返回默认值）
        """
        window = component.get_root_window()
        if window is None:
            return MediaQueryData()

        data = getattr(window, "_media_query_data", None)
        if data is None:
            # 懒初始化
            data = MediaQueryData(
                width=int(window.width),
                height=int(window.height),
            )
            window._media_query_data = data

        return data


class LayoutBuilder(Component):
    """布局构建器（Flutter LayoutBuilder）

    根据父组件传递的约束条件动态构建子组件。
    当约束变化时（如窗口 resize），自动重建子组件。

    Example:
        LayoutBuilder(
            builder=lambda constraints: (
                Row(children=[nav, Expanded(child=content)])
                if constraints.max_width >= 768
                else Column(children=[nav, content])
            )
        )
    """

    def __init__(self, builder: Optional[Callable[[BoxConstraints], Component]] = None, key=None):
        """初始化布局构建器。

        Args:
            builder: 回调函数，接收 BoxConstraints 约束参数，返回构建的子组件
            key: 组件标识键
        """
        super().__init__(key=key)
        self._builder = builder
        self._last_constraints: Optional[Tuple[float, float, float, float]] = None
        self._built_child: Optional[Component] = None

    def get_preferred_size(self) -> Tuple[float, float]:
        if self._built_child:
            return self._built_child.get_preferred_size()
        return (100.0, 50.0)

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        if self._builder is None:
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        # 检查约束是否变化，变化时重建子组件
        constraints_key = (constraints.min_width, constraints.max_width, constraints.min_height, constraints.max_height)

        if constraints_key != self._last_constraints:
            self._last_constraints = constraints_key

            # 移除旧子组件
            if self._built_child is not None:
                old_child = self._built_child
                if old_child in self._children:
                    self.remove_child(old_child)

            # 构建新子组件：在 LayoutBuilder 的 context 作用域内执行 builder，
            # 子树内的 use_context 才能读到上层 Provider（§23）。
            self._built_child = self._run_builder(self._builder, constraints)
            if self._built_child:
                self.add_child(self._built_child)

        # 布局子组件
        if self._built_child:
            child_w, child_h = self._built_child.layout(constraints)
            self._built_child.set_bounds_internal(0, 0, child_w, child_h)
            self.width, self.height = constraints.constrain(child_w, child_h)
        else:
            self.width, self.height = constraints.constrain(0, 0)

        return (self.width, self.height)

    def render(self, context: IGraphicsContext):
        if self._built_child:
            self._built_child.paint(context)
