"""
绘制型效果器共享基类

提供「单子组件包装器」的公共布局逻辑：尺寸跟随子组件，
子组件定位到局部 (0,0)。渲染与命中测试由子类实现。
"""

from typing import Optional

from ..core import BoxConstraints, Component


class _SingleChildEffectBase(Component):
    """单子组件效果器基类

    布局约定（与 Opacity/ClipRect 一致）：
    - 透明代理：父约束原样下传（效果器不改变子组件布局）
    - 自身尺寸 = 子组件经约束钳制后的尺寸
    - 子组件通过 set_bounds_internal(0, 0, ...) 定位到局部原点
    """

    def __init__(self, child: Optional[Component] = None, **kwargs):
        super().__init__(**kwargs)
        self._child: Optional[Component] = None
        self.child = child

    @property
    def child(self) -> Optional[Component]:
        """被包装的子组件（运行期可替换 / 置 None，走组件树挂载卸载）。"""
        return self._child

    @child.setter
    def child(self, value: Optional[Component]):
        if self._child is value:
            return
        old = self._child
        if old is not None and old in self._children:
            # remove_child：卸载旧子树并清 parent，避免旧子树滞留挂载
            self.remove_child(old)
        self._child = value
        if value is not None and value not in self._children:
            self.add_child(value)
        self.request_layout()

    def get_preferred_size(self):
        if self._child:
            return self._child.get_preferred_size()
        return (0, 0)

    def layout(self, constraints: BoxConstraints):
        # 父约束原样下传：Align / Container 等填充型子组件需要完整可用空间
        if self._child is None:
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)
        child_w, child_h = self._child.layout(constraints)
        self.width, self.height = constraints.constrain(child_w, child_h)
        self._child.set_bounds_internal(0, 0, child_w, child_h)
        return (self.width, self.height)

    def find_component_at(self, x: float, y: float):
        # disabled 只禁交互：命中落在效果器自身，不再下传给子组件
        if self.disabled:
            return self if self.visible and self.contains_point(x, y) else None
        return super().find_component_at(x, y)
