"""
控制流组件模块
提供响应式控制流组件，类似 Vue 的 v-if/v-for

设计统一采用 builder 模式（构造函数回调），等价于 Vue 的插槽语义：
- Show / Switch / For / Index / ErrorBoundary 通过 builder
  回调构造子组件（对应 Vue 的默认插槽 / 作用域插槽）
- （声明式浮层包装器 `Overlay` 位于 lyncui.ui.overlay，不再是控制流组件）

包含：
- Show: 条件渲染组件（类似 v-if），builder 模式
- Switch: 多分支条件渲染组件（类似 v-if/v-elif/v-else），配合 Match 描述符
- Match: Switch 的分支描述符（数据类，非组件）
- For: 列表渲染组件（类似 v-for，keyed 复用），builder 模式
- Index: 按索引复用的列表渲染组件（Solid Index 语义）
- ErrorBoundary: 错误边界（子树异常 → fallback，支持 reset 恢复）
- Provider: 上下文提供组件（create_context / use_context 的注入点）
- ThemeScope: 子树主题作用域（对标 antd ConfigProvider / Flutter Theme）

注意：Visible / Disabled 已迁移至 lyncui.ui.effects 模块，
它们是"效果包装组件"（始终持有子组件，仅修改渲染/行为），
而非控制流（决定子组件是否创建/销毁）。
"""

from .error_boundary import ErrorBoundary
from .for_each import For
from .index import Index
from .match import Match
from .provider import Provider
from .show import Show
from .switch import Switch
from .theme_scope import ThemeScope

__all__ = [
    "Show",
    "Switch",
    "Match",
    "For",
    "Index",
    "ErrorBoundary",
    "Provider",
    "ThemeScope",
]
