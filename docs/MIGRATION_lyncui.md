# 0.25.0 → 0.26.0 迁移说明：项目更名为 LyncUI

> 本版为破坏性改名版本：发行包、导入包名与环境变量前缀统一改为 `LyncUI` / `lyncui`。
> 不提供 `tiny_gui` 兼容包或旧环境变量回退；公开组件、API 符号与行为保持不变。

## 1. 包名与导入

| 旧 | 新 |
|:---|:---|
| 发行名 `tiny_gui` | `lyncui` |
| 源码目录 `src/tiny_gui/` | `src/lyncui/` |
| `import tiny_gui` / `from tiny_gui.ui import ...` | `import lyncui` / `from lyncui.ui import ...` |
| `importlib.metadata.version("tiny_gui")` | `importlib.metadata.version("lyncui")` |
| `tiny_gui.core.logger` 的 logger 名 | `lyncui.core.logger` 的 logger 名（`logging.getLogger("lyncui")`） |

示例：

```python
# 旧
from tiny_gui import App, Button, Text, create_signal
from tiny_gui.theme import SeedTokens, Theme, theme_manager

# 新
from lyncui import App, Button, Text, create_signal
from lyncui.theme import SeedTokens, Theme, theme_manager
```

## 2. 环境变量

`TINY_GUI_*` 全部改为 `LYNCUI_*`，旧变量不再读取：

| 旧 | 新 |
|:---|:---|
| `TINY_GUI_BACKEND` | `LYNCUI_BACKEND` |
| `TINY_GUI_RENDERER` | `LYNCUI_RENDERER` |
| `TINY_GUI_FRAME_CLOCK` | `LYNCUI_FRAME_CLOCK` |
| `TINY_GUI_BITMAP_CACHE` | `LYNCUI_BITMAP_CACHE` |
| `TINY_GUI_MOTION` | `LYNCUI_MOTION` |
| `TINY_GUI_BACKGROUND_THREADS` | `LYNCUI_BACKGROUND_THREADS` |
| `TINY_GUI_REAL_WINDOW_TESTS` | `LYNCUI_REAL_WINDOW_TESTS` |

## 3. 用户可见默认值与内部标识

- `App` / `Window` 默认标题与托盘默认 tooltip 由 `Tiny GUI` 改为 `LyncUI`；显式传入 `title` / `tooltip` 的代码不受影响。
- 内部标识同步更名：Windows 消息窗口类名（`LyncUI_TrayMsgWND_*` / `LyncUI_HotkeyMsgWND_*` / `LyncUIMessageLoop_*`）、后台线程名（`lyncui-timer` / `lyncui-bg` 等）与帧时钟名（`lyncui-frame-clock*`）。依赖日志或调试器里旧线程名的脚本需同步调整。
- 私有哨兵字符串 `__tiny_gui_*` 改为 `__lyncui_*`（仅用于内部标记，不属于公开接口）。

## 4. 仓库与文档

- GitHub 仓库与文档链接改为 `ye-xue/LyncUI`；运行示例前若已有旧工作区，请更新 remote 与本地目录名。
- `docs/MIGRATION_*.md`、`docs/AUDIT_*` 与 0.25.0 及更早的 CHANGELOG 条目作为历史记录保留旧名，不在本版重写。

## 5. 验收

```bash
.venv/Scripts/python.exe -m ruff check src tests examples
.venv/Scripts/python.exe -m mypy src
.venv/Scripts/python.exe -m pytest
```

升级后确认旧引用已清理（历史文档除外）：

```bash
git grep -inE "tiny_gui|tiny-gui|tiny gui|tinygui|tiny_gui" -- . ':!CHANGELOG.md' ':!docs/MIGRATION_*' ':!docs/AUDIT_*'
```
