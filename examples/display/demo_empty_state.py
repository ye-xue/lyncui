#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""空 / 加载 / 错误三态演示。

- 1 ListView 空状态：复用统一 ``Empty``，支持「新建 / 清空」验证空态自动显隐；
- 2 Tree 空状态；
- 3 数据组件三态（审计 P0）：Chart / Table 的空态、加载（Spin）、错误（Alert + 重试），
  Transfer / Select / TreeSelect 的空态，全部走 ``ui/_empty_state`` 共享实现。
"""

from lyncui.ui import (
    Button,
    Chart,
    Column,
    Empty,
    ListView,
    Row,
    Select,
    SizedBox,
    Spacer,
    Table,
    Tag,
    Text,
    Transfer,
    Tree,
    TreeSelect,
    Window,
)
from lyncui.ui.display.virtual_table import TableColumn


def create_demo_window():
    projects = []
    next_index = 0
    holder = {}

    status = Text(text="当前 0 个项目，列表显示空状态", font_size=14)

    def on_create(event):
        nonlocal next_index
        project_list = holder["list"]
        next_index += 1
        row = Row(
            padding=8,
            children=[
                Text(text=f"项目 {next_index:02d}", strong=True),
                Spacer(),
                Tag(text="进行中", color="success"),
            ],
        )
        projects.append(row)
        project_list.add_child(row)
        project_list.request_layout()
        status.text = f"已新建 {len(projects)} 个项目，空状态已隐藏"

    def on_clear(event):
        nonlocal next_index
        project_list = holder["list"]
        if not projects:
            status.text = "当前没有项目，无需清空"
            return
        for row in projects:
            project_list.remove_child(row)
        projects.clear()
        next_index = 0
        project_list.request_layout()
        status.text = "项目已清空，空状态重新出现"

    empty_state = Empty(
        description="暂无项目",
        details="创建第一个项目开始使用",
        children=[Button(text="新建项目", type="primary", on_click=on_create)],
    )

    project_list = ListView(spacing=4, empty=empty_state)
    holder["list"] = project_list

    # ===== 3 数据组件三态（P0：F-CHART-01 / F-TB-01..03 / F-TR-01 / F-SEL-01）=====
    state_status = Text(text="数据组件三态：空态给原因 + 下一步，加载用 Spin，错误用 Alert + 重试", font_size=14)

    chart_empty = Chart(type="bar", data=[], labels=[])
    chart_loading = Chart(type="line", data=[], loading=True)
    chart_error = Chart(type="line", data=[], error="图表数据加载失败")

    def on_chart_retry(event):
        chart_error.error = None
        chart_error.data = [12, 18, 9, 15]
        chart_error.labels = ["一", "二", "三", "四"]
        state_status.text = "图表重试成功：错误态消失并恢复数据"

    chart_error.on_retry = on_chart_retry

    columns = [
        TableColumn(data_index="id", title="ID", width=70),
        TableColumn(data_index="name", title="名称", width=120),
    ]
    table_empty = Table(columns=columns, data_source=[])
    table_loading = Table(columns=columns, data_source=[], loading=True)
    table_error = Table(
        columns=columns,
        data_source=[],
        error="表格数据加载失败",
        on_retry=lambda e: setattr(table_error, "error", None),
    )

    return Window(
        title="空/加载/错误三态演示",
        width=860,
        height=760,
        children=[
            ListView(
                padding=20,
                child=Column(
                    children=[
                        Text(text="空 / 加载 / 错误三态演示", font_size=24, strong=True),
                        SizedBox(height=5),
                        Text(
                            text="ListView / Tree 复用 Empty；Chart / Table / Transfer / Select 接入共享三态",
                            color="info",
                            font_size=14,
                        ),
                        SizedBox(height=24),
                        Text(text="1  ListView 空状态", font_size=18, strong=True),
                        SizedBox(height=8),
                        SizedBox(height=240, child=project_list),
                        SizedBox(height=8),
                        Row(spacing=12, children=[status, Button(text="清空项目", on_click=on_clear)]),
                        SizedBox(height=28),
                        Text(text="2  Tree 空状态", font_size=18, strong=True),
                        SizedBox(height=8),
                        SizedBox(height=160, child=Tree(tree_data=[], empty=Empty(description="暂无树节点"))),
                        SizedBox(height=28),
                        Text(text="3  数据组件三态（Chart / Table / Transfer / Select）", font_size=18, strong=True),
                        SizedBox(height=6),
                        state_status,
                        SizedBox(height=12),
                        Text(text="3.1 Chart：空态 / 加载 / 错误 + 重试", font_size=14, strong=True),
                        SizedBox(height=8),
                        Row(
                            spacing=12,
                            children=[
                                SizedBox(width=240, height=160, child=chart_empty),
                                SizedBox(width=240, height=160, child=chart_loading),
                                SizedBox(width=240, height=160, child=chart_error),
                            ],
                        ),
                        SizedBox(height=16),
                        Text(text="3.2 Table：空态 / 加载 / 错误", font_size=14, strong=True),
                        SizedBox(height=8),
                        Row(
                            spacing=12,
                            children=[
                                SizedBox(width=240, height=180, child=table_empty),
                                SizedBox(width=240, height=180, child=table_loading),
                                SizedBox(width=240, height=180, child=table_error),
                            ],
                        ),
                        SizedBox(height=16),
                        Text(text="3.3 Transfer 双面板空态", font_size=14, strong=True),
                        SizedBox(height=8),
                        SizedBox(
                            height=220,
                            child=Transfer(
                                data_source=[],
                                target_keys=[],
                                empty_tip={"text": "暂无可选数据", "details": "请先创建数据源"},
                            ),
                        ),
                        SizedBox(height=16),
                        Text(text="3.4 Select / TreeSelect 空下拉（点击触发器查看空态）", font_size=14, strong=True),
                        SizedBox(height=8),
                        Row(
                            spacing=12,
                            children=[
                                SizedBox(width=240, child=Select(options=[], placeholder="暂无选项")),
                                SizedBox(width=240, child=TreeSelect(tree_data=[], placeholder="暂无节点")),
                            ],
                        ),
                        SizedBox(height=24),
                    ]
                ),
            )
        ],
    )


if __name__ == "__main__":
    print("=" * 70)
    print("-> 空/加载/错误三态演示")
    print("=" * 70)
    create_demo_window().run()
