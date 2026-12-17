# 平台层契约（src/tiny_gui/platform）

> 上级契约：[根 AGENTS.md](../../../AGENTS.md) §7（通用底线与路由）。本文件承接平台层细则；本目录内以本文及 ADR 0003 为准，与代码不一致时以代码为准并记录差异。
> 适用：`platform/`（`system` / `window` / `message_loop` / `rendering` / `capabilities` / `keys` /
> `hints`）与 `platform/windows/`（D2D / DComp 后端）、`platform/headless/`。

## 1. 职责边界（最硬的约束）

**平台层只做翻译与转发：OS API → 统一 `Event` → `Window`。严禁任何 UI 业务逻辑。**

- 不感知焦点：键盘事件交给 `Window`，由 `FocusManager` 决定接收者。
- 不做布局、不读组件、不判断业务状态。
- 输入法、拖拽选择等复杂交互放组件层 / 窗口层，平台层只提供原始输入。

## 2. 抽象接口

平台功能**必须**通过以下接口暴露，`WindowManager` 只是各后端内部助手：

| 接口 | 职责 |
|:---|:---|
| `ISystem` | 系统级能力（时钟、DPI、光标、剪贴板等） |
| `IWindow` | 窗口创建 / 显示 / 客户区 / 消息分发 |
| `IMessageLoop` | 消息泵 |
| `IRenderer` | 渲染器整体（层 / 帧 / 资源） |
| `IGraphicsContext` | 单帧绘制上下文（含 `Path`） |

新增后端必须实现**全部四个**核心接口 + `get_backend_capabilities()`，并接入
`tests/platform/conformance/`——一致性测试是新增后端的准入门槛，不是可选项。

## 3. 句柄不透明

- `window_handle` 是**不透明 token**，渲染器之外不得解释其含义。
- **UI 层不得新增 `Window.hwnd` 读取**；现有两个受限逃逸口由 `Window` 独占持有。
- 新增对原生句柄的依赖前先问：能否通过 `IWindow` / `ISystem` 表达。

## 4. 值类型的导入方向（易错点）

`platform/rendering.py` **只在类型注解里**引用值类型，运行时**不持有**这些名字：

```python
if TYPE_CHECKING:
    from ..core.graphics import Color, Font, Rect
```

因此：

- ✅ `from ..core import Rect, Color, Font`（或 `from ..core.graphics import ...`）
- ❌ `from ..platform.rendering import Rect` → 运行时抛 `ImportError`

新增图形值类型的流程：`core/graphics.py` 定义 → `core/__init__.py` 的 `__all__` 导出 →
`platform/rendering.py` 的 `TYPE_CHECKING` 补导入 → 更新文档。

## 5. 后端切换与候选链

- 生产后端仅 Windows：**DComp 分层** / **D2D 单层**，由 `TINY_GUI_RENDERER` 选择。
- 后端解析是**惰性 + 候选链**（`TINY_GUI_BACKEND`），失败才降级；**不得**在 import 期硬失败。
- `get_backend_capabilities()` 是能力声明的唯一来源；组件按能力降级，**不得**按后端类名分支。

## 6. 帧时钟

- 首选 `FrameClock`（`DwmFlush` 对齐垂直同步）；不可用时才退 `SetTimer` + `WM_TIMER`。
- `WM_TIMER` 受 **15.6ms** 量化，**只作兜底**，**不得**作为新平台的默认帧时钟。
- 帧节拍**单通道**：不要同时用两套机制驱动同一帧。

## 7. 去 hwnd 化暂缓（ADR 0003）

渲染目标抽象**按 ADR 0003 暂缓**，由第二个真实后端驱动，**不凭猜测提前设计**。
不要在只有 Windows 一个后端时就引入泛化的 target 抽象。

## 8. headless 后端

`platform/headless/` 是测试基线，不是简化版生产后端：

- 必须与生产后端**行为同构**（同样的接口语义），否则测试通过但真机出错。
- 涉及真实窗口 / 对话框的测试用 `--windows-gui` 或 `TINY_GUI_REAL_WINDOW_TESTS=1` 显式启用。
- 新增 headless 行为时，同步在 `tests/platform/conformance/` 补一致性用例。

## 9. 禁止项

- **禁止**平台层感知焦点、读组件树、做业务判断。
- **禁止** `core/` 反向导入 `platform.rendering`（依赖方向是 `core < theme < platform < ui`）。
- **禁止**在 UI 层解释 `window_handle` 或新增 `Window.hwnd` 读取。
- **禁止**用后端类名做 `isinstance` / 字符串判断来降级——用能力声明。
- **禁止**在 import 期解析后端；必须惰性 + 候选链。

> 后端现状与能力表见 [GUIDE_implementation_patterns §7](../../../docs/GUIDE_implementation_patterns.md#7-平台后端现状) ·
> 决策依据 [ADR 0003](../../../docs/adr/0003-renderer-interface.md)。
