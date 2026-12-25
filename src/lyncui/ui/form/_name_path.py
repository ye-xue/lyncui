"""NamePath 基础设施：嵌套字段路径的规范化 / 格式化 / 读写。

``NamePath = Union[str, Sequence[Union[str, int]]]``：

- ``"user"`` → ``("user",)``；``["users", 0, "name"]`` → ``("users", 0, "name")``；
- 错误 key 统一格式化为 ``"users[0].name"``；
- ``set_in`` 就地创建 dict / list（list 越界补 None），供 Form.values 装配。
"""

from typing import Any, Dict, List, Sequence, Tuple, Union

NamePath = Union[str, Sequence[Union[str, int]]]
NormalizedNamePath = Tuple[Union[str, int], ...]


def normalize_name_path(path: Any) -> NormalizedNamePath:
    """把 NamePath 规范化为 tuple；非法元素（bool / 空串 / 其他类型）抛 ValueError。"""
    if isinstance(path, str):
        if not path:
            raise ValueError("NamePath 不能为空字符串")
        return (path,)
    if isinstance(path, (list, tuple)):
        if not path:
            raise ValueError("NamePath 序列不能为空")
        parts: List[Union[str, int]] = []
        for part in path:
            if isinstance(part, bool):
                raise ValueError(f"NamePath 不允许 bool 元素: {part!r}")
            if isinstance(part, str):
                if not part:
                    raise ValueError("NamePath 不允许空字符串元素")
                parts.append(part)
            elif isinstance(part, int):
                if part < 0:
                    raise ValueError(f"NamePath 列表索引必须 >= 0，收到 {part!r}")
                parts.append(part)
            else:
                raise ValueError(
                    f"NamePath 元素必须是 str 或 int，收到 {type(part).__name__}: {part!r}"
                )
        return tuple(parts)
    raise ValueError(f"NamePath 必须是 str 或序列，收到 {type(path).__name__}: {path!r}")


def format_name_path(path: Any) -> str:
    """把 NamePath 格式化为 ``"users[0].name"`` 形式。"""
    result = ""
    for part in normalize_name_path(path):
        if isinstance(part, int):
            result += f"[{part}]"
        else:
            result = f"{result}.{part}" if result else part
    return result


def get_in(values: Any, path: Any, default: Any = None) -> Any:
    node = values
    for part in normalize_name_path(path):
        if isinstance(part, int):
            if not isinstance(node, (list, tuple)) or part >= len(node):
                return default
            node = node[part]
        else:
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
    return node


def set_in(values: Dict[str, Any], path: Any, value: Any) -> None:
    """把 ``value`` 写入嵌套结构；沿途按下一段类型创建 dict / list。"""
    parts = normalize_name_path(path)
    node: Any = values
    for index, part in enumerate(parts):
        last = index == len(parts) - 1
        next_part = None if last else parts[index + 1]
        if isinstance(part, int):
            if not isinstance(node, list):
                raise ValueError(
                    f"NamePath {format_name_path(parts)} 需要 list 容器，实际为 {type(node).__name__}"
                )
            while len(node) <= part:
                node.append(None)
            if last:
                node[part] = value
                return
            if not isinstance(node[part], (dict, list)):
                node[part] = [] if isinstance(next_part, int) else {}
            node = node[part]
        else:
            if not isinstance(node, dict):
                raise ValueError(
                    f"NamePath {format_name_path(parts)} 需要 dict 容器，实际为 {type(node).__name__}"
                )
            if last:
                node[part] = value
                return
            if not isinstance(node.get(part), (dict, list)):
                node[part] = [] if isinstance(next_part, int) else {}
            node = node[part]


def delete_in(values: Any, path: Any) -> None:
    """删除路径末端值（list 删除索引会前移后续元素）。"""
    parts = normalize_name_path(path)
    node: Any = values
    for part in parts[:-1]:
        if isinstance(part, int):
            if not isinstance(node, (list, tuple)) or part >= len(node):
                return
            node = node[part]
        else:
            if not isinstance(node, dict) or part not in node:
                return
            node = node[part]
    last = parts[-1]
    if isinstance(last, int):
        if isinstance(node, list) and last < len(node):
            del node[last]
    elif isinstance(node, dict):
        node.pop(last, None)


def is_prefix_path(prefix: NormalizedNamePath, path: NormalizedNamePath) -> bool:
    """``path`` 是否等于 ``prefix`` 或以 ``prefix`` 开头。"""
    return len(path) >= len(prefix) and path[: len(prefix)] == prefix


def paths_conflict(a: NormalizedNamePath, b: NormalizedNamePath) -> bool:
    """两个注册路径是否冲突（相等或一个为另一个的前缀）。"""
    return is_prefix_path(a, b) or is_prefix_path(b, a)


__all__ = [
    "NamePath",
    "NormalizedNamePath",
    "normalize_name_path",
    "format_name_path",
    "get_in",
    "set_in",
    "delete_in",
    "is_prefix_path",
    "paths_conflict",
]
