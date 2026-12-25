"""
Switch 多分支条件渲染组件

类似 Vue 的 v-if/v-elif/v-else；形态对齐 SolidJS 的 Switch + Match 组合：
Switch 负责评估与构建，Match 只是轻量分支描述符（见 match.py）。
"""

from typing import Callable, List, Optional, Tuple

from ...core.logger import logger
from ...core.reactive import Owner, create_effect, is_reactive
from ..core import Component
from ._base import _SingleChildControlFlow
from .match import Match

# fallback 分支的内部标识（与 cases 索引区分；None 表示无命中）
_FALLBACK_BRANCH = -1


class Switch(_SingleChildControlFlow):
    """
    多分支条件渲染组件

    根据一组 Match 描述符选择一个分支显示，仅命中分支的 builder 会被调用，
    未命中分支不会构造任何组件（避免无谓实例化与副作用）。
    全部未命中时调用 `fallback`（builder thunk，默认 None = 不显示）。

    采用 builder 模式：Match.builder 是构造函数而非预构造实例，
    与 For 的 builder=lambda、Show 的 builder=lambda 风格一致。

    builder 只返回**单个 Component**——Switch 是控制流组件，不承担布局职责，
    layout 直接把父约束透传给子组件。若需分支内显示多个子组件，
    请用 Column/Row 包裹后返回。

    分支重建语义（对齐 SolidJS 非 keyed Switch/Match）：
    响应式模式下仅当"命中分支"变化时才销毁并重建子组件；同一分支内条件值
    变化（如两个 truthy 值之间切换）不会重建，现有子组件原样保留。分支内
    内容随数据变化应由子组件的响应式属性承担（把 Signal/Memo getter 传给
    子组件 property）。builder 在 untrack 中执行（由 ``Component._run_builder``
    统一保证）：builder 内直接读取信号既不会建立依赖也不会触发更新，
    构造结果视为该次分支的静态快照。

    使用示例：
        # 静态条件
        Switch(
            cases=[
                Match(when=True, builder=lambda: Text(text="始终显示")),
            ],
        )

        # 响应式条件 + else 分支 + fallback
        status, set_status = create_signal('loading')
        Switch(
            cases=[
                Match(when=is_loading, builder=lambda: Text(text="加载中...")),
                Match(when=is_error, builder=lambda: Text(text="出错")),
                Match(when=None, builder=lambda: Text(text="正常内容")),  # else
            ],
            fallback=lambda: Text(text="无匹配"),
        )
    """

    # 类级类型声明（property 定义先于 __init__ 赋值，mypy 需显式注解）
    _cases: List[Match]
    _fallback: Optional[Callable[[], Component]]

    @property
    def cases(self):
        return self._cases

    @cases.setter
    def cases(self, value: Optional[List[Match]]):
        normalized = value if value is not None else []
        for case in normalized:
            if not isinstance(case, Match):
                raise TypeError(
                    "Switch 的 cases 必须由 Match 描述符构成，例如 "
                    "Match(when=cond, builder=lambda: Text(...))；"
                    f"收到 {type(case).__name__}"
                )
            if case.builder is not None and not callable(case.builder):
                raise TypeError(
                    "Match 的 builder 必须是返回 Component 的函数（thunk），"
                    f"收到 {type(case.builder).__name__}"
                )
            if callable(case.when) and not is_reactive(case.when):
                logger.warning(
                    "Switch: Match.when 传入了普通 callable（%s），无响应式标记，"
                    "将按静态真值处理且永不更新。响应式条件请传 create_signal/"
                    "create_memo 的 getter（注意不要误传 setter）",
                    getattr(case.when, "__name__", None) or repr(case.when),
                )
        # 同值短路：重建订阅会销毁并重建子组件，代价高（cases 内含描述符对象，
        # 无法可靠深比较，用引用/空值判断）
        if normalized is self._cases or (value is None and not self._cases):
            return
        self._cases = normalized
        if self._is_mounted:
            self._rebuild_subscription()

    @property
    def fallback(self):
        return self._fallback

    @fallback.setter
    def fallback(self, value):
        if value is not None and not callable(value):
            raise TypeError(
                "Switch 的 fallback 必须是返回 Component 的 builder 函数（thunk），"
                f"收到 {type(value).__name__}"
            )
        if value is self._fallback:
            return
        self._fallback = value
        if self._is_mounted:
            self._rebuild_subscription()

    def __init__(
        self,
        cases: Optional[List[Match]] = None,
        fallback: Optional[Callable[[], Component]] = None,
        key=None,
    ):
        """
        Args:
            cases: Match 描述符列表，按顺序评估，第一个命中（且 builder
                   未返回 None）的分支被构建。Match.when=None 为 else 分支。
            fallback: 全部分支未命中时的兜底 builder（无参函数，返回**单个**
                      Component）；默认 None 表示无命中时不显示任何内容。
            key: 组件标识键
        """
        super().__init__(key=key)

        # 纯内部状态（无 property）
        self._cases = []
        self._fallback = None
        # 子组件统一存放在基类 _children（builder 返回单个 Component）
        self._cleanup_fn: Optional[Callable[[], None]] = None
        # 当前命中分支的标识（cases 索引 / _FALLBACK_BRANCH / None 无命中）。
        # 响应式模式下以"命中分支标识是否变化"作为重建判据，而非子组件实例 identity。
        self._last_matched_branch: Optional[int] = None

        # property 参数走 setter
        self.cases = cases
        self.fallback = fallback

    def _build_branch(self, builder, *args, label: str = "Match.builder"):
        """在独立子树 owner 内执行分支 builder，返回 (组件或 None, owner)"""
        return self._build_single_child(builder, *args, label=label, allow_none=True)

    def _match_branch(self) -> Tuple[Optional[int], Optional[Callable]]:
        """只评估 ``when``，返回 (分支标识, builder)，不执行 builder。

        用于「分支未变则不重建」的快速判定：``_evaluate`` 会执行 builder 才能
        确认它是否返回 None，代价是分支未变时也会产生副作用/绑定。
        """
        for index, case in enumerate(self.cases):
            if case.when is None:
                matched = True
            elif is_reactive(case.when):
                matched = bool(case.when())
            else:
                matched = bool(case.when)

            if not matched or not case.builder:
                continue
            return index, case.builder

        if self._fallback is not None:
            return _FALLBACK_BRANCH, self._fallback
        return None, None

    def _evaluate(self):
        """评估 cases + fallback，返回 (命中分支标识, 分支组件或 None, owner)

        - 无匹配时返回 (None, None, None)
        - 条件读取在 effect 追踪上下文中进行（条件信号是唯一应触发重评估的依赖）
        - builder 在所属子树 owner 作用域内执行（由 ``Component._run_builder``
          统一保证）：分支内读取的信号不会成为 update_branch effect 的依赖，
          而 builder 内创建的 memo/effect 归属该 owner，分支切换或
          放弃时级联释放（ADR 0001）
        - builder 返回 None 视为该分支放弃，继续尝试后续分支
        - builder 返回非 Component 且非 None 的值视为错误，立即抛 TypeError
        """
        for index, case in enumerate(self.cases):
            if case.when is None:
                matched = True
            elif is_reactive(case.when):
                matched = bool(case.when())
            else:
                matched = bool(case.when)

            if not matched:
                continue
            if not case.builder:
                continue

            component, owner = self._build_branch(case.builder)
            if component is None:
                continue
            return index, component, owner

        if self._fallback is not None:
            fallback = self._fallback
            component, owner = self._build_branch(fallback, label="fallback")
            if component is not None:
                return _FALLBACK_BRANCH, component, owner

        return None, None, None

    def _rebuild_subscription(self):
        """清理旧 effect 和子组件，重新评估"""
        if self._cleanup_fn:
            self._cleanup_fn()
            self._cleanup_fn = None

        self._destroy_child()
        self._last_matched_branch = None
        self._setup_subscription()

    def _setup_subscription(self):
        has_reactive = any(is_reactive(case.when) for case in self.cases)

        if has_reactive:

            def update_branch():
                # 先只评估条件：分支未变直接返回，不执行 builder（避免副作用与
                # 临时组件/绑定的重复创建；旧实现会构建后丢弃产物）
                branch, _builder = self._match_branch()
                if branch == self._last_matched_branch:
                    return

                matched_branch, matched, owner = self._evaluate()
                if matched_branch == self._last_matched_branch:
                    # builder 返回 None 后回退到同一分支：保留现有子组件
                    self._release_subtree_owner(owner)
                    return
                self._last_matched_branch = matched_branch
                self._destroy_child()
                if matched is not None:
                    self._create_child(matched, owner)
                else:
                    self._release_subtree_owner(owner)
                    self.request_layout()

            # detached=True：update_branch 重跑时不应级联销毁上一轮在 owner
            # 上下文中构建的子组件订阅（分支未变时子组件被保留，其绑定必须
            # 存活）。清理由 _cleanup_fn / unmount 负责。
            # create_effect 构造时立即执行一次，完成首次分支评估与构建，
            # 不再额外手动调用（避免 builder 双重执行）。
            self._cleanup_fn = create_effect(update_branch, detached=True)
        else:
            matched_branch, matched, owner = self._evaluate()
            self._last_matched_branch = matched_branch
            if matched is not None:
                self._create_child(matched, owner)
            else:
                self._release_subtree_owner(owner)

    def _create_child(self, child, owner: Optional[Owner] = None):
        self.add_child(child)
        self._child_owner = owner

        self.request_layout()

    def mount(self):
        super().mount()
        if not self._cleanup_fn:
            self._setup_subscription()

    def unmount(self):
        if self._cleanup_fn:
            self._cleanup_fn()
            # 清理后必须置空：mount() 以 _cleanup_fn 是否存在判断是否需要重建
            # 订阅，残留旧 cleanup 会让重挂载后永久无内容（P1）。
            self._cleanup_fn = None
        self._destroy_child()
        self._last_matched_branch = None
        self.request_layout()
        super().unmount()
