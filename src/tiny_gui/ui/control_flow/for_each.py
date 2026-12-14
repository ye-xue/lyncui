"""
For 列表渲染组件
类似 Vue 的 v-for
"""

import inspect
import math
from typing import Any, Callable, Dict, Optional, cast

from ...core import Rect
from ...core.logger import logger
from ...core.reactive import Owner, create_effect, untrack
from ...core.store import is_store
from ...theme import theme_manager
from ..core import Component
from ..motion import MotionValue
from ._base import layout_vertical_stack


class _DuplicateKey:
    """重复 key 的命名空间包装：与任何用户 key 不可能相等/同哈希

    同一轮 rebuild 中出现重复 key 时，第 2 次及之后的项改用此包装键，
    使每个项拥有独立的 map 槽位——避免旧子组件被双重卸载、
    以及后续更新时产生永不卸载的孤儿子组件（内存泄漏）。
    """

    __slots__ = ("original", "index")

    def __init__(self, original, index: int):
        self.original = original
        self.index = index

    def __hash__(self):
        return hash(("__tiny_gui_for_duplicate__", self.original, self.index))

    def __eq__(self, other):
        return (
            isinstance(other, _DuplicateKey)
            and self.original == other.original
            and self.index == other.index
        )


class For(Component):
    """列表渲染组件 - 类似 Vue 的 v-for

    根据列表数据动态渲染子组件。
    支持 key 函数用于复用已存在的子组件（类似 Vue 的 :key）。

    复用策略（SolidJS For 语义）：
    - key 相同、item 对象身份未变且 index 未变（同一对象、位置不变）→ 复用子组件，保留状态
    - key 相同但 item 是新对象（数据已更新）→ 重新调用 builder 替换子组件
      （注意：该行内部状态不保留。若需保留行内状态，请保持 item 引用稳定，
      把会变化的字段做成 Signal getter 传给子组件属性实现细粒度更新）
    - store 数据源在列表结构性插入/删除（以及未按 key 对齐的重排）后，原有
      item 子代理会失效（见 ``core.store.StoreNode`` 的「子代理失效边界」）；
      For 以**传入 builder 的 item 对象身份**判定复用，失效代理会让该行重建，
      builder 重新拿到当前 store 中的活代理——行内
      ``on_click=lambda: item[...] = ...`` 写入不会命中已失效的旧代理。
    - builder 接收 index 时，列表移动导致 index 变化 → 重建该项，保证序号渲染正确
    - key 新增 → 创建子组件
    - key 移除 → 卸载子组件
    - 重复 key → 第 2 次及之后的项按新增处理并记录 warning（每项独立槽位，
      不复用、不误卸载，移除时正常清理）

    因此 builder 函数可直接读取 item 字段渲染（无需手动 create_memo），
    只要修改 item 时返回新对象即可触发该项重渲染（不可变更新模式）。

    支持四种数据源：
    1. 普通列表：For(each=["A", "B"], builder=lambda item: Text(text=item))
    2. 响应式信号：For(each=items_signal, builder=lambda item: Text(text=item))
    3. 响应式列表：For(each=todos_signal, builder=lambda item: Text(text=item["text"]))
       （create_signal 返回的 getter，setter 更新自动触发 UI 更新）
    4. Store 列表代理：For(each=store_todos, builder=...)
       结构变化（append/insert/remove/整体替换）自动增删子组件；
       行内字段突变**不重建整行**（item 代理身份未变），细粒度更新由
       builder 内的 memo 模式承担：
           builder=lambda item: Text(text=create_memo(lambda: item["text"]))

    each 是 property，传入响应式数据源时基类自动绑定。

    新增行高亮（``highlight_new``，审计 §4.10 建议）：
    聊天消息 / 实时日志 / 任务流等「新内容到达」场景需要让用户注意到新增行。
    开启后，列表结构更新时**新增**的行（key 首次出现）在挂载时绘制
    ``primary_bg`` 渐隐高亮（``highlight_duration`` 秒，走 ``MotionValue`` +
    motion token；动效 reduced / off 时直接落终值、不注册动画帧）。
    key 复用 / 数据更新不重复高亮；首次填充（mount）与 builder / key 变化引起的
    整体重建不触发；默认关闭 = 零视觉变化。

    空列表占位：使用 Show 组件控制，条件须用 create_memo 派生
    （普通 lambda 不是响应式值，传给 when 会按静态真值处理、永不更新）：
        is_empty = create_memo(lambda: len(todos()) == 0)
        Show(when=is_empty, builder=lambda: Text("暂无数据"))
    For 自身只负责列表渲染。

    使用示例：
        # 普通列表
        For(
            each=["Apple", "Banana"],
            builder=lambda item: Text(text=item)
        )

        # 响应式列表（推荐：create_signal + setter 更新）
        todos, set_todos = create_signal([{"id": 1, "text": "学习", "done": False}])
        For(
            each=todos,  # 传入 create_signal 的 getter
            builder=lambda item, index: Text(text=f"{index + 1}. {item['text']}"),
            key=lambda item: item["id"],  # 可选，用于复用优化
        )

        # Store 列表
        todos, set_todos = create_store([{"id": 1, "text": "学习", "done": False}])
        For(
            each=todos,
            key=lambda item: item["id"],
            builder=lambda item: Text(text=item["text"]),  # 行内快照
            # 或：Text(text=create_memo(lambda: item["text"]))  # 字段级响应
        )
    """

    # 类级类型声明（property 定义先于 __init__ 赋值，mypy 需显式注解）
    _each: Any
    _builder: Optional[Callable[..., Component]]
    _key_fn: Optional[Callable[[Any], Any]]
    _accepts_index_cache: Optional[bool]
    _store_cleanup: Optional[Callable[[], None]]
    # 新增行高亮（highlight_new）状态
    _highlight_new: bool
    _highlight_duration: float
    _highlights_armed: bool
    _highlight_motions: Dict[Component, MotionValue]

    @property
    def each(self):
        return self._each

    @each.setter
    def each(self, value):
        items = value if value is not None else []
        if callable(items):
            logger.warning(
                "For: each 传入了普通 callable（%s），无响应式标记，将按静态值处理且"
                "永不更新。响应式列表请传 create_signal/create_memo 的 getter"
                "（注意不要误传 setter）",
                getattr(items, "__name__", None) or repr(items),
            )
        # 同一列表对象重复赋值（如绑定 effect 因其他依赖重跑触发）无需重建
        if items is self._each:
            return
        self._each = items
        if self._is_mounted:
            self._refresh_children()

    @property
    def key_fn(self) -> Optional[Callable[[Any], Any]]:
        """行 key 提取函数（``For(each, builder, key=...)`` 的 key 参数）。

        注意：``For.key`` 是基类组件标识键，行 key 函数通过本属性读写。
        """
        return self._key_fn

    @key_fn.setter
    def key_fn(self, value: Optional[Callable[[Any], Any]]):
        if value is self._key_fn:
            return
        self._key_fn = value
        if self._is_mounted:
            self._rebuild_all_suppressing_highlights()

    # ==================== 新增行高亮（highlight_new） ====================

    @property
    def highlight_new(self) -> bool:
        """新增行是否绘制 ``primary_bg`` 渐隐高亮（默认 False = 零视觉变化）。

        ``True`` 时仅对列表结构更新中**新增**的行（key 首次出现）触发一次渐隐
        高亮；key 复用 / 数据更新、首次填充（mount）、builder / key 变化引起的
        整体重建均不重复高亮。运行期置 ``False`` 会立即清除尚未结束的高亮。
        """
        return self._highlight_new

    @highlight_new.setter
    def highlight_new(self, value: bool):
        normalized = bool(value)
        if self._highlight_new == normalized:
            return
        self._highlight_new = normalized
        if not normalized:
            # 关闭后不得残留高亮：立即落终值并注销动画
            self._clear_all_highlights()
        self.request_repaint()

    @property
    def highlight_duration(self) -> float:
        """新增行高亮渐隐时长（秒，默认 2.0；0 = 不播动画，直接落终值）。

        在行新增时读取；运行期修改只影响之后新增的行（既有高亮按原时长继续）。
        """
        return self._highlight_duration

    @highlight_duration.setter
    def highlight_duration(self, value: float):
        converted = float(value)
        if not math.isfinite(converted) or converted < 0.0:
            raise ValueError("highlight_duration 必须为 >= 0 的有限秒数")
        if self._highlight_duration == converted:
            return
        self._highlight_duration = converted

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
            # 渲染函数已变化：销毁全部子组件后重建（复用逻辑会误判为"引用未变"）
            self._rebuild_all_suppressing_highlights()
        else:
            self.request_layout()

    def __init__(
        self,
        each=None,
        builder: Optional[Callable[[Any, int], Component]] = None,
        key: Optional[Callable[[Any], Any]] = None,
        highlight_new: bool = False,
        highlight_duration: float = 2.0,
    ):
        """
        Args:
            each: 要渲染的列表数据（列表、Signal/Memo getter、Store 列表代理）
            builder: 列表项渲染函数，接收单个项（以及可选的 index）并返回 Component
            key: key 生成函数，用于复用已存在的子组件
            highlight_new: 新增行是否绘制 ``primary_bg`` 渐隐高亮（默认 False =
                零视觉变化）。适用于聊天消息 / 实时日志 / 任务流等「新内容到达」提示：
                列表结构更新时新增的行（key 首次出现）在挂载时高亮并渐隐；key 复用 /
                数据更新、首次填充与 builder / key 整体重建不重复高亮。
            highlight_duration: 新增行高亮渐隐时长（秒，默认 2.0；0 = 不播动画直接
                落终值）；动效 reduced / off 时同样直接落终值、不注册动画帧。
        """
        super().__init__()

        # 纯内部状态（无 property）
        self._each = []
        self._builder = builder
        self._key_fn = key
        self._accepts_index_cache = None
        self._store_cleanup: Optional[Callable[[], None]] = None
        self._item_map: Dict[Any, Component] = {}
        # key → 传给 builder 的 item 对象（普通列表为元素，store 列表为路径子代理）
        # 复用判定要求身份一致：旧代理失效后必须重建该行，builder 才会拿到活代理
        self._item_proxy_map: Dict[Any, Any] = {}
        self._item_index_map: Dict[Any, int] = {}
        # 每个存活 item 的子树 owner：builder 内创建的 memo/effect
        # 随行销毁（ADR 0001）
        self._item_owner_map: Dict[Any, Owner] = {}
        # 新增行高亮：存储字段先于 setter 初始化（相等守卫会读取）
        self._highlight_new = False
        self._highlight_duration = 2.0
        self._highlights_armed = False
        self._highlight_motions: Dict[Component, MotionValue] = {}
        self.padding = 0
        self.spacing = 0

        # property 参数走 setter，触发响应式绑定
        if each is not None:
            self.each = each
        self.highlight_new = highlight_new
        self.highlight_duration = highlight_duration

    def _teardown_store_subscription(self) -> None:
        """取消 store 结构订阅（数据源切换/卸载时调用）"""
        if self._store_cleanup is not None:
            self._store_cleanup()
            self._store_cleanup = None

    def _setup_store_subscription(self) -> None:
        """订阅 store 列表结构：长度 + 逐项 key（index 值信号捕捉项替换/移动）

        builder 在 untrack 中执行：行内字段读取不成为结构订阅依赖，
        字段突变不会重建整行（精细更新由 builder 内 memo 承担）。
        """
        items = self._each

        def sync():
            _ = len(items)  # 结构信号：增删项触发
            for item in items:  # 迭代同时订阅各 index 值信号
                self._make_key(item)
            untrack(lambda: self._rebuild_children(items))

        # detached=True：订阅生命周期归组件自身（unmount 统一清理）
        self._store_cleanup = create_effect(sync, detached=True)

    def _refresh_children(self) -> None:
        """按数据源类型刷新子组件（store → 重建结构订阅；其他 → 直接重建）"""
        self._teardown_store_subscription()
        if is_store(self._each):
            self._setup_store_subscription()
        else:
            self._rebuild_children(self._each)

    def _builder_accepts_index(self) -> bool:
        """检测 builder 是否接收第二个参数 index（结果缓存，builder 变化时失效）

        按 ``inspect.signature`` 参数个数探测 arity：≥2 时按 ``(item, index)``
        调用，否则按 ``(item)`` 调用。探测失败时按单参处理并记录 warning。
        """
        cached = self._accepts_index_cache
        if cached is None:
            if not self._builder:
                cached = False
            else:
                try:
                    cached = len(inspect.signature(self._builder).parameters) >= 2
                except (TypeError, ValueError):
                    logger.warning(
                        "For: 无法探测 builder 的签名（%s），将按单参 (item) 调用。"
                        "如需 index，请使用显式签名的函数/lambda",
                        getattr(self._builder, "__name__", None) or repr(self._builder),
                    )
                    cached = False
            self._accepts_index_cache = cached
        return cached

    def _make_key(self, item) -> Any:
        """生成 item 的复用键；key 函数返回不可哈希值时给出明确错误"""
        if self._key_fn is None:
            return id(item)
        key = self._key_fn(item)
        try:
            hash(key)
        except TypeError:
            raise TypeError(
                f"For 的 key 函数返回了不可哈希的值（{type(key).__name__}），"
                f"无法用作复用键。请让 key 返回 str/int 等可哈希值（如 item['id']）"
            ) from None
        return key

    # ==================== 新增行高亮 ====================

    def _rebuild_all_suppressing_highlights(self) -> None:
        """整体重建（builder / key 变化）：既有行不算新增，不触发高亮。"""
        armed = self._highlights_armed
        self._highlights_armed = False
        try:
            self._destroy_all_children()
            self._refresh_children()
        finally:
            self._highlights_armed = armed

    def _start_highlight(self, child: Component) -> None:
        """为新增行启动 ``primary_bg`` 渐隐高亮（仅 key 首次出现的行）。

        用 ``MotionValue`` 驱动 1 → 0 进度：动效 reduced / off、时长 0 或组件无
        窗口时直接落终值（不注册动画帧）；动画期间每帧只 ``request_repaint``。
        """
        existing = self._highlight_motions.pop(child, None)
        if existing is not None:
            existing.dispose()
        motion = MotionValue(self, initial=1.0, duration=self._highlight_duration, curve="leave")
        self._highlight_motions[child] = motion
        motion.set_target(0.0)
        if not motion.is_animating:
            # 降级路径（reduced / off、时长 0、无窗口）：已直接落终值，无需保留状态
            motion.dispose()
            self._highlight_motions.pop(child, None)

    def _clear_highlight(self, child: Optional[Component]) -> None:
        """停止并注销单行高亮（行被移除 / 整体销毁时调用）。"""
        if child is None:
            return
        motion = self._highlight_motions.pop(child, None)
        if motion is not None:
            motion.dispose()

    def _clear_all_highlights(self) -> None:
        """停止并注销全部高亮（运行期关闭 highlight_new / 卸载时调用）。"""
        for motion in self._highlight_motions.values():
            motion.dispose()
        self._highlight_motions.clear()

    def _paint_highlight(self, context, child: Component) -> None:
        """在子组件下方绘制渐隐高亮（绘制期属性，逐帧只 request_repaint）。"""
        motion = self._highlight_motions.get(child)
        if motion is None:
            return
        progress = max(0.0, min(1.0, motion.value))
        if progress <= 0.0:
            # 渐隐结束（或降级直接落终值）：释放 controller，后续帧零开销
            if not motion.is_animating:
                motion.dispose()
                self._highlight_motions.pop(child, None)
            return
        theme = theme_manager.current_theme
        context.draw_rectangle(
            Rect(0, child.offset_y, self.width, child.height),
            fill_color=theme.primary_bg.with_alpha(progress),
            radius=float(theme.border_radius_sm),
        )

    def _rebuild_children(self, items):
        """根据列表数据重建子组件，使用 key + 引用相等性 + index 决定复用或重渲染

        - key 相同、item 对象身份未变（is）且 index 未变 → 复用子组件，保留状态
        - key 相同但 item 是新对象 → 卸载旧子组件并重新调用 builder
        - builder 使用 index 且 index 变化（列表移动）→ 重建该项，保证序号正确
        - key 新增 → 创建子组件
        - key 移除 → 卸载子组件
        - 同一轮出现重复 key → 第 2 次起改用 _DuplicateKey 命名空间键：
          每项独立槽位，不复用、不误卸载旧子组件，移除时正常清理（记录 warning）

        身份判定按 **传入 builder 的 item 对象本身**：普通列表为元素对象；
        store 列表为路径子代理。store 就地字段突变不改变子代理身份 → 不重建行；
        整体替换 / 结构性插入删除会丢弃旧子代理（旧代理进入失效状态）→
        该行重建，builder 重新读取到当前活代理；按 key 对齐的 ``reconcile``
        重排保留子代理，行继续复用。
        """
        accepts_index = self._builder_accepts_index()

        new_item_map = {}
        new_proxy_map = {}
        new_index_map = {}
        new_owner_map = {}
        new_children = []

        for index, item in enumerate(items):
            item_key = self._make_key(item)

            # 重复 key 检测：本轮已消费同 key → 分配命名空间键，避免误复用本轮
            # 已消费的项；命名空间槽位仍按 index 独立查旧节点，保证重复行被替换时
            # 旧子组件能正常卸载/释放 owner（旧实现跳过查找导致永久泄漏）
            if item_key in new_item_map:
                logger.warning(
                    "For: 检测到重复 key（%r，index=%d），该项将按新增处理。"
                    "请检查 key 函数是否对每个 item 返回唯一值",
                    item_key,
                    index,
                )
                item_key = _DuplicateKey(item_key, index)

            existing_child = self._item_map.get(item_key)
            existing_item = self._item_proxy_map.get(item_key)
            existing_index = self._item_index_map.get(item_key)

            if (
                existing_child is not None
                and existing_item is item
                and (not accepts_index or existing_index == index)
            ):
                # item 身份与位置均未变：复用子组件，保留状态（复用同一 VNODE）
                child = existing_child
                owner = self._item_owner_map[item_key]
            else:
                # 新增或数据更新：卸载旧子组件并重新渲染
                if existing_child is not None and hasattr(existing_child, "unmount"):
                    self._clear_highlight(existing_child)
                    existing_child.unmount()
                old_owner = self._item_owner_map.get(item_key)
                if old_owner is not None:
                    self._release_subtree_owner(old_owner)

                if accepts_index:
                    built, built_owner = self._build_single_child(
                        cast(Callable[..., Any], self._builder), item, index
                    )
                else:
                    built, built_owner = self._build_single_child(
                        cast(Callable[..., Any], self._builder), item
                    )
                assert built is not None and built_owner is not None
                child, owner = built, built_owner
                self.add_child(child)
                # 仅「新增行」（key 首次出现）触发高亮：key 复用 / 数据更新不重复
                if existing_child is None and self._highlight_new and self._highlights_armed:
                    self._start_highlight(child)

            new_item_map[item_key] = child
            new_proxy_map[item_key] = item
            new_index_map[item_key] = index
            new_owner_map[item_key] = owner
            new_children.append(child)

        # 卸载已移除的子组件
        old_keys = set(self._item_map.keys())
        new_keys = set(new_item_map.keys())
        removed_keys = old_keys - new_keys

        for key in removed_keys:
            removed_child = self._item_map[key]
            self._clear_highlight(removed_child)
            self.remove_child(removed_child)
            self._release_subtree_owner(self._item_owner_map.get(key))

        self._item_map = new_item_map
        self._item_proxy_map = new_proxy_map
        self._item_index_map = new_index_map
        self._item_owner_map = new_owner_map
        self._children = new_children

        self.request_layout()

    def _destroy_all_children(self):
        """销毁全部子组件，用于渲染函数变化时的强制重建"""
        self._clear_all_highlights()
        for child in list(self._children):
            self.remove_child(child)
        for owner in self._item_owner_map.values():
            self._release_subtree_owner(owner)

        self._item_map.clear()
        self._item_proxy_map.clear()
        self._item_index_map.clear()
        self._item_owner_map.clear()

    def mount(self):
        super().mount()
        # mount 时首次构建（此时 _is_mounted 已为 True；store 数据源建立结构订阅）。
        # 首次填充不算「新增行」：不触发 highlight_new 高亮。
        self._highlights_armed = False
        try:
            self._refresh_children()
        finally:
            self._highlights_armed = True

    def unmount(self):
        self._teardown_store_subscription()
        self._destroy_all_children()
        self._highlights_armed = False
        super().unmount()

    def layout(self, constraints):
        return layout_vertical_stack(
            self._children,
            constraints,
            padding=self.padding,
            spacing=self.spacing,
        )

    def render(self, context):
        for child in self._children:
            if self._highlight_motions:
                self._paint_highlight(context, child)
            child.paint(context)
