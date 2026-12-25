# 事件循环与帧调度指南

> 最后校验：2026-10-25（lyncui 0.7.0）

## 概述

lyncui 采用双层优先级机制确保用户交互的响应性：

1. **Windows 消息层**：利用 Windows 消息循环天然的消息优先级，确保用户输入先于动画帧处理
2. **任务队列层**：`event_loop` 的优先级队列，用于应用内部任务的调度

## 第一层：Windows 消息优先级（帧调度）

### 消息处理优先级

Windows 消息循环天然保证了消息的处理顺序：

| 优先级 | 消息类型 | 说明 |
|--------|---------|------|
| **最高** | `WM_KEYDOWN`, `WM_CHAR`, `WM_MOUSEMOVE`, `WM_LBUTTONDOWN` 等 | 用户输入，始终先于其他消息处理 |
| **中** | `WM_PAINT` (0x000F) | 渲染，在用户输入处理完后处理 |
| **最低** | `WM_TIMER` (0x0113) | 动画帧，只有在所有用户事件处理完后才触发 |

这确保了 **"先处理输入，再渲染"** 的 Flutter 风格行为。

### Flutter VSync 驱动模型

动画帧调度采用 Flutter 的 `scheduleFrame` 模式：

```
┌──────────────────────────────────────────────────────────────┐
│              Flutter scheduleFrame 流程                       │
│                                                              │
│  AnimationController.forward()                               │
│       ↓                                                      │
│  Ticker.start() → scheduleFrame()                            │
│       ↓                                                      │
│  if (_hasScheduledFrame) return  ← 防止重复调度               │
│  _hasScheduledFrame = true                                   │
│  PlatformDispatcher.scheduleFrame() → 请求VSync              │
│       ↓                                                      │
│  ⏳ 等待 VSync 信号（由显示器刷新率决定）                     │
│     60Hz → 16.67ms | 120Hz → 8.33ms | 144Hz → 6.94ms       │
│       ↓                                                      │
│  handleBeginFrame()                                          │
│    _hasScheduledFrame = false  ← 重置标志                    │
│    1. transientCallbacks (动画 Ticker._tick)                 │
│    2. persistentCallbacks (Build → Layout → Paint)           │
│    3. 如果动画仍活跃 → scheduleFrame() 请求下一帧             │
└──────────────────────────────────────────────────────────────┘
```

### lyncui 的实现

| Flutter 概念 | lyncui 实现 | 作用 |
|---|---|---|
| `SchedulerBinding.scheduleFrame()` | `IWindow.schedule_repaint()`（Windows 实现：`WindowsWindow.schedule_repaint()`） | 请求下一帧 |
| `_hasScheduledFrame` | `Window._frame_scheduled` | 防止重复调度 |
| VSync 信号 | `SetTimer` + `WM_TIMER` | 模拟 VSync 时序 |
| `handleBeginFrame()` | `WM_TIMER` → `InvalidateRect` → `WM_PAINT` | 帧回调 |
| 显示器刷新率 | `GetDeviceCaps(VREFRESH)` | 动态帧间隔 |
| 取消 scheduleFrame | `stop_animation_timer()` | 停止定时器 |

### 帧调度流程

```
AnimationController.forward()
       ↓
AnimationManager.register(animatable)
       ↓
AnimationManager._ensure_running() → Window.request_repaint()
       ↓
┌─────────────────────────────────────────────────────┐
│ Window._on_paint()                                  │
│                                                     │
│  1. AnimationManager._process_frame(delta)          │
│     → 遍历所有活跃 Animatable.on_animation_frame()  │
│     → 更新动画进度                                   │
│                                                     │
│  2. Layout → Paint (组件渲染)                        │
│                                                     │
│  3. if has_active_animations:                       │
│       if not _frame_scheduled:                      │
│         _frame_scheduled = True                     │
│         platform_window.schedule_repaint() ← 请求下一帧│
│     else:                                           │
│       _frame_scheduled = False                      │
│       platform_window.stop_animation_timer() ← 停止定时器│
└─────────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────────┐
│ IWindow.schedule_repaint()（WindowsWindow）          │
│                                                     │
│  refresh_rate = GetDeviceCaps(VREFRESH)  ← 显示器   │
│  frame_interval = 1000 / refresh_rate    ← 动态帧率 │
│  SetTimer(hwnd, TIMER_ID, frame_interval) ← 模拟VSync│
│                                                     │
│  60Hz → 16ms | 120Hz → 8ms | 144Hz → 7ms           │
└─────────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────────┐
│ WM_TIMER 到达（模拟 VSync 信号）                     │
│                                                     │
│  KillTimer(hwnd, TIMER_ID)  ← One-shot：立即停止    │
│  _frame_scheduled = False    ← 重置调度标志          │
│  InvalidateRect(hwnd)        ← 触发 WM_PAINT        │
└─────────────────────────────────────────────────────┘
```

### 关键设计原则

