"""
Match 分支描述符

配合 Switch 使用，形态对齐 SolidJS 的 Switch + Match 组合。
"""

from dataclasses import dataclass
from typing import Any, Callable, Optional

from ..core import Component


@dataclass
class Match:
    """Switch 的分支描述符（数据类，自身不是组件）

    - when: 分支条件
      - bool: 普通布尔值（静态真值）
      - Signal/Memo getter: 响应式值，变化时 Switch 重新评估分支
      - None: else 分支（恒为真，通常放最后作为兜底）
    - builder: 无参构造函数，仅命中时调用，返回**单个** Component。
      返回 None 视为该分支放弃，Switch 继续尝试后续分支。

    使用示例：
        Switch(
            cases=[
                Match(when=is_loading, builder=lambda: Text(text="加载中...")),
                Match(when=is_error, builder=lambda: Text(text="出错")),
                Match(when=None, builder=lambda: Text(text="正常内容")),  # else
            ],
        )
    """

    when: Any = None
    builder: Optional[Callable[[], Component]] = None
