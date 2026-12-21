# Tiny GUI 开发要求

> 契约分三层：**根契约**（本文，全仓通用底线与路由）→ **目录级契约**（`src/**/AGENTS.md`，按路径自动注入，承接该目录的实施细则）→ **docs 教程**（示例、验收与背景）。
> 规则冲突时，该目录适用的**更具体契约优先**；与代码不一致时**以代码为准**，把差异记入 PR / issue，不因实现偏差自行修改契约。完整细则只在负责它的契约里展开，本文只保留通用底线、索引与必要摘要。

## 开工前

### 三条门禁

**每次改动后必跑，全绿才算完成。三条门禁一律使用「完整权限」（非沙箱 / 非受限令牌）；测试入口会硬拒绝受限会话，不能以受限运行、跳过或绕过代替基线：**

```bash
.venv/Scripts/python.exe -m ruff check src tests examples   # 1. lint
.venv/Scripts/python.exe -m mypy src                        # 2. 类型
.venv/Scripts/python.exe -m pytest                          # 3. 测试（headless 默认）
```

与 [.github/workflows/ci.yml](.github/workflows/ci.yml) 同源；`uv run <tool>` 等价，若 `uv` 报 `Could not acquire lock` 就用上面的形式。基线 ruff 0 / mypy 0（仅 D2D / DComp 渲染器 override）/ pytest 全绿；真实后端需 `--windows-gui` 或 `TINY_GUI_REAL_WINDOW_TESTS=1`。运行工具默认若是文件沙箱，先切换「完全权限」再跑（DSH 为 `danger-full-access`，见 [MANUAL_VERIFICATION_WINDOWS §5](docs/MANUAL_VERIFICATION_WINDOWS.md)）；普通本机终端 / CI runner 的非受限令牌无需管理员提权。

回归 bug **必须带用例**。新增 / 删除演示必须同步 `tests/example_smoke/demo_manifest.py`，窗口型演示提供 `create_demo_window()`，会拉真实对话框的登记 `CLICK_EXCLUDED_DEMOS`（见 [CHECKLIST §5](docs/CHECKLIST_component.md)）。

> 受限令牌下 pytest 在配置阶段直接报错退出，这是环境门禁，不是代码失败：切「完全权限」重跑同一命令，不改测试或断言、不手工跳过。`[WinError 5]` 的历史判据与旧残留清理见 [MANUAL_VERIFICATION_WINDOWS §5](docs/MANUAL_VERIFICATION_WINDOWS.md)。

### 停手条款

契约未覆盖的设计取舍、跨模块重构、删除公开 API —— **先问**，不要自行扩大改动范围。

### 收尾自检三问

交付前逐条自答，任一为「否」就不算完成：① 对应目录的 AGENTS.md 是否已读并遵守？② 三条门禁是否真的全绿？③ 12 条红线是否逐条过了——尤其是布局出口、`paint_bounds`、`capture=False`、硬编码令牌？

### 任务路由

| 我要… | 先读（通用底线见编号节，细则见目录契约） | 配套 |
|:---|:---|:---|
| 写 / 改组件 | §5 §6 §10–§12 §17–§19 + 红线 | [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) · [CHECKLIST](docs/CHECKLIST_component.md) |
| 视觉设计 / 评审 | §6 §17 | [ui/AGENTS.md](src/tiny_gui/ui/AGENTS.md) · [GUIDE_design](docs/GUIDE_design.md) |
| 布局 / 尺寸 | §5 §19 | [layouts/AGENTS.md](src/tiny_gui/ui/layouts/AGENTS.md) · [GUIDE_layout](docs/GUIDE_layout.md) |
| 效果器 / 包装组件 | §8.3 §18 | [effects/AGENTS.md](src/tiny_gui/ui/effects/AGENTS.md) |
| 主题 / 颜色 / 令牌 | §6 §17 | [theme/AGENTS.md](src/tiny_gui/theme/AGENTS.md) |
| 事件 / 命中 / 光标 | §9 §18 | [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) · [GUIDE_event](docs/GUIDE_event.md) |
| 浮层 / 弹窗 / 服务 | §13 | [overlay/AGENTS.md](src/tiny_gui/ui/overlay/AGENTS.md) |
| 动画 / 定时 / 响应式 | §8 §4 | [core/AGENTS.md](src/tiny_gui/core/AGENTS.md) · [GUIDE_animation](docs/GUIDE_animation.md) |
| 表单类组件 | §10 §11 §17 | [form/AGENTS.md](src/tiny_gui/ui/form/AGENTS.md) |
| 平台 / 渲染后端 | §7 | [platform/AGENTS.md](src/tiny_gui/platform/AGENTS.md) · [GUIDE_rendering](docs/GUIDE_rendering.md) · [ADR 0003](docs/adr/0003-renderer-interface.md) |
| 多窗口 / App | §24 | [window/AGENTS.md](src/tiny_gui/ui/window/AGENTS.md) · [GUIDE_lifecycle](docs/GUIDE_lifecycle.md) |
| 发布版本 X.Y.Z | 收到「发布版本 X.Y.Z」后读并执行 [docs/RELEASE.md](docs/RELEASE.md) | [release.yml](.github/workflows/release.yml) |