1. **VSync 驱动**：不立即重绘，而是等待下一个"VSync"（`WM_TIMER`），帧率由显示器刷新率决定
2. **先处理输入，再渲染**：`WM_TIMER` 是 Windows 最低优先级消息，用户输入事件总是先于动画帧处理
3. **One-shot 定时器**：`WM_TIMER` 触发后立即 `KillTimer`，在 `_on_paint` 中按需重新 `SetTimer`，避免定时器堆积
4. **`_frame_scheduled` 防重复**：当前帧未完成时不会重复调度，类似 Flutter 的 `_hasScheduledFrame`
5. **动态帧间隔**：通过 `GetDeviceCaps(VREFRESH)` 查询显示器实际刷新率，自动适配不同显示器

---

## 第二层：任务队列优先级

### 优先级级别

系统定义了5个优先级级别（从高到低）：

| 优先级 | 值 | 说明 | 使用场景 |
|--------|-----|------|----------|
| `IMMEDIATE` | 0 | 立即执行，最高优先级 | 紧急错误处理、关键系统事件 |
| `HIGH` | 1 | 高优先级 | 用户交互事件（触摸、点击、滚动等） |
| `NORMAL` | 2 | 普通优先级（默认） | 一般UI更新、动画帧 |
| `LOW` | 3 | 低优先级 | 后台任务、数据预加载 |
| `IDLE` | 4 | 空闲优先级，最低 | 日志记录、非关键清理任务 |

**数值越小，优先级越高。**

### 基本用法

#### 1. 提交带优先级的任务

```python
from lyncui.core import event_loop, TaskPriority

# 高优先级任务 - 用户点击
event_loop.post_event(
    lambda: handle_user_click(),
    priority=TaskPriority.HIGH
)

# 普通优先级任务（默认）
event_loop.post_event(
    lambda: update_ui()
)

# 低优先级任务 - 后台加载
event_loop.post_event(
    lambda: preload_data(),
    priority=TaskPriority.LOW
)
```

#### 2. 定时器中使用优先级

```python
from lyncui.core import TaskPriority

# 在窗口/组件上下文中通过 window.timer_manager 访问定时器管理器
def setup_timers(window):
    # 高优先级定时器
    window.timer_manager.set_timer(
        callback=lambda: update_animation(),
        interval_ms=16,  # ~60fps
        priority=TaskPriority.HIGH
    )

    # 低优先级重复定时器
    window.timer_manager.set_interval(
        callback=lambda: check_for_updates(),
        interval_ms=5000,
        priority=TaskPriority.LOW
    )
```

### 执行规则

#### 1. 优先级排序

高优先级任务总是先于低优先级任务执行：

```python
# 提交顺序：LOW -> NORMAL -> HIGH
event_loop.post_event(lambda: print("LOW"), TaskPriority.LOW)
event_loop.post_event(lambda: print("NORMAL"), TaskPriority.NORMAL)
event_loop.post_event(lambda: print("HIGH"), TaskPriority.HIGH)

# 执行顺序：HIGH -> NORMAL -> LOW
event_loop.process_events()
# 输出:
# HIGH
# NORMAL
# LOW
```

#### 2. 同优先级 FIFO

相同优先级的任务按照先进先出（FIFO）顺序执行：

```python
# 提交三个相同优先级的任务
event_loop.post_event(lambda: print(1), TaskPriority.NORMAL)
event_loop.post_event(lambda: print(2), TaskPriority.NORMAL)
event_loop.post_event(lambda: print(3), TaskPriority.NORMAL)

# 执行顺序保持提交顺序
event_loop.process_events()
# 输出:
# 1
# 2
# 3
```

#### 3. 混合优先级和FIFO

```python
event_loop.post_event(lambda: print("N1"), TaskPriority.NORMAL)
event_loop.post_event(lambda: print("H1"), TaskPriority.HIGH)
event_loop.post_event(lambda: print("N2"), TaskPriority.NORMAL)
event_loop.post_event(lambda: print("H2"), TaskPriority.HIGH)
event_loop.post_event(lambda: print("I1"), TaskPriority.IMMEDIATE)

event_loop.process_events()
# 输出:
# I1        (IMMEDIATE 最先)
# H1, H2    (HIGH 按FIFO)
# N1, N2    (NORMAL 按FIFO)
```

### 实际应用场景

#### 场景1：优化用户交互响应

```python
class Button(Component):
    def on_click(self, event):
        # 用户点击事件使用高优先级，确保快速响应
        event_loop.post_event(
            lambda: self.handle_click(),
            priority=TaskPriority.HIGH
        )
```

#### 场景2：后台数据预加载

```python
class DataList(Component):
    def on_mount(self):
        # 初始数据加载使用普通优先级
        event_loop.post_event(
            lambda: self.load_initial_data(),
            priority=TaskPriority.NORMAL
        )
        
        # 更多数据预加载使用低优先级，不影响当前交互
        event_loop.post_event(
            lambda: self.preload_more_data(),
            priority=TaskPriority.LOW
        )
```

#### 场景3：日志和监控

