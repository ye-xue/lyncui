# 窗口与事件分发契约（src/tiny_gui/ui/window）

> 上级契约：[根 AGENTS.md](../../../../AGENTS.md) §1 §9 §24（通用底线与路由）· [ui/AGENTS.md](../AGENTS.md)。本文件承接窗口与事件分发细则；本目录内以本文为准，与代码不一致时以代码为准并记录差异。
> 适用：`window/`（`window.py` / `event_dispatcher.py` / `window_events.py` / `window_pipeline.py` / `click_synthesizer.py` / `window_tray.py` / `window_dialogs.py`）。

## 1. 消息流

```
Windows 消息循环 → window_proc → _handle_special_message（WM_PAINT / WM_TIMER / WM_DESTROY）
  → _convert_message_to_event → IRootHost.dispatch_event → Window.handle_event
  （捕获 Window→目标 → 目标 → 冒泡 目标→Window）
帧节拍线程（FrameClock）→ IRootHost.post_frame_callback → event_loop.post_event
  → Window 帧交付（_deliver_frame → on_animation_timer）
```

- **优先级**：用户输入 > 事件队列帧交付 > `WM_PAINT` > `WM_TIMER`（无 DWM 时兼作帧回退）。
- `WM_PAINT` 必须立即处理并 `EndPaint`；`WM_DESTROY` 必须清理资源、释放窗口并发送 `WindowEvent.CLOSED`。
- 窗口层**不写业务逻辑**：输入法、拖拽选择等复杂交互放组件层。

## 2. 三阶段分发的两条路径（易错点）

- **捕获 / 冒泡沿 `logical_parent`**（声明关系）：被浮层宿主 adopt 的子树仍经过声明者。
- **ENTER / LEAVE 沿 `parent`**（宿主层），且**不冒泡**：合成事件以 `bubble=False` 派发，只执行捕获 → 目标。
- 因此**祖先的 `capture=True` 监听会收到子组件的 LEAVE**。容器做 hover 判定**必须用目标阶段**（`capture=False`），否则鼠标移进子组件就被误判为移出。
- ENTER / LEAVE 的派发规则是标准 DOM 语义：鼠标从 A 移到 B 时，对旧路径**公共祖先之外**的组件（叶子优先）派发 LEAVE，对新路径公共祖先之外的组件（根优先）派发 ENTER；父容器在子组件间移动不产生抖动。
- 鼠标移出窗口（目标为 root / None）→ 沿旧路径逐层派发 LEAVE。

> 实现见 [event_dispatcher.py](event_dispatcher.py) 的 `handle_pointer_motion` / `ancestor_path`。

## 3. 事件对象

- `event.target` **固定**为最初目标；`event.current_target` 是当前处理组件。测试直接调 handler 时**必须**设 `evt.current_target = comp`。
- 鼠标坐标 `event.mouse.x/y` 是**窗口客户区逻辑像素**；handler 内用 `event.local_x/local_y`。
- **禁止**修改 `event.mouse` / `mouse_data`；**禁止**手写 `event.mouse.x - self.x`；**禁止**调 `get_absolute_position()` 换算。
- 任何阶段 `stop_propagation()` 停止后续所有传播；`prevent_default()` 只标记默认行为。
- 同组件同事件可注册多个监听器：`on()` 追加不覆盖，`off(type, callback)` 移除单个，`off(type, capture=False)` 移除对应阶段。

## 4. 点击合成

- `CLICK` 仅在 **按下与释放命中同一目标**时合成；双击按目标隔离。
- 逻辑鼠标捕获 `request_mouse_capture()` 必须与平台 `SetCapture` 同步，否则拖拽出界会丢事件。
- 点击合成逻辑集中在 `click_synthesizer.py`，**禁止**在组件里各自实现"按下计数"。

## 5. 焦点

- **平台层不感知焦点**：键盘事件交给 `Window`，由 `FocusManager` 决定接收者。
- 焦点结论只从 `FocusManager` 读，**禁止**组件缓存"当前焦点"全局。
- 浮层焦点走 `OverlayHost.sync_focus_trap()` / `set_focus_scope()`，见 [overlay/AGENTS.md](../overlay/AGENTS.md)。

## 6. 帧交付与挂起

- 帧节拍单通道：`FrameClock` 优先，`SetTimer` + `WM_TIMER` 只作兜底（15.6ms 量化，**不得**作为新平台默认）。
- `_frame_scheduled` / `_frame_timer_active` 保证当前帧未完成不重复调度。
- 窗口不可见 → `_suspend_frame_loop()`；恢复 → `_resume_frame_loop()`。**禁止**在不可见时继续空转。

## 7. 多窗口与 App 归属（对应根 §24）

- **循环上提**：`App` 独占唯一 `EventLoop` 与线程级 `IMessageLoop`；`Window` **不得**创建 / 启动 / 停止进程循环；`Window.close()` 只注销与清理自身。
- **单 UI 线程**：所有窗口同线程创建 / 布局 / 绘制 / 收发事件；跨线程统一 `event_loop.post_event`。
- **单活动 App**：一个进程 / 线程只允许一个未 shutdown 的 `App`（第二个抛 `RuntimeError`）。
- **归属**：`Component.get_root_window()` 只走 mount 缓存 + 父链；**禁止**读 active / current window 全局；已挂载组件跨窗口 `add_child` / `insert_child` 抛 `ValueError`。
- **注册表与退出**：`App.create_window()` 默认 `open()`；默认最后窗口关闭退出，托盘 / 后台用 `App(quit_on_last_window_closed=False)` + `app.quit()`。
- **兼容 API**：`get_current_window()` / `set_current_window()` 已于 0.10 删除。

## 8. 平台边界（对应根 §7）

- 平台功能只经 `ISystem` / `IWindow` / `IMessageLoop` / `IRenderer` / `IGraphicsContext`；`window_handle` 是**不透明 token**，渲染器之外不得解释。
- **UI 层不得新增 `Window.hwnd` 读取**（两个受限逃逸口由 `Window` 持有）。
- 新增后端必须实现四个接口 + `get_backend_capabilities()` 并接入 `tests/platform/conformance/`。

## 9. 测试约定

- headless 多窗口：`HeadlessRunner` + `App.attach_window()` + `pump_once()` / `pump_frame()` 步进。
- 真实后端测试需 `--windows-gui` 或 `TINY_GUI_REAL_WINDOW_TESTS=1`。
- 事件分发改动必须补 ENTER / LEAVE 无抖动、capture 不下发 LEAVE 的用例。

> 完整消息表见 [docs/GUIDE_event_priority.md](../../../../docs/GUIDE_event_priority.md) · 生命周期见 [docs/GUIDE_lifecycle.md](../../../../docs/GUIDE_lifecycle.md)。
