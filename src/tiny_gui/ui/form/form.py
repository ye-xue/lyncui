"""Form / FormItem 表单体系（Flutter 风格布局）。

- 布局：``FormItem`` 默认 label 在上、控件在下（``Column``）；传 ``label_width``
  数值时 label 固定宽度、控件用 ``Expanded`` 占满剩余宽度（``Row`` 组合）；
  ``label_width="auto"`` 时同样在左侧显示 label，宽度自动取表单内最宽标签
  （包含必填星号、冒号与标签间距），各表单项的控件从同一位置开始。
  左侧标签的主控件进入 min-height = 标签行高的对齐槽位（antd ``control-input``
  语义）：所有主控件统一在槽内垂直居中，矮于行高者居中、高于行高者撑高槽位
  后自然从顶部展开；help / extra 不参与槽位对齐。
  栅格列（``label_col`` / ``wrapper_col``）已删除，列宽由 ``label_width`` 手动控制。
- 值收集：字段控件（Input / Select / DatePicker / Checkbox / Switch / ...）由
  ``FormItem(name=..., child=...)`` 托管，控件 ``on_change`` 后自动回写表单值。
- 校验：``required`` / ``pattern`` / ``min`` / ``max`` / ``len`` / ``type`` /
  ``enum`` / ``whitespace`` / ``validator``（同步或 async）。
- 联动：``dependencies``（依赖字段变化时重新校验）、``should_update``
  （值变化后的刷新谓词）、``Form.on_values_change``。
- 控件校验态：``FormItem.validate_status`` 与规则结果会同步到控件的 ``status``
  （Input / Select / DatePicker 等支持 error / warning 边框）。

异步校验：``validator`` 返回 awaitable 时在后台线程执行（``run_in_background``），
完成后回到主线程更新状态。无事件循环（未挂载 / 纯单元测试）时退化为同步执行。
"""

import asyncio
import copy
import inspect
import math
import re
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Literal, Mapping, Optional, Sequence, Tuple, Union, cast

from ...core import Curve, Font
from ...core.animation import AnimationController
from ...core.background import run_in_background
from ...core.logger import logger
from ...core.text_utils import estimate_text_width
from ...theme import theme_manager
from .._metrics import resolve_component_tokens
from ..core import BoxConstraints, Component
from ..display import Text
from ..effects._base import _SingleChildEffectBase
from ..enums import (
    ComponentSize,
    ContainerAlignment,
    CrossAxisAlignment,
    MainAxisAlignment,
    MainAxisSize,
    ValidateStatus,
)
from ..layouts import Column, Container, Expanded, Row
from ..motion import motion_curve, motion_duration
from ._name_path import (
    NamePath,
    NormalizedNamePath,
    format_name_path,
    get_in,
    is_prefix_path,
    normalize_name_path,
    paths_conflict,
    set_in,
)

if TYPE_CHECKING:  # pragma: no cover
    from .form_list import FormList

__all__ = ["Form", "FormItem", "FormInstance", "use_form"]

_MISSING = object()

Rule = Union[Mapping[str, Any], Callable[[Any], Any]]
LabelWidth = Union[float, Literal["auto"]]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URL_RE = re.compile(r"^(https?|ftp)://[^\s/$.?#].[^\s]*$", re.IGNORECASE)


def cast_optional_str(value: Any) -> Optional[str]:
    return None if value is None else str(value)


def _normalize_label_width(value: Optional[Union[float, str]], owner: str) -> Optional[LabelWidth]:
    """校验并归一化 ``label_width``：``None`` / 非负有限数值 / ``"auto"``。"""
    if value is None:
        return None
    if isinstance(value, str):
        if value.strip().lower() == "auto":
            return "auto"
        raise ValueError(f"{owner}.label_width 仅支持非负有限数值或 'auto'，收到 {value!r}")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{owner}.label_width 必须是非负有限数值或 'auto'，收到 {value!r}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{owner}.label_width 必须是非负有限数值或 'auto'，收到 {value!r}")
    return float(value)


def _normalize_validator_result(result: Any) -> Optional[str]:
    """validator 返回值 → 错误消息（None/True 视为通过）。"""
    if result is None or result is True:
        return None
    if result is False:
        return "校验失败"
    if isinstance(result, str):
        return result
    if isinstance(result, (list, tuple)):
        return str(result[0]) if result else "校验失败"
    return str(result) if result else None


def _run_awaitable(awaitable: Any, on_result: Callable[[Any], None], on_error: Callable[[BaseException], None], loop: Any) -> None:
    def _worker():
        return asyncio.run(awaitable)

    if loop is None:
        try:
            on_result(asyncio.run(awaitable))
        except Exception as exc:  # noqa: BLE001 - 校验异常统一转错误消息
            on_error(exc)
        return
    run_in_background(_worker, on_complete=on_result, on_error=on_error, event_loop=loop)


def _rule_message(rule: Mapping[str, Any], fallback: str) -> str:
    message = rule.get("message")
    return str(message) if message is not None else fallback


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, tuple)):
        return len(value) == 0 or all(_is_empty(item) for item in value)
    if isinstance(value, (dict, set)):
        return len(value) == 0
    return False


def _evaluate_rule(rule: Rule, value: Any) -> Union[None, str, Any]:
    """执行单条规则：返回 None（通过）/ 错误消息 / awaitable（异步 validator）。"""
    if callable(rule) and not isinstance(rule, Mapping):
        return rule(value)

    validator = rule.get("validator")
    required = bool(rule.get("required", False))

    if required and _is_empty(value):
        return _rule_message(rule, "该字段为必填项")

    if not _is_empty(value):
        if "whitespace" in rule and rule.get("whitespace") and isinstance(value, str) and not value.strip():
            return _rule_message(rule, "内容不能为空白字符")

        pattern = rule.get("pattern")
        if pattern is not None:
            regex = pattern if hasattr(pattern, "search") else re.compile(str(pattern))
            if not regex.search(str(value)):
                return _rule_message(rule, "格式不正确")

        enum_values = rule.get("enum")
        if enum_values is not None and value not in enum_values:
            return _rule_message(rule, "值不在允许范围内")

        rule_type = rule.get("type")
        if rule_type is not None and not _check_type(str(rule_type), value):
            return _rule_message(rule, f"类型应为 {rule_type}")

        if "len" in rule:
            try:
                length = len(value)
            except TypeError:
                length = None
            if length is not None and length != int(rule["len"]):
                return _rule_message(rule, f"长度必须为 {rule['len']}")

        if "min" in rule:
            bound = rule["min"]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if value < bound:
                    return _rule_message(rule, f"不能小于 {bound}")
            else:
                try:
                    if len(value) < int(bound):
                        return _rule_message(rule, f"长度不能小于 {bound}")
                except TypeError:
                    pass

        if "max" in rule:
            bound = rule["max"]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if value > bound:
                    return _rule_message(rule, f"不能大于 {bound}")
            else:
                try:
                    if len(value) > int(bound):
                        return _rule_message(rule, f"长度不能大于 {bound}")
                except TypeError:
                    pass

    if validator is not None:
        if not callable(validator):
            raise TypeError("rules 的 validator 必须是可调用对象")
        return validator(value)

    return None


def _check_type(rule_type: str, value: Any) -> bool:
    normalized = rule_type.strip().lower()
    if normalized == "email":
        return bool(_EMAIL_RE.match(str(value)))
    if normalized == "url":
        return bool(_URL_RE.match(str(value)))
    if normalized == "number":
        if isinstance(value, bool):
            return False
        if isinstance(value, (int, float)):
            return True
        try:
            float(str(value))
            return True
        except ValueError:
            return False
    if normalized == "integer":
        if isinstance(value, bool):
            return False
        if isinstance(value, int):
            return True
        try:
            int(str(value))
            return True
        except ValueError:
            return False
    if normalized == "array":
        return isinstance(value, (list, tuple, set))
    if normalized == "string":
        return isinstance(value, str)
    return True


