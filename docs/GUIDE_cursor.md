# 鼠标光标切换功能实现

## 概述

为 LyncUI 框架添加了鼠标光标自动切换功能，当用户将鼠标悬停在不同类型的组件上时，系统会自动显示相应的光标形状，提升用户体验。

## 功能特性

### 支持的光标类型

使用 `CursorType` 枚举定义所有光标类型（位于 `platform/window.py`）：

| 枚举值 | 使用场景 |
|--------|---------|
| `CursorType.ARROW` | 默认光标，移出组件时恢复 |
| `CursorType.HAND` | 可点击的启用按钮、链接 |
| `CursorType.IBEAM` | 文本输入框 |
| `CursorType.NO` | 禁用的按钮或不可交互元素 |
| `CursorType.WAIT` | 加载/处理中状态 |
| `CursorType.CROSS` | 选择区域 |
| `CursorType.SIZE_NS` | 垂直调整大小 |
| `CursorType.SIZE_WE` | 水平调整大小 |
| `CursorType.SIZE_NWSE` | 西北-东南对角线调整 |
| `CursorType.SIZE_NESW` | 东北-西南对角线调整 |
| `CursorType.MOVE` | 移动（四向箭头） |

## 架构设计

### 1. 平台层抽象 (IWindow)

在 `platform/window.py` 中定义抽象接口：

```python
@abstractmethod
def set_cursor(self, cursor_type: CursorType):
    """设置鼠标光标形状"""
    pass
```

### 2. Windows 平台实现

在 `platform/windows/window_manager.py` 中实现：

```python
from ..window import CursorType

def set_cursor(self, window_handle: Any, cursor_type: CursorType):
    # Windows 光标常量映射
    cursor_map = {
        CursorType.ARROW: 32512,      # IDC_ARROW
        CursorType.IBEAM: 32513,      # IDC_IBEAM
        CursorType.HAND: 32649,       # IDC_HAND
        CursorType.WAIT: 32514,       # IDC_WAIT
        CursorType.CROSS: 32515,      # IDC_CROSS
        CursorType.SIZE_NS: 32645,    # IDC_SIZENS
        CursorType.SIZE_WE: 32644,    # IDC_SIZEWE
        CursorType.SIZE_NWSE: 32642,  # IDC_SIZENWSE
        CursorType.SIZE_NESW: 32643,  # IDC_SIZENESW
        CursorType.NO: 32648,         # IDC_NO
        CursorType.MOVE: 32646,       # IDC_SIZEALL
    }
    
    cursor_id = cursor_map.get(cursor_type, 32512)
    h_cursor = user32.LoadCursorW(None, cursor_id)
    
    if h_cursor:
        user32.SetCursor(h_cursor)
```

### 3. 组件基类辅助方法

在 `ui/core.py` 的 Component 类中添加便捷方法：

```python
from ..platform.window import CursorType

def set_cursor(self, cursor_type: CursorType):
    """设置鼠标光标形状"""
    wm = self.get_window_manager()
    if wm and hasattr(self.parent, 'hwnd'):
        wm.set_cursor(self.parent.hwnd, cursor_type)
```

### 4. 组件集成

#### Button 组件

```python
from ...platform.window import CursorType

def _handle_mouse_enter(self, event):
    """处理鼠标移入事件"""
    if self.enabled:
        self.hovered = True
        self.set_cursor(CursorType.HAND)  # 启用按钮显示手型光标
        self._trigger_repaint()
    else:
        self.set_cursor(CursorType.NO)  # 禁用按钮显示禁止光标

def _handle_mouse_leave(self, event):
    """处理鼠标移出事件"""
    if self.enabled:
        self.hovered = False
        self.pressed = False
    self.set_cursor(CursorType.ARROW)  # 恢复默认箭头光标
    self._trigger_repaint()
```

#### Input 组件

```python
from ...platform.window import CursorType

def _handle_mouse_enter(self, event):
    """处理鼠标移入事件"""
    self.set_cursor(CursorType.IBEAM)  # 文本输入显示 I型光标

def _handle_mouse_leave(self, event):
    """处理鼠标移出事件"""
    self.set_cursor(CursorType.ARROW)  # 恢复默认箭头光标
```

