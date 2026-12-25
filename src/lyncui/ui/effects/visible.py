"""
Visible 可见性控制组件（``Show(keep_alive=True)`` 的便捷包装）
通过 visible 属性控制子组件的显示/隐藏
"""

from typing import List, Optional

from ..control_flow.show import Show
from ..core import Component
from ..enums import CrossAxisAlignment, MainAxisSize
from ..layouts import Column


class Visible(Show):
    """
    可见性控制组件

    控制子组件的显示/隐藏（不销毁组件，仅隐藏并保留状态）。
    等价于 ``Show(when=..., builder=..., keep_alive=True)``。

    支持两种用法：
    1. 普通布尔值：Visible(when=True, children=[Text(...)])
    2. 响应式信号：Visible(when=show_signal, children=[Text(...)])

    与 Show 的区别：
    - Show：条件为 false 时销毁子组件，条件为 true 时重新创建
    - Visible：条件为 false 时仅隐藏子组件，保留组件状态

    ``when`` 继承自 ``Show``，传入 Signal getter 时基类自动绑定响应式。
    """

    def __init__(
        self,
        when: bool = True,
        child: Optional[Component] = None,
        children: Optional[List[Component]] = None,
        key=None,
    ):
        """
        Args:
            when: 可见性条件（布尔值或 Signal/Memo getter）
            child: 单个子组件
            children: 多个子组件列表（与 child 同时提供时按 child 在前合并）
            key: 组件标识键
        """
        items: List[Component] = []
        if child is not None:
            items.append(child)
        if children:
            items.extend(children)

        builder = self._make_builder(items)
        super().__init__(when=when, builder=builder, keep_alive=True, key=key)

    @staticmethod
    def _make_builder(items: List[Component]):
        if not items:
            return None
        if len(items) == 1:
            return lambda: items[0]

        def _build_column() -> Component:
            # MIN/START 保持旧 Visible 的 shrink-wrap + 左对齐堆叠语义
            return Column(
                children=items,
                spacing=0,
                main_axis_size=MainAxisSize.MIN,
                cross_axis_align=CrossAxisAlignment.START,
            )

        return _build_column
