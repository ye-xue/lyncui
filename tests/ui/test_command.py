"""Command / CommandSet 与菜单集成测试。"""

from lyncui.ui import Actions, Command, CommandSet, MenuItem, Window


def test_command_run_respects_enabled():
    calls = []
    enabled = False
    command = Command("run", "执行", lambda: calls.append(1), enabled=lambda: enabled)

    assert command.run() is False
    assert calls == []

    enabled = True
    assert command.run() is True
    assert calls == [1]


def test_command_checked_provider():
    state = False
    command = Command("toggle", "切换", lambda: None, checked=lambda: state)
    assert command.is_checked() is False
    state = True
    assert command.is_checked() is True


def test_command_set_execute_and_last_wins():
    calls = []
    commands = CommandSet(
        [
            Command("a", "A", lambda: calls.append("first")),
            Command("a", "A2", lambda: calls.append("second")),
        ]
    )
    assert len(commands) == 1
    assert commands.execute("a") is True
    assert calls == ["second"]
    assert commands.execute("missing") is False


def test_menu_item_from_command_snapshots_state():
    enabled = False
    checked = False
    command = Command(
        "copy",
        "复制",
        lambda: None,
        shortcut="Ctrl+C",
        enabled=lambda: enabled,
        checked=lambda: checked,
    )
    item = MenuItem.from_command(command)
    assert item.disabled is True
    assert item.checked is False
    assert item.shortcut == "Ctrl+C"

    enabled = True
    checked = True
    assert item.disabled is True
    assert item.checked is False


def test_actions_from_commands():
    calls = []
    enabled = False
    actions = Actions.from_commands(
        CommandSet(
            [
                Command("save", "保存", lambda: calls.append("save"), enabled=lambda: enabled),
                Command("open", "打开", lambda: calls.append("open")),
            ]
        )
    )

    actions.actions["save"]()
    assert calls == []
    enabled = True
    actions.actions["save"]()
    actions.actions["open"]()
    assert calls == ["save", "open"]


def test_context_menu_renders_shortcut_and_check(headless_runner):
    window = Window(title="T", width=400, height=300)
    runner = headless_runner(window)
    window.context_menu.show(
        [
            MenuItem("copy", "复制", shortcut="Ctrl+C", checked=True),
            MenuItem("paste", "粘贴", shortcut="Ctrl+V"),
        ],
        x=40,
        y=50,
    )
    ctx = runner.pump_frame()

    texts = ctx.texts()
    assert "Ctrl+C" in texts
    assert "Ctrl+V" in texts
    assert "✓" in texts
