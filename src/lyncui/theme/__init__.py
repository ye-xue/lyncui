"""
主题系统

四层 token 模型（ADR 0006）：

    SeedTokens（颜色 / 尺寸种子 + components 覆盖）
        │  generate（AntD generate / darkAlgorithm）
        ▼
    Map tokens（X_bg / X_hover / X_text* + 中性 map token）
        │  curate
        ▼
    Alias tokens（Theme 公开集合：基色 / 中性语义 / 字号 / 圆角 / spacing / 阴影）
        │  resolve
        ▼
    Component tokens（ui/_component_tokens.py 颜色 + ui/_metrics.py 尺寸/间距）

默认种子采用 Ant Design v6（``#1677ff`` / ``#52c41a`` / ``#faad14`` / ``#ff4d4f``，
``info`` 同 ``primary``）；色板算法移植 ``@ant-design/colors`` v8 与
``darkAlgorithm``。组件只读 Alias + Component token；Map 可被
``SeedTokens.overrides`` 覆盖，但组件不得直接读取。

自定义主题（切换一律按注册名 ``set_theme``，不做暗色智能切换）：

    theme_manager.register(Theme(SeedTokens(
        name="my",
        components={"Button": {"bg": "#1677ff", "height": 40}},
    )))
    theme_manager.set_theme("my")
"""

from .manager import ThemeManager, current_scoped_theme, theme_manager, theme_scope
from .palette import generate_neutral_palette, generate_palette
from .theme import SeedTokens, Theme

__all__ = [
    "Theme",
    "SeedTokens",
    "ThemeManager",
    "theme_manager",
    "theme_scope",
    "current_scoped_theme",
    "generate_palette",
    "generate_neutral_palette",
]