### 组件红线 12 条（违反即返工）

1. 布局只走 `layout(constraints)`，出口 `constraints.constrain()`；子组件必须 `layout()` → `set_bounds_internal(x, y, w, h)`（§5 / §19）。
2. 渲染用局部 (0,0) 坐标；绘制范围超出布局矩形必须重写 `paint_bounds()`（§18）。
3. 视觉矩形与命中矩形分离（`_icon_rect()` / `_hit_rect()`）；命中前先做区域守卫，负局部坐标不得 `int()` 截断（§18）。
4. 颜色 / 字号 / 间距 / 圆角只读主题 token 或 `ui/_metrics.py`，禁止硬编码（§6 / §17）。
5. 枚举参数 `Union[Enum, str]` + `convert_enum`；内部只比枚举，不预留未实现成员（§15）。
6. 样式 / 尺寸参数默认 `None`，经 `effective_xxx` 统一出口，具体值优先（§17）。
7. 所有构造参数都有 property；机械样板用 `reactive_attr`（§11 / §12）。
8. 便捷事件回调接收原生 `Event`；容器悬停 / 移出**必须** `capture=False`，**禁止** `capture=True`（会收到子组件 LEAVE，误判整体移出）（§9.2 / §22）。
9. 沿 `logical_parent` 冒泡的面板事件先判 `event.target is not self`（§9.4）。
10. 动画用核心设施；直接 `Animatable` 每帧 `request_repaint()`；浮层显隐只用绘制期属性（§8.4 / §8.5 / §8.7）。
11. 包装 / 效果组件布局透明代理：父约束原样下传，自身尺寸取子组件 `layout()` 返回值（§8.3）。
12. `disabled` 只禁交互，不覆盖语义色（§6 / §10）。

## 架构契约

> 编号是跨文档锚点。每节只留跨目录底线与负责契约入口；完整规则只在对应目录契约展开，未下沉的短约定由本文负责。

### 1. 分层架构与职责分离

三层严格分离，**严禁反向依赖与跨层业务逻辑**：平台只翻译 `OS API → Event → Window`，窗口层负责生命周期、帧循环、焦点与浮层宿主，组件层自治布局与渲染；布局 / 绘制 / 命中跟 `parent`，事件 / context / 生命周期跟 `logical_parent`。

> 细则：[window](src/tiny_gui/ui/window/AGENTS.md) · [overlay](src/tiny_gui/ui/overlay/AGENTS.md) · [core](src/tiny_gui/core/AGENTS.md)。

### 2. 逻辑像素与 DPI 缩放

全面使用**逻辑像素**（浮点）；渲染层才按窗口 DPI 转物理像素。**严禁**用物理像素做组件布局计算。

### 3. 组件自治与生命周期

组件 `render` 自包含；资源随 `before_mount` / `on_mount` / `on_unmount` 管理。`unmount()` 只清订阅、保留绑定 getter，再次 `mount()` 可重建；生命周期 effect 是销毁语义，需在 `on_mount` 重建。

> 生命周期教程：[GUIDE_lifecycle](docs/GUIDE_lifecycle.md)。

### 4. 响应式数据驱动

状态用 `Signal` / `Memo`；绑定、失效与订阅统一由框架处理，**组件不解析 callable、不导入 `is_reactive`、不自行订阅**，`create_effect()` 仅用于生命周期副作用（控制流除外）。

> 完整约束：[core/AGENTS.md](src/tiny_gui/core/AGENTS.md) §2–3。

### 5. Flutter 风格单次约束驱动布局

唯一入口 `layout(constraints)`：约束向下、尺寸向上、父定位置，每子每帧只 `layout()` 一次，出口 `constraints.constrain(w, h)`；禁止在 `render()` 算尺寸或绕过父约束。