```python
class AppMonitor(Component):
    def log_performance(self):
        # 性能日志使用空闲优先级，不影响主流程
        event_loop.post_event(
            lambda: self.collect_metrics(),
            priority=TaskPriority.IDLE
        )
```

### 统计和调试

可以使用 `get_stats()` 方法查看队列中各优先级的任务分布：

```python
stats = event_loop.get_stats()
print(f"队列大小: {stats['queue_size']}")
print(f"优先级分布: {stats['priority_distribution']}")
# 输出示例:
# 队列大小: 10
# 优先级分布: {'HIGH': 3, 'NORMAL': 5, 'LOW': 2}
```

### 性能考虑

1. **避免滥用高优先级**：只有真正紧急的任务才应使用 `IMMEDIATE` 或 `HIGH` 优先级
2. **合理使用低优先级**：后台任务、预加载等应使用 `LOW` 或 `IDLE` 优先级
3. **默认优先级足够**：大多数UI更新使用默认的 `NORMAL` 优先级即可
4. **监控队列长度**：定期检查 `get_stats()` 确保队列不会无限增长

---

## 两层优先级的协作

```
┌──────────────────────────────────────────────────────────────┐
│              WindowsMessageLoop.pump()（第一层）               │
│                                                              │
│  用户输入 (WM_KEYDOWN, WM_MOUSEMOVE, ...)                    │
│       ↓ 先处理                                               │
│  动画帧 (WM_TIMER → WM_PAINT)                                │
│       ↓ 后处理                                               │
│                                                              │
│  ┌────────────────────────────────────────────────────┐      │
│  │          event_loop 任务队列（第二层）               │      │
│  │                                                    │      │
│  │  IMMEDIATE → HIGH → NORMAL → LOW → IDLE            │      │
│  │                                                    │      │
│  │  用于应用内部任务的优先级调度                         │      │
│  └────────────────────────────────────────────────────┘      │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

- **第一层（Windows 消息）**：决定"什么时候处理"，保证用户输入优先于动画帧
- **第二层（任务队列）**：决定"应用内部任务的处理顺序"，用于后台任务、预加载等

## 与 Flutter 的完整对比

| 特性 | Flutter | lyncui |
|------|---------|----------|
| 帧调度 | `SchedulerBinding.scheduleFrame()` | `schedule_repaint()` + `SetTimer` |
| VSync 信号 | 操作系统提供 | `WM_TIMER` 模拟 |
| 帧率适配 | 自动跟随显示器刷新率 | `GetDeviceCaps(VREFRESH)` 动态计算 |
| 防重复调度 | `_hasScheduledFrame` | `_frame_scheduled` |
| 动画驱动 | `Ticker` | `Animatable` |
| 最高优先级 | immediate | IMMEDIATE (0) |
| 用户交互 | touch | HIGH (1) |
| 动画/渲染 | animation | NORMAL (2) |
| 后台任务 | - | LOW (3) |
| 空闲任务 | idle | IDLE (4) |
| 任务队列实现 | HeapPriorityQueue | heapq (最小堆) |
| FIFO保证 | ✓ | ✓ |

## 最佳实践

1. **用户交互优先**：所有用户输入相关的事件都应使用 `HIGH` 优先级
2. **动画使用帧调度**：动画应通过 `AnimationManager` 驱动，而非手动创建定时器
3. **后台任务降级**：非关键任务使用 `LOW` 或 `IDLE` 优先级
4. **紧急情况慎用**：`IMMEDIATE` 仅用于真正的紧急情况
5. **保持一致性**：在项目中建立统一的优先级使用规范

## 示例代码

完整示例请参考：
- `examples/feedback/demo_loading.py` - 动画帧调度演示（Spin 加载动画）
- `examples/core/demo_event_priority.py` - 优先级功能演示
- `tests/core/test_event_loop_priority.py` - 优先级测试用例
- `tests/core/test_timer_priority.py` - 定时器优先级测试

## 特殊消息与事件类型（补充）

| 优先级 | 消息 | 说明 |
|:---|:---|:---|
| 最高 | `WM_KEYDOWN` / `WM_CHAR` / `WM_MOUSEMOVE` 等 | 用户输入，先于合成消息 |
| 高 | 事件队列中的帧交付（`event_loop.post_event`） | VSync 帧节拍，与输入同队列 FIFO |
| 中 | `WM_PAINT` | 渲染 |
| 最低 | `WM_TIMER` | 无 DWM 时的回退帧 / 通用定时器 |

- `WM_PAINT` (0x000F)：直接调用 `Window._on_paint()`，必须立即处理并 `EndPaint`。
- `WM_TIMER` (0x0113)：通用定时器；无 DWM 时兼作帧回退（仅在存在在途帧请求时回调）。
- `WM_DESTROY` (0x0002)：**必须**清理资源、释放窗口资源并发送 `WindowEvent.CLOSED`。
- 事件类型：`MouseEvent`（移动 / 点击 / 滚轮）、`KeyEvent`（按下 / 释放）、
  `WindowEvent`（大小变化 / 关闭）、`PaintEvent`（需要重绘）。
