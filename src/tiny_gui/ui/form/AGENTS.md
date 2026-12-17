# 数据录入契约（src/tiny_gui/ui/form）

> 上级契约：[根 AGENTS.md](../../../../AGENTS.md) §10 §11 §17（通用底线与路由）· [ui/AGENTS.md](../AGENTS.md)。本文件承接数据录入细则；本目录内以本文为准，与代码不一致时以代码为准并记录差异。
> 适用：`form/`（Input / InputNumber / Select / Cascader / TreeSelect / Slider / Switch / Radio / Checkbox / DatePicker / RangePicker / TimePicker / Upload / Rate / Form 等）。

## 1. 取值与回调

- **值绑定统一 `value`**；布尔勾选统一 `checked`；展示文本 `text`。**不要**为单个组件发明 `current` / `selected` / `checked_value` 之类的同义名。
- **便捷回调收原生 `Event`**；业务回调（`on_change`）载荷是**值**，不回传 `event.target.value`。
- 回调**运行期可更新**：赋值 / 替换 / 置 `None` 都必须生效——内部读 `self._on_change` 当前值，**不得**在构造时捕获成局部变量。
- 未识别的 `on_*` 构造参数**必须报错**。

## 2. 受控 / 非受控

- 内部状态与外部值分离：用户输入先更新内部态并触发 `request_repaint()` / `request_layout()`，再由回调把值交出去。
- **外部赋同值不得打断输入**：setter 要有相等守卫；**禁止**在 setter 里无条件重置光标 / 选区 / IME 组词状态。
- **禁止在 render / layout 中写回属性**——只在事件处理和 setter 内改状态。

## 3. 校验双通道

校验产物分两条通道，**不得混用**：

| 通道 | 用途 | 表现 |
|:---|:---|:---|
| 状态通道 | 组件自身 `status`（error / warning）| 边框、图标、辅助文本 |
| 消息通道 | `Form` / `FormItem` 汇总的错误文案 | 表单项下方说明文字 |

- 组件**不自己拼装**表单级错误文案；只暴露自身状态与 `on_change`。
- 校验失败**不得**静默吞掉输入；也不得用 `Exception` 中断渲染。

## 4. 输入法与文本（历史事故高发区）

- **IME 组词期间不得派发 `on_change`**——监听 `COMPOSITION_START` / `COMPOSITION_END`，组词中用 `_composing` 守卫。
- 光标 / 选区用**逻辑像素字符索引**，不得用字节偏移。
- 文本测量走框架的 text 工具，**禁止**自建字符宽度表。

## 5. 数字输入（InputNumber / Slider）

- 步进按钮、清除按钮是**小热区**：视觉矩形 `_icon_rect()` 与命中矩形 `_hit_rect()` 分离，且**命中矩形不得挤压输入区**。
- 容器 hover 状态**必须 `on(..., capture=False)`**：`capture=True` 会在鼠标从输入框移到步进按钮时收到子组件 LEAVE，导致按钮闪现消失。
- 钳制（`min` / `max`）在提交时做，**不要在每次按键就改写用户正在输入的文本**。
- 内建同名参数（`max` / `min`）**不作 property 名**。

## 6. 弹层型控件（Select / Cascader / DatePicker / RangePicker / TreeSelect）

- 下拉面板一律走 `overlay/` 宿主与 `placement=`，**禁止**读 `get_root_window()` 手工定位；细则见 [overlay/AGENTS.md](../overlay/AGENTS.md)。
- **触发器守卫**：面板开关判定必须检查点击是否落在触发器矩形内，否则首击关闭或选完重开。
- 面板内 Tab 用 `set_focus_scope()` 限制，不接管 `FocusManager`。
- 面板打开 / 关闭后的焦点归还走 `sync_focus_trap()` 语义，不要手写 `focus()` 抢焦点。

## 7. 尺寸与样式

- 高度 / 字号 / 内边距只读 `ui/_metrics.py` 与主题 token；`size` 三档走 `ComponentSize`。
- **用户尺寸走 `preferred_width` / `preferred_height`**；`width` / `height` 是布局结果，禁止同名 property。
- 样式参数默认 `None`，经 `effective_xxx` 出口；**具体值优先于档位**。
- `disabled` **只禁交互，不覆盖语义色**；`readonly` 与 `disabled` 语义不同，不得合并。

## 8. 自检

- 输入框：中文组词、粘贴长文本、清空、`disabled` / `readonly`、主题切换来回。
- 数字框：负数、`min` / `max` 边界、步进按住、悬停不闪。
- 选择器：面板首击、连续切换、外点关闭、面板内滚动、嵌套打开。
- 提交前跑通根契约「三条门禁」。