def _validate_rules(
    value: Any,
    rules: Sequence[Rule],
    done: Callable[[Optional[str]], None],
    loop: Any,
) -> None:
    """顺序执行规则；遇到异步 validator 时挂起并在完成后继续。"""
    index = 0

    def step() -> None:
        nonlocal index
        while index < len(rules):
            rule = rules[index]
            index += 1
            try:
                outcome = _evaluate_rule(rule, value)
            except Exception as exc:  # noqa: BLE001 - 规则内部异常视为校验失败
                message = _rule_message(rule, str(exc)) if isinstance(rule, Mapping) else str(exc)
                done(message)
                return

            if inspect.isawaitable(outcome):
                rule_ref = rule

                def _on_result(result: Any, _rule: Rule = rule_ref) -> None:
                    message = _normalize_validator_result(result)
                    if message:
                        done(message)
                    else:
                        step()

                def _on_error(exc: BaseException, _rule: Rule = rule_ref) -> None:
                    fallback = str(exc) if str(exc) else "校验失败"
                    done(_rule_message(_rule, fallback) if isinstance(_rule, Mapping) else fallback)

                _run_awaitable(outcome, _on_result, _on_error, loop)
                return

            error = _normalize_validator_result(outcome)
            if error:
                done(error)
                return
        done(None)

    step()


class FormInstance:
    """表单实例：值读写 / 重置 / 校验 / 提交（``use_form()`` 创建）。"""

    def __init__(self) -> None:
        self._form: Optional["Form"] = None

    @property
    def is_attached(self) -> bool:
        return self._form is not None

    @property
    def values(self) -> Dict[str, Any]:
        return self._form.values if self._form is not None else {}

    def get_field_value(self, name: str) -> Any:
        if self._form is None:
            return None
        return self._form.get_field_value(name)

    def get_fields_value(self, names: Optional[Union[str, Sequence[str]]] = None) -> Dict[str, Any]:
        if self._form is None:
            return {}
        return self._form.get_fields_value(names)

    def set_field_value(self, name: str, value: Any) -> None:
        if self._form is not None:
            self._form.set_field_value(name, value)

    def set_fields_value(self, values: Mapping[str, Any]) -> None:
        if self._form is not None:
            self._form.set_fields_value(values)

    def reset_fields(self, names: Optional[Union[str, Sequence[str]]] = None) -> None:
        if self._form is not None:
            self._form.reset_fields(names)

    def validate_fields(
        self,
        names: Optional[Union[str, Sequence[str]]] = None,
        on_complete: Optional[Callable[[Dict[str, str]], None]] = None,
    ) -> Optional[Dict[str, str]]:
        if self._form is None:
            if on_complete is not None:
                on_complete({})
            return {}
        return self._form.validate_fields(names, on_complete)

    def submit(self) -> None:
        if self._form is not None:
            self._form.submit()

    def _attach(self, form: "Form") -> None:
        if self._form is not None and self._form is not form:
            raise RuntimeError("FormInstance 已绑定到另一个 Form")
        self._form = form

    def _detach(self, form: "Form") -> None:
        if self._form is form:
            self._form = None


def use_form() -> FormInstance:
    """创建一个可传给 ``Form(form=...)`` 的表单实例。"""
    return FormInstance()


class _HelpReveal(_SingleChildEffectBase):
    """校验 help 的绘制期揭示包装器（透明度 + 自顶向下的高度裁剪）。

    审计批次 2 的 Form 动效实现：``FormItem`` 校验反馈的出现 / 消失只改**绘制期
    属性**（opacity / clip），help 文本的高度仍由布局正常测量 —— 状态变化时
    一次性 ``request_layout()``，动画帧只 ``request_repaint()``（ADR 0008 v1：
    页面 base 层内部不做逐帧布局动画，AGENTS §8.7）。

    布局语义与 ``Opacity`` / ``ClipRect`` 一致：父约束原样下传，自身尺寸取子组件
    布局结果（布局透明代理）。``progress`` 为绘制期进度 0→1：先按高度裁剪揭示，
    同时透明度渐入；0 时完全不绘制、不参与命中。
    """

    _progress: float

    def __init__(self, child: Optional[Component] = None, progress: float = 0.0, **kwargs):
        super().__init__(child=child, **kwargs)
        # progress setter 有相等性守卫（守卫先读字段），super 后、setter 前初始化
        self._progress = 0.0
        self.progress = progress

    @property
    def progress(self) -> float:
        """揭示进度（0 = 完全收起，1 = 完全显示）。"""
        return self._progress

    @progress.setter
    def progress(self, value: float):
        clamped = max(0.0, min(1.0, float(value)))
        if self._progress == clamped:
            return
        self._progress = clamped
        self.request_repaint()

    def render(self, ctx):
        if self._child is None or self._progress <= 0.0:
            return
        ctx.save()
        try:
            if self._progress < 1.0:
                ctx.set_opacity(self._progress)
                ctx.save_clip()
                try:
                    ctx.clip_rect(0.0, 0.0, self.width, self.height * self._progress)
                    self._child.paint(ctx)
                finally:
                    ctx.restore_clip()
            else:
                self._child.paint(ctx)
        finally:
            ctx.restore()

    def find_component_at(self, x: float, y: float):
        """命中与绘制同源：裁剪区（高度 × 进度）外不命中（AGENTS §18）。"""
        if self._progress <= 0.0 or not self.contains_point(x, y):
            return None
        if y > self.height * self._progress:
            return None
        return super().find_component_at(x, y)


class _FormControlSlot(Component):
    """``FormItem`` 主控件的对齐槽位。

    对齐 antd 的 ``.ant-form-item-control-input``：只负责定位，不改变控件自身
    尺寸，也不按控件类型区分。水平约束原样下传（含 ``Column`` STRETCH 的 tight
    宽度），子控件每帧只 ``layout()`` 一次。

    左侧标签模式下槽位 ``min-height = FormItem.label_height``，所有主控件统一在
    槽内垂直居中：矮于标签行高者位于槽中（例如 Slider / Switch / 短 textarea /
    单行选项组）；高于标签行高者把槽位撑高，自身从槽顶展开。因此“高控件顶部
    对齐、矮控件居中”是同一条规则的自然结果，无需白名单分类。

    槽位只铺排主控件；help / extra 是 ``FormItem._body`` 中槽位之后的兄弟节点，
    不会影响这里的居中基准。标签盒保持固定标签行高并始终贴槽顶。
    """

    _reserve_label_height: bool

    def __init__(
        self,
        child: Optional[Component] = None,
        reserve_label_height: bool = False,
        **kwargs,
    ):
        super().__init__(**kwargs)
        # 仅在左侧标签模式下启用最小高度；顶部标签模式由外层 Column 排布
        self._reserve_label_height = bool(reserve_label_height)
        if child is not None:
            self.add_child(child)

    def _label_height(self) -> float:
        # 动态读主题：label_height 随主题档位变化，不在构造期缓存
        return float(resolve_component_tokens("FormItem")["label_height"])

    def get_preferred_size(self) -> Tuple[float, float]:
        children = [c for c in self._children if c.visible]
        if not children:
            return (0.0, 0.0)
        width, height = children[0].get_preferred_size()
        if self._reserve_label_height:
            height = max(float(height), self._label_height())
        return (float(width), float(height))

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        children = [c for c in self._children if c.visible]
        if not children:
            self.width, self.height = constraints.constrain(0, 0)
            return (self.width, self.height)

        child = children[0]
        # 横向保持父约束（STRETCH 时是 tight 宽度，主控件仍铺满控件列）；
        # 纵向放松给控件自身自然高度，由槽位决定是否补足到标签行高。
        child_constraints = BoxConstraints(
            min_width=constraints.min_width,
            max_width=constraints.max_width,
            min_height=0,
            max_height=constraints.max_height,
        )
        child_w, child_h = child.layout(child_constraints)

        # antd control-input 语义：min-height = 标签行高；所有控件统一居中，
        # 高于最小高度的控件自行撑高槽位，offset 为 0 即从槽顶展开。
        min_h = self._label_height() if self._reserve_label_height else 0.0
        slot_h = max(float(child_h), min_h)
        slot_h = max(float(child_h), min(slot_h, float(constraints.max_height)))
        width, height = constraints.constrain(float(child_w), slot_h)
        child_y = (height - float(child_h)) / 2.0 if self._reserve_label_height else 0.0
        self.width, self.height = width, height
        child.set_bounds_internal(0.0, child_y, float(child_w), float(child_h))
        return (width, height)

    def render(self, context) -> None:
        for child in self._children:
            child.paint(context)


