# ADR 0003：渲染接口去 hwnd 化

- 状态：已采纳（2026-10-25）
- 任务：TODO T3.1（仅 ADR；实现暂缓）
- 影响面：`platform/rendering.py`、`platform/window.py`、`platform/headless/*`、`platform/windows/*`、`ui/core.py`、`ui/window.py`、`agents.md` §7
- 相关：ADR 0002（浮层职责收敛）、TODO T3.2–T3.5、T5.3

## 背景

`IWindow` 已经是"每窗口对象"：实例在构造时绑定平台窗口，方法签名不再接收
`window_handle`（`platform/window.py` 的类 docstring 明确记录了这一演进）。
但渲染侧仍保持旧形态：

- `IRenderer` 的每个方法（`begin_paint` / `end_paint` / `mark_layer_dirty` /
  `begin_layered_frame` / `invalidate` / `cleanup` / `get_client_rect` /
  `set_window_scale_factor` / `create_measure_context` / `release_measure_context`
  / 分层协议全部方法）都要求传入 `window_handle`；
- `IRootHost.on_paint_requested(hwnd)` 也接收句柄；
- UI 层直接读取 `Window.hwnd` 并把它透传给渲染器。

现状盘点（2026-10-25，`grep -i hwnd`）：

| 位置 | 用途 | 性质 |
|:---|:---|:---|
| `ui/window.py`（约 45 处） | 把 `self.hwnd` 透传给 `IRenderer`；绘制/分层/清理/scale factor | UI 层持有平台句柄 |
| `ui/core.py`（7 处） | `measure_context()` 创建/释放测量上下文；`request_layout/repaint` 以 `window.hwnd` 非空作为"已绑定平台"门闩 | UI 组件绕过 Window 直接拿句柄 |
| `platform/windows/d2d_renderer.py`（30 处） | 作为 `HWND` 创建/绑定 D2D RenderTarget，`GetClientRect` 等 | Windows 实现细节 |
| `platform/windows/dcomp_renderer.py`（30 处） | 同上 + DComp 视觉树/交换链 | Windows 实现细节 |
| `platform/windows/window.py` / `window_manager.py` | Win32 窗口句柄 | Windows 实现细节 |
| `platform/windows/system.py` | 窗口相关系统调用 | Windows 实现细节 |
| `platform/headless/renderer.py` / `headless/window.py` / `headless/runner.py` | 合成整数句柄，渲染器完全忽略 | 证明句柄在契约层已是不透明 token |

关键观察：

1. **接口层的 `window_handle` 已经是不透明 token**：`IRenderer` 不做任何平台类型
   声明，headless 传整数、Windows 传 `HWND` 均可工作。真正的问题不是"参数名"，
   而是 **UI 层可以直接读取并向渲染器透传句柄**。
2. **单窗口架构**：`Window` 是唯一的 UI 根，`IRenderer` 的句柄参数在同一进程内
   恒等于 `Window.hwnd`。为它引入一层间接寻址在当前形态下没有消除任何真实复杂度。
   （注：ADR 0007 起支持多窗口；每个 Window 仍持有自己的 renderer 实例，句柄仍是
   每个渲染器的不透明 token，本 ADR 关于去 hwnd 化的结论不变。）
3. **分层协议**：`mark_layer_dirty` / `begin_layered_frame` 等同样以句柄寻址，
   token（`BASE_LAYER` / 浮层组件对象）本身已是不透明句柄；分层状态完全在渲染器
   内部。去 hwnd 化必须同时覆盖这套协议，否则会留下两套寻址方式。
4. **跨平台目标从未落地为第二个生产后端**：`headless` 是测试桩，Windows 是唯一
   真实后端。没有第二实现时，抽象的正确形状无法被验证。

## 决策一：不引入 `RenderTargetHandle` / `WindowRenderContext` 抽象（本轮）

**决定：不做完整去 hwnd 化重构。** 保留 `IRenderer` 现有的 `window_handle`
参数，但将其**契约化**为不透明渲染目标 token，并收紧 UI 层的直接访问。

理由：

- 参数在接口层已是 `Any` 语义的不透明 token，改名/包装不改变任何调用方行为；
- 真正的痛点（UI 直接消费句柄）可以用**纪律 + 单一出口**解决，成本远低于引入
  新抽象层；引入 `WindowRenderContext` 会把约 20 个 `IRenderer` 方法全部复制一遍
  或引入双向委托，在只有一个后端时是纯成本；
- 抽象应由第二个真实后端驱动（"rule of two"）。现在设计 `RenderTargetHandle`
  只能凭猜测，未来跨平台时大概率要重写；
- T3.2–T3.4 的平台健壮性工作（工厂所有权、设备丢失、线程亲和）都发生在
  `window_handle` 这一层，先抽象会放大这些任务的风险面。

**边界与纪律（本轮生效）：**

1. `window_handle` 在 `IRenderer` / `IRootHost` 签名中**只允许作为不透明 token
   透传**：平台层不得假设其类型（Windows 实现可 `cast` 为 `HWND`，headless
   继续使用合成整数）。接口层禁止出现 `HWND` / `ctypes` 类型。
2. UI 层**不得新增**对 `Window.hwnd` 的读取。现有读取点（`ui/core.py` 的测量
   上下文、`ui/window.py` 的渲染器透传）视为**平台逃逸口**，由 `Window` 统一
   持有并注释来源；新组件不得出现 `window.hwnd` / `getattr(window, "hwnd")`。
3. `ui/core.py` 的 `measure_context()` 是唯一允许组件层间接触发渲染器调用的
   入口；后续如需扩展测量/渲染能力，加在 `Window` 上而不是暴露 `hwnd`。
