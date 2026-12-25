"""Form.List 动态字段：动态增删 / 移动 / 清空行（含列表级规则）。

对齐 AntD ``Form.List``：``builder(fields, operations)`` 返回行内容组件；
行字段名称使用 ``field.name_path + ("field",)``。行 key 稳定（int），
结构变化时按 key 复用差异重建（通过值快照恢复未删除行的控件值）。

列表级 ``rules`` 校验整个列表值（required / min / max / validator），
错误显示在列表底部，复用 FormItem 的反馈文本样式。
"""

import copy
import inspect
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple, Union, cast

from ...theme import theme_manager
from .._metrics import resolve_component_tokens
from ..core import Component
from ..display.text import Text
from ..enums import ComponentSize
from ..layouts import Column
from ._name_path import NamePath, NormalizedNamePath, normalize_name_path
from .form import (
    Form,
    Rule,
    _evaluate_rule,
    _is_empty,
    _normalize_validator_result,
    _rule_message,
    _run_awaitable,
)


class FormListField:
    """列表行（稳定 ``key`` + 当前 ``index`` + 行名称路径）。"""

    def __init__(self, key: int, index: int, name_path: NormalizedNamePath):
        self.key = key
        self.index = index
        self.name_path = name_path

    def __repr__(self) -> str:
        return f"FormListField(key={self.key}, index={self.index})"


class FormListFields(Sequence[FormListField]):
    """行视图（支持 ``len()`` / 迭代 / 下标）。"""

    def __init__(self, fields: List[FormListField]):
        self._fields = list(fields)

    def __len__(self) -> int:
        return len(self._fields)

    def __iter__(self) -> Iterator[FormListField]:
        return iter(self._fields)

    def __getitem__(self, index):
        return self._fields[index]


class FormListOperations:
    """行操作（builder 内可直接调用；FormList 同名便捷方法等价）。"""

    def __init__(self, form_list: "FormList"):
        self._form_list = form_list

    def add(self, initial_value: Optional[Mapping[str, Any]] = None, index: Optional[int] = None) -> None:
        self._form_list.add(initial_value, index)

    def remove(self, index: int) -> None:
        self._form_list.remove(index)

    def move(self, from_index: int, to_index: int) -> None:
        self._form_list.move(from_index, to_index)

    def clear(self) -> None:
        self._form_list.clear()