class FormItem(Component):
    """表单项：label + 控件 + 校验反馈。

    用法::

        FormItem(
            name="username",
            label="用户名",
            rules=[{"required": True, "message": "请输入用户名"}],
            child=Input(placeholder="用户名"),
        )
    """

    def __init__(
        self,
        child: Optional[Component] = None,
        name: Optional[NamePath] = None,
        label: Optional[str] = None,
        rules: Optional[Sequence[Rule]] = None,
        help: Optional[str] = None,
        extra: Optional[str] = None,
        validate_status: Optional[Union[ValidateStatus, str]] = None,
        required: Optional[bool] = None,
        dependencies: Optional[Sequence[NamePath]] = None,
        should_update: Optional[Callable[[Dict[str, Any]], bool]] = None,
        label_width: Optional[Union[float, str]] = None,
        value_prop: Optional[str] = None,
        validate_on_change: bool = False,
        **kwargs,
    ):
        """
        Args:
            child: 被托管的控件（Input / Select / DatePicker / Checkbox / Switch 等）
            name: 字段名（收集到 ``Form.values``；None 时纯展示、不参与校验收集）
            label: 标签文本
            rules: 校验规则列表（dict 或 validator 函数）
            help: 自定义帮助/错误文本（优先于规则消息）
            extra: 常驻辅助说明文本
            validate_status: 显式校验状态（success / warning / error / validating）
            required: 是否显示必填星号（None 时由 rules 的 required 推导）
            dependencies: 依赖字段名列表（依赖变化时重新校验本项）
            should_update: 值变化后的刷新谓词；返回 True 时刷新本项反馈
            label_width: 标签宽度。数值 = 固定宽度；None = 继承 Form.label_width；
                ``"auto"`` = 自动宽度（在 Form(label_width="auto") 内与其它自动项共享
                最宽标签宽度；单独设置时取本项最宽标签）。None 且未继承数值/auto 时
                label 在控件上方。
            value_prop: 控件值属性名（None 自动识别 value / checked）
            validate_on_change: 用户修改后是否立即校验（默认 False，提交时校验）
        """
        super().__init__(**kwargs)

        # 手写 property 依赖字段（super 后、首次 setter 前初始化）
        self._name_path: Optional[NormalizedNamePath] = None
        self._name_is_str = True
        self._label: Optional[str] = None
        self._rules: List[Rule] = []
        self._help: Optional[str] = None
        self._extra: Optional[str] = None
        self._validate_status: Optional[ValidateStatus] = None
        self._required_override: Optional[bool] = None
        self._dependencies: List[NormalizedNamePath] = []
        self._should_update: Optional[Callable[[Dict[str, Any]], bool]] = None
        self._label_width: Optional[LabelWidth] = None
        self._natural_label_width_cache: Optional[Tuple[Any, Tuple[Any, ...], float]] = None
        self._value_prop = value_prop
        self._validate_on_change = bool(validate_on_change)

        # 内部状态
        self._control = child
        self._form: Optional[Form] = None
        self._registered = False
        self._rule_error: Optional[str] = None
        self._rule_status: Optional[ValidateStatus] = None
        self._touched = False
        self._validated_once = False
        self._pending = 0
        self._initial_value: Any = None
        self._initial_captured = False
        self._original_on_change: Optional[Callable] = None
        self._original_on_change_bound = False
        self._built_signature: Optional[Tuple[Any, ...]] = None

        # label / 反馈文本（重建 root 时复用，保留当前消息与状态）
        self._label_text = Text(text="")
        self._required_mark = Text(text="*", color="error")
        self._required_mark.visible = False
        self._help_text = Text(text="", size=ComponentSize.SMALL, color="secondary", wrap=True)
        # help 显隐由 _HelpReveal 包装器控制（opacity + 高度裁剪）；文本自身常显，
        # 避免直接切 visible 造成逐状态布局跳变
        self._help_text.visible = True
        self._help_reveal = _HelpReveal(child=self._help_text)
        self._help_reveal.visible = False
        self._extra_text = Text(text="", size=ComponentSize.SMALL, color="secondary", wrap=True)
        self._extra_text.visible = False

        # 校验 help 出现 / 消失：绘制期 opacity + clip 揭示（0→1）。高度参与布局，
        # 但只在状态变化时 request_layout 一次；动画帧只 request_repaint（ADR 0008）。
        self._help_progress = 0.0
        self._help_target_visible = False
        self._help_layout_stale = False
        self._help_curve: Optional[Curve] = None
        self._help_ctrl = AnimationController(0.0, on_end=self._on_help_anim_end)
        self._help_ctrl.add_listener(self._on_help_anim_frame)

        initial_name: Optional[Union[str, NormalizedNamePath]] = (
            None
            if name is None
            else (name if isinstance(name, (str, tuple)) else tuple(name))
        )
        self.name = initial_name
        self.label = label
        self.help = help
        self.extra = extra
        self.validate_status = (
            self.convert_enum(validate_status, ValidateStatus) if validate_status is not None else None
        )
        self._required_override = None if required is None else bool(required)
        self.dependencies = dependencies  # type: ignore[assignment]
        self.should_update = should_update
        self.label_width = label_width
        self.rules = list(rules) if rules else []

        self._root = self._build_root()
        self.add_child(self._root)

    # ==================== 公开属性 ====================

    @property
    def name(self) -> Optional[Union[str, NormalizedNamePath]]:
        """字段名（输入 str 返回 str；输入序列返回 tuple；None = 纯展示）。"""
        if self._name_path is None:
            return None
        if len(self._name_path) == 1 and self._name_is_str:
            return cast(str, self._name_path[0])
        return self._name_path

    @name.setter
    def name(self, value: Optional[NamePath]):
        if value is None:
            normalized: Optional[NormalizedNamePath] = None
            is_str = True
        else:
            normalized = normalize_name_path(value)
            is_str = isinstance(value, str)
        if self._name_path == normalized and self._name_is_str == is_str:
            return
        old = self._name_path
        if self._registered and self._form is not None:
            self._form._rename_item(self, old, normalized)  # noqa: SLF001 - 同一模块协作
        self._name_path = normalized
        self._name_is_str = is_str

    @property
    def name_path(self) -> Optional[NormalizedNamePath]:
        """规范化后的字段路径（tuple；None = 未命名）。"""
        return self._name_path

    @property
    def label(self) -> Optional[str]:
        return self._label

    @label.setter
    def label(self, value: Optional[str]):
        value = str(value) if value is not None else None
        if self._label == value:
            return
        self._label = value
        self._label_text.text = f"{value}:" if value is not None else ""
        self._natural_label_width_cache = None
        self.request_layout()

    @property
    def rules(self) -> List[Rule]:
        return list(self._rules)

    @rules.setter
    def rules(self, value: Optional[Sequence[Rule]]):
        normalized = list(value) if value is not None else []
        self._rules = normalized
        self._refresh_required_mark()
        self._rule_error = None
        self._rule_status = None
        self._refresh_feedback()
        self._apply_control_status()

    @property
    def help(self) -> Optional[str]:
        return self._help

    @help.setter
    def help(self, value: Optional[str]):
        value = str(value) if value is not None else None
        if self._help == value:
            return
        self._help = value
        self._refresh_feedback()

    @property
    def extra(self) -> Optional[str]:
        return self._extra

    @extra.setter
    def extra(self, value: Optional[str]):
        value = str(value) if value is not None else None
        if self._extra == value:
            return
        self._extra = value
        self._extra_text.text = value or ""
        self._extra_text.visible = bool(value)
        self.request_layout()

    @property
    def validate_status(self) -> Optional[ValidateStatus]:
        return self._validate_status

    @validate_status.setter
    def validate_status(self, value: Optional[Union[ValidateStatus, str]]):
        converted = self.convert_enum(value, ValidateStatus) if value is not None else None
        if self._validate_status == converted:
            return
        self._validate_status = converted
        self._refresh_feedback()
        self._apply_control_status()

    @property
    def required(self) -> bool:
        if self._required_override is not None:
            return self._required_override
        return any(isinstance(rule, Mapping) and bool(rule.get("required")) for rule in self._rules)

    @required.setter
    def required(self, value: Optional[bool]):
        normalized = None if value is None else bool(value)
        if self._required_override == normalized:
            return
        self._required_override = normalized
        self._refresh_required_mark()

    @property
    def dependencies(self) -> List[NormalizedNamePath]:
        """依赖字段路径列表（规范化 tuple；这些字段变化时重新校验本项）。"""
        return list(self._dependencies)

    @dependencies.setter
    def dependencies(self, value: Optional[Sequence[NamePath]]):
        self._dependencies = [normalize_name_path(path) for path in (value or [])]

    @property
    def should_update(self) -> Optional[Callable[[Dict[str, Any]], bool]]:
        return self._should_update

    @should_update.setter
    def should_update(self, value: Optional[Callable[[Dict[str, Any]], bool]]):
        if value is not None and not callable(value):
            raise TypeError("should_update 必须是接收 values 字典的谓词函数")
        self._should_update = value

    @property
    def label_width(self) -> Optional[Union[float, str]]:
        """显式标签宽度：``None`` 继承 Form；数值固定宽度；``"auto"`` 自动宽度。"""
        return self._label_width

    @label_width.setter
    def label_width(self, value: Optional[Union[float, str]]):
        normalized = _normalize_label_width(value, "FormItem")
        if self._label_width == normalized:
            return
        self._label_width = normalized
        self._rebuild_root_if_needed()

    @property
    def validate_on_change(self) -> bool:
        return self._validate_on_change

    @validate_on_change.setter
    def validate_on_change(self, value: bool):
        self._validate_on_change = bool(value)

    @property
    def control(self) -> Optional[Component]:
        return self._control

    @property
    def child(self) -> Optional[Component]:
        """被托管的控件（运行期可替换 / 置 None，重建 FormItem 根容器）。"""
        return self._control

    @child.setter
    def child(self, value: Optional[Component]):
        if self._control is value:
            return
        old = self._control
        if old is not None and old.parent is not None:
            old.parent.detach_child(old)
        self._control = value
        # 根容器结构依赖控件 identity：强制重建（_structure_signature 不含控件）
        self._built_signature = None
        self._rebuild_root_if_needed()

    @property
    def value(self) -> Any:
        """当前控件值（无控件 / 未识别值属性时为 None）。"""
        if self._control is None:
            return None
        prop = self._resolve_value_prop()
        if prop is None:
            return None
        return getattr(self._control, prop, None)

    @value.setter
    def value(self, value: Any):
        self.set_value(value)

    @property
    def error_message(self) -> Optional[str]:
        return self._help if self._help is not None else self._rule_error

    @property
    def is_validating(self) -> bool:
        return self._pending > 0

    # ==================== 值 ====================

    def _resolve_value_prop(self) -> Optional[str]:
        if self._control is None:
            return None
        if self._value_prop is not None:
            return self._value_prop
        if hasattr(self._control, "value"):
            return "value"
        if hasattr(self._control, "checked"):
            return "checked"
        return None

    def set_value(self, value: Any) -> None:
        if self._control is None:
            return
        prop = self._resolve_value_prop()
        if prop is None:
            return
        setattr(self._control, prop, value)

    def reset(self) -> None:
        self.set_value(copy.deepcopy(self._initial_value))
        self._touched = False
        self._validated_once = False
        self._rule_error = None
        self._rule_status = None
        self._refresh_feedback()
        self._apply_control_status()

    # ==================== 校验 ====================

    def validate(self, on_complete: Optional[Callable[[Optional[str]], None]] = None) -> Optional[str]:
        """校验本项。同步返回错误消息（None = 通过）；异步校验时返回 None 并回调。"""
        result: Dict[str, Any] = {"done": False, "message": None}

        def done(message: Optional[str]) -> None:
            result["done"] = True
            result["message"] = message
            if on_complete is not None:
                on_complete(message)

        self._run_validation(done, self._form_event_loop())
        if result["done"]:
            return cast_optional_str(result["message"])
        return None

    def _run_validation(self, done: Callable[[Optional[str]], None], loop: Any) -> None:
        self._validated_once = True
        if not self._rules:
            self._set_rule_error(None)
            done(None)
            return
        self._pending += 1
        self._refresh_feedback()

        def finish(message: Optional[str]) -> None:
            self._pending = max(0, self._pending - 1)
            self._set_rule_error(message)
            done(message)

        _validate_rules(self.value, self._rules, finish, loop)

    def _set_rule_error(self, message: Optional[str]) -> None:
        self._rule_error = message
        self._rule_status = ValidateStatus.ERROR if message else None
        self._refresh_feedback()
        self._apply_control_status()

    def _form_event_loop(self) -> Any:
        window = self.get_root_window()
        return getattr(window, "event_loop", None) if window is not None else None

    def _effective_status(self) -> Optional[ValidateStatus]:
        if self._validate_status is not None:
            return self._validate_status
        return self._rule_status

    def _apply_control_status(self) -> None:
        if self._control is None:
            return
        from ...core.binding import get_attr_setter

        if get_attr_setter(type(self._control), "status") is None:
            return
        status = self._effective_status()
        try:
            self._control.status = status  # type: ignore[attr-defined]
        except (AttributeError, TypeError, ValueError):
            logger.debug("[FormItem] 控件 status 赋值失败，忽略", exc_info=True)

    # ==================== 反馈展示 ====================

    def _required_mark_enabled(self) -> bool:
        """Form 级 ``required_mark=False`` 时全局关闭必填星号。"""
        form = self._form
        return True if form is None else bool(form.required_mark)

    def _refresh_required_mark(self) -> None:
        show = self.required and self._label is not None and self._required_mark_enabled()
        self._required_mark.visible = show
        self.request_layout()

    def _refresh_feedback(self) -> None:
        """同步 help 文本 / 颜色 / 显隐（显隐走绘制期动画，布局一次）。"""
        status = self._effective_status()
        message = self._help if self._help is not None else self._rule_error
        want_visible = bool(message)
        if not want_visible and (self._help_target_visible or self._help_ctrl.is_animation_active()):
            # 退场动画期间保留最后文本用于绘制；收尾回调里再清空并折叠布局
            if self._help_target_visible:
                self._help_target_visible = False
                self._start_help_transition()
            return
        if message:
            if status == ValidateStatus.ERROR:
                color = "error"
            elif status == ValidateStatus.WARNING:
                color = "warning"
            elif status == ValidateStatus.SUCCESS:
                color = "success"
            else:
                color = "secondary"
            self._help_text.color = color
        text_changed = self._help_text.text != (message or "")
        if text_changed:
            self._help_text.text = message or ""
            if not self._help_target_visible:
                # 退场动画中文本变化：布局未刷新，进场前补一次状态布局
                self._help_layout_stale = True
        if want_visible != self._help_target_visible:
            self._help_target_visible = want_visible
            self._start_help_transition()

    # ==================== help 出现 / 消失动效 ====================

    def _help_animation_manager(self):
        window = self.get_root_window()
        return getattr(window, "animation_manager", None) if window is not None else None

    def _start_help_transition(self) -> None:
        """启动 help 揭示 / 收起动画（只改进度，不触发布局）。

        降级路径（无 ``animation_manager`` / 动效关闭 / 时长 0）直接落终值：
        进场一次布局显示、退场一次布局折叠，均不注册动画。
        """
        target_visible = self._help_target_visible
        if target_visible and not self._help_reveal.visible:
            # 一次性布局：help 高度参与布局（后续动画帧只改绘制期裁剪/透明度）
            self._help_reveal.visible = True
            self.request_layout()
        elif target_visible and self._help_layout_stale:
            # 退场途中文本变化导致布局陈旧：进场（状态变化）时补一次布局
            self._help_layout_stale = False
            self.request_layout()
        duration = motion_duration("base")
        manager = self._help_animation_manager()
        if duration <= 0.0 or manager is None:
            self._snap_help(target_visible)
            return
        self._help_curve = motion_curve("default")
        self._help_ctrl.duration = duration
        if target_visible:
            if self._help_progress >= 1.0 and not self._help_ctrl.is_animation_active():
                return
            self._help_ctrl.forward()
        else:
            if self._help_progress <= 0.0 and not self._help_ctrl.is_animation_active():
                self._finish_help_hidden()
                return
            self._help_ctrl.reverse()
        manager.register(self._help_ctrl)

    def _snap_help(self, visible: bool) -> None:
        """动效关闭 / 无窗口：直接落终值（并触发现有完成语义）。"""
        self._help_ctrl.stop()
        manager = self._help_animation_manager()
        if manager is not None:
            manager.unregister(self._help_ctrl)
        if visible:
            self._help_progress = 1.0
            self._help_reveal.progress = 1.0
            return
        self._help_progress = 0.0
        self._help_reveal.progress = 0.0
        self._finish_help_hidden()

    def _finish_help_hidden(self) -> None:
        """收起收尾：隐藏包装器、清空文本、一次性折叠布局。"""
        self._help_layout_stale = False
        if not self._help_reveal.visible:
            return
        self._help_reveal.visible = False
        self._help_text.text = ""
        self.request_layout()
        self.request_repaint()

    def _on_help_anim_frame(self) -> None:
        """动画帧：只更新绘制期进度并请求重绘（绝不 request_layout）。"""
        curve = self._help_curve
        linear = self._help_ctrl.value
        progress = curve.transform(linear) if curve is not None else linear
        self._help_progress = max(0.0, min(1.0, progress))
        self._help_reveal.progress = self._help_progress
        self.request_repaint()

    def _on_help_anim_end(self) -> None:
        """动画自然收尾（含 ``complete_immediately``）：收起后折叠一次布局。"""
        if self._help_target_visible:
            return
        self._finish_help_hidden()

    # ==================== 布局结构 ====================

    def _show_required_mark(self) -> bool:
        return bool(self.required and self._label is not None and self._required_mark_enabled())

    def _measure_label_width(self) -> float:
        """量取本项标签所需宽度（星号 + 间距 + 文本 + 冒号），按主题动态计算。

        与渲染同源：走 ``measure_context().measure_text`` 精确测量；无渲染器时
        按 ``estimate_text_width`` 估算。结果向上取整并保留 1px 亚像素余量，
        避免 Row 按整数分配列宽后标签被挤出；按 (主题, 文本, 必填星号,
        label_gap) 缓存。
        """
        if self._label is None:
            return 0.0
        theme = theme_manager.current_theme
        tokens = resolve_component_tokens("FormItem")
        label_gap = int(tokens["label_gap"])
        show_mark = self._show_required_mark()
        cache_key = (id(theme), self._label_text.text, show_mark, label_gap)
        cached = self._natural_label_width_cache
        if cached is not None and cached[0] is theme and cached[1] == cache_key:
            return cached[2]

        text = str(self._label_text.text)
        measured = False
        width = 0.0
        # 以当前主题 token 取字号（而非 _label_text 上可能尚未随主题重建的旧字号），
        # 保证主题切换时自动列宽即时重算（B3-6）。
        label_font_size = int(tokens["label_font_size"])
        with self.measure_context() as ctx:
            if ctx is not None:
                try:
                    label_font = Font(
                        size=label_font_size,
                        weight=theme.font_weight_normal,
                    )
                    width = float(ctx.measure_text(text, label_font)[0])
                    if show_mark:
                        star_font = Font(
                            size=self._required_mark.effective_font_size,
                            weight=theme.font_weight_normal,
                        )
                        star_width = float(ctx.measure_text("*", star_font)[0])
                        width += star_width + label_gap
                    measured = True
                except Exception as exc:  # noqa: BLE001 - 测量失败与 Text 一致回退估算
                    logger.warning("[FormItem] 标签宽度测量失败，回退到估算: %s", exc)
        if not measured:
            width = float(max(label_font_size, estimate_text_width(text, label_font_size)))
            if show_mark:
                star_font_size = self._required_mark.effective_font_size
                width += max(star_font_size, estimate_text_width("*", star_font_size)) + label_gap
        result = float(math.ceil(width)) + 1.0
        if measured:
            # 只缓存渲染器的精确测量；构造期无渲染器时的估算值待挂载后重算，
            # 避免把不精确的估算列宽固化下来。
            self._natural_label_width_cache = (theme, cache_key, result)
        return result

    def _current_label_width(self) -> Optional[float]:
        """当前生效的标签宽度：显式数值 > Form 的 auto 共享宽度 / 固定宽度 > 本项 auto。"""
        if self._label_width is not None and self._label_width != "auto":
            return float(self._label_width)
        form = self._form
        if form is not None and form.label_width == "auto":
            return form._resolve_auto_label_width()  # noqa: SLF001 - 同一模块协作
        if self._label_width == "auto":
            return self._measure_label_width()
        if form is not None:
            inherited = form.label_width
            return None if inherited is None else float(inherited)
        return None

    def _structure_signature(self) -> Tuple[Any, ...]:
        # 有 / 无标签决定是否给主控件预留对齐槽位；运行期增删标签时一并重建结构
        return (self._current_label_width(), self._label is not None)

    def _build_root(self) -> Component:
        signature = self._structure_signature()
        self._built_signature = signature
        label_width, has_label = signature
        tokens = resolve_component_tokens("FormItem")

        # antd：label 后固定追加冒号（::after content ':'）；help / extra 与正文同字号，
        # 颜色 colorTextDescription(text_tertiary)。
        self._label_text.text = f"{self._label}:" if self._label is not None else ""
        self._label_text.font_size = int(tokens["label_font_size"])
        self._label_text.color = tokens["label_color"]
        self._required_mark.color = tokens["required_mark_color"]
        help_font_size = int(tokens["help_font_size"])
        self._help_text.font_size = help_font_size
        self._help_text.color = "tertiary"
        self._extra_text.font_size = help_font_size
        self._extra_text.color = "tertiary"
        self._required_mark.visible = (
            self.required and self._label is not None and self._required_mark_enabled()
        )
        label_row = Row(
            children=[self._required_mark, self._label_text],
            spacing=int(tokens["label_gap"]),
            main_axis_size=MainAxisSize.MIN,
            cross_axis_align=CrossAxisAlignment.CENTER,
        )
        # antd `label > label { height: controlHeight }`：标签占 32px 行高（含垂直居中）
        label_box_height = int(tokens["label_height"])
        label_row.visible = self._label is not None

        self._body = Column(
            children=[],
            spacing=int(tokens["body_gap"]),
            cross_axis_align=CrossAxisAlignment.STRETCH,
            main_axis_size=MainAxisSize.MIN,
        )
        # 主控件单独放进对齐槽位；help / extra 留在槽位外的 body 中，
        # 因此常驻说明或校验提示不会改变标签与主控件的对齐基准。
        self._control_slot = _FormControlSlot(
            child=self._control,
            reserve_label_height=label_width is not None and has_label,
        )
        if self._control is not None:
            self._body.add_child(self._control_slot)
        self._body.add_child(self._help_reveal)
        self._body.add_child(self._extra_text)

        if label_width is None:
            label_box = Container(
                child=label_row,
                height=label_box_height,
                alignment=ContainerAlignment.CENTER_LEFT,
            )
            label_box.visible = self._label is not None
            self._label_box = label_box
            return Column(
                children=[label_box, self._body],
                spacing=int(tokens["help_gap"]),
                cross_axis_align=CrossAxisAlignment.STRETCH,
                main_axis_size=MainAxisSize.MIN,
            )

        label_box = Container(
            child=label_row,
            width=label_width,
            height=label_box_height,
            alignment=ContainerAlignment.CENTER_RIGHT,
        )
        label_box.visible = self._label is not None
        self._label_box = label_box
        return Row(
            children=[label_box, Expanded(child=self._body)],
            spacing=int(tokens["horizontal_gap"]),
            cross_axis_align=CrossAxisAlignment.START,
            main_axis_size=MainAxisSize.MAX,
        )

    def _rebuild_root_if_needed(self, *, _in_layout: bool = False) -> None:
        if not hasattr(self, "_root"):
            # 构造期：属性 setter 先于首次 build_root 执行，结构在 __init__ 末尾统一构建
            self._built_signature = None
            return
        if self._structure_signature() == self._built_signature:
            if not _in_layout:
                self.request_layout()
            return
        old_root = self._root
        for piece in (self._control, self._help_reveal, self._extra_text, self._label_text, self._required_mark):
            if piece is not None and piece.parent is not None:
                piece.parent.detach_child(piece)
        self._root = self._build_root()
        self.replace_child(old_root, self._root)
        if not _in_layout:
            self.request_layout()

    def get_preferred_size(self) -> Tuple[float, float]:
        return self._root.get_preferred_size()

    def layout(self, constraints: BoxConstraints) -> Tuple[float, float]:
        # Form(label_width="auto") 的共享宽度由兄弟项共同决定：标签 / 必填 / 主题 /
        # 表单默认值变化后，在本项布局前同步结构（同宽时零开销，不重复排布局）。
        # 固定宽度时签名不会变化，保持原有路径。
        if self._structure_signature() != self._built_signature:
            self._rebuild_root_if_needed(_in_layout=True)
        width, height = self._root.layout(constraints)
        self._root.set_bounds_internal(0, 0, width, height)
        self.width, self.height = constraints.constrain(width, height)
        return (self.width, self.height)

    def render(self, context) -> None:
        self._root.paint(context)

    # ==================== 生命周期 ====================

    def on_mount(self) -> None:
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)
        # 挂载前无渲染器时的估算宽度不可复用：挂载后重新测量
        self._natural_label_width_cache = None
        form = self._find_form()
        if form is not None:
            form._register_item(self)  # noqa: SLF001 - 同一模块协作
        self._bind_control_change()
        self._apply_control_status()

    def on_unmount(self) -> None:
        theme_manager.remove_listener(self._on_theme_changed)
        self._help_ctrl.stop()
        self._help_ctrl.remove_listener(self._on_help_anim_frame)
        manager = self._help_animation_manager()
        if manager is not None:
            manager.unregister(self._help_ctrl)
        self._unbind_control_change()
        if self._form is not None:
            self._form._unregister_item(self)  # noqa: SLF001
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str) -> None:
        """主题切换：label/body 间距在 _build_root 烘焙进 Column/Row，重建根结构（B3-6）。"""
        self._built_signature = None
        self._natural_label_width_cache = None
        self._rebuild_root_if_needed()

    def _find_form(self) -> Optional["Form"]:
        node = self.parent
        while node is not None:
            if isinstance(node, Form):
                return node
            node = node.parent
        return None

    def _bind_control_change(self) -> None:
        if self._control is None or self._original_on_change_bound:
            return
        original = getattr(self._control, "on_change", None)
        if not hasattr(type(self._control), "on_change"):
            return
        self._original_on_change = original
        self._control.on_change = self._handle_control_change  # type: ignore[attr-defined]
        self._original_on_change_bound = True

    def _unbind_control_change(self) -> None:
        if self._control is None or not self._original_on_change_bound:
            return
        if getattr(self._control, "on_change", None) is self._handle_control_change:
            self._control.on_change = self._original_on_change  # type: ignore[attr-defined]
        self._original_on_change = None
        self._original_on_change_bound = False

    def _handle_control_change(self, *args: Any) -> None:
        if self._original_on_change is not None:
            self._original_on_change(*args)
        self._touched = True
        if self._form is not None:
            if self._validate_on_change or self._validated_once:
                self._run_validation(lambda _message: None, self._form_event_loop())
            else:
                self._set_rule_error(None)  # 用户修改后清除旧错误，提交时再校验
            self._form._on_field_value_changed(self)  # noqa: SLF001

    def _on_form_defaults_changed(self) -> None:
        self._rebuild_root_if_needed()

    def _refresh_from_values(self) -> None:
        self._refresh_feedback()
        self._apply_control_status()
        self.request_layout()


