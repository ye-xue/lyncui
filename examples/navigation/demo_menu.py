#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Menu 菜单组件完整功能演示
展示内联/水平模式、多级嵌套、图标、隐藏图标(show_icon=False)、长子项列表滚动、
水平栏 "…" 溢出折叠、收起模式浮层子菜单、danger/disabled/shortcut、
多选与点击触发等效果
"""

from lyncui.ui import Column, ListView, Menu, MenuItem, SizedBox, Text, Window
from lyncui.ui.enums import MenuMode


def MI(label, key=None, icon="", children=None, disabled=False):
    return MenuItem(key=key or label, label=label, icon=icon, children=children, disabled=disabled)


def create_demo_window():
    content = Column(
        children=[
            Text(text="Menu 菜单组件完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="展示内联/水平模式、多级嵌套、Menu嵌套Menu等效果", color="info", font_size=14),
            SizedBox(height=30),
            Text(text="1  内联菜单（纵向）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="mode=INLINE 显示纵向内联菜单", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MenuItem("home", "首页", icon="🏠"),
                    MenuItem("user", "用户管理", icon="👤"),
                    MenuItem("settings", "系统设置", icon="⚙"),
                ],
                mode=MenuMode.INLINE,
            ),
            SizedBox(height=30),
            Text(text="2  水平菜单（浮层子菜单）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="mode=HORIZONTAL 悬停含子菜单的顶级项弹出浮层，支持多级级联；移出浮层区域自动收起", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MenuItem("home", "首页", icon="🏠"),
                    MenuItem(
                        "products",
                        "产品",
                        icon="📦",
                        children=[
                            MenuItem("p-web", "Web 应用"),
                            MenuItem(
                                "p-mobile",
                                "移动端",
                                children=[
                                    MenuItem("p-ios", "iOS"),
                                    MenuItem("p-android", "Android"),
                                ],
                            ),
                            MenuItem("p-desktop", "桌面端", disabled=True),
                            MenuItem("p-all", "全部产品", divided=True),
                        ],
                    ),
                    MenuItem("about", "关于", icon="ℹ"),
                ],
                mode=MenuMode.HORIZONTAL,
                on_select=lambda info: print(f"[on_select] 选中: {info['key']}"),
                on_open_change=lambda keys: print(f"[on_open_change] {keys}"),
            ),
            SizedBox(height=30),
            Text(text="3  Menu 嵌套 Menu（内联可折叠，推荐方式）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="items= 使用 MenuItem 嵌套，结构统一一致", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MI(label="首页", icon="🏠", key="home"),
                    MI(
                        label="用户管理",
                        icon="👤",
                        key="user",
                        children=[
                            MI(label="用户列表", key="user-list"),
                            MI(label="角色管理", key="user-role"),
                            MI(label="权限设置", key="user-auth"),
                        ],
                    ),
                    MI(
                        label="产品管理",
                        icon="📦",
                        key="products",
                        children=[
                            MI(label="产品列表", key="prod-list"),
                            MI(label="添加产品", key="prod-add"),
                            MI(label="产品分类", key="prod-cat"),
                        ],
                    ),
                    MI(label="系统设置", icon="⚙", key="settings"),
                ],
                mode=MenuMode.INLINE,
                on_select=lambda info: print(f"[on_select] 选中: {info['key']}"),
                on_open_change=lambda keys: print(f"[on_open_change] {keys}"),
            ),
            SizedBox(height=30),
            Text(text="4  带禁用项和分割线的菜单", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="disabled 和 divided 控制禁用和分割线", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MenuItem("edit", "编辑"),
                    MenuItem("copy", "复制"),
                    MenuItem("paste", "粘贴", disabled=True),
                    MenuItem("divider-1", "", divided=True),
                    MenuItem("delete", "删除"),
                    MenuItem("rename", "重命名"),
                ],
                mode=MenuMode.INLINE,
            ),
            SizedBox(height=30),
            Text(text="5  Menu 嵌套 Menu（多层级深度）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="Menu 嵌套 Menu 支持任意层级深度", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MI(
                        label="计划管理",
                        icon="📅",
                        key="plan_manage",
                        children=[
                            MI(
                                label="OTIS排产",
                                icon="📊",
                                key="otis_scheduling",
                                children=[
                                    MI(label="客户序号", icon="📋", key="client_serial_number"),
                                    MI(label="排产明细", icon="📝", key="schedule_detail"),
                                    MI(label="主件配置", icon="⚙", key="master_config"),
                                    MI(label="件号配置", icon="🔩", key="part_number_config"),
                                    MI(label="主类型排产配置", icon="🔧", key="master_type_schedule_config"),
                                ],
                            ),
                            MI(
                                label="OTIS装箱完工",
                                icon="📦",
                                key="otis_packing_finished",
                                children=[
                                    MI(label="扫描", icon="📷", key="scan"),
                                    MI(label="明细", icon="📄", key="detail"),
                                ],
                            ),
                        ],
                    ),
                    MI(
                        label="生产管理",
                        icon="🏭",
                        key="production_manage",
                        children=[
                            MI(label="工单管理", icon="📑", key="work_order"),
                            MI(label="报工记录", icon="✅", key="report_record"),
                        ],
                    ),
                    MI(label="系统设置", icon="⚙", key="system_settings"),
                ],
                mode=MenuMode.INLINE,
                on_select=lambda info: print(f"[on_select] 选中: {info['key']}"),
                on_open_change=lambda keys: print(f"[on_open_change] {keys}"),
            ),
            SizedBox(height=30),
            Text(text="6  Menu 嵌套 Menu（带禁用和分割线）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="使用 disabled 和 divided 参数控制", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MI(
                        label="数据管理",
                        icon="💾",
                        key="data_manage",
                        children=[
                            MI(label="数据导入", key="import"),
                            MI(label="数据导出", key="export"),
                            MI(label="数据备份", key="backup", disabled=True),
                        ],
                    ),
                ],
                mode=MenuMode.INLINE,
                on_select=lambda info: print(f"[on_select] 选中: {info['key']}"),
            ),
            SizedBox(height=30),
            Text(text="7  字典数据入口（data= 兼容）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="items= 为主入口；data= 接受字典列表，经 MenuItem.from_list 转换", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                data=[
                    {
                        "label": "计划管理",
                        "key": "plan_manage_v2",
                        "icon": "📅",
                        "children": [
                            {"label": "排产明细", "key": "schedule_detail_v2"},
                            {"label": "主件配置", "key": "master_config_v2"},
                        ],
                    },
                    {
                        "label": "系统设置",
                        "key": "system_settings_v2",
                        "icon": "⚙",
                    },
                ],
                mode=MenuMode.INLINE,
                on_select=lambda info: print(f"选中: {info['key']}"),
            ),
            SizedBox(height=30),
            Text(text="8  纯文字菜单（隐藏图标）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="show_icon=False 不渲染图标，布局按纯文字计算，不为图标预留空间", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MI(
                        label="首页",
                        icon="🏠",
                        key="plain_home",
                    ),
                    MI(
                        label="用户管理",
                        icon="👤",
                        key="plain_user",
                        children=[
                            MI(label="用户列表", key="plain_user_list"),
                            MI(
                                label="角色管理",
                                key="plain_user_role",
                                children=[
                                    MI(label="角色列表", key="plain_user_role_list"),
                                    MI(label="角色编辑", key="plain_user_role_edit"),
                                ],
                            ),
                        ],
                    ),
                    MI(label="系统设置", icon="⚙", key="plain_settings"),
                ],
                mode=MenuMode.INLINE,
                show_icon=False,
                on_select=lambda info: print(f"选中: {info['key']}"),
            ),
            SizedBox(height=30),
            Text(text="9  收起的内联菜单（inline_collapsed）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="inline_collapsed=True 收起为图标栏；子菜单改为右侧浮层（hover/点击展开）", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MI(label="首页", icon="🏠", key="collapsed_home"),
                    MI(
                        label="用户管理",
                        icon="👤",
                        key="collapsed_user",
                        children=[MI(label="用户列表", key="collapsed_user_list")],
                    ),
                    MI(label="系统设置", icon="⚙", key="collapsed_settings"),
                ],
                mode=MenuMode.INLINE,
                inline_collapsed=True,
            ),
            SizedBox(height=30),
            Text(text="10  长子项列表（浮层内滚动）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="子菜单项超过窗口高度时，面板限高并在内部滚动（滚轮滚动面板，不关闭菜单）", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MI(
                        label="长列表菜单",
                        icon="📜",
                        key="long_list_menu",
                        children=[
                            MI(label=f"列表项 {i + 1}", icon="📄", key=f"long_item_{i}")
                            for i in range(20)
                        ],
                    ),
                    MI(label="其他", icon="📌", key="long_other"),
                ],
                mode=MenuMode.HORIZONTAL,
                on_select=lambda info: print(f"[long] 选中: {info['key']}"),
            ),
            SizedBox(height=30),
            Text(text="11  水平栏溢出折叠（\"…\" 子菜单）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="容器宽度不足时，放不下的顶级项收进 \"…\" 合成子菜单（overflowed_indicator 可改）", color="info", font_size=12),
            SizedBox(height=15),
            SizedBox(
                width=320,
                child=Menu(
                    items=[
                        MI(label=f"菜单项{i + 1}", key=f"overflow_item_{i}")
                        for i in range(8)
                    ],
                    mode=MenuMode.HORIZONTAL,
                    overflowed_indicator="更多",
                    on_select=lambda info: print(f"[overflow] 选中: {info['key']}"),
                ),
            ),
            SizedBox(height=30),
            Text(text="12  danger / disabled / shortcut / 多选", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="danger 项使用 error 色（含弹层）；MenuItem(shortcut=...) 右对齐快捷键；multiple=True 多选", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MenuItem("copy_v2", "复制", shortcut="Ctrl+C"),
                    MenuItem("paste_v2", "粘贴", shortcut="Ctrl+V", disabled=True),
                    MenuItem("delete_v2", "删除", danger=True, shortcut="Del"),
                    MenuItem("ban_v2", "禁用此项", disabled=True),
                ],
                mode=MenuMode.INLINE,
                multiple=True,
                selected_keys=["copy_v2"],
                on_select=lambda info: print(f"[multiple] 选中: {info['selected_keys']}"),
                on_deselect=lambda info: print(f"[multiple] 取消: {info['selected_keys']}"),
            ),
            SizedBox(height=30),
            Text(text="13  点击触发 / 延迟 / 长标签省略", font_size=18, strong=True),
            SizedBox(height=10),
            Text(
                text="trigger_submenu_action=click 时 hover 不打开；submenu_open_delay/submenu_close_delay 秒；长标签超过弹层宽度上限（popup_max_width）自动省略",
                color="info",
                font_size=12,
            ),
            SizedBox(height=15),
            Menu(
                items=[
                    MI(
                        label="点击展开的子菜单",
                        icon="🖱",
                        key="click_menu",
                        children=[
                            MI(label="这是一个非常非常长的菜单项标签，用于演示省略号截断效果", icon="📝", key="click_long"),
                            MI(label="普通项", key="click_normal"),
                        ],
                    )
                ],
                mode=MenuMode.HORIZONTAL,
                trigger_submenu_action="click",
                submenu_open_delay=0.1,
                submenu_close_delay=0.2,
                overflowed_indicator="…",
            ),
            SizedBox(height=30),
            Text(text="14  纵向菜单（vertical，子菜单右侧浮层）", font_size=18, strong=True),
            SizedBox(height=10),
            Text(text="mode=vertical 子菜单不内联撑高，hover/点击在右侧浮层展开（antd 默认模式）", color="info", font_size=12),
            SizedBox(height=15),
            Menu(
                items=[
                    MI(label="仪表盘", icon="📊", key="vertical_dashboard"),
                    MI(
                        label="订单管理",
                        icon="📦",
                        key="vertical_orders",
                        children=[
                            MI(label="订单列表", key="vertical_order_list"),
                            MI(label="订单统计", key="vertical_order_stats"),
                        ],
                    ),
                    MI(label="系统设置", icon="⚙", key="vertical_settings"),
                ],
                mode=MenuMode.VERTICAL,
                on_select=lambda info: print(f"[vertical] 选中: {info['key']}"),
                on_open_change=lambda keys: print(f"[vertical] open: {keys}"),
            ),
            SizedBox(height=30),
        ],
        spacing=10,
    )

    window = Window(
        title="Menu 菜单组件完整演示",
        width=800,
        height=2700,
        children=[
            ListView(padding=20, child=content),
        ],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Menu 菜单组件完整演示")
    print("=" * 70)
    print()
    print("演示内容：")
    print("  1. 内联菜单（纵向） - mode=INLINE")
    print("  2. 水平菜单（悬停弹出浮层子菜单，级联/移出收起/点击选中）")
    print("  3. Menu 嵌套 Menu（推荐方式）")
    print("  4. 带禁用项和分割线的菜单")
    print("  5. Menu 嵌套 Menu（多层级深度）")
    print("  6. Menu 嵌套 Menu（带禁用和分割线）")
    print("  7. 字典数据入口 - data=（经 MenuItem.from_list 转换）")
    print("  8. 纯文字菜单（show_icon=False 隐藏图标）")
    print("  9. 收起的内联菜单（inline_collapsed=True，子菜单浮层）")
    print("  10. 长子项列表（浮层内滚动）")
    print("  11. 水平栏溢出折叠（\"…\" 子菜单 / overflowed_indicator）")
    print("  12. danger / disabled / shortcut / 多选")
    print("  13. 点击触发 / 延迟 / 长标签省略")
    print("  14. 纵向菜单（vertical，子菜单右侧浮层）")
    print()
    print("=" * 70)
    print()

    window = create_demo_window()
    window.run()
