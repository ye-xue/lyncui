"""icons 命名空间契约（A9）：图标不再星导出到 ``display`` 包。

- ``tiny_gui.ui.display.icons`` 子模块可直接访问；
- ``display`` 包不再具备图标名属性（避免数百个工厂污染公共命名空间）；
- ``display.Tag`` 是组件 ``Tag``，不是同名图标。
- 第三方商标 / 品牌 logo 不随框架分发（见 ``test_no_brand_icons``）。
"""

import pytest

import tiny_gui.ui.display as display
from tiny_gui.ui.display import Tag, icons
from tiny_gui.ui.display.tag import Tag as TagComponent


def test_icons_submodule_accessible():
    assert icons.Home is not None
    assert icons.Close is not None


def test_icon_names_not_exported_from_display():
    for name in ("Home", "Alert", "Calendar", "Close", "Select"):
        assert not hasattr(display, name), f"display 不应再导出图标 {name}"
        assert name not in display.__all__


def test_display_table_is_component_not_icon():
    from tiny_gui.ui.display.virtual_table.table import Table as TableComponent

    assert display.Table is TableComponent


def test_display_tag_is_component_not_icon():
    assert Tag is TagComponent
    assert Tag.__module__ == "tiny_gui.ui.display.tag"


def test_no_brand_icons():
    """品牌图标整体移除：字典、工厂、``__all__`` 三处都不允许残留。

    第三方商标（社交平台 / 云厂商 / 操作系统 / 编程语言 / 商业产品）不随框架分发，
    避免商标许可风险；应用需要时用 ``Icon(svg=...)`` 内联自有素材。
    """
    brand_kebab = {
        # 中国互联网 / 云
        "alibaba", "alipay", "alipay-circle", "aliwangwang", "aliyun", "ant-cloud",
        "ant-design", "baidu", "bilibili", "dingding", "dingtalk", "harmony-o-s",
        "qq", "taobao", "taobao-circle", "wechat", "wechat-work", "weibo",
        "weibo-circle", "weibo-square", "yuque", "zhihu",
        # 海外社交 / 消费
        "amazon", "behance", "behance-square", "dribbble", "dribbble-square",
        "discord", "dropbox", "facebook", "google", "google-plus", "instagram", "linkedin",
        "medium", "medium-workmark", "pinterest", "reddit", "skype", "slack",
        "slack-square", "spotify", "tik-tok", "twitch", "twitter", "whats-app",
        "x", "yahoo", "youtube",
        # 操作系统 / 浏览器
        "android", "apple", "windows", "linux", "ie", "chrome", "html5",
        # 开发工具 / 语言
        "code-sandbox", "codepen", "codepen-circle", "docker", "kubernetes",
        "gitlab", "github", "java", "java-script", "python", "ruby", "dot-net",
        "open-a-i", "sketch", "mac-command",
    }
    leaked = brand_kebab & set(icons._ICON_SVGS)
    assert leaked == set(), f"品牌图标残留：{sorted(leaked)}"
    for name in ("Docker", "Kubernetes", "Python", "Github", "Wechat", "Apple", "Discord", "X"):
        assert name not in icons.__all__, f"{name} 不应出现在 __all__"
        assert not hasattr(icons, name), f"icons 不应再提供 {name}"
    for name in ("wechat", "github", "apple", "discord", "x"):
        with pytest.raises(ValueError, match="Unknown icon name"):
            icons.create_icon(name)
