#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Table 虚拟滚动表格完整演示

参考: https://visactor.com/vtable

演示内容：
1. 入门 - 基础表格 / 斑马纹 / 边框 / 组合表格
2. 完整特性 - 列类型系统(text/link/progress/checkbox/radio/image) + 行序号列 + 排序 + tooltip
3. 列宽模式 - fixed/auto/min/max + 容器级 adaptive + 手动拖拽 + 列宽读写 API
4. 响应式数据源 API - create_signal + setter（增/插/删/改/替换/清空）
5. 空表 / 加载 / 错误三态 - empty_tip / loading / error
6. 行选择 - radio / 受控 / 禁用行 + 行序号列 format/style/header_icon 扩展
7. 单元格编辑 + 条件格式化 + 表尾汇总 - 文本/数字/日期编辑 + 校验 + 数据条/色阶/图标集 + auto_sum
8. 多级表头 - header_groups
9. 列拖拽排序 + 列显示隐藏 - move_column / set_column_visible / set_column_order
10. 水平滚动 + 动态行高 - 25 列 + row_height_func
11. 自定义渲染（返回组件）+ 冻结列 - render 返回 Component + frozen_col_count
12. 多列排序 + scrollbar_mode + 行/单元格事件 + 单元格读写 - get_cell_value / set_cell_value
13. row_count + row_builder 延迟构建 + scroll_to_row - 超大数据集
14. 展开行 + 行样式 + 右侧冻结 + size - expandable / row_class_name / row_classes
15. 树形数据行 - children 嵌套 + 级联选择 + 折叠全选 + on_tree_expand
16. cell_style 扩展样式 - 语义色背景 / 边框 / 圆角 / 字体 / 对齐
"""

from tiny_gui import (
    Button,
    Column,
    ListView,
    Row,
    SizedBox,
    Text,
    Window,
    create_signal,
)
from tiny_gui.core import Color
from tiny_gui.ui import Container, Divider, Table
from tiny_gui.ui.display.virtual_table import TableColumn
from tiny_gui.ui.enums import (
    TableCellType,
    TableColumnAlign,
    TableColumnWidthMode,
    TableWidthMode,
)


def create_demo_window():
    import random

    random.seed(42)
    cities = ["北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "南京"]
    names = ["张三", "李四", "王五", "赵六", "孙七", "周八", "吴九", "郑十"]
    statuses = ["进行中", "已完成", "待审核", "已取消"]
    departments = ["研发部", "市场部", "财务部", "人事部", "运营部"]

    # ===== 生成数据 =====
    def make_data(count=200):
        data = []
        for i in range(count):
            score = random.randint(50, 100)
            data.append(
                {
                    "id": 1000 + i,
                    "name": random.choice(names),
                    "age": random.randint(20, 45),
                    "city": random.choice(cities),
                    "department": random.choice(departments),
                    "score": score,
                    "progress": random.randint(10, 100),
                    "active": random.choice([True, False]),
                    "primary": (i % 5 == 0),
                    "status": random.choice(statuses),
                    "link": "查看详情",
                    "avatar": f"U{i + 1}",
                    "description": f"这是第 {i + 1} 位员工的详细描述信息，内容可能很长很长很长很长很长",
                    "join_date": f"{2015 + i % 9}-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}",
                    "rating": random.randint(1, 5),
                }
            )
        return data

    data = make_data(200)

    # ===== 状态信号 =====
    select_info, set_select_info = create_signal("未选择")
    sort_info, set_sort_info = create_signal("未排序")
    api_info, set_api_info = create_signal("点击按钮调用响应式数据源 API")
    width_info, set_width_info = create_signal("拖动标题分割线可调整列宽")
    empty_info, set_empty_info = create_signal("当前表格为空")
    sel_info, set_sel_info = create_signal("受控选择：初始选中首个可选行")
    edit_info, set_edit_info = create_signal("双击 / F2 / Enter 编辑；Esc 取消；Ctrl+Z/Y 撤销重做")
    col_info, set_col_info = create_signal("列操作反馈")
    events_info, set_events_info = create_signal("单击 / 双击单元格或行")
    lazy_info, set_lazy_info = create_signal("row_count=500 + row_builder 按需构建")
    expand_info, set_expand_info = create_signal("点击首列左侧三角展开详情")
    tree_info, set_tree_info = create_signal("勾选父行级联子行；表头全选含折叠子行")

    # ===== 自定义样式回调 =====
    def status_style(value, row_data, row_idx):
        """状态列：语义 token 颜色 + 状态底色 + 字重（主题切换自动跟随）"""
        style_map = {
            "进行中": {"color": "warning", "bg_color": "warning_bg", "font_weight": 600},
            "已完成": {"color": "success", "bg_color": "success_bg", "font_weight": 600},
            "待审核": {"color": "text_secondary", "bg_color": "fill_secondary"},
            "已取消": {"color": "error", "bg_color": "error_bg", "strikeout": True},
        }
        return style_map.get(value, {"color": "text"})

    def score_style(value, row_data, row_idx):
        """分数列：错误 / 成功语义色 + 背景 / 边框 / 圆角 / 字形"""
        if value < 60:
            return {
                "color": "error",
                "bg_color": "error_bg",
                "border_color": "error",
                "border_width": 1,
                "border_radius": 4,
                "font_weight": 600,
                "italic": True,
            }
        if value >= 90:
            return {
                "color": "success",
                "bg_color": "success_bg",
                "font_weight": 700,
                "underline": True,
            }
        return {"color": "text"}

    # ===== 自定义格式化回调 =====
    def format_score(value, row_data, row_idx):
        return f"{value}分"

    # ===== 列定义 =====
    full_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER, sorter=True),
        TableColumn(data_index="avatar", title="头像", width=60, align=TableColumnAlign.CENTER, cell_type=TableCellType.IMAGE),
        TableColumn(data_index="name", title="姓名", width=80, sorter=True),
        TableColumn(data_index="age", title="年龄", width=60, align=TableColumnAlign.CENTER, sorter=True),
        TableColumn(data_index="city", title="城市", width=80),
        TableColumn(data_index="department", title="部门", width=90),
        TableColumn(
            data_index="score",
            title="分数",
            width=70,
            align=TableColumnAlign.CENTER,
            sorter=True,
            render=format_score,
            cell_style=score_style,
        ),
        TableColumn(data_index="progress", title="完成度", width=110, cell_type=TableCellType.PROGRESS),
        TableColumn(
            data_index="active", title="激活", width=50, align=TableColumnAlign.CENTER, cell_type=TableCellType.CHECKBOX
        ),
        TableColumn(
            data_index="primary", title="主选", width=50, align=TableColumnAlign.CENTER, cell_type=TableCellType.RADIO
        ),
        TableColumn(data_index="status", title="状态", width=80, align=TableColumnAlign.CENTER, cell_style=status_style),
        TableColumn(data_index="description", title="描述(悬停看全文)", width=150),
        TableColumn(
            data_index="link",
            title="操作",
            width=80,
            align=TableColumnAlign.CENTER,
            cell_type=TableCellType.LINK,
            resizable=False,
        ),
    ]

    # ===== 回调 =====
    def on_select(keys, rows):
        if rows:
            set_select_info(f"已选中 {len(rows)} 行, keys: {list(keys)[:3]}{'...' if len(keys) > 3 else ''}")
        else:
            set_select_info("未选择")

    def on_table_change(sorter, extra):
        if extra.get("action") != "sort":
            return
        if isinstance(sorter, list):
            sorter = sorter[-1] if sorter else None
        if sorter is None:
            set_sort_info("取消排序")
            return
        order_text = "升序" if sorter["order"] == "ascend" else "降序"
        set_sort_info(f"按 [{sorter['field']}] {order_text}")

    # ===== 2. 完整特性演示 =====
    table_full = Table(
        columns=full_columns,
        data_source=data,
        row_key="id",
        row_series_number={"width": 60, "title": "序号"},
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        default_column_width=100,
        tooltip_enabled=True,
        row_selection={"type": "checkbox", "on_change": on_select},
        on_change=on_table_change,
    )

    # ===== 3. 列宽模式演示 =====
    width_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER),
        TableColumn(data_index="name", title="姓名", width=80),
        TableColumn(
            data_index="city",
            title="城市(auto)",
            width_mode=TableColumnWidthMode.AUTO,
            min_width=80,
            max_width=150,
        ),
        TableColumn(
            data_index="description",
            title="描述(max+换行)",
            width_mode=TableColumnWidthMode.MAX,
            width=170,
            min_width=120,
        ),
        TableColumn(
            data_index="department",
            title="部门(min 吸收剩余)",
            width_mode=TableColumnWidthMode.MIN,
            width=120,
        ),
    ]

    table_widths = Table(
        columns=width_columns,
        data_source=data[:50],
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        default_column_width=100,
        tooltip_enabled=True,
        auto_wrap_text=True,
    )

    adaptive_columns = [
        TableColumn(data_index="name", title="姓名", width=100),
        TableColumn(data_index="city", title="城市", width=180),
        TableColumn(data_index="department", title="部门", width=120),
    ]

    table_adaptive = Table(
        columns=adaptive_columns,
        data_source=data[:8],
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        width_mode=TableWidthMode.ADAPTIVE,
    )

    def read_widths(event):
        widths = table_widths.get_column_widths()
        parts = [f"{key}={int(value)}" for key, value in list(widths.items())[:4]]
        set_width_info("get_column_widths(): " + ", ".join(parts) + " ...")

    def set_widths(event):
        table_widths.set_column_widths({"name": 140, "city": 110})
        set_width_info("set_column_widths({name: 140, city: 110})")

    def reset_widths(event):
        table_widths.reset_column_widths()
        set_width_info("reset_column_widths(): 已恢复各列默认宽度")

    # ===== 4. 响应式数据源 API 演示（create_signal + setter）=====
    api_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER),
        TableColumn(data_index="name", title="姓名", width=80),
        TableColumn(data_index="age", title="年龄", width=60, align=TableColumnAlign.CENTER),
        TableColumn(data_index="city", title="城市", width=80),
    ]

    # 响应式数据源：通过 setter 更新（setter 自动触发表格刷新）
    table_reactive_records, set_table_reactive_records = create_signal([dict(r) for r in data[:20]])

    table_reactive = Table(
        columns=api_columns,
        data_source=table_reactive_records,
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        row_series_number={"width": 60, "title": "序号"},
        empty_tip={"text": "点击按钮添加数据", "icon": "📋"},
    )

    # ===== 5. 空数据提示演示 =====
    table_empty_records, set_table_empty_records = create_signal([])

    table_empty = Table(
        columns=[
            TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER),
            TableColumn(data_index="name", title="姓名", width=120),
        ],
        data_source=table_empty_records,
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        empty_tip={"text": "暂无数据，请点击下方按钮添加", "icon": "🗂️"},
    )

    def set_table_empty_state(kind: str):
        """空表上演示 loading / error 两态（审计 F-TB-02/F-TB-03 示例缺口）。"""
        if kind == "loading":
            table_empty.error = None
            table_empty.loading = True
            set_empty_info("loading=True：居中 Spin，保持尺寸，阻断行交互")
        elif kind == "error":
            table_empty.loading = False
            table_empty.error = "加载失败，请重试"
            set_empty_info("error='加载失败，请重试'：Alert + 重试按钮")
        else:
            table_empty.loading = False
            table_empty.error = None
            set_empty_info("已恢复正常状态")

    # ===== 6. 行选择：radio / 受控 / 禁用行 =====
    selection_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER),
        TableColumn(data_index="name", title="姓名", width=90),
        TableColumn(data_index="age", title="年龄", width=60, align=TableColumnAlign.CENTER),
        TableColumn(data_index="status", title="状态", width=90, align=TableColumnAlign.CENTER),
        TableColumn(data_index="city", title="城市", width=80),
    ]

    first_selectable_id = next(r["id"] for r in data if r["status"] != "已取消")
    radio_state = {"keys": [first_selectable_id]}

    def radio_selection_config():
        return {
            "type": "radio",
            "selected_row_keys": list(radio_state["keys"]),
            "get_check_box_props": lambda record: {"disabled": record.get("status") == "已取消"},
            "on_change": on_radio_select,
        }

    def on_radio_select(keys, rows):
        radio_state["keys"] = list(keys)
        # 受控模式：点击只回调，父层把新 key 回写给 row_selection 才生效
        table_radio.row_selection = radio_selection_config()
        if rows:
            set_sel_info(f"受控选择: {rows[0]['name']} (key={keys[0]})；已取消行禁用")
        else:
            set_sel_info("受控选择: 无")

    table_radio = Table(
        columns=selection_columns,
        data_source=[dict(r) for r in data[:30]],
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        row_selection=radio_selection_config(),
    )

    def select_first_enabled(event):
        radio_state["keys"] = [first_selectable_id]
        table_radio.row_selection = radio_selection_config()
        set_sel_info("受控选择: 首个可选行")

    def clear_radio(event):
        radio_state["keys"] = []
        table_radio.row_selection = radio_selection_config()
        set_sel_info("受控选择: 无")

    # 行序号列扩展：format / style / header_icon / disable_column_resize
    series_columns = [
        TableColumn(data_index="name", title="姓名", width=110),
        TableColumn(data_index="status", title="状态", width=90, align=TableColumnAlign.CENTER),
        TableColumn(data_index="score", title="分数", width=80, align=TableColumnAlign.CENTER),
    ]

    table_series = Table(
        columns=series_columns,
        data_source=[dict(r) for r in data[:30]],
        row_key="id",
        row_series_number={
            "width": 90,
            "title": "No.",
            "header_icon": "#",
            "format": lambda row_idx, row_data: f"{row_idx + 1:02d}",
            "style": lambda row_idx, row_data: (
                {"color": "#1677ff"} if row_data.get("status") == "已完成" else {"color": "#8c8c8c"}
            ),
            "disable_column_resize": True,
        },
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
    )

    # ===== 7. 单元格编辑 + 条件格式化 + 表尾汇总 =====
    def validate_age(value, row_data, row_idx):
        """年龄校验：18-65"""
        try:
            v = int(value)
            if 18 <= v <= 65:
                return True
            return "年龄必须在 18-65 之间"
        except ValueError:
            return "请输入有效数字"

    def on_cell_edit(row_key, col_key, new_value, old_value, row_data):
        set_edit_info(f"on_cell_edit: {col_key} {old_value!r} -> {new_value!r} (key={row_key})")

    edit_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER),
        TableColumn(data_index="name", title="姓名(可编辑)", width=100, editable=True, editor="text"),
        TableColumn(
            data_index="age",
            title="年龄(可编辑)",
            width=90,
            align=TableColumnAlign.CENTER,
            editable=True,
            editor="number",
            validator=validate_age,
        ),
        TableColumn(
            data_index="join_date",
            title="入职日期(可编辑)",
            width=110,
            align=TableColumnAlign.CENTER,
            editable=True,
            editor="date",
        ),
        TableColumn(
            data_index="score",
            title="分数(数据条)",
            width=120,
            align=TableColumnAlign.CENTER,
            conditional_format={"type": "data_bar", "min": 0, "max": 100, "color": "#4CAF50", "bg_color": "#E0E0E0"},
        ),
        TableColumn(
            data_index="progress",
            title="进度(色阶)",
            width=120,
            align=TableColumnAlign.CENTER,
            conditional_format={
                "type": "color_scale",
                "min": 0,
                "max": 100,
                "min_color": "#FF6B6B",
                "max_color": "#4CAF50",
            },
        ),
        TableColumn(
            data_index="rating",
            title="评级(图标集)",
            width=110,
            align=TableColumnAlign.CENTER,
            conditional_format={
                "type": "icon_set",
                "icons": [(0, "☆"), (2, "★"), (3, "★★"), (4, "★★★")],
                "colors": ["#bfbfbf", "#faad14", "#fa8c16", "#f5222d"],
            },
        ),
        TableColumn(data_index="city", title="城市", width=80),
    ]

    table_edit = Table(
        columns=edit_columns,
        data_source=[dict(r) for r in data[:100]],
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        summary={"height": 40, "auto_sum": True, "cells": {"name": {"text": "合计"}}},
        on_cell_edit=on_cell_edit,
    )

    # ===== 8. 多级表头 =====
    group_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER),
        TableColumn(data_index="name", title="姓名", width=80),
        TableColumn(data_index="age", title="年龄", width=60, align=TableColumnAlign.CENTER),
        TableColumn(data_index="chinese", title="语文", width=70, align=TableColumnAlign.CENTER),
        TableColumn(data_index="math", title="数学", width=70, align=TableColumnAlign.CENTER),
        TableColumn(data_index="english", title="英语", width=70, align=TableColumnAlign.CENTER),
    ]

    header_groups = [
        {"title": "基本信息", "cols": ["id", "name", "age"]},
        {"title": "成绩", "cols": ["chinese", "math", "english"]},
    ]

    # 生成成绩数据
    score_data = []
    for i in range(50):
        score_data.append(
            {
                "id": 100 + i,
                "name": random.choice(names),
                "age": random.randint(18, 25),
                "chinese": random.randint(60, 100),
                "math": random.randint(60, 100),
                "english": random.randint(60, 100),
            }
        )

    table_groups = Table(
        columns=group_columns,
        data_source=score_data,
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=80,  # 双层表头需要更高
        header_groups=header_groups,
    )

    # ===== 9. 列拖拽 + 列显示隐藏 =====
    cols_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER, draggable=True),
        TableColumn(data_index="name", title="姓名", width=80, draggable=True),
        TableColumn(data_index="age", title="年龄", width=60, align=TableColumnAlign.CENTER, draggable=True),
        TableColumn(data_index="city", title="城市", width=80, draggable=True),
    ]

    table_cols = Table(
        columns=cols_columns,
        data_source=[dict(r) for r in data[:20]],
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        row_series_number={"width": 60, "title": "序号"},
    )

    def hide_id(event):
        table_cols.set_column_visible("id", False)
        set_col_info("set_column_visible('id', False)")

    def show_id(event):
        table_cols.set_column_visible("id", True)
        set_col_info("set_column_visible('id', True)")

    def move_name_front(event):
        # 行序号列固定 index 0，用户列从 index 1 开始
        table_cols.move_column(2, 1)
        set_col_info("move_column(2, 1): 姓名列移到用户列首位")

    def reset_order(event):
        table_cols.set_column_order(["id", "name", "age", "city"])
        set_col_info("set_column_order([...]): 已恢复列顺序")

    def reset_col_data(event):
        table_cols.data_source = [dict(r) for r in data[:20]]
        set_col_info("data_source 已重置为前 20 条")

    # ===== 10. 水平滚动 + 动态行高 =====
    h_columns = [TableColumn(data_index=f"c{i}", title=f"第{i}列", width=100) for i in range(25)]
    h_data = []
    for i in range(30):
        row = {f"c{j}": f"数据{i}-{j}" for j in range(25)}
        h_data.append(row)

    table_hscroll = Table(
        columns=h_columns,
        data_source=h_data,
        row_key=None,
        row_height=36,
        header_height=40,
        row_height_func=lambda r, i: 30 if i % 3 == 0 else (50 if i % 3 == 1 else 40),
        stripe=True,
        bordered=True,
    )

    # ===== 11. 自定义渲染（返回组件）+ 冻结列 =====
    def custom_score_render(value, row_data, row_idx):
        """render 回调返回真实组件（Container + Text），由表格在 layout 阶段物化"""
        v = int(value or 0)
        if v >= 90:
            label, text_color, bg = f"⭐ {v} 分", "success", "#F6FFED"
        elif v < 60:
            label, text_color, bg = f"✗ {v} 分", "danger", "#FFF1F0"
        else:
            label, text_color, bg = f"✓ {v} 分", "secondary", "#F0F5FF"
        return Container(
            padding=6,
            color=Color.from_hex(bg),
            child=Text(text=label, color=text_color, font_size=12),
        )

    custom_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER),
        TableColumn(data_index="name", title="姓名", width=80),
        TableColumn(
            data_index="score",
            title="分数(render 返回组件)",
            width=150,
            align=TableColumnAlign.CENTER,
            render=custom_score_render,
        ),
        TableColumn(data_index="city", title="城市", width=80),
        TableColumn(data_index="extra", title="扩展", width=100),
        TableColumn(data_index="m1", title="备注A", width=120),
        TableColumn(data_index="m2", title="备注B", width=120),
        TableColumn(data_index="m3", title="备注C", width=120),
        TableColumn(data_index="m4", title="备注D", width=120),
    ]

    custom_data = []
    for i in range(15):
        custom_data.append(
            {
                "id": 200 + i,
                "name": random.choice(names),
                "score": random.randint(40, 100),
                "city": random.choice(cities),
                "extra": f"数据{i + 1}",
                "m1": f"A{i}",
                "m2": f"B{i}",
                "m3": f"C{i}",
                "m4": f"D{i}",
            }
        )

    table_custom = Table(
        columns=custom_columns,
        data_source=custom_data,
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        frozen_col_count=2,  # 冻结前2列
    )

    # ===== 12. 多列排序 + 事件 + 单元格读写 API =====
    def cell_click_handler(row_idx, col_idx, value):
        set_events_info(f"单元格点击: row={row_idx}, col={col_idx}, val={value}")

    def row_click_handler(row_idx, row_data):
        set_events_info(f"行点击: row={row_idx}, name={row_data.get('name')}")

    def cell_double_click_handler(row_idx, col_idx, value):
        set_events_info(f"单元格双击: row={row_idx}, col={col_idx}, val={value}")

    def row_double_click_handler(row_idx, row_data):
        set_events_info(f"行双击: row={row_idx}, name={row_data.get('name')}")

    events_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER),
        TableColumn(
            data_index="name",
            title="姓名(按长度排)",
            width=110,
            sorter=lambda a, b: len(a.get("name", "")) - len(b.get("name", "")),
        ),
        TableColumn(data_index="age", title="年龄", width=60, align=TableColumnAlign.CENTER, sorter=True),
        TableColumn(data_index="city", title="城市", width=80, sorter=True),
    ]
    page_data = []
    for i in range(25):
        page_data.append(
            {
                "id": 500 + i,
                "name": random.choice(names),
                "age": random.randint(20, 45),
                "city": random.choice(cities),
            }
        )

    table_events = Table(
        columns=events_columns,
        data_source=page_data,
        row_key="id",
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
        on_row_click=row_click_handler,
        on_cell_click=cell_click_handler,
        on_row_double_click=row_double_click_handler,
        on_cell_double_click=cell_double_click_handler,
        multiple_sort=True,  # 多列排序
        scrollbar_mode="always",  # 滚动条始终显示
        ellipsis=True,  # 显式启用省略号
    )

    def read_sort_state(event):
        set_events_info(f"sort_state = {table_events.sort_state}")

    def read_cell(event):
        set_events_info(f"get_cell_value(1, 0) = {table_events.get_cell_value(1, 0)}")

    def write_cell(event):
        table_events.set_cell_value(3, 0, "苏州")
        set_events_info("set_cell_value(3, 0, '苏州') 已写入第 1 行城市")

    # ===== 13. row_count + row_builder 延迟构建 =====
    def lazy_row_builder(idx):
        """延迟构建行数据：只在渲染时才构建该行"""
        return {
            "id": 800 + idx,
            "name": names[idx % len(names)],
            "age": 20 + (idx % 30),
            "city": cities[idx % len(cities)],
        }

    lazy_columns = [
        TableColumn(data_index="id", title="ID", width=70, align=TableColumnAlign.CENTER),
        TableColumn(data_index="name", title="姓名", width=80),
        TableColumn(data_index="age", title="年龄", width=60, align=TableColumnAlign.CENTER),
        TableColumn(data_index="city", title="城市", width=80),
    ]

    table_lazy = Table(
        columns=lazy_columns,
        row_count=500,  # 总共500行
        row_builder=lazy_row_builder,  # 延迟构建
        stripe=True,
        bordered=True,
        row_height=36,
        header_height=40,
    )

    def scroll_lazy(event):
        table_lazy.scroll_to_row(400)
        set_lazy_info("scroll_to_row(400): 已定位到第 400 行")

    def lazy_read_cell(event):
        set_lazy_info(f"get_cell_value(1, 0) = {table_lazy.get_cell_value(1, 0)}")

    def lazy_back_top(event):
        table_lazy.scroll_to_row(0)
        set_lazy_info("scroll_to_row(0): 回到顶部")

    # ===== 14. 展开行 + 行样式 + 右侧冻结 + size =====
    p1_columns = [
        TableColumn(data_index="name", title="员工"),
        TableColumn(data_index="department", title="部门"),
        TableColumn(data_index="score", title="绩效", align=TableColumnAlign.CENTER, sorter=True),
        TableColumn(data_index="level", title="等级", align=TableColumnAlign.CENTER),
    ]
    p1_data = [
        {
            "key": str(i),
            "name": f"员工{i + 1:02d}",
            "department": ["研发", "设计", "运营", "市场"][i % 4],
            "score": 60 + (i * 7) % 40,
            "level": "A" if (60 + (i * 7) % 40) >= 85 else "B",
        }
        for i in range(10)
    ]

    def on_row_expand(expanded, record):
        set_expand_info(f"{'展开' if expanded else '收起'}: {record.get('name', '')}")

    table_expand = Table(
        columns=p1_columns,
        data_source=p1_data,
        size="small",
        expandable=True,
        expand_render=lambda record, index: Container(
            padding=12,
            color=Color.from_hex("#F6FFED"),
            child=Text(
                text=f"{record['name']} 的详情：部门 {record['department']}，绩效 {record['score']} 分",
                font_size=12,
                color="success",
            ),
        ),
        expand_height=48,
        row_class_name=lambda record, index: "grade-a" if record["level"] == "A" else None,
        row_classes={"grade-a": {"bg_color": "#FFF7E6"}},
        on_row=lambda record, index: {"on_click": lambda event: set_expand_info(f"onRow click: {record['name']}")},
        on_expand=on_row_expand,
        right_frozen_col_count=1,
        on_change=lambda sorter, extra: set_expand_info(f"on_change: {extra}"),
    )

    def expand_all(event):
        table_expand.expanded_row_keys = {row["key"] for row in p1_data}
        set_expand_info("expanded_row_keys = 全部行 key")

    def collapse_all(event):
        table_expand.expanded_row_keys = set()
        set_expand_info("expanded_row_keys = set()")

    # ===== 15. 树形数据行（treeData）=====
    def category_tree():
        return [
            {
                "key": "digital",
                "name": "数码产品",
                "amount": 128000,
                "children": [
                    {"key": "phone", "name": "手机", "amount": 86000},
                    {"key": "laptop", "name": "笔记本", "amount": 42000},
                ],
            },
            {
                "key": "home",
                "name": "家居用品",
                "amount": 56000,
                "children": [
                    {"key": "desk", "name": "桌椅", "amount": 26000},
                    {"key": "light", "name": "灯具", "amount": 18000},
                    {"key": "bed", "name": "床品", "amount": 12000},
                ],
            },
            {
                "key": "office",
                "name": "办公耗材",
                "amount": 21000,
                "children": [
                    {"key": "paper", "name": "纸张", "amount": 9000},
                    {"key": "pen", "name": "文具", "amount": 7000},
                ],
            },
            {"key": "other", "name": "其他", "amount": 3000},
        ]

    tree_columns = [
        TableColumn(data_index="name", title="分类", width=260, sorter=True),
        TableColumn(data_index="amount", title="销售额", width=160, align="right", sorter=True),
    ]

    def on_tree_expand(expanded_keys, record, expanded):
        set_tree_info(
            f"{'展开' if expanded else '收起'}: {record.get('name')}（当前展开 {len(expanded_keys)} 个节点）"
        )

    table_tree = Table(
        columns=tree_columns,
        data_source=category_tree(),
        row_key="key",
        default_expand_all_rows=True,
        row_series_number={"cell_type": "checkbox", "check_strictly": False},
        indent_size=15,
        on_tree_expand=on_tree_expand,
        tree_expand_on_row_click=True,
    )

    # ===== 16. cell_style 扩展样式演示 =====
    def sample_style(value, row_data, row_idx):
        """按行类型返回 cell_style 字典：语义色 / 背景 / 边框 / 字形 / 对齐"""
        kind = row_data.get("kind")
        if kind == "primary":
            return {
                "color": "primary",
                "bg_color": "primary_bg",
                "font_size": 15,
                "font_weight": 600,
                "align": "center",
            }
        if kind == "warning":
            return {
                "color": "warning",
                "bg_color": "warning_bg",
                "border_color": "warning",
                "border_width": 1.5,
                "border_radius": 4,
                "align": "center",
            }
        if kind == "error":
            return {
                "color": "error",
                "bg_color": "error_bg",
                "border_color": "error",
                "border_width": 1,
                "border_radius": 4,
                "strikeout": True,
            }
        return {
            "color": "success",
            "bg_color": "success_bg",
            "font_size": 15,
            "font_weight": 600,
            "italic": True,
            "underline": True,
            "align": "right",
        }

    style_columns = [
        TableColumn(
            data_index="name",
            title="样式项",
            width=130,
            cell_style=lambda value, row_data, row_idx: {"color": "text", "font_weight": 600},
        ),
        TableColumn(data_index="sample", title="cell_style 预览", width=170, cell_style=sample_style),
        TableColumn(
            data_index="note",
            title="对应键",
            width=360,
            cell_style=lambda value, row_data, row_idx: {"color": "text_secondary", "font_size": 12},
        ),
    ]
    style_data = [
        {
            "key": "1",
            "name": "主色强调",
            "sample": "primary",
            "note": "color / bg_color / font_size / font_weight / align=center",
            "kind": "primary",
        },
        {
            "key": "2",
            "name": "警告边框",
            "sample": "warning",
            "note": "border_color / border_width / border_radius / align=center",
            "kind": "warning",
        },
        {
            "key": "3",
            "name": "错误删除线",
            "sample": "error",
            "note": "color / bg_color / border_* / strikeout（默认左对齐）",
            "kind": "error",
        },
        {
            "key": "4",
            "name": "成功斜体下划线",
            "sample": "success",
            "note": "font_size / font_weight / italic / underline / align=right",
            "kind": "success",
        },
    ]
    table_cell_style = Table(
        columns=style_columns,
        data_source=style_data,
        row_key="key",
        bordered=True,
        row_height=36,
        header_height=40,
    )

    # ===== 按钮回调 =====
    def clear_selection(event):
        table_full.clear_selected()
        set_select_info("已清除选择")

    def get_select_records_demo(event):
        records = table_full.get_select_records()
        keys = table_full.get_select_keys()
        if records:
            set_select_info(f"get_select_records: {len(records)} 条, keys={keys[:3]}{'...' if len(keys) > 3 else ''}")
        else:
            set_select_info("未选中任何记录（先勾选行）")

    def get_record_by_key_demo(event):
        keys = table_full.get_select_keys()
        key = keys[0] if keys else data[0]["id"]
        record = table_full.get_record_by_key(key)
        if record:
            set_select_info(f"get_record_by_key({key}) = {{name: {record.get('name')}, city: {record.get('city')}}}")

    def append_records_demo(event):
        new_records = [
            {
                "id": 9999,
                "name": "新员工A",
                "age": 28,
                "city": "北京",
                "department": "研发部",
                "score": 85,
                "progress": 60,
                "active": True,
                "primary": False,
                "status": "进行中",
                "link": "查看",
                "avatar": "NA",
                "description": "新追加的员工A",
                "join_date": "2024-01-01",
                "rating": 4,
            },
            {
                "id": 10000,
                "name": "新员工B",
                "age": 32,
                "city": "上海",
                "department": "市场部",
                "score": 92,
                "progress": 80,
                "active": True,
                "primary": True,
                "status": "已完成",
                "link": "查看",
                "avatar": "NB",
                "description": "新追加的员工B",
                "join_date": "2023-06-15",
                "rating": 5,
            },
        ]
        set_table_reactive_records(table_reactive_records() + new_records)  # setter 追加多条
        set_api_info(f"append: 追加 2 条, 当前共 {len(table_reactive_records())} 条")

    def insert_record_demo(event):
        new_record = {
            "id": 5000,
            "name": "插入员工",
            "age": 25,
            "city": "深圳",
            "department": "运营部",
            "score": 75,
            "progress": 50,
            "active": False,
            "primary": False,
            "status": "待审核",
            "link": "查看",
            "avatar": "IN",
            "description": "插入到位置2的员工",
            "join_date": "2022-09-01",
            "rating": 3,
        }
        set_table_reactive_records(table_reactive_records()[:2] + [new_record] + table_reactive_records()[2:])
        set_api_info(f"insert(2, ...): 已插入, 当前共 {len(table_reactive_records())} 条")

    def delete_records_demo(event):
        if len(table_reactive_records()) >= 2:
            first_two = table_reactive_records()[:2]
            set_table_reactive_records([r for r in table_reactive_records() if r not in first_two])
            set_api_info(f"remove: 已删除 2 条, 剩余 {len(table_reactive_records())} 条")

    def update_record_demo(event):
        if table_reactive_records():
            current = table_reactive_records()
            set_table_reactive_records([{**current[0], "name": "已更新", "age": 99}] + current[1:])
            updated = table_reactive_records()
            set_api_info(f"records[0] = {{...}}: name={updated[0]['name']}, age={updated[0]['age']}")

    def set_records_demo(event):
        new_data = [{"id": 2000 + i, "name": f"重置{i}", "age": 20 + i, "city": "杭州"} for i in range(5)]
        set_table_reactive_records(new_data)
        set_api_info(f"records[:] = [...]: 重置为 {len(new_data)} 条")

    def clear_demo(event):
        set_table_reactive_records([])
        set_api_info("clear(): 已清空所有数据")

    def toggle_empty_table(event):
        if not table_empty_records():
            new_data = [{"id": 3000 + i, "name": f"数据{i + 1}"} for i in range(3)]
            set_table_empty_records(new_data)
            set_empty_info(f"已添加 {len(new_data)} 条数据")
        else:
            set_table_empty_records([])
            set_empty_info("已清空，可再次添加")

    # ===== 1. 入门示例数据 =====
    basic_columns = [
        TableColumn(data_index="name", title="姓名", width=120),
        TableColumn(data_index="age", title="年龄", width=80, align=TableColumnAlign.CENTER),
        TableColumn(data_index="city", title="城市", width=120),
        TableColumn(data_index="score", title="分数", width=80, align=TableColumnAlign.CENTER, sorter=True),
        TableColumn(data_index="grade", title="等级", width=80, align=TableColumnAlign.CENTER),
    ]

    basic_data = [
        {"name": "张三", "age": 25, "city": "北京", "score": 95, "grade": "A"},
        {"name": "李四", "age": 30, "city": "上海", "score": 88, "grade": "B"},
        {"name": "王五", "age": 22, "city": "广州", "score": 92, "grade": "A"},
        {"name": "赵六", "age": 28, "city": "深圳", "score": 78, "grade": "C"},
        {"name": "孙七", "age": 35, "city": "杭州", "score": 85, "grade": "B"},
    ]

    basic_more_data = basic_data + [
        {"name": "周八", "age": 27, "city": "成都", "score": 91, "grade": "A"},
        {"name": "吴九", "age": 32, "city": "武汉", "score": 76, "grade": "C"},
        {"name": "郑十", "age": 26, "city": "南京", "score": 89, "grade": "B"},
    ]

    # ===== 构建界面 =====
    content = Column(
        children=[
            Text(text="Table 虚拟滚动表格完整演示", font_size=24, strong=True),
            SizedBox(height=5),
            Text(text="参考: https://visactor.com/vtable", color="info", font_size=12),
            SizedBox(height=5),
            Text(
                text=(
                    "列类型 | 列宽模式 | 行选择 | 编辑/条件格式/汇总 | 多级表头 | 列拖拽/显隐 | "
                    "水平滚动 | 冻结列 | 多列排序 | 单元格读写 | 延迟构建 | 展开行 | 树形行 | cell_style 扩展样式"
                ),
                color="info",
                font_size=12,
            ),
            SizedBox(height=25),
            # ===== 1. 入门 =====
            Text(text="1  入门：基础表格 / 斑马纹 / 边框", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="columns + data_source 的最简用法", color="info", font_size=12),
            SizedBox(height=10),
            Table(columns=basic_columns, data_source=basic_data, row_height=36, header_height=40),
            SizedBox(height=20),
            Text(text="stripe=True 启用斑马纹", color="info", font_size=12),
            SizedBox(height=10),
            Table(columns=basic_columns, data_source=basic_data, stripe=True, row_height=36, header_height=40),
            SizedBox(height=20),
            Text(text="bordered=True 显示单元格边框", color="info", font_size=12),
            SizedBox(height=10),
            Table(columns=basic_columns, data_source=basic_data, bordered=True, row_height=36, header_height=40),
            SizedBox(height=20),
            Text(text="组合使用：斑马纹 + 边框 + 更多数据（虚拟滚动）", color="info", font_size=12),
            SizedBox(height=10),
            Table(
                columns=basic_columns, data_source=basic_more_data, stripe=True, bordered=True, row_height=36, header_height=40
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 2. 完整特性 =====
            Text(text="2  完整特性演示", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text="cell_type: image/checkbox/radio/progress/link | row_series_number 行序号 | sorter | tooltip | row_key",
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=280,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_full,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Text(text="选择: ", font_size=12, strong=True),
                    Text(text=select_info, font_size=12, color="info"),
                    SizedBox(width=20),
                    Text(text="排序: ", font_size=12, strong=True),
                    Text(text=sort_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=5),
            Row(
                children=[
                    Button(text="清除选择", on_click=clear_selection),
                    SizedBox(width=10),
                    Button(text="获取选中记录", on_click=get_select_records_demo),
                    SizedBox(width=10),
                    Button(text="按key获取记录", on_click=get_record_by_key_demo),
                ],
            ),
            SizedBox(height=6),
            Text(text="提示: 描述列超宽省略，悬停单元格显示完整内容 tooltip", color="secondary", font_size=12),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 3. 列宽模式 =====
            Text(text="3  列宽模式 + 手动调整 + 列宽 API", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text=(
                    "width_mode: auto(城市) / max(描述，封顶170并自动换行) / min(部门，吸收剩余) / fixed | "
                    "auto_wrap_text 自动换行+自动行高 | 拖动标题分割线调整列宽"
                ),
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=260,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_widths,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Button(text="读取列宽", on_click=read_widths),
                    SizedBox(width=8),
                    Button(text="设定列宽", on_click=set_widths),
                    SizedBox(width=8),
                    Button(text="重置列宽", on_click=reset_widths),
                    SizedBox(width=16),
                    Text(text=width_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=16),
            Text(text="容器级 width_mode=adaptive：按列宽比例撑满容器", color="info", font_size=12),
            SizedBox(height=8),
            Container(
                height=200,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_adaptive,
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 4. 响应式数据源 API =====
            Text(text="4  响应式数据源 API（create_signal + setter）", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="data_source 接收 Signal getter，setter 更新后表格自动刷新", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                height=220,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_reactive,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Text(text=api_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Button(text="append", on_click=append_records_demo),
                    SizedBox(width=8),
                    Button(text="insert(2)", on_click=insert_record_demo),
                    SizedBox(width=8),
                    Button(text="delete前2条", on_click=delete_records_demo),
                    SizedBox(width=8),
                    Button(text="update首条", on_click=update_record_demo),
                    SizedBox(width=8),
                    Button(text="切片替换", on_click=set_records_demo),
                    SizedBox(width=8),
                    Button(text="clear", on_click=clear_demo),
                ],
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 5. 空表 / 加载 / 错误三态 =====
            Text(text="5  空数据 / 加载 / 错误三态", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="empty_tip 配置文字和图标；下方按钮演示 loading / error", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                height=180,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_empty,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Button(text="添加/清空数据", on_click=toggle_empty_table),
                    SizedBox(width=8),
                    Button(text="加载态", on_click=lambda e: set_table_empty_state("loading")),
                    SizedBox(width=8),
                    Button(text="错误态", on_click=lambda e: set_table_empty_state("error")),
                    SizedBox(width=8),
                    Button(text="恢复正常", on_click=lambda e: set_table_empty_state("normal")),
                    SizedBox(width=16),
                    Text(text=empty_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 6. 行选择 =====
            Text(text="6  行选择：radio / 受控 / 禁用行 + 行序号列扩展", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text=(
                    "row_selection.type='radio' | selected_row_keys 受控（点击只回调，on_change 回写）| "
                    "get_check_box_props 禁用【已取消】行"
                ),
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=240,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_radio,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Button(text="选中首个可选行", on_click=select_first_enabled),
                    SizedBox(width=8),
                    Button(text="清空选择", on_click=clear_radio),
                    SizedBox(width=16),
                    Text(text=sel_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=16),
            Text(
                text="row_series_number.format/style/header_icon（文本模式：点击行序号不整行高亮）",
                color="info",
                font_size=12,
            ),
            SizedBox(height=8),
            Container(
                height=220,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_series,
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 7. 单元格编辑 + 条件格式化 + 表尾汇总 =====
            Text(text="7  单元格编辑 + 条件格式化 + 表尾汇总", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text=(
                    "双击 / F2 / Enter 编辑，Esc 取消，方向键移动焦点，Ctrl+Z/Y 撤销重做，Ctrl+C/V 或右键菜单复制粘贴 | "
                    "分数数据条 / 进度色阶 / 评级图标集 | 表尾自动求和"
                ),
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=260,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_edit,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Text(text=edit_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 8. 多级表头 =====
            Text(text="8  多级表头", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="header_groups 列分组表头", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                height=240,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_groups,
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 9. 列拖拽排序 + 列显示隐藏 =====
            Text(text="9  列拖拽排序 + 列显示隐藏", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="拖拽列标题改变列顺序 | 切换列显示/隐藏", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                height=240,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_cols,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Button(text="隐藏ID列", on_click=hide_id),
                    SizedBox(width=8),
                    Button(text="显示ID列", on_click=show_id),
                    SizedBox(width=8),
                    Button(text="姓名列移到最前", on_click=move_name_front),
                    SizedBox(width=8),
                    Button(text="重置列顺序", on_click=reset_order),
                    SizedBox(width=8),
                    Button(text="重置数据", on_click=reset_col_data),
                ],
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Text(text=col_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 10. 水平滚动 + 动态行高 =====
            Text(text="10  水平滚动 + 动态行高", font_size=18, strong=True),
            SizedBox(height=8),
            Text(text="Shift+滚轮水平滚动多列表格(25列) | row_height_func 动态行高(隔行高低) | 30行数据", color="info", font_size=12),
            SizedBox(height=10),
            Container(
                height=300,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_hscroll,
            ),
            SizedBox(height=6),
            Text(text="技巧: Shift + 鼠标滚轮可水平滚动 | 行高交替为 30/50/40px", color="info", font_size=12),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 11. 自定义渲染 + 冻结列 =====
            Text(text="11  自定义渲染（返回组件）+ 冻结列", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text="render 回调返回 Container+Text 组件 | frozen_col_count=2 冻结前两列 | 横向滚动查看冻结效果",
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=220,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_custom,
            ),
            SizedBox(height=6),
            Text(text="前2列(ID/姓名)已冻结, 向右滚动时保持可见 | 分数列由 render 返回的组件渲染", color="info", font_size=12),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 12. 多列排序 + 事件 + 单元格读写 =====
            Text(text="12  多列排序 + 事件 + 单元格读写 API", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text=(
                    "multiple_sort 多列排序（姓名列为自定义比较器）| scrollbar_mode='always' | "
                    "on_row_click / on_cell_click / on_row_double_click / on_cell_double_click"
                ),
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=200,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_events,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Text(text=events_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Button(text="读取排序状态", on_click=read_sort_state),
                    SizedBox(width=8),
                    Button(text="读取单元格", on_click=read_cell),
                    SizedBox(width=8),
                    Button(text="写入单元格", on_click=write_cell),
                ],
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 13. row_count + row_builder 延迟构建 =====
            Text(text="13  row_count + row_builder 延迟构建", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text="row_count=500 + row_builder 延迟构建: 只渲染可见行, 适合超大数据集 | scroll_to_row 程序化定位",
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=220,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_lazy,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Button(text="跳到第400行", on_click=scroll_lazy),
                    SizedBox(width=8),
                    Button(text="读取第1行姓名", on_click=lazy_read_cell),
                    SizedBox(width=8),
                    Button(text="回到顶部", on_click=lazy_back_top),
                    SizedBox(width=16),
                    Text(text=lazy_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 14. 展开行 + 行样式 + 右侧冻结 =====
            Text(text="14  展开行 + 行样式 + 右侧冻结 + size", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text=(
                    "点击首列左侧三角展开详情；row_class_name + row_classes 高亮 A 级行；"
                    "最后一列冻结在右侧；size=small 紧凑密度；on_expand 回调"
                ),
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=360,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_expand,
            ),
            SizedBox(height=6),
            Row(
                children=[
                    Button(text="全部展开", on_click=expand_all),
                    SizedBox(width=8),
                    Button(text="全部收起", on_click=collapse_all),
                    SizedBox(width=16),
                    Text(text=expand_info, font_size=12, color="info"),
                ],
            ),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 15. 树形数据行 =====
            Text(text="15  树形数据行（treeData）", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text=(
                    "children 嵌套记录 | 默认展开全部 | 逐层排序 | 点击行或箭头展开 | 级联选择（check_strictly=False，含半选）"
                    "| 全选含折叠子行"
                ),
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=460,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_tree,
            ),
            SizedBox(height=6),
            Text(text=tree_info, color="secondary", font_size=12),
            SizedBox(height=25),
            Divider(),
            SizedBox(height=10),
            # ===== 16. cell_style 扩展样式 =====
            Text(text="16  cell_style 扩展样式（颜色 / 背景 / 字形 / 对齐 / 边框）", font_size=18, strong=True),
            SizedBox(height=8),
            Text(
                text=(
                    "语义色名（primary / success / warning / error 与 *_bg）随主题切换 | "
                    "bg_color / border_color / border_width / border_radius | "
                    "font_size / font_weight / italic / underline / strikeout | align"
                ),
                color="info",
                font_size=12,
            ),
            SizedBox(height=10),
            Container(
                height=220,
                color=Color.from_hex("#FFFFFF"),
                border_radius=8,
                border_color=Color.from_hex("#DCDFE6"),
                border_width=1,
                child=table_cell_style,
            ),
        ],
        spacing=0,
    )

    return Window(
        title="Table 虚拟滚动表格完整演示",
        width=900,
        height=1000,
        children=[
            ListView(padding=20, child=content),
        ],
    )


if __name__ == "__main__":
    print("=" * 60)
    print("Table 虚拟滚动表格完整演示")
    print("参考: https://visactor.com/vtable")
    print("=" * 60)
    print()
    print("  1. 入门：基础表格 / 斑马纹 / 边框 / 组合表格")
    print("  2. 完整特性：列类型 image/checkbox/radio/progress/link + 行序号 + 排序 + tooltip")
    print("  3. 列宽模式：fixed/auto/min/max + 容器级 adaptive + 列宽读写 API")
    print("  4. 响应式数据源 API：create_signal + setter 增/插/删/改/替换/清空")
    print("  5. 空表 / 加载 / 错误三态：empty_tip / loading / error")
    print("  6. 行选择：radio / 受控 / 禁用行 + 行序号 format/style/header_icon")
    print("  7. 单元格编辑 + 条件格式化 + 表尾汇总")
    print("     - 文本/数字/日期编辑 + 校验 + Ctrl+Z/Y 撤销重做 + Ctrl+C/V 复制粘贴")
    print("     - 数据条 / 色阶 / 图标集 + 表尾 auto_sum")
    print("  8. 多级表头：header_groups")
    print("  9. 列拖拽排序 + 列显示隐藏 + 数据重置")
    print(" 10. 水平滚动 + 动态行高：Shift+滚轮水平滚动 / row_height_func")
    print(" 11. 自定义渲染（返回组件）+ 冻结列")
    print(" 12. 多列排序 + scrollbar_mode + 行/单元格单击与双击 + 单元格读写")
    print(" 13. row_count + row_builder 延迟构建 + scroll_to_row")
    print(" 14. 展开行 + 行样式 + 右侧冻结 + size")
    print(" 15. 树形数据行：children 嵌套 + 级联选择 + 折叠全选 + on_tree_expand")
    print(" 16. cell_style 扩展样式：语义色背景 / 边框 / 圆角 / 字体 / 对齐")
    print()
    print("=" * 60)

    window = create_demo_window()
    window.run()
