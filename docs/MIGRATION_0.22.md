# 迁移到 0.22：拖拽区改为事件期拖拽

> 状态：**已发布**（`pyproject.toml` = 0.22.0）。
> 破坏性变更：`Window.set_drag_region()` / `Window.clear_drag_region()` 已删除，
> `IWindow` 同步移除这两个方法（headless / Windows 后端）。

## 1. 为什么删除

静态拖拽区的实现是：`WM_NCHITTEST` 命中矩形就返回 `HTCAPTION`。这有两个后果：

1. **该区域的鼠标消息变成非客户区消息**（`WM_NCLBUTTONDOWN` / `WM_NCMOUSEMOVE`），
   平台层不会把它们转换成 `Event`——不只是"点击被拖拽抢走"，而是**整个 UI
   命中链都不参与**，hover / ENTER-LEAVE / CLICK / 右键菜单全部失效。
2. **浮层无法参与判定**：拖拽区是一组静态矩形，浮层是运行期开合的组件，
   排除区（`exclude=`）只能覆盖"应用事先就知道"的按钮，盖在标题栏上的
   Modal / Dropdown / Tooltip 一律被吞。

现象：无边框窗口在标题栏声明拖拽区后，弹出浮层盖住标题栏，**浮层上位于该区域
的内容点不动、也没有 hover**。

## 2. 新写法：`DragArea`

```python
from tiny_gui import Container, Row, Text, Window, Button
from tiny_gui.ui import DragArea

title_bar = DragArea(
    child=Container(
        height=44,
        child=Row(children=[Text("应用标题"), Button(text="×")]),
    )
)

win = Window(title="App", title_bar=False, child=title_bar)
```

不需要再声明任何矩形：`DragArea` 在**客户区事件**里判定，按下照常派发给最上层
组件；只有确认"这是在拖拽区空白处拖拽"之后才调用 `window.begin_drag()` 由系统
接管移动。

因此：

- 浮层盖在标题栏上时，命中链路自然把事件交给浮层，**拖拽不会有任何机会触发**；
- 拖拽区里的按钮 / 输入框按下不拖窗口（组件守卫）；
- 标题栏文字上仍可拖动（纯展示组件不拦）。

### 三个参数

| 参数 | 默认 | 说明 |
|:--|:--|:--|
| `child` | `None` | 拖拽区内容（布局透明代理：父约束原样下传） |
| `threshold` | `None` → `_metrics.DRAG_THRESHOLD`（4px） | 位移超过该值才真正开始拖 |
| `double_click_maximize` | `True` | 双击切换最大化 / 还原 |

### 为什么不是"按下就拖"

`start_drag()` 是阻塞调用，系统 move 循环会消费掉按下之后的全部鼠标消息。
若在 `MOUSE_DOWN` 立即拖拽，双击的第二次抬起永远收不到，**双击最大化必然失效**。
`DragArea` 因此采用阈值门控：位移 ≥ 4px 才拖（阈值 < 双击判定容差 5px）。

## 3. 手写事件（不用组件）

```python
def on_title_bar_move(event):          # 需要自己做阈值判定
    win.begin_drag()                   # 不是 start_drag()

titled.on(EventType.MOUSE_MOVE, on_title_bar_move)
```

`begin_drag()` 与 `start_drag()` 的区别：前者在调用前清空按下态、释放逻辑鼠标
捕获，返回后重同步悬停状态（原生拖拽期间收不到抬起，不清理会留下幽灵按下态）。

## 4. 行为差异（迁移前请确认）

| 项目 | 0.18–0.21（静态区域） | 0.22（事件期） |
|:--|:--|:--|
| 拖拽区内的 hover / CLICK | 收不到（非客户区） | 正常收到（未超阈值时） |
| 浮层覆盖拖拽区 | 浮层不可交互 | 正常交互 |
| 开始跟手的时机 | 按下立即 | 位移 ≥ 4px |
| 双击最大化 | 系统 caption 语义 | `DragArea` 用框架合成的双击 |
| 右键菜单 / `CONTEXT_MENU` | 收不到 | 正常（弹在拖拽区内也可） |
| Aero Snap / 拖到顶部最大化 | 系统提供 | 系统提供（同一 `WM_NCLBUTTONDOWN`） |
| 标题栏内的按钮 | 必须手工进 `exclude` | 自动排除 |
| 系统边框缩放热区 | `WM_NCHITTEST` 自绘 | 不变（仍是四边 / 四角） |

## 5. 验收

```bash
.venv/Scripts/python.exe -m pytest tests/ui/layouts/test_drag_area.py
.venv/Scripts/python.exe -m pytest tests/platform/windows_gui/test_frameless_window.py --windows-gui
```

真实窗口手工项见 [MANUAL_VERIFICATION_WINDOWS.md](MANUAL_VERIFICATION_WINDOWS.md)
中的「无边框窗口拖拽（事件期）」「浮层盖住拖拽区」两行。

## 6. 第三方品牌图标已移除

0.22 同时移除全部第三方品牌图标（`wechat` / `github` / `windows` / `python` /
`docker` 等，共 71 个），以及 `Docker` / `DotNet` / `HarmonyOS` / `Java` /
`JavaScript` / `Kubernetes` / `Linux` / `MacCommand` / `OpenAI` / `Pinterest` /
`Python` / `Ruby` / `Spotify` / `TikTok` / `Twitch` / `X` / `Discord`
共 17 个公开工厂函数；`create_icon()` 传入品牌名会抛 `ValueError`。
需要品牌标识时请用 `Icon(svg=...)` 内联自有素材。
