# 性能基线（Benchmarks）

本目录是 LyncUI 的**性能基线工具**，用于让"是否需要把某段逻辑下沉到 C"成为
**由数据触发的决策**，而不是主观判断。

> 本目录不参与 pytest 收集（`pyproject.toml` 的 `norecursedirs` 已排除），
> 基准测试是 wall-clock 敏感的，不适合混入 CI 全量回归。

## 三层结构

| 层 | 脚本 | 回答的问题 | 环境 |
|:---|:---|:---|:---|
| Tier 1 | `bench_headless.py` | Python 计算成本有多高？（布局 + 绘制调用记录） | 纯 Python，CI 可跑，确定性 |
| Tier 2 | `bench_e2e.py` | 完整管线（含 Direct2D / ctypes）帧时间多少？ | 真实窗口，手动跑 |
| 对比 | `compare.py` | 相对基线是否回归？ | 读取两份 JSON |

## 快速开始

```bash
# Tier 1：全部场景（约 1-2 分钟），结果写入 benchmarks/results/
uv run python -m benchmarks.bench_headless

# 只跑指定场景、指定帧数
uv run python -m benchmarks.bench_headless --scenarios S1_flat_1000,S5_list_10k_virtual --frames 100

# 建立/刷新基线（benchmarks/baseline.json）
uv run python -m benchmarks.bench_headless --save-baseline

# 列出场景
uv run python -m benchmarks.bench_headless --list

# Tier 2：真实窗口（会打开窗口；duration 秒后自动关闭）
uv run python -m benchmarks.bench_e2e --scenario all --duration 10
uv run python -m benchmarks.bench_e2e --scenario e2e_list_10k_scroll --duration 5
uv run python -m benchmarks.bench_e2e --save-baseline    # benchmarks/baseline_e2e.json

# 对比（默认按 tier 自动选择 baseline*.json；回归 >20% 时退出码 1）
uv run python -m benchmarks.compare --current benchmarks/results/headless_XXXX.json
uv run python -m benchmarks.compare --current benchmarks/results/e2e_XXXX.json --threshold 0.15
```

> **注意**：Tier 2 每个场景启动独立子进程，隔离进程级图形资源与消息循环；
> 单场景则在当前进程内直接运行。多窗口能力（0.10+）不改变该基准隔离策略。

## 场景一览（Tier 1）

| 场景 | 验证目标 |
|:---|:---|
| `S1_flat_100/500/1000` | 平坦宽树：线性组件成本（稳态为纯重绘） |
| `S2_deep_20` | 深嵌套：递归深度成本 O(depth) |
| `S3_layout_churn_500` | 每帧一次全树重布局（layout pass = 1/帧） |
| `S4_repaint_only_500` | 纯重绘路径（无布局） |
| `S5_list_1k_plain` | 非虚拟列表滚动：全量布局对照 |
| `S5_list_10k_virtual` | 虚拟列表滚动：**0 次全树布局**，仅视口内项 |
| `S6_grid_10k_virtual` | 虚拟网格滚动 |
| `S7_virtual_table_100k` | 虚拟表格 10 万行（`row_builder` 懒加载） |
| `S8_anim_10/100` | 并发动画帧循环 + 属性写入 |
| `S9_event_deep` | 深树鼠标事件（三阶段分发 + 命中测试） |
| `S10_text_cold_500` | 文本测量冷启动（首帧布局，预热 0） |

Tier 2 场景：`e2e_flat_1000`、`e2e_list_10k_scroll`、`e2e_anim_100`、`e2e_mixed`、
`e2e_overlay_anim`（浮层隔离：动画浮层不触发 base 重绘，用于对比 DComp 分层渲染与
D2D 单层渲染，`LYNCUI_RENDERER=dcomp|d2d` 切换）。

## 指标定义

每个场景输出以下字段（JSON 见 `baseline.json` 结构）：

| 字段 | 含义 |
|:---|:---|
| `wall_frame_time_ms` | 基准脚本外部 wall-clock 帧时间（avg/p50/p95/p99/max） |
| `perf_render.*` | `PerfStats` 框架内部帧耗时（`avg_frame_time` / `p95_frame_time` / `fps` / 各 stage） |
| `perf_layout.*` | 布局耗时（仅统计实际发生布局的帧；`p95_layout_time`） |
| `draw_calls_per_frame` | 每帧图形上下文调用数（`HeadlessGraphicsContext.calls` 长度，**含 save/translate/restore 等状态调用**）——ctypes 开销的代理指标 |
| `layout_passes_per_frame` | 每帧全树布局次数（`Window.layout` 调用计数；虚拟滚动应为 0） |
| `component_bounds_sets_per_frame` | 每帧参与布局定位的组件数（`Component.set_bounds_internal` 计数） |
| `full_layout_bounds` | 单帧强制全量布局的组件数（树规模/可见规模的可比指标） |
| `peak_alloc_mb` | tracemalloc 峰值内存（插桩 pass，不含预热） |

> 计时与插桩分离：布局计数包装器会引入每组件一次 Python 调用开销，
> 因此计数在**独立的插桩 pass** 中完成，不污染计时数据。

## 何时评估"下沉 C"

**三个条件同时满足**才启动"可选加速器 DLL"评估（纯 C ABI + ctypes 加载，
不引入 CPython 扩展依赖）：

