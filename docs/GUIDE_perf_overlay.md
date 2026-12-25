# 实时性能浮层（PerformanceOverlay）

> 适用版本：0.19.0+。给开发者一个**窗口级**的实时性能 HUD：FPS 波动图、帧间隔、
> 绘制耗时与卡顿计数。它不是通用监控面板，也不替代 `enable_perf_stats()` 的
> 分阶段日志报表。

## 1. 快速开始

```python
from lyncui.ui import Window, Text

window = Window(title="Demo", width=900, height=600, child=Text("hello"))

# 显示（首次调用才创建组件；tooltip 层，无 barrier，不阻断内容交互）
window.perf_overlay.show()

# 显隐 / 翻转
window.perf_overlay.hide()
window.perf_overlay.toggle()

# 覆盖目标帧率（默认读取窗口所在显示器刷新率，失败回退 60）
window.perf_overlay.show(target_fps=120)

# 四角停靠（浮层显示后；窗口 resize 时自动跟随）
window.perf_overlay.view.corner = "bottomLeft"

window.run()
```

`window.perf_overlay` 是 **per-window 服务**（不是全局单例）：多窗口各自独立，
窗口销毁时自动清理。组件也可直接声明，但需要显式指定层与放置：

```python
from lyncui.ui import PerformanceOverlay

overlay = PerformanceOverlay(corner="topRight", on_close=lambda: print("closed"))
window.show_overlay(
    overlay,
    layer="tooltip",
    placement=overlay.overlay_placement,
)
```

## 2. 显示内容

```text
┌──────────────────────────────┐
│ PERF                    60 Hz × │
│ 59.8 FPS                    /60 │
│ ▂▃▄▅▆▇▆▅▄▃▂▃▄▅▆▇▆▅▄▃▂▃▄▅▆▇     │
│ FRAME 16.7 ms      CPU 1.2 ms │
│ LAYOUT 0.3 ms     DRAW 0.8 ms │
│ EVENT 0.1 ms       EVT/s 12   │
│ ANIM 1             LAYERS 2   │
│ P95   17.1 ms      JANK 0     │
│ DROP  0            QUEUE 0    │
└──────────────────────────────┘
```

| 指标 | 计算口径 |
|:---|:---|
| `FPS` | 最近 1 秒内实际提交的帧数 / 时间跨度；上限为目标帧率的 1.05 倍 |
| `FRAME` | 最近 1 秒平均帧间隔（`1000 / FPS`） |
| `CPU` | 最近 1 秒「整帧耗时」P50（TRANSIENT + 布局 + 绘制） |
| `LAYOUT` | 最近 1 秒布局耗时 P50（只统计实际发生布局的帧，重绘帧的 0 不稀释） |
| `DRAW` | 最近 1 秒绘制耗时 P50（begin/clear + 组件绘制 + end，不含布局） |
| `EVENT` | 最近 1 秒事件处理耗时 P50 |
| `EVT/s` | 最近 1 秒事件频率（事件队列中的每一次 `handle_event`） |
| `ANIM` | 当前活跃动画数（`AnimationManager`，不含暂停项） |
| `LAYERS` | 当前视觉层数（内容层 `BASE_LAYER` + 活动浮层；隐藏条目不计数） |
| `P95` | 整帧耗时 P95，用于观察尖峰 |
| `JANK` | 最近 1 秒内帧间隔 > 目标间隔 × 1.5 的帧数 |
| `DROP` | 最近 1 秒估算丢帧数（`round(帧间隔 / 目标间隔) - 1` 累加） |
| `QUEUE` | 事件循环待处理任务数（`event_loop.get_stats()["queue_size"]`） |

- FPS 颜色：≥ 目标 90% 用 `success`，≥ 60% 用 `warning`，其余 `error`；
  无样本时显示 `--`（灰色）。
- FPS 波动图：50 个采样点 × 100ms = 最近 **5 秒**；柱高按 `fps / target_fps`
  归一化，顶部细线是目标线，中线是 50% 参考线。启动阶段的空桶留白（不画 0 FPS
  假尖峰）；浮层可见期间若超过 0.3 秒没有新帧（UI 线程冻结），该采样点画成
  **0 FPS 红色下探** 并计入 `JANK` / 丢帧。
- 关闭按钮有独立视觉矩形与放大命中矩形（AGENTS §18）；点击后 `hide()` 并回调
  `on_close`。

## 3. 数据来源：Window.frame_metrics

每个 `Window` 在构造时创建一个 `FrameMetrics`（固定容量 600 帧，60 FPS 约 10 秒）；
只有按需开关开启时，才在每帧 `on_paint` 末尾记录一次：

```python
window.enable_frame_metrics(True)       # 手动开启（不显示浮层也可采样）
window.frame_metrics.sample_count       # 当前缓冲帧数
window.frame_metrics.target_fps         # 目标帧率（Hz）
window.frame_metrics.record_event(1.2)  # 观测开启时由 Window 逐事件调用（毫秒）
snapshot = window.frame_metrics.snapshot()
# FrameSnapshot(fps=59.9, frame_time_ms=16.7, p50_ms=1.2,
#               layout_p50_ms=0.3, render_p50_ms=0.8,
#               event_rate=12.0, event_p50_ms=0.1, ...)
window.frame_metrics.reset()
```