class FormList(Column):
    """动态字段列表。

    用法::

        FormList(
            name="users",
            builder=lambda fields, ops: Column(children=[
                Row(children=[
                    FormItem(name=f.name_path + ("name",), child=Input()),
                    Button(text="删除", on_click=lambda e, i=f.index: ops.remove(i)),
                ])
                for f in fields
            ]),
            rules=[{"min": 1, "message": "至少保留一行"}],
        )
    """

    def __init__(
        self,
        name: NamePath,
        builder: Callable[[FormListFields, FormListOperations], Component],
        initial_value: Optional[Sequence[Any]] = None,
        rules: Optional[Sequence[Rule]] = None,
        help: Optional[str] = None,
        extra: Optional[str] = None,
        **kwargs,
    ):
        super().__init__(
            children=None,
            spacing=int(resolve_component_tokens("FormList")["spacing"]),
            cross_axis_align="stretch",
            main_axis_size="min",
            **kwargs,
        )

        self._name_path = normalize_name_path(name)
        self._builder = builder
        self._initial_value = list(initial_value) if initial_value is not None else None
        self._rules: List[Rule] = list(rules) if rules else []
        self._help = help
        self._extra = extra
        self._entries: List[Tuple[int, Dict[str, Any]]] = []
        self._next_key = 0
        self._operations = FormListOperations(self)
        self._content: Optional[Component] = None
        self._form: Optional[Form] = None
        self._list_registered = False
        self._seeded = False
        self._pending_restore: Optional[Dict[int, Dict[str, Any]]] = None
        self._list_rule_error: Optional[str] = None

        self._error_text = Text(text="", size=ComponentSize.SMALL, color="error", wrap=True)
        self._error_text.visible = False
        self._extra_text = Text(text="", size=ComponentSize.SMALL, color="secondary", wrap=True)
        self._extra_text.visible = False
        self.add_child(self._error_text)
        self.add_child(self._extra_text)
        self._sync_extra_text()

        if self._initial_value is not None:
            self._seed_entries(self._initial_value)

    # ==================== 公开属性 ====================

    @property
    def name(self) -> Union[str, NormalizedNamePath]:
        if len(self._name_path) == 1:
            return cast(str, self._name_path[0])
        return self._name_path

    @property
    def name_path(self) -> NormalizedNamePath:
        return self._name_path

    @property
    def builder(self):
        return self._builder

    @builder.setter
    def builder(self, value):
        self._builder = value
        self._rebuild()

    @property
    def rules(self) -> List[Rule]:
        return list(self._rules)

    @rules.setter
    def rules(self, value: Optional[Sequence[Rule]]):
        self._rules = list(value or [])

    @property
    def help(self) -> Optional[str]:
        return self._help

    @help.setter
    def help(self, value: Optional[str]):
        self._help = value
        self._refresh_error_text()

    @property
    def extra(self) -> Optional[str]:
        return self._extra

    @extra.setter
    def extra(self, value: Optional[str]):
        self._extra = value
        self._sync_extra_text()

    @property
    def entries(self) -> List[Dict[str, Any]]:
        return [copy.deepcopy(value) for _, value in self._entries]

    # ==================== 行操作 ====================

    def add(
        self, initial_value: Optional[Mapping[str, Any]] = None, index: Optional[int] = None
    ) -> None:
        snapshot = self._snapshot_rows()
        value: Dict[str, Any] = dict(initial_value) if isinstance(initial_value, Mapping) else {}
        key = self._next_key
        self._next_key += 1
        entry = (key, value)
        if index is None:
            self._entries.append(entry)
        else:
            if index < 0:
                index = 0
            if index > len(self._entries):
                index = len(self._entries)
            self._entries.insert(index, entry)
        self._rebuild(snapshot)

    def remove(self, index: int) -> None:
        if not 0 <= index < len(self._entries):
            raise IndexError(f"FormList.remove 索引越界: {index}")
        snapshot = self._snapshot_rows()
        del self._entries[index]
        self._rebuild(snapshot)

    def move(self, from_index: int, to_index: int) -> None:
        count = len(self._entries)
        if not 0 <= from_index < count:
            raise IndexError(f"FormList.move 源索引越界: {from_index}")
        if not 0 <= to_index < count:
            raise IndexError(f"FormList.move 目标索引越界: {to_index}")
        if from_index == to_index:
            return
        snapshot = self._snapshot_rows()
        entry = self._entries.pop(from_index)
        self._entries.insert(to_index, entry)
        self._rebuild(snapshot)

    def clear(self) -> None:
        self._entries = []
        self._rebuild({})

    # ==================== Form 同步 ====================

    def _find_form(self) -> Optional[Form]:
        node: Optional[Component] = self.parent
        while node is not None:
            if isinstance(node, Form):
                return node
            node = node.parent
        return None

    def _seed_entries(self, values: Sequence[Any]) -> None:
        self._entries = []
        self._next_key = 0
        for value in values:
            self._entries.append((self._next_key, dict(value) if isinstance(value, Mapping) else {}))
            self._next_key += 1
        self._seeded = True

    def _seed_source(self) -> Optional[Sequence[Any]]:
        if self._initial_value is not None:
            return self._initial_value
        if self._form is not None:
            value = self._form._get_initial_value(self._name_path)  # noqa: SLF001
            return cast(Optional[Sequence[Any]], value)
        return None

    def _fields_view(self) -> FormListFields:
        return FormListFields(
            [
                FormListField(key, index, self._name_path + (index,))
                for index, (key, _value) in enumerate(self._entries)
            ]
        )

    def _snapshot_rows(self) -> Dict[int, Dict[str, Any]]:
        """按稳定行 key 快照行值（增删行后按 key 恢复，避免值串行）。"""
        if self._form is None:
            return {}
        base = self._name_path
        snapshot: Dict[int, Dict[str, Any]] = {}
        for index, (key, value) in enumerate(self._entries):
            current = self._form.get_field_value(base + (index,))
            snapshot[key] = dict(current) if isinstance(current, dict) else dict(value)
        return snapshot

    def _child_fields(self, row_path: NormalizedNamePath):
        if self._form is None:
            return []
        result = []
        for path, item in self._form._fields.items():  # noqa: SLF001
            if len(path) > len(row_path) and path[: len(row_path)] == row_path:
                result.append((path[len(row_path):], item))
        return result

    def _restore_rows(self, snapshot: Dict[int, Dict[str, Any]]) -> None:
        if self._form is None:
            return
        base = self._name_path
        for index, (key, entry_value) in enumerate(list(self._entries)):
            row_data = snapshot.get(key)
            source = row_data if row_data is not None else entry_value
            for suffix, item in self._child_fields(base + (index,)):
                from ._name_path import get_in as _get_in

                marker = object()
                value = _get_in(source, suffix, marker)
                if value is not marker:
                    item.set_value(copy.deepcopy(value))

    def _update_entry_values(self) -> None:
        if self._form is None:
            return
        base = self._name_path
        for index, (key, value) in enumerate(list(self._entries)):
            current = self._form.get_field_value(base + (index,))
            if isinstance(current, dict):
                merged = dict(value)
                merged.update(current)
                self._entries[index] = (key, merged)

    def _sync_form_values(self) -> None:
        if self._form is None or not self._list_registered:
            return
        self._update_entry_values()
        self._form._set_list_value(  # noqa: SLF001
            self._name_path, [copy.deepcopy(value) for _, value in self._entries]
        )
        self.request_layout()
        self.request_repaint()

    # ==================== 构建 ====================

    def _rebuild(self, snapshot: Optional[Dict[int, Dict[str, Any]]] = None) -> None:
        if snapshot is None:
            snapshot = self._snapshot_rows()
        old_content = self._content
        if old_content is not None:
            if old_content.parent is self:
                self.remove_child(old_content)
            self._content = None
        fields = self._fields_view()
        content = self._run_builder(self._builder, fields, self._operations)
        if not isinstance(content, Component):
            raise TypeError(
                f"FormList 的 builder 必须返回 Component 实例，实际返回: {type(content).__name__}"
            )
        self._content = content
        self.insert_child(0, content)
        if self._is_mounted:
            self._restore_rows(snapshot)
        else:
            self._pending_restore = snapshot
        self._sync_form_values()
        self.request_layout()

    def _ensure_built(self) -> None:
        if self._content is None:
            self._rebuild()

    def layout(self, constraints):
        self._ensure_built()
        if self._pending_restore is not None:
            snapshot = self._pending_restore
            self._pending_restore = None
            self._restore_rows(snapshot)
            self._sync_form_values()
        return super().layout(constraints)

    # ==================== 列表级校验 ====================

    def _current_list_value(self) -> List[Any]:
        if self._form is not None and self._list_registered:
            value = self._form._get_list_value(self._name_path)  # noqa: SLF001
            if value is not None:
                return value
        return [copy.deepcopy(value) for _, value in self._entries]

    def _run_list_validation(self, done: Callable[[Optional[str]], None], loop: Any) -> None:
        if not self._rules:
            done(None)
            return
        value = self._current_list_value()
        rules = list(self._rules)

        index = 0

        def step() -> None:
            nonlocal index
            while index < len(rules):
                rule = rules[index]
                index += 1
                # 列表长度规则：空列表也参与 min / max / len 比较（对齐 AntD）
                if isinstance(rule, Mapping) and isinstance(value, (list, tuple)):
                    length = len(value)
                    failed = False
                    for key, message in (
                        ("min", f"长度不能小于 {rule.get('min')}"),
                        ("max", f"长度不能大于 {rule.get('max')}"),
                        ("len", f"长度必须为 {rule.get('len')}"),
                    ):
                        if key not in rule:
                            continue
                        try:
                            bound = int(rule[key])
                        except (TypeError, ValueError):
                            continue
                        bad = length < bound if key == "min" else (
                            length > bound if key == "max" else length != bound
                        )
                        if bad:
                            done(_rule_message(rule, message))
                            failed = True
                            break
                    if failed:
                        return
                    if rule.get("required") and _is_empty(value):
                        done(_rule_message(rule, "该字段为必填项"))
                        return
                    if "validator" not in rule:
                        continue
                try:
                    outcome = _evaluate_rule(rule, value)
                except Exception as exc:  # noqa: BLE001 - 规则内部异常视为校验失败
                    done(
                        _rule_message(rule, str(exc)) if isinstance(rule, Mapping) else str(exc)
                    )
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
                        done(
                            _rule_message(_rule, fallback)
                            if isinstance(_rule, Mapping)
                            else fallback
                        )

                    _run_awaitable(outcome, _on_result, _on_error, loop)
                    return
                error = _normalize_validator_result(outcome)
                if error:
                    done(error)
                    return
            done(None)

        step()

    def set_list_error(self, message: Optional[str]) -> None:
        self._list_rule_error = message
        self._refresh_error_text()

    def _refresh_error_text(self) -> None:
        message = self._help if self._help is not None else self._list_rule_error
        self._error_text.text = message or ""
        self._error_text.visible = bool(message)
        self.request_layout()

    def _sync_extra_text(self) -> None:
        self._extra_text.text = self._extra or ""
        self._extra_text.visible = bool(self._extra)
        self.request_layout()

    def reset_to_initial(self) -> None:
        source = self._seed_source()
        if source is None:
            self.clear()
            return
        self._seed_entries(source)
        self._rebuild()

    # ==================== 生命周期 ====================

    def on_mount(self):
        super().on_mount()
        theme_manager.add_listener(self._on_theme_changed)
        self._form = self._find_form()
        if not self._seeded:
            source = self._seed_source()
            if source is not None:
                self._seed_entries(source)
            self._seeded = True
        if self._form is not None and not self._list_registered:
            self._form._register_list(  # noqa: SLF001
                self._name_path, [copy.deepcopy(value) for _, value in self._entries], self
            )
            self._list_registered = True
        self._rebuild()

    def on_unmount(self):
        theme_manager.remove_listener(self._on_theme_changed)
        if self._form is not None and self._list_registered:
            self._form._unregister_list(self._name_path)  # noqa: SLF001
            self._list_registered = False
        self._form = None
        super().on_unmount()

    def _on_theme_changed(self, theme_name: str) -> None:
        """主题切换：Column 行间距来自 theme.spacing_xxs（B3-6）。"""
        self.spacing = int(resolve_component_tokens("FormList")["spacing"])
        self.request_layout()



__all__ = ["FormList", "FormListField", "FormListFields", "FormListOperations"]
