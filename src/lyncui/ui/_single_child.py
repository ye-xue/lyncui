"""单子组件包装器的 ``child`` property 公共实现。

包装型组件（Tooltip / Popover / Popconfirm / Fullscreen / AnimatedProps 等）
运行期替换 ``child`` 时必须走组件树语义：旧子树 ``remove_child``（卸载 +
清 parent），新子树 ``add_child``（挂载 + 继承 context），并触发重布局。
"""

from typing import Optional

from .core import Component


class SingleChildPropertyMixin(Component):
    """为 ``_child`` 字段提供统一的 ``child`` 读写 property。"""

    _child: Optional[Component]

    @property
    def child(self) -> Optional[Component]:
        """被包装的子组件（运行期可替换 / 置 None）。"""
        return self._child

    @child.setter
    def child(self, value: Optional[Component]):
        if self._child is value:
            return
        old = self._child
        if old is not None and old in self._children:
            self.remove_child(old)
        self._child = value
        if value is not None and value not in self._children:
            self.add_child(value)
        self.request_layout()


__all__ = ["SingleChildPropertyMixin"]
