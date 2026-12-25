"""无头（Headless）测试后端测试套件

验证 ``lyncui.platform.headless`` 子包：
- 接口一致性（所有桩实现满足 ABC 抽象方法约束）
- 渲染输出（draw_* 调用被正确记录、可断言）
- 事件分发（鼠标/键盘事件到达目标组件）
- 布局计算（BoxConstraints 驱动的 Flutter 风格布局）
- 组件生命周期（mount/unmount 钩子、响应式更新）
- 常用组件（Button/Text/Input/Switch/Checkbox 等）端到端渲染与交互
"""
