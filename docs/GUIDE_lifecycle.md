# 组件生命周期管理

tiny_gui 提供了轻量级的组件生命周期管理，帮助你更好地管理组件资源和副作用。

## 📋 生命周期钩子

### `before_mount()`

组件挂载前调用（只调用一次）。

**适用场景：**
- 数据预加载/初始化
- 参数验证
- 资源预分配
- 设置初始状态
- 异步数据获取

**示例：**
```python
class DataComponent(Component):
    def before_mount(self):
        """组件挂载前预加载数据"""
        # 同步数据初始化
        self.data = load_initial_data()
        
        # 或者启动异步加载
        import threading
        def fetch_data():
            self.data = api.fetch_data()
            self._trigger_repaint()
        
        thread = threading.Thread(target=fetch_data, daemon=True)
        thread.start()
```

### `on_mount()`

组件挂载时调用（只调用一次）。

**适用场景：**
- 启动定时器/动画
- 建立外部连接（WebSocket、API等）
- 注册全局事件监听
- 初始化副作用

**示例：**
```python
class TimerComponent(Text):
    def on_mount(self):
        """组件挂载时启动定时器"""
        window = self.get_root_window()
        if window is None:
            return

        def on_tick():
            self.counter += 1
            self.text = f"Timer: {self.counter}"
            self._trigger_repaint()

        self._timer_id = window.timer_manager.set_timer(on_tick, 1000)
```

### `on_unmount()`

组件卸载前调用（在cleanup中自动调用）。

**适用场景：**
- 停止定时器/动画
- 断开外部连接
- 取消全局事件监听
- 清理副作用

**示例：**
```python
class TimerComponent(Text):
    def on_unmount(self):
        """组件卸载时停止定时器"""
        if self._timer_id:
            window = self.get_root_window()
            if window is not None:
                window.timer_manager.kill_timer(self._timer_id)
            self._timer_id = None
```

## 🔧 自动清理机制

`Component.cleanup()` 方法会自动执行以下操作：

1. **调用 `on_unmount()`** - 触发生命周期钩子
2. **取消响应式订阅** - 清理所有 create_effect 订阅
3. **停止动画/定时器** - 如果组件有`stop_animation()`方法

**使用示例：**
```python
# 窗口关闭时自动清理
window = Window(...)
window.run()  # 关闭窗口时会自动调用 cleanup()
```

## 💡 最佳实践

### 1. 定时器管理

```python
class AnimatedComponent(Component):
    def on_mount(self):
        self.start_animation()
    
    def on_unmount(self):
        self.stop_animation()
```

### 2. 外部资源管理

```python
class WebSocketComponent(Component):
    def on_mount(self):
        self.ws = websocket.connect("ws://...")
        self.ws.on_message = self.handle_message
    
    def on_unmount(self):
        if hasattr(self, 'ws'):
            self.ws.close()
```

### 3. 全局事件监听

```python
class KeyboardListener(Component):
    def on_mount(self):
        # 注册全局键盘监听
        pass
    
    def on_unmount(self):
        # 取消全局键盘监听
        pass
```

## 📊 生命周期流程

```
组件创建
   ↓
添加到组件树
   ↓
mount() 被调用
   ↓
before_mount() 执行 ← 数据预加载、验证、初始化
   ↓
标记为已挂载 (_is_mounted = True)
   ↓
on_mount() 执行 ← 启动定时器、建立连接等副作用
   ↓
递归挂载子组件
   ↓
组件运行中...
   ↓
从组件树移除 / 窗口关闭
   ↓
cleanup() 被调用
   ↓
unmount() 被调用
   ↓
递归卸载子组件
   ↓
on_unmount() 执行 ← 清理副作用
   ↓
响应式订阅取消
   ↓
动画/定时器停止
   ↓
组件销毁
```

## 🪟 窗口与 App 生命周期（0.10+）

多窗口由 `App` 统一管理：App 持有唯一 `EventLoop` 与平台消息循环，窗口只是注册项。

| 阶段 | 入口 | 行为 |
|:---|:---|:---|
| 创建 | `app.create_window(...)` | 构造窗口；默认立即 `open()` |
| 打开 | `Window.open()` | 以 `WindowSpec` 创建平台窗口、attach/mount、`on_ready`、首帧完成后显示、登记到 App |
| 运行 | `App.run()` | 启动唯一消息循环；阻塞直到 `quit()` 或退出策略触发 |
| 关闭 | `Window.close()` | 只注销/清理自身；不停止进程循环；关闭后不可重开 |
| 退出 | `App.quit()` | 关闭所有窗口、停止循环、`shutdown_system()` 一次 |

- 默认最后窗口关闭即退出；托盘/后台应用用 `App(quit_on_last_window_closed=False)`。
- 单窗口兼容：`Window.run()` 内部创建隐式 App，行为与 0.9 一致。
- 组件生命周期不因多窗口改变；`Window.close()` 会卸载窗口组件树并 dispose 窗口服务。
- headless 测试用 `HeadlessRunner` + `App.attach_window()`，不要直接 `App.run()`。