class Form(Column):
    """表单容器：值收集 / 校验 / 联动（Flutter 风格布局）。

    用法::

        form = Form(
            label_width=96,
            initial_values={"username": "admin"},
            on_values_change=lambda changed, values: ...,
            on_finish=lambda values: ...,
            children=[
                FormItem(name="username", label="用户名", rules=[{"required": True}],
                         child=Input()),
            ],
        )
    """

    def __init__(
        self,
        children: Optional[List[Component]] = None,
        initial_values: Optional[Mapping[str, Any]] = None,
        label_width: Optional[Union[float, str]] = None,
        required_mark: bool = True,
        on_values_change: Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]] = None,
        on_finish: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_finish_failed: Optional[Callable[[Dict[str, str]], None]] = None,
        form: Optional[FormInstance] = None,
        spacing: Optional[int] = None,
        padding: Optional[int] = None,
        key=None,
    ):
        """
        Args:
            children: FormItem 列表
            initial_values: 字段初始值（首次注册时写入对应控件）
            label_width: 标签宽度。None = label 在控件上方；数值 = 固定宽度在左侧；
                ``"auto"`` = 在左侧并自动取表单内最宽标签所需的宽度（含必填星号、
                冒号与标签间距），所有自动项共享列宽，控件从同一位置开始。
            required_mark: 是否显示必填星号
            on_values_change: 用户修改字段后的回调，参数为 (changed, all_values)
            on_finish: ``submit()`` 校验通过后的回调，参数为 values
            on_finish_failed: ``submit()`` 校验失败后的回调，参数为 {name: message}
            form: use_form() 创建的表单实例（None 时自动创建）
            spacing: 表单项间距（None 使用 Form 组件 token ``spacing``）
            padding: 内边距（None 使用 Form 组件 token ``padding``）
            key: 组件标识
        """
        tokens = resolve_component_tokens("Form")
        super().__init__(
            children=None,
            main_axis_align=MainAxisAlignment.START,
            cross_axis_align=CrossAxisAlignment.STRETCH,
            main_axis_size=MainAxisSize.MAX,
            spacing=spacing if spacing is not None else int(tokens["spacing"]),
            padding=padding if padding is not None else int(tokens["padding"]),
            key=key,
        )

        self._items: List[FormItem] = []
        self._fields: Dict[NormalizedNamePath, FormItem] = {}
        # 未显式传 spacing 时（默认 None）跟随主题 spacing_lg；显式值不随主题改写
        self._spacing_explicit = spacing is not None
        self._initial_values: Dict[str, Any] = dict(initial_values) if initial_values else {}
        # 未注册路径的写入（AntD 语义：仍参与 values 装配）
        self._extra_values: Dict[NormalizedNamePath, Any] = {}
        # Form.List 注册：路径 → 列表值占位（FormList 实例由 form_list 维护）
        self._list_values: Dict[NormalizedNamePath, List[Any]] = {}
        self._list_registrations: List[Tuple[NormalizedNamePath, "FormList"]] = []
        self._label_width: Optional[LabelWidth] = None
        self._auto_label_width_cache: Optional[Tuple[Any, Tuple[Any, ...], float]] = None
        self.label_width = label_width
        self._required_mark = bool(required_mark)
        self._on_values_change = on_values_change
        self._on_finish = on_finish
        self._on_finish_failed = on_finish_failed

        self._form_instance = form if form is not None else FormInstance()
        self._form_instance._attach(self)  # noqa: SLF001 - 同一模块协作

        if children:
            for child in children:
                self.add_child(child)

    # ==================== 配置 ====================

    @property
    def form(self) -> FormInstance:
        return self._form_instance

    @property
    def label_width(self) -> Optional[Union[float, str]]:
        """标签宽度：None / 数值（固定宽度）/ ``"auto"``（自动最宽标签宽度）。

        未显式指定时读取 Form 组件 token ``label_width``；``0`` 表示标签在控件上方
        （与 ``None`` 等价，方便只通过 components 覆盖表达「统一左侧标签」）。
        ``"auto"`` 与数值一样启用左侧标签，仅表单项未显式指定数值宽度时参与
        共享宽度计算（显式 ``label_width=数值`` 的项保持固定列宽、不影响共享值）。
        """
        if self._label_width is not None:
            return self._label_width
        token_width = float(resolve_component_tokens("Form")["label_width"])
        return token_width if token_width > 0 else None

    @label_width.setter
    def label_width(self, value: Optional[Union[float, str]]):
        normalized = _normalize_label_width(value, "Form")
        if self._label_width == normalized:
            return
        self._label_width = normalized
        self._auto_label_width_cache = None
        for item in self._items:
            item._on_form_defaults_changed()  # noqa: SLF001
        self.request_layout()

    def _resolve_auto_label_width(self) -> float:
        """``label_width="auto"`` 的共享列宽：表单内自动项标签宽度的最大值。

        仅统计未显式设数值宽度且当前可见的表单项；每项量取自带冒号标签文本、
        可见必填星号与星号间距（``FormItem.label_gap``）。按成员与输入签名缓存，
        标签、必填态、成员、主题或间距变化后下次读取自动重算。
        """
        theme = theme_manager.current_theme
        label_gap = int(resolve_component_tokens("FormItem")["label_gap"])
        members = [
            item
            for item in self._items
            if (item._label_width is None or item._label_width == "auto") and item.visible
        ]
        key = (
            label_gap,
            tuple(
                (id(item), item._label_width == "auto", item._label_text.text, item._show_required_mark())
                for item in members
            ),
        )
        cached = self._auto_label_width_cache
        if cached is not None and cached[0] is theme and cached[1] == key:
            return cached[2]
        widths = [item._measure_label_width() for item in members]
        width = max(widths, default=0.0)
        # 仅当每个成员都取到了渲染器精确测量结果时才缓存共享宽度；
        # 有成员回退到估算（无渲染器 / 测量异常）时每次重算，待渲染器可用后自动纠正。
        precise = all(
            item._label is None
            or (
                item._natural_label_width_cache is not None
                and item._natural_label_width_cache[0] is theme
                and item._natural_label_width_cache[2] == member_width
            )
            for item, member_width in zip(members, widths)
        )
        self._auto_label_width_cache = (theme, key, width) if precise else None
        return width

    @property
    def required_mark(self) -> bool:
        return self._required_mark

    @required_mark.setter
    def required_mark(self, value: bool):
        converted = bool(value)
        if self._required_mark == converted:
            return
        self._required_mark = converted
        # 运行期切换：所有已构建表单项的星号可见性同步刷新
        for item in self._items:
            item._refresh_required_mark()  # noqa: SLF001
        self.request_layout()

    @property
    def on_values_change(self) -> Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]]:
        return self._on_values_change

    @on_values_change.setter
    def on_values_change(self, value: Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]]):
        self._on_values_change = value

    @property
    def on_finish(self) -> Optional[Callable[[Dict[str, Any]], None]]:
        return self._on_finish

    @on_finish.setter
    def on_finish(self, value: Optional[Callable[[Dict[str, Any]], None]]):
        self._on_finish = value

    @property
    def on_finish_failed(self) -> Optional[Callable[[Dict[str, str]], None]]:
        return self._on_finish_failed

    @on_finish_failed.setter
    def on_finish_failed(self, value: Optional[Callable[[Dict[str, str]], None]]):
        self._on_finish_failed = value

    # ==================== 注册 ====================

    def _check_path_conflict(self, path: NormalizedNamePath, item: FormItem) -> None:
        for existing, other in self._fields.items():
            if other is item:
                continue
            if paths_conflict(existing, path):
                raise ValueError(
                    f"Form 字段路径冲突: {format_name_path(path)!r} 与已注册的 "
                    f"{format_name_path(existing)!r}（路径不得互为前缀）"
                )
        for list_path in self._list_values:
            # 列表路径可以是字段路径的祖先（行内字段），反向则冲突
            if path == list_path or is_prefix_path(path, list_path):
                raise ValueError(
                    f"Form 字段路径冲突: {format_name_path(path)!r} 与 Form.List "
                    f"{format_name_path(list_path)!r}"
                )

    def _register_item(self, item: FormItem) -> None:
        if item._registered:  # noqa: SLF001
            return
        path = item.name_path
        if path is not None:
            self._check_path_conflict(path, item)
        item._form = self  # noqa: SLF001
        item._registered = True  # noqa: SLF001
        self._items.append(item)
        if path is not None:
            self._fields[path] = item
            initial = get_in(self._initial_values, path, _MISSING)
            if initial is not _MISSING and not item._initial_captured:  # noqa: SLF001
                item.set_value(copy.deepcopy(initial))
        if not item._initial_captured:  # noqa: SLF001
            item._initial_value = copy.deepcopy(item.value)  # noqa: SLF001
            item._initial_captured = True  # noqa: SLF001
        item._on_form_defaults_changed()  # noqa: SLF001

    def _unregister_item(self, item: FormItem) -> None:
        if not item._registered:  # noqa: SLF001
            return
        item._registered = False  # noqa: SLF001
        item._form = None  # noqa: SLF001
        if item in self._items:
            self._items.remove(item)
        path = item.name_path
        if path is not None and self._fields.get(path) is item:
            del self._fields[path]

    def _rename_item(
        self,
        item: FormItem,
        old: Optional[NormalizedNamePath],
        new: Optional[NormalizedNamePath],
    ) -> None:
        if old is not None and self._fields.get(old) is item:
            del self._fields[old]
        if new is not None:
            self._check_path_conflict(new, item)
            self._fields[new] = item

    # ==================== Form.List 内部 API ====================

    def _register_list(
        self, path: NormalizedNamePath, values: List[Any], widget: "FormList"
    ) -> None:
        if path in self._list_values:
            raise ValueError(f"Form.List 路径重复注册: {format_name_path(path)!r}")
        for existing in self._fields:
            if paths_conflict(existing, path):
                raise ValueError(
                    f"Form.List 路径 {format_name_path(path)!r} 与字段 "
                    f"{format_name_path(existing)!r} 冲突"
                )
        self._list_values[path] = copy.deepcopy(values)
        self._list_registrations.append((path, widget))

    def _unregister_list(self, path: NormalizedNamePath) -> None:
        self._list_values.pop(path, None)
        self._list_registrations = [
            entry for entry in self._list_registrations if entry[0] != path
        ]

    def _set_list_value(self, path: NormalizedNamePath, values: List[Any]) -> None:
        self._list_values[path] = copy.deepcopy(values)

    def _get_list_value(self, path: NormalizedNamePath) -> Optional[List[Any]]:
        values = get_in(self.values, path, _MISSING)
        if values is _MISSING:
            return None
        return list(values) if isinstance(values, list) else None

    def _get_initial_value(self, path: NormalizedNamePath) -> Any:
        return get_in(self._initial_values, path, None)

    # ==================== 值 ====================

    @property
    def values(self) -> Dict[str, Any]:
        root: Dict[str, Any] = {}
        # 1) Form.List 占位（保证空列表 / 无字段行也存在）
        for path, values in self._list_values.items():
            set_in(root, path, copy.deepcopy(values))
        # 2) 注册字段最终值（覆盖占位）
        for path, item in self._fields.items():
            set_in(root, path, item.value)
        # 3) 未注册路径写入
        for path, value in self._extra_values.items():
            set_in(root, path, copy.deepcopy(value))
        return root

    def get_field_value(self, name: NamePath) -> Any:
        path = normalize_name_path(name)
        item = self._fields.get(path)
        if item is not None:
            return item.value
        assembled = self.values
        value = get_in(assembled, path, _MISSING)
        return None if value is _MISSING else value

    def get_fields_value(
        self, names: Optional[Union[NamePath, Sequence[NamePath]]] = None
    ) -> Dict[str, Any]:
        if names is None:
            return self.values
        if isinstance(names, str):
            paths: List[NormalizedNamePath] = [normalize_name_path(names)]
        else:
            items = list(names)
            if any(isinstance(part, (list, tuple)) for part in items):
                paths = [normalize_name_path(part) for part in items]
            else:
                # 扁平字符串序列 = 多个字段名（兼容旧 API）
                paths = [normalize_name_path(part) for part in items]
        result: Dict[str, Any] = {}
        for path in paths:
            value = self.get_field_value(path)
            if value is not None:
                result[format_name_path(path)] = value
        return result

    def set_field_value(self, name: NamePath, value: Any) -> None:
        path = normalize_name_path(name)
        item = self._fields.get(path)
        if item is not None:
            item.set_value(value)
            return
        if path in self._list_values:
            if not isinstance(value, (list, tuple)):
                raise ValueError(f"Form.List 路径 {format_name_path(path)!r} 的值必须是列表")
            self._list_values[path] = copy.deepcopy(list(value))
        else:
            self._extra_values[path] = copy.deepcopy(value)

    def set_fields_value(self, values: Mapping[Any, Any]) -> None:
        for name, value in values.items():
            self.set_field_value(name, value)

    def reset_fields(self, names: Optional[Union[NamePath, Sequence[NamePath]]] = None) -> None:
        if names is None:
            targets = list(self._fields.values())
            self._extra_values = {}
            for path in list(self._list_values):
                self._reset_list(path)
        else:
            if isinstance(names, str) or isinstance(names, tuple):
                paths = [normalize_name_path(names)]
            elif any(isinstance(part, (list, tuple)) for part in names):
                paths = [normalize_name_path(part) for part in names]
            else:
                paths = [normalize_name_path(part) for part in names]
            targets = []
            for path in paths:
                targets.extend(
                    item
                    for item_path, item in self._fields.items()
                    if is_prefix_path(path, item_path)
                )
                for extra_path in list(self._extra_values):
                    if is_prefix_path(path, extra_path):
                        del self._extra_values[extra_path]
                for list_path in list(self._list_values):
                    if is_prefix_path(path, list_path):
                        self._reset_list(list_path)
        for item in targets:
            item.reset()

    def _reset_list(self, path: NormalizedNamePath) -> None:
        for list_path, widget in list(self._list_registrations):
            if list_path == path:
                widget.reset_to_initial()
                return

    # ==================== 校验 ====================

    def validate_fields(
        self,
        names: Optional[Union[NamePath, Sequence[NamePath]]] = None,
        on_complete: Optional[Callable[[Dict[str, str]], None]] = None,
    ) -> Optional[Dict[str, str]]:
        """校验字段；同步完成时返回 {formatted_path: message}（空字典 = 通过）。

        名称支持前缀路径（如 ``("users", 0)`` 作用于该行全部字段）；
        Form.List 的列表级规则一并汇总。存在异步 validator 时返回 None，
        结果在全部完成后通过 ``on_complete`` 回调（``Form.submit()`` 走同一管线）。
        """
        list_targets: List[Tuple[NormalizedNamePath, "FormList"]] = []
        if names is None:
            targets = [item for item in self._fields.values() if item.name_path is not None]
            list_targets = self._list_widgets()
        else:
            if isinstance(names, str) or isinstance(names, tuple):
                paths = [normalize_name_path(names)]
            elif any(isinstance(part, (list, tuple)) for part in names):
                paths = [normalize_name_path(part) for part in names]
            else:
                paths = [normalize_name_path(part) for part in names]
            targets = []
            for path in paths:
                targets.extend(
                    item
                    for item_path, item in self._fields.items()
                    if is_prefix_path(path, item_path)
                )
                list_targets.extend(
                    entry for entry in self._list_widgets() if is_prefix_path(path, entry[0])
                )

        state: Dict[str, Any] = {
            "pending": len(targets) + len(list_targets),
            "errors": {},
            "finalized": False,
        }

        def finalize() -> None:
            if state["finalized"]:
                return
            state["finalized"] = True
            if on_complete is not None:
                on_complete(dict(state["errors"]))

        if not targets and not list_targets:
            finalize()
            return {}

        loop = self._form_event_loop()
        for item in targets:

            def done(message: Optional[str], _item: FormItem = item) -> None:
                state["pending"] -= 1
                if message:
                    item_path = _item.name_path
                    key = format_name_path(item_path) if item_path is not None else ""
                    state["errors"][key] = message
                if state["pending"] == 0:
                    finalize()

            item._run_validation(done, loop)  # noqa: SLF001

        for list_path, form_list in list_targets:

            def list_done(
                message: Optional[str],
                _path: NormalizedNamePath = list_path,
                _widget: "FormList" = form_list,
            ) -> None:
                state["pending"] -= 1
                _widget.set_list_error(message)
                if message:
                    state["errors"][format_name_path(_path)] = message
                if state["pending"] == 0:
                    finalize()

            form_list._run_list_validation(list_done, loop)  # noqa: SLF001

        if state["pending"] == 0:
            finalize()
        if state["finalized"]:
            return dict(state["errors"])
        return None

    def _list_widgets(self) -> List[Tuple[NormalizedNamePath, "FormList"]]:
        return list(self._list_registrations)

    def _form_event_loop(self) -> Any:
        window = self.get_root_window()
        return getattr(window, "event_loop", None) if window is not None else None

    def submit(self) -> None:
        """校验全部字段；通过则 ``on_finish(values)``，否则 ``on_finish_failed(errors)``。"""

        def done(errors: Dict[str, str]) -> None:
            if errors:
                if self._on_finish_failed is not None:
                    self._on_finish_failed(errors)
            elif self._on_finish is not None:
                self._on_finish(self.values)

        self.validate_fields(on_complete=done)

    # ==================== 联动 ====================

    def on_mount(self) -> None:
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)
        # 估算值不得跨挂载复用（例如挂载前先手工 layout 过 auto 表单）
        self._auto_label_width_cache = None
        self._form_instance._attach(self)  # noqa: SLF001 - 重新挂载时恢复实例绑定

    def on_unmount(self) -> None:
        theme_manager.remove_listener(self._on_theme_changed)
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str) -> None:
        """主题切换：未显式指定 spacing 时重读主题间距（B3-6）。"""
        if not self._spacing_explicit:
            self.spacing = int(resolve_component_tokens("Form")["spacing"])
            self.request_layout()

    def _on_field_value_changed(self, item: FormItem) -> None:
        item_path = item.name_path
        changed = {format_name_path(item_path): item.value} if item_path is not None else {}
        if changed and self._on_values_change is not None:
            try:
                self._on_values_change(changed, self.values)
            except Exception:
                logger.exception("[Form] on_values_change 回调异常")

        for other in list(self._items):
            if other is item:
                continue
            try:
                dep_hit = item_path is not None and any(
                    is_prefix_path(dep, item_path) or is_prefix_path(item_path, dep)
                    for dep in other._dependencies  # noqa: SLF001
                )
                if dep_hit:
                    if other._validated_once or other._validate_on_change:  # noqa: SLF001
                        other._run_validation(lambda _message: None, self._form_event_loop())  # noqa: SLF001
                    else:
                        other._refresh_from_values()  # noqa: SLF001
                elif other.should_update is not None:
                    if other.should_update(self.values):
                        other._refresh_from_values()  # noqa: SLF001
            except Exception:
                logger.exception("[Form] 字段联动刷新异常（%s）", type(other).__name__)

    def unmount(self) -> None:
        super().unmount()
        self._form_instance._detach(self)  # noqa: SLF001