> 完整规则（STRETCH、固定尺寸交集、虚拟滚动等）：[layouts](src/tiny_gui/ui/layouts/AGENTS.md) · [ui](src/tiny_gui/ui/AGENTS.md) §1。

### 6. 主题与令牌契约

令牌四层 `SeedTokens` → Map → Alias → Component：组件只读 Alias / Component，**Map 可覆盖不可读**。颜色、尺寸、间距只读令牌或 `ui/_metrics.py`，主题值在 `render` / `layout` 动态读取，**禁止缓存快照**。

> 细则与架构：[theme](src/tiny_gui/theme/AGENTS.md) · [ADR 0006](docs/adr/0006-theme-token-layers.md)。

### 7. 平台无关性目标

平台能力只经统一接口访问；`window_handle` 是**不透明 token**，UI 不得新增 `Window.hwnd` 读取；新后端须通过 conformance，渲染目标去 hwnd 化按 [ADR 0003](docs/adr/0003-renderer-interface.md) 暂缓。

> 职责边界、导入方向与 headless：[platform](src/tiny_gui/platform/AGENTS.md)。

### 8. 帧调度与动画系统

**核心能力优先，禁止自造轮子**：动画、定时、焦点、线程与绑定只用既有设施；禁止手工插值、自建帧循环 / UI 定时器或 easing。细则：[core](src/tiny_gui/core/AGENTS.md) §4–7 · [ui](src/tiny_gui/ui/AGENTS.md) §8 · [overlay](src/tiny_gui/ui/overlay/AGENTS.md) §7。

#### 8.1 帧调度

空闲停帧、节拍单通道；首选 `FrameClock`，`WM_TIMER` 仅兜底。见 core §5、window §6。

#### 8.2 定时任务与动画的边界

定时点走 `timer_manager`，禁止借动画帧做定时或让 `is_animation_active()` 恒真。见 core §5–6。

#### 8.3 隐式动画：AnimatedProps

隐式动画统一用 `AnimatedProps`：仅 `update()` 启动，目标为配置型属性；布局透明代理，失效归子组件。见 ui §8、effects §6。

#### 8.4 核心能力优先（禁止自造轮子）

动效开关、时长、曲线走 `ui/motion.py`（浮层用 `overlay/_motion.py`），禁止自建或快照时长。见 ui §8、core §4。

#### 8.5 直接 Animatable 的逐帧失效义务

直接实现 `Animatable` 必须逐帧对变化区域 `request_repaint()`；例外与收尾见 core §4。

#### 8.6 时间单位约定

UI 公开时间参数用**秒**（`float`，无后缀）；`TimerManager` / 平台接口用**毫秒**（`int`，`_ms`），边界显式 `int(seconds * 1000)`；`duration=0` 不自动关闭。见 core §6。

#### 8.7 浮层动画：绘制期属性优先

浮层显隐 / 让位 / 淡入淡出只用绘制期属性，动画帧禁止 `request_layout()`；布局动画只能落在条目级布局根。见 overlay §7。

### 9. 事件处理

#### 9.1 消息到事件

`WM_PAINT` 即时处理并 `EndPaint`；`WM_DESTROY` 清理资源、释放窗口并发送关闭事件。细则见 window §1。

#### 9.2 三阶段事件流

按目标 + 冒泡 / 捕获传播，可 `stop_propagation()`；拦截子交互用 hit-testing，不靠 `capture=True`。见 window §2–4、ui §5。

#### 9.3 坐标系与事件对象

handler 用 `event.local_x` / `event.local_y`；禁止手写窗口坐标减法、`get_absolute_position()` 换算或改事件数据。见 window §3。

#### 9.4 树的双重身份（宿主父 vs 逻辑父）

双父链分工见 §1；`logical_children` 只是只读投影，不驱动 layout / mount / unmount；面板事件守卫见红线 9。见 overlay §6。

### 10. 参数三层分类原则

按**框架是否读取该属性**分层：框架读 → 基类；多组件共享 → 通用规范；组件独有 → 私有。构造顺序与命名见 ui §4。

### 11. 属性赋值规范

属性优先 `reactive_attr`，构造器直接赋值；手写 setter 只留给缓存、重建、校验、联动或派生默认，依赖字段须在首次 setter 前初始化。见 ui §4。

### 12. Property 定义规范

所有 `__init__` 参数都有 property；手写 setter 必须有相等守卫、失效通知与缓存清理，`render` / `layout` 只读 `effective_xxx`。见 ui §4。

### 13. 浮层宿主（OverlayHost）与浮层组件