### 多窗口所有权与生命周期细则

1. **循环上提**：`App` 独占唯一 `EventLoop` 与线程级 `IMessageLoop`；`Window` 不得创建 / 启动 / 停止进程循环，`Window.close()` 只注销与清理自身。
2. **单 UI 线程**：所有窗口在同一线程创建、布局、绘制、收发事件；跨线程统一 `event_loop.post_event`。
3. **窗口注册表**：`App.create_window()` 默认立即 `open()`；`Window.open()` 建平台窗口 + mount + `on_ready` + show + 登记；`Window.run()` 是单窗口兼容入口（隐式 App，不弃用）。
4. **退出策略**：默认最后窗口关闭退出；托盘 / 后台应用 `App(quit_on_last_window_closed=False)` + 显式 `app.quit()`；`shutdown_system()` 由 App 退出路径调用一次。运行中 `App.close_all()` 与逐个关闭窗口语义一致。
5. **单活动 App**：一个进程 / 线程只允许一个未 shutdown 的 `App`，构造第二个抛 `RuntimeError`；shutdown 后 `create_window` / `attach_window` / `bind_tray` / `show_tray` / `hide_tray` 均拒绝调用。
6. **组件归属**：`Component.get_root_window()` 只走 mount 缓存 + `parent` / `logical_parent` 链；未挂载返回 `None`。禁止读取 active / current window 全局。
7. **active window**：`get_active_window()` 只服务应用级命令（托盘恢复、未声明归属的命令式浮层），不得用于组件归属；窗口关闭后 active 按 MRU 选择下一个存活窗口。
8. **兼容 API**：0.10 已删除 `get_current_window()` / `set_current_window()`，迁移见 [MIGRATION_0.10.md](MIGRATION_0.10.md)。
9. **跨窗口 reparent**：已挂载组件跨窗口 `add_child` / `insert_child` 抛 `ValueError`，需卸载后重建。
10. **资源所有权**：renderer 默认归 Window（注入归调用方）；close 顺序 `cleanup(hwnd)` → 平台窗口销毁 → 自有 renderer `shutdown()`；D2D 工厂引用计数、DComp 设备链 / system 由 App 退出统一释放。
11. **托盘**：应用级单图标（`App.bind_tray()`）；`Window.bind_tray()` 复用同一图标；多窗口菜单默认按插入序恢复窗口；`bind_tray(show=False)` 后用 `show_tray()` / `hide_tray()` 控制图标，激活最小化窗口先 `restore()`。
12. **窗口位置**：`App.create_window(x=..., y=...)` 指定初始位置；未指定按级联策略（30px 步长）。
13. **创建期规格与首帧后显示**：`Window.open()` 将标题 / 尺寸 / 位置 / 图标 / `title_bar` / `frame` / `corner_radius` 打包为不可变 `WindowSpec` 一次传给平台窗口，平台在创建窗口时应用装饰样式（不再先创建再逐个 setter）；支持首帧延迟显示的后端在隐藏状态完成首帧绘制后再 `ShowWindow`，避免空白窗口闪现。
14. **App 前后台归属**：`APP_FOREGROUND` / `APP_BACKGROUND` 以 App 为单一事实来源去重（`app.is_foreground`）。状态发生真实变化时，`App(on_app_foreground=..., on_app_background=...)` 回调触发一次，并向所有已登记窗口的兼容回调 `on_app_foreground` / `on_app_background` 各广播一次；重复的窗口级平台事件不再重复触发。

**测试约定**：headless 多窗口用 `App(message_loop=HeadlessMessageLoop())` + `App.create_window(open=False)` + `HeadlessRunner` + `App.attach_window()`；用 `pump_once()` / `pump_frame()` 步进，不对 headless 调 `App.run()`。

## ⚠️ 注意事项

1. **`on_mount()` 只会被调用一次** - 即使组件重新渲染也不会再次调用
2. **`on_unmount()` 由 `cleanup()` 自动调用** - 不需要手动调用
3. **生命周期是递归的** - 父组件的生命周期会触发子组件的生命周期
4. **避免在生命周期中修改组件树** - 可能导致不可预期的行为

## 🎯 与Vue生命周期的对比

| Vue | tiny_gui | 说明 |
|-----|----------|------|
| `beforeMount` | `before_mount()` | 挂载前（数据预加载） |
| `mounted` | `on_mount()` | 挂载后（启动副作用） |
| `beforeUnmount` | `on_unmount()` | 卸载前（清理副作用） |
| `unmounted` | (包含在cleanup中) | 组件已卸载 |

tiny_gui采用简化的设计，提供三个核心生命周期钩子，覆盖90%的使用场景。

## 📖 完整示例

查看 `examples/core/demo_lifecycle.py` 了解完整的使用示例。

```bash
python examples/core/demo_lifecycle.py
```
