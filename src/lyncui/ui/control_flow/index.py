"""
Index 列表渲染组件（SolidJS Index 语义）

按**索引**复用行（非 keyed For）：
- builder 接收 ``(item, index)``；item 是**每索引一个响应式信号 getter**，
  可直接传给组件属性自动绑定（索引内容变化时行内更新，不重建行）
- 列表移动（reorder）不会重建行——每行的索引语义不变，内容原地更新
- 与 For 的差异：For 按 key/item 身份复用（key 变则重建行），
  Index 按索引复用（内容在索引间移动时行不销毁）

适用于纯位置渲染（如按索引更新的仪表盘格子）；需要 keyed 语义请用 For。
"""

import inspect
from typing import Any, Callable, List, Optional, Tuple, cast

from ...core.logger import logger
from ...core.reactive import Owner, create_signal
from ..core import Component
from ._base import layout_vertical_stack


class Index(Component):
    """按索引复用的列表渲染组件（SolidJS Index）"""

    _each: Any
    _builder: Optional[Callable[..., Component]]
    _accepts_index_cache: Optional[bool]

    @property
    def each(self):
        return self._each

    @each.setter
    def each(self, value):
        items = value if value is not None else []
        if callable(items):
            logger.warning(
                "Index: each 传入了普通 callable（%s），无响应式标记，将按静态值处理且"
                "永不更新。响应式列表请传 create_signal/create_memo 的 getter"
                "（注意不要误传 setter）",
                getattr(items, "__name__", None) or repr(items),
            )
        if items is self._each:
            return
        self._each = items
        if self._is_mounted:
            self._rebuild()

    @property
    def builder(self):
        return self._builder

    @builder.setter
    def builder(self, value):
        if value is self._builder:
            return
        self._builder = value
        self._accepts_index_cache = None
        if self._is_mounted:
            self._destroy_all_children()
            self._rebuild()

    def __init__(
        self,
        each=None,
        builder: Optional[Callable[..., Component]] = None,
        key=None,
    ):
        """
        Args:
            each: 列表数据源（列表或 Signal/Memo getter）
            builder: 行构造函数，接收 ``(item, index)``；item 为响应式 getter
                     （单参签名 ``(item)`` 亦支持，此时不接收 index）
            key: 组件标识键
        """
        super().__init__(key=key)

        # 纯内部状态（无 property）
        self._each = []
        self._builder = builder
        self._accepts_index_cache = None
        # 每索引一个信号（getter, setter）：行内响应式绑定同一 getter 跨索引更新
        self._item_signals: List[Tuple[Callable[[], Any], Callable[[Any], None]]] = []
        # 子组件统一存放在基类 _children
        # 每行一个子树 owner：行内 builder 创建的 memo/effect 随行销毁
        self._item_owners: List[Owner] = []

        # property 参数走 setter，触发响应式绑定
        if each is not None:
            self.each = each

    def _builder_accepts_index(self) -> bool:
        """检测 builder 是否接收第二个参数 index（结果缓存，builder 变化时失效）"""
        cached = self._accepts_index_cache
        if cached is None:
            if not self._builder:
                cached = False
            else:
                try:
                    cached = len(inspect.signature(self._builder).parameters) >= 2
                except (TypeError, ValueError):
                    logger.warning(
                        "Index: 无法探测 builder 的签名（%s），将按单参 (item) 调用。",
                        getattr(self._builder, "__name__", None) or repr(self._builder),
                    )
                    cached = False
            self._accepts_index_cache = cached
        return cached

    def _item_getter(self, index: int) -> Callable[[], Any]:
        """索引 index 的 item 响应式 getter（可直接绑定组件属性）"""
        while len(self._item_signals) <= index:
            self._item_signals.append(create_signal(cast(Any, None)))
        return self._item_signals[index][0]

    def _sync_item_signals(self, items: List[Any]) -> None:
        """把每个索引的当前值写入对应信号（列表变化时行内容原地更新）"""
        while len(self._item_signals) < len(items):
            self._item_signals.append(create_signal(cast(Any, None)))
        for index, value in enumerate(items):
            self._item_signals[index][1](value)

    def _rebuild(self) -> None:
        items = self._each
        self._sync_item_signals(items)
        accepts_index = self._builder_accepts_index()

        # 行数与列表长度对齐：不足则新增（新索引），超出则销毁
        while len(self._children) < len(items):
            index = len(self._children)
            if self._builder is None:
                break
            item = self._item_getter(index)
            if accepts_index:
                child, owner = self._build_single_child(self._builder, item, index)
            else:
                child, owner = self._build_single_child(self._builder, item)
            assert child is not None and owner is not None
            self.add_child(child)
            self._item_owners.append(owner)

        while len(self._children) > len(items):
            self.remove_child(self._children[-1])
            if self._item_owners:
                self._release_subtree_owner(self._item_owners.pop())

        self.request_layout()

    def _destroy_all_children(self) -> None:
        for child in list(self._children):
            self.remove_child(child)
        for owner in self._item_owners:
            self._release_subtree_owner(owner)
        self._item_owners.clear()

    def mount(self):
        super().mount()
        self._rebuild()

    def unmount(self):
        self._destroy_all_children()
        super().unmount()

    def layout(self, constraints):
        # 与 For 一致：垂直堆叠（控制流不承担布局的简化版，无 padding/spacing）
        return layout_vertical_stack(self._children, constraints)

    def render(self, context):
        for child in self._children:
            child.paint(context)


__all__ = ["Index"]