`Window` 唯一直接子组件是 `OverlayHost`；浮层 z 序只认条目插入序，层名只是语义预设。`hide()` 只切可见性，`release()` / `close()` 出层保留实例，`dispose()` 是终态；旧管理 API 已删，服务是 per-window。

> 生命周期、焦点与服务：[overlay](src/tiny_gui/ui/overlay/AGENTS.md) §1–3、§8–9。

### 14. 数据节点类的 children 默认值规范

`MenuItem`、`TreeNode` 等数据节点的 `children` 默认值用 `None`，不用 `[]`。

### 15. `convert_enum` 字符串转换规则

`convert_enum` 匹配前统一规范化（小写、去 `_` / `-`），组件内不得另写；枚举签名与扩展见 [ui](src/tiny_gui/ui/AGENTS.md) §6。

### 16. 颜色转换工具方法

颜色转换统一用 `Color.from_hex()` / `Color.to_rgb()`，禁止重复 `_hex_to_rgb` 或对 `Color` token 往返。见 ui §6。

### 17. effective_xxx 属性优先级规范

同时支持档位与具体值时**具体值优先**：具体值 → 组件覆盖 → 档位 / schema 默认 → 主题 Alias 默认；`render` / `layout` 只读 `effective_xxx`。详见 ui §4/§7、theme §4–6。

### 18. 坐标计算与渲染分离原则

坐标在 layout 阶段算完，组件在局部 (0,0) 渲染；只覆写 `render()`，平移、裁剪与 `paint()` 归框架。超出布局矩形绘制必须重写 `paint_bounds()`；滚动偏移烤进子组件 offset，视觉与命中同源。见 ui §2–3、layouts §5–6、effects §2–4。

### 19. 子组件布局完整性原则

`layout()` 必须用 `set_bounds_internal(x, y, w, h)` 写入完整边界；标准流程为子约束 → `child.layout()` → 设置边界 → 返回自身尺寸。仅视口外虚拟条目可只更主轴 offset。见 ui §1、layouts §3–4。

### 20. 模块依赖与导入源原则

依赖方向 `core < theme < platform < ui`，**严禁反向依赖**。纯值类型从 `core` 导入；平台接口从 `platform.rendering` 导入，禁止从该模块导入 `Rect`。详情见 core §1、platform §4。

### 21. store 使用规范

store 不是 getter：响应式展示用 `create_memo` / `create_selector`；`unwrap` 不订阅不通知且不得传回属性；读写主线程独占，更新优先就地。见 core §8。

### 22. `on` 双语义与事件注册

`on(deps, fn, *, defer=False)` 包装响应式依赖，`Component.on(...)` 注册事件，注释须说明指代。便捷回调接收原生 `Event`，业务载荷是**值**，未识别的 `on_*` 必须报错。细则见 core §2、ui §5。

### 23. Context 注入与 create_selector 规范

`use_context` 仅 setup 时调用并一次捕获，作用域外返回 `default`；新增控制流 / 动态挂载须走 `_run_builder` / `_mount_child`。列表选中态用 `create_selector`，无 owner 要 `dispose()`。详见 core §8。

### 24. 多窗口与 App 运行时

`App` 独占唯一 `EventLoop` 与线程级 `IMessageLoop`；所有窗口同 UI 线程，跨线程统一 `event_loop.post_event`，一个进程 / 线程只允许一个未 shutdown 的 `App`。归属只走 mount 缓存 + 父链，其余见 window §7–9。

## 附录

### 日志使用规范

所有日志统一用 `tiny_gui.core.logger` 的 `logger` 实例；禁止 `print`、`logging.getLogger(__name__)`、`basicConfig` 或模块级 `logging.*`。级别与异常记录约定见 core §10。

### 文档索引

- 入口与使用：[README.md](README.md)；组件检查 / 交付 / 事故：[CHECKLIST_component.md](docs/CHECKLIST_component.md)。
- 视觉与实现：[GUIDE_design.md](docs/GUIDE_design.md)、[GUIDE_implementation_patterns.md](docs/GUIDE_implementation_patterns.md)；主题、布局、渲染、动画、事件、浮层、生命周期等专题教程在 [docs/](docs/)。
- 决策与迁移：[adr/](docs/adr/)、`docs/MIGRATION_*.md`、`docs/CHEATSHEET_*.md`。

### 目录级契约（按路径自动注入）

`src/**/AGENTS.md` 按路径自动注入，只对所在目录及子目录生效；入口见「任务路由」。更具体的适用规则优先，未覆盖的通用底线回退到本文；与代码不一致仍以代码为准并记录差异。