4. `window.hwnd` 非空作为"平台已绑定"的判据保持现状（headless 也满足），
   不新增 `is_platform_bound()` 之类的平行状态。

## 决策二：headless 的"无窗口句柄"表达维持现状

`HeadlessWindow.handle` 返回类级自增整数（`platform/headless/window.py`），
`HeadlessRenderer` 对所有方法忽略该参数。这恰好是目标语义的现有证明：

- **"无窗口句柄"= 一个不透明 token，渲染器不解释它**；
- headless 渲染目标由 `HeadlessRenderer` 自身的 `width/height/dpi_scale`
  定义，而不是由句柄定义；
- 若未来引入 `RenderTargetHandle`，headless 只需把该整数包装成 token，无需
  新增"无句柄"分支。

因此本轮无需为 headless 增加任何表达方式。

## 决策三：分层渲染协议随接口一起暂不抽象

分层协议的所有方法（`mark_layer_dirty` / `mark_all_layers_dirty` /
`begin_layered_frame` / `should_paint_layer` / `begin_paint_layer` /
`end_paint_layer` / `end_layered_frame`）继续保留 `window_handle` 参数，
与基础渲染方法保持一致：

- 同一渲染器内混用"有句柄"和"无句柄"两套寻址会制造第二种状态来源；
- 分层状态（表面、脏区、交换链）本来就完全由渲染器内部管理，UI 层只传 token；
- 去 hwnd 化的触发条件同时覆盖两套协议（见下节阶段 2）。

## 触发条件与分阶段迁移路径（若未来启动）

**触发条件（满足任一）：**

1. 新增第二个真实图形后端（macOS / Linux / 软件光栅化），需要同一 `IRenderer`
   接口在无 `HWND` 环境工作；
2. 需要多窗口渲染器共享（同一 `IRenderer` 实例服务多个窗口），句柄参数的
   "每调用一次寻址"语义成为瓶颈；
3. UI 层对 `hwnd` 的读取点超过当前规模（10 处）且出现第三种用途。

**阶段 0（本轮已落地）**：契约化 + 纪律 + ADR；不动接口。

**阶段 1（后端驱动，低风险）**：

1. 在 `platform/rendering.py` 引入 `RenderTargetHandle`（`NewType` 或空类），
   把 `IRenderer` 所有 `window_handle: Any` 改为 `target: RenderTargetHandle`；
2. Windows 实现在入口 `cast` 为 `HWND`，headless 用合成整数包装；
3. `Window.attach_platform` 生成并持有 token，`Window.hwnd` 降级为平台层内部属性；
4. `IRootHost.on_paint_requested(hwnd)` 改为无参或接收 token；
5. 更新 `tests/platform/conformance/` 的接口矩阵。

**阶段 2（可选，消除 UI 逃逸口）**：为 `IRenderer` 增加 `bind_target(token)`
返回每窗口门面（`WindowRenderContext`），`Window` 只与门面交互；`ui/core.py`
的 `measure_context()` 改调 `Window.create_measure_context()`。此阶段在出现
第二个真实后端后再评估，避免凭猜测设计 API。

**阶段 3（可选）**：`IWindow.handle` 从公开接口降级为平台内部属性；
`IRootHost` 与 `IRenderer` 的 token 生命周期由 `Window.attach/detach_platform`
统一管理。

## 兼容策略

- **公开 API 不变**：`IRenderer` / `IRootHost` 的方法签名、`Window.hwnd`、
  `IWindow.handle` 全部保持现状；headless 与 Windows 后端零改动。
- **新增代码约束**：新平台后端必须把 `window_handle` 当作不透明 token；
  新 UI 组件不得读取 `hwnd`（见决策一边界与纪律）。
- **未来改名**：阶段 1 的 `window_handle → target` 属于 0.x 阶段可接受的
  参数改名，届时在 CHANGELOG 提供迁移说明（自定义渲染器实现者需要同步签名）。

## 对 `agents.md` 的调整

§7 原文"虽然目前主要实现为 Windows 平台，但架构设计需为跨平台预留空间"
容易读成"渲染接口也必须现在就跨平台"。本轮改为明确分层：

- 平台抽象边界（`ISystem` / `IWindow` / `IRenderer` / `IGraphicsContext`）
  继续作为跨平台预留；
- 渲染目标句柄**明确为不透明 token**，去 hwnd 化实现**暂缓**，由本 ADR
  记录触发条件与迁移路径；
- UI 层直接访问 `hwnd` 是受限逃逸口，禁止扩大。

## 后果

**正面：**

- 不引入第二套渲染寻址 API，T3.2–T3.4 可以在稳定的句柄契约上推进；
- "UI 不得直接读句柄"成为可审查的纪律，新增代码有据可依；
- 跨平台表述从模糊的"预留空间"收敛为"接口已抽象、实现按触发条件推进"。

**代价：**

- UI 层仍保留 10 处 `hwnd` 读取，跨平台时需要阶段 2 才完全消除；
- `IRenderer` 的 `window_handle` 名实不符（实为不透明 token），靠文档与
  代码注释弥补；
- 若第二个后端突然出现，阶段 1 的机械改名会触及所有渲染器实现（一次性的
  可控成本）。

## 参考

- `docs/adr/0001-reactive-ownership.md`、`docs/adr/0002-overlay-consolidation.md`（ADR 格式）
- `src/lyncui/platform/rendering.py`（`IRenderer` 接口）
- `src/lyncui/platform/window.py`（`IWindow` 已完成的每窗口收敛）
- `src/lyncui/platform/headless/renderer.py`（句柄不透明性的既有证明）
- TODO T3.1
