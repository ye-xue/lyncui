"""轻量命令模型：标签 / 图标 / 快捷键 / 启用态 / 勾选态 / 执行。"""

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Iterator, Optional, Tuple, Union

_BoolProvider = Union[bool, Callable[[], bool]]


@dataclass(frozen=True)
class Command:
    """可复用的菜单/工具栏命令。

    ``enabled`` / ``checked`` 可传静态值或零参回调；``MenuItem.from_command``
    在菜单打开时求值并快照，避免菜单可见期间状态变化导致行状态漂移。
    """

    key: str
    label: str
    execute: Callable[[], Any]
    icon: Any = ""
    shortcut: str = ""
    enabled: _BoolProvider = True
    checked: Optional[_BoolProvider] = None
    danger: bool = False

    def is_enabled(self) -> bool:
        return bool(self.enabled() if callable(self.enabled) else self.enabled)

    def is_checked(self) -> Optional[bool]:
        if self.checked is None:
            return None
        return bool(self.checked() if callable(self.checked) else self.checked)

    def run(self) -> bool:
        if not self.is_enabled():
            return False
        self.execute()
        return True


class CommandSet:
    """按 key 查找与执行的命令集合。"""

    def __init__(self, commands: Iterable[Command] = ()):
        self._commands: Dict[str, Command] = {}
        for command in commands:
            self.add(command)

    def add(self, command: Command) -> None:
        if not command.key:
            raise ValueError("Command.key must be non-empty")
        self._commands[command.key] = command

    def get(self, key: str) -> Optional[Command]:
        return self._commands.get(key)

    def execute(self, key: str) -> bool:
        command = self._commands.get(key)
        return command.run() if command is not None else False

    @property
    def commands(self) -> Tuple[Command, ...]:
        return tuple(self._commands.values())

    def __iter__(self) -> Iterator[Command]:
        return iter(self._commands.values())

    def __len__(self) -> int:
        return len(self._commands)

    def __contains__(self, key: str) -> bool:
        return key in self._commands


__all__ = ["Command", "CommandSet"]