## 使用示例

### 基础用法

```python
from lyncui.ui import Button, Input, Window, Column

# 按钮自动显示手型光标（启用）或禁止光标（禁用）
btn = Button(
    text="点击我",
    type="primary",
    on_click=lambda e=None: print("按钮被点击")
)

# 输入框自动显示 I型光标
input_field = Input(placeholder="请输入文本")

window = Window(
    title="光标测试",
    width=400,
    height=300,
    child=Column(children=[btn, input_field])
)

window.run()
```

### 手动设置光标

```python
from lyncui.platform.window import CursorType

class CustomComponent(Component):
    def _handle_mouse_enter(self, event):
        # 可以自定义任何光标类型
        self.set_cursor(CursorType.WAIT)  # 显示等待光标
    
    def _handle_mouse_leave(self, event):
        self.set_cursor(CursorType.ARROW)  # 恢复默认
```

## 测试与验证

自动化测试：

- `tests/platform/conformance/test_system_contract.py` — `get_cursor_position()` 契约（双后端一致性）
- 组件层光标切换（悬停/禁用）无独立单测，统一通过下方交互验证覆盖

交互验证（手动运行 `examples/platform/demo_window.py`，内含 `set_cursor` / `get_cursor_position` / 鼠标捕获 / 刷新率演示）：

```bash
python examples/platform/demo_window.py
```

验证内容包括：
1. ✅ 悬停在启用按钮上 → 手型光标
2. ✅ 悬停在禁用按钮上 → 禁止光标
3. ✅ 悬停在输入框上 → I型光标
4. ✅ 移出组件 → 默认箭头光标
5. ✅ 点击按钮切换状态 → 光标自动更新

## 技术要点

### 1. 平台无关设计

- 抽象接口定义在 `IWindow`
- 具体实现在各平台的 `IWindow` 中（Windows：`WindowsWindow.set_cursor` 保存光标类型，由 `WM_SETCURSOR` 统一设置；headless：记录调用）
- 未来可以轻松扩展到其他平台（macOS、Linux）

### 2. 自动管理

- 组件通过 mouse enter/leave 事件自动切换光标
- 无需手动管理光标状态
- 移出组件时自动恢复默认光标

### 3. 响应式支持

- 与 Button 的 enabled 响应式属性完美配合
- 当 enabled 状态改变时，光标自动更新
- 无需额外代码处理

### 4. 性能优化

- 只在必要时调用 SetCursor
- 避免频繁的系统调用
- 不影响渲染性能

## 注意事项

1. **光标恢复**：确保在 mouse leave 事件中恢复默认光标，避免光标状态残留
2. **禁用状态**：禁用组件应显示禁止光标，提供清晰的视觉反馈
3. **嵌套组件**：光标设置基于当前组件，子组件可以覆盖父组件的光标
4. **跨平台**：目前仅实现 Windows 版本，其他平台需要单独实现
5. **文件拖放禁用**：`enable_file_drop(False)` 时 Windows 后端通过 OLE
   `IDropTarget` 返回 `DROPEFFECT_NONE`，外部拖拽文件悬停显示禁止光标；
   启用后由 `DragAcceptFiles` 提供复制光标与 `WM_DROPFILES` 投递

## 相关文件

- `src/lyncui/platform/window.py` - CursorType 枚举定义与抽象接口
- `src/lyncui/platform/windows/window_manager.py` - Windows 实现
- `src/lyncui/platform/windows/drop_target.py` - 禁用文件拖放的 OLE 拒绝目标（禁止光标）
- `src/lyncui/ui/core.py` - Component 基类辅助方法
- `src/lyncui/ui/display/button.py` - Button 组件集成
- `src/lyncui/ui/form/input.py` - Input 组件集成

## 未来扩展

可以考虑添加更多光标类型和场景：

1. **拖拽光标**：拖拽操作时显示移动光标
2. **文本选择**：选中文本时显示文本选择光标
3. **链接组件**：为 Link/TextLink 组件添加手型光标
4. **调整大小**：为 ResizableContainer 添加调整大小光标
5. **自定义光标**：支持加载自定义光标文件 (.cur, .ani)