1. Tier 2 `P95` 帧时间 > 16.6ms（60Hz）或 > 8.3ms（120Hz）；
2. 且 Tier 1 显示 Python 的 `layout + render_components` 占帧时间 > 50%；
3. 且 `draw_calls_per_frame × 单次 ctypes 开销估算` > 5ms。

否则**继续纯 Python 优化**（ctypes 批量化、布局缓存、脏区域重绘）。
当前基线证据（`baseline.json`）：虚拟列表滚动 0 次全树布局、虚拟表格单帧
布局 2 个组件——架构层（虚拟化 / 帧调度收敛 / 测量缓存 / 视口剔除）已经消除了
大部分"需要 C 才能解决"的热点。

## 基线结论（2026-09-20 优化后，Windows / CPython 3.8.10 32-bit）

Tier 1（无头，Python 侧计算成本）：

| 场景 | wall P95 | 布局/帧 | 每帧布局组件数 | 结论 |
|:---|:---|:---|:---|:---|
| S1_flat_100 / 500 / 1000 | 0.82 / 1.74 / **2.99ms** | 0.00 | 0（重绘帧） | 视口剔除后与树规模基本解耦 |
| S3_layout_churn_500 | 4.60ms | 1.00 | 501 | 每帧全树重布局成本 |
| S4_repaint_only_500 | 6.21ms | 0.00 | 0 | 包装器（Opacity/Container）仍逐层递归，纯重绘路径 |
| S5_list_1k_plain | 6.56ms | 1.00 | 1002 | 全量布局对照 |
| S5_list_10k_virtual | 4.78ms | **0.00** | 33 | 虚拟化生效：滚动不重布局 |
| S6_grid_10k_virtual | 4.23ms | 0.00 | 58 | 虚拟网格 |
| S7_virtual_table_100k | 1.10ms | 0.00 | 2 | 行直接渲染，无子组件开销 |
| S8_anim_100 | 2.27ms | 0.00 | 0 | 100 个并发动画 |
| S10_text_cold_500 | 1.46ms | 冷启动 1 帧 | — | 首帧文本测量（缓存修复后） |

Tier 2（真实 Direct2D）：

| 场景 | avg 帧时间 | P95 | 主要耗时阶段 |
|:---|:---|:---|:---|
| e2e_flat_1000 | **7.53ms** | 11.56ms | render_components（仅可见部分绘制） |
| e2e_list_10k_scroll | 8.22ms | 8.69ms | render_components 5.4ms |
| e2e_anim_100 | 6.24ms | 6.61ms | render_components 2.2ms |
| e2e_mixed | 17.19ms | 31.16ms | render_components + layout（见下） |

### 已完成的优化（2026-09-20）

1. **视口剔除**：`paint_bounds()` 契约 + 叶子剔除（`e2e_flat_1000` 85.3ms → 7.5ms，
   绘制调用 4004 → 252/帧）。细节与规则见 AGENTS §18「视口剔除与 paint_bounds 契约」。
2. **字体回退分段缓存 LRU 抖动修复**：容量 512 → 8192（超过容量时每帧 100% 未命中）。
3. **D2D 变换镜像**：`save/translate/restore` 每组件 COM 调用 5 次 → ≤2 次。
4. **Text 主题派生值按主题实例缓存**：`effective_color` / `_SIZE_CONFIG` 零重复构建。

### 剩余观察（继续纯 Python 优化的候选）

- `e2e_mixed` 的 P95（31ms）主要来自偶发的 `end_paint` 尖峰（`EndDraw`/Present，
  最大 30ms），属 GPU/合成器路径而非 Python 计算；如需稳定 60fps 可评估帧率上限
  与 Present 策略（对齐 §8 帧调度）。
- 包装器组件（Opacity/Container 等有子组件的节点）不参与剔除，纯重绘路径仍有
  逐层 `save/translate/restore` 成本（S4 6.21ms/500 组件）——潜在优化方向是
  "子树绘制边界"缓存。
- 条件 3（`draw_calls × ctypes 开销`）的精确化：可在 Tier 2 增加 COM 调用计数/耗时，
  把估算变为实测。


## 基线维护

- `baseline.json`（Tier 1）与 `baseline_e2e.json`（Tier 2）入库；`results/` 目录已 gitignore。
- 基线包含 `env` 指纹（CPU / Python 版本 / 平台），跨机器数值不可比，仅作趋势参考。
- 刷新基线的时机：确认性能改善后（先看 `compare` 输出再 `--save-baseline`）。
- CI 建议：Tier 1 可作**趋势报警**（不阻断合并），Tier 2 手动执行、结果贴 issue/CHANGELOG。

## 新增场景

在 `scenarios.py` 中继承 `Scenario`：

```python
class MyScenario(Scenario):
    def __init__(self):
        super().__init__()
        self.name = "S11_my_case"
        self.description = "……"

    def build(self):        # 构建组件树
        return Column(children=[...])

    def mutate(self, frame):  # 每帧在 pump_frame 之前调用（frame 全局递增，勿假设从 0 开始）
        ...

    def verify(self):       # 可选自检，返回说明字符串
        return "..."
```

然后注册到 `_registry()`。冷启动等无法在插桩 pass 复现的场景设置 `track_counts = False`。