- **按需开启，默认关闭**：显示性能浮层、`window.enable_frame_metrics(True)` 或
  `enable_perf_stats(True)` 任一存在时才记录帧间隔与整帧耗时；全部关闭时窗口
  每帧**零额外采样**（没有额外 `perf_counter` 与队列写入）。
- **开启后的开销**：约 3µs/帧（60 FPS 约 0.02% CPU）、内存上限约 70KB/窗口；
  空闲无帧时为零。浮层显示时会重置采样窗口（`restart_sampling`），从当前帧重新积累。
- **分阶段计时按需开启**：`LAYOUT` / `DRAW` / `EVENT` 需要额外 `perf_counter`，
  只在浮层可见（`Window._perf_probe_count > 0`）或 `enable_perf_stats=True` 时采集；
  两者都未开启时该路径零额外计时。`record_frame(layout_ms=..., render_ms=...)`
  的缺省值为 0，因此 `FrameSnapshot` 中对应分位数为 0。
- **空闲归零**：超过 `0.3s` 没有新帧即视为空闲，FPS 归 0、不把「用户 3 秒没操作」
  记成 0.3 FPS，也不计入卡顿。浮层可见时传入 `idle_as_stall=True`：持续出帧的
  观察者遇到长间隔说明 UI 线程冻结，此时返回一次 0 FPS 的卡顿样本而非空闲留白。
- **与 `PerfStats` 的分工**：`enable_perf_stats()` 是显式开启的分阶段诊断（布局 /
  事件 / 动画 / 组件级计时 + 日志报表）；`FrameMetrics` 是按需开启的轻量帧节奏采样。
  两者互不依赖，可同时开启。
- **目标帧率**：`show()` 时读取 `window.get_refresh_rate()`；也可用 `target_fps=`
  显式覆盖。显式值会持久保存在服务上，窗口移动到其他刷新率显示器后调用
  `window.perf_overlay.set_target_fps(None)` 恢复自动跟随。

## 4. 连续帧与开销

浮层实现 `Animatable`，可见时每帧 `request_repaint()`：

- 只有连续帧才能测出「窗口真实能达到的 FPS」；如果只按 10Hz 刷新浮层，
  测到的就会是 10 FPS。
- 分层渲染（DComp）下，浮层是独立视觉组，连续帧只重绘浮层自身；单层后端
  （D2D）会整窗重绘，这是实时观测的固有成本。
- 隐藏时 `is_animation_paused()` 为 True：注册关系保留、帧循环空闲，再次 `show()`
  后从当前时刻续跑，无需重新注册。
- **观测开销只在显示期间产生**：每帧约 8 次 `perf_counter`（布局 / 绘制分阶段）、
  每次事件 2 次（事件耗时）、每 100ms 读取一次动画数 / 视觉层数 / 事件队列长度；
  隐藏时全部关闭（引用计数归零）。
- **不绑定全局快捷键**：显隐只走服务 API，避免吞掉应用自己的 F1–F12。

## 5. 生命周期与 API

| API | 说明 |
|:---|:---|
| `window.perf_overlay.show(target_fps=None)` | 懒创建 + 显示 + 重置采样 + 置顶；返回组件 |
| `window.perf_overlay.hide()` | 隐藏（保留实例与层） |
| `window.perf_overlay.toggle(target_fps=None)` | 翻转 |
| `window.perf_overlay.is_visible` | 当前是否可见 |
| `window.perf_overlay.view` | 组件实例（未 show 过时为 `None`） |
| `window.perf_overlay.target_fps` | 目标帧率覆盖（`None` = 自动） |
| `window.perf_overlay.set_target_fps(fps)` | 运行期设置目标帧率（`None` 恢复自动） |
| `window.enable_frame_metrics(True/False)` | 手动开启/关闭轻量帧采样（不显示浮层时使用） |
| `PerformanceOverlay` | `corner` / `target_fps` / `on_close` / `snapshot` |
| `PerfOverlayCorner` | `topLeft` / `topRight` / `bottomLeft` / `bottomRight` |

`corner` / `target_fps` / `on_close` 均可在运行期赋值；`corner` 变化会同步更新
宿主条目的 placement 并触发一次浮层重排（窗口 resize 时位置自动跟随）。

## 6. 已知边界

- **只统计本窗口**：不采集进程 CPU / GPU / 内存；需要这些指标请在应用层接入。
- **FPS 是提交帧率**：窗口空闲时没有帧（显示 0/`--`），不是显示器刷新率。
- **观察者效应**：浮层自身绘制耗时会计入 `CPU`；对极低配置机器，连续帧本身会带来
  可感知开销，仅在排查时打开。
- **目标线不自动跟随刷新率变化**：窗口移动到不同 Hz 的显示器后需重新 `show()`
  或显式设置 `target_fps`。
