#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Form 表单体系演示

同一张 ``Form(label_width="auto")`` 中同时演示所有输入组件：
标签列自动取最宽标签（含必填星号、冒号与间距），各控件左缘对齐；
提交 / 重置展示值收集与校验，顶部按钮可切换自动 / 固定 / 顶部标签布局。
"""

from datetime import date, time

from tiny_gui import create_signal
from tiny_gui.ui import (
    Button,
    Calendar,
    Cascader,
    Checkbox,
    CheckboxGroup,
    Column,
    DatePicker,
    Form,
    FormItem,
    Input,
    InputNumber,
    ListView,
    Radio,
    RadioButton,
    RadioGroup,
    RangePicker,
    Rate,
    Row,
    Segmented,
    SegmentedOption,
    Select,
    SizedBox,
    Slider,
    Switch,
    Text,
    TimePanel,
    TimePicker,
    Transfer,
    TransferItem,
    TreeSelect,
    Upload,
    Window,
    use_form,
)
from tiny_gui.ui.display.tree import TreeNode

REGION_OPTIONS = [
    {
        "label": "浙江",
        "value": "zj",
        "children": [
            {"label": "杭州", "value": "hz", "children": [{"label": "西湖区", "value": "xh", "is_leaf": True}]},
            {"label": "宁波", "value": "nb", "children": [{"label": "海曙区", "value": "hs", "is_leaf": True}]},
        ],
    },
    {
        "label": "江苏",
        "value": "js",
        "children": [
            {"label": "南京", "value": "nj", "children": [{"label": "鼓楼区", "value": "gl", "is_leaf": True}]},
        ],
    },
]

ORG_TREE = [
    TreeNode(
        title="华东大区",
        key="east",
        children=[
            TreeNode(title="上海办事处", key="sh"),
            TreeNode(title="杭州办事处", key="hz"),
        ],
    ),
    TreeNode(title="华南大区", key="south", children=[TreeNode(title="深圳办事处", key="sz")]),
]


def create_demo_window():
    form = use_form()
    result, set_result = create_signal("尚未提交")
    layout_mode, set_layout_mode = create_signal("auto")

    # 值回调：业务载荷是值，仅更新页面状态提示；表单值由 FormItem 统一汇总到 form.values
    def record(label):
        return lambda value, *rest: set_result(f"{label} = {value!r}")

    def collect_upload(files):
        set_result(f"附件：{len(files)} 个文件" if files else "附件：已清空")

    upload = Upload(
        accept=".png,.pdf,.txt",
        max_size=5 * 1024 * 1024,
        button_text="点击选择或拖入文件（可选 .png / .pdf / .txt）",
        on_change=collect_upload,
    )

    items = [
        FormItem(
            name="username",
            label="用户名",
            rules=[
                {"required": True, "message": "请输入用户名"},
                {"pattern": r"^[a-zA-Z0-9_]{3,}$", "message": "至少 3 位字母、数字或下划线"},
            ],
            child=Input(placeholder="请输入用户名", allow_clear=True),
        ),
        FormItem(
            name="password",
            label="密码",
            rules=[{"required": True, "message": "请输入密码"}, {"min": 6, "message": "密码至少 6 位"}],
            child=Input(placeholder="请输入密码", type="password", allow_clear=True, visibility_toggle=True),
        ),
        FormItem(
            name="confirm",
            label="确认密码",
            dependencies=["password"],
            rules=[
                {"required": True, "message": "请再次输入密码"},
                {
                    "validator": lambda value: (
                        None if value == form.get_field_value("password") else "两次输入的密码不一致"
                    )
                },
            ],
            child=Input(placeholder="请再次输入密码", type="password"),
        ),
        FormItem(
            name="bio",
            label="个人简介（多行）",
            child=Input(
                placeholder="请输入多行文本，自动高度 2~4 行",
                type="textarea",
                auto_size={"min_rows": 2, "max_rows": 4},
            ),
        ),
        FormItem(
            name="email",
            label="邮箱",
            rules=[{"type": "email", "message": "邮箱格式不正确"}],
            extra="选填，用于接收通知；其余字段按需体验",
            child=Input(placeholder="name@example.com"),
        ),
        FormItem(
            name="age",
            label="年龄（InputNumber）",
            rules=[{"required": True, "message": "请输入年龄"}, {"min": 18, "message": "年龄至少 18 岁"}],
            child=InputNumber(value=18, min=0, max=120, step=1, controls=True, on_change=record("年龄")),
        ),
        FormItem(
            name="volume",
            label="音量（Slider）",
            child=Slider(
                value=40,
                min=0,
                max=100,
                step=5,
                show_value=True,
                on_change=record("音量"),
            ),
        ),
        FormItem(
            name="notify",
            label="通知开关（Switch）",
            child=Switch(checked=True, text="接收邮件通知", on_change=record("通知开关")),
        ),
        FormItem(
            name="agree",
            label="协议勾选（Checkbox）",
            # Checkbox.value 是选项标识字符串；布尔勾选态是 checked，需显式指定
            value_prop="checked",
            rules=[{"validator": lambda value: None if value is True else "请先勾选同意协议"}],
            child=Checkbox(text="我已阅读并同意用户协议", on_change=record("同意协议")),
        ),
        FormItem(
            name="hobbies",
            label="兴趣爱好（CheckboxGroup）",
            child=CheckboxGroup(
                options=["阅读", "音乐", "运动", "旅行"],
                value=["阅读"],
                cross_axis_align="start",
                on_change=record("兴趣爱好"),
            ),
        ),
        FormItem(
            name="gender",
            label="性别（Radio）",
            child=RadioGroup(
                value="female",
                children=[
                    Radio(text="男", value="male"),
                    Radio(text="女", value="female"),
                    Radio(text="保密", value="secret", disabled=True),
                ],
                cross_axis_align="start",
                on_change=record("性别"),
            ),
        ),
        FormItem(
            name="city_button",
            label="城市（RadioButton）",
            child=RadioGroup(
                value="bj",
                option_type="button",
                children=[
                    RadioButton(text="北京", value="bj"),
                    RadioButton(text="上海", value="sh"),
                ],
                cross_axis_align="start",
                on_change=record("城市按钮"),
            ),
        ),
        FormItem(
            name="role",
            label="角色（Select）",
            rules=[{"required": True, "message": "请选择角色"}],
            child=Select(
                options=[
                    {"label": "管理员", "value": "admin"},
                    {"label": "普通用户", "value": "user"},
                    {"label": "访客", "value": "guest"},
                ],
                placeholder="请选择角色",
                allow_clear=True,
                on_change=record("角色"),
            ),
        ),
        FormItem(
            name="score",
            label="满意度（Rate）",
            child=Rate(value=3.5, allow_half=True, on_change=record("评分")),
        ),
        FormItem(
            name="view",
            label="周期（Segmented）",
            child=Segmented(
                options=[
                    SegmentedOption(label="日", value="day"),
                    SegmentedOption(label="周", value="week"),
                    SegmentedOption(label="月", value="month"),
                ],
                value="week",
                block=True,
                on_change=record("周期"),
            ),
        ),
        FormItem(
            name="birthday",
            label="生日（DatePicker）",
            child=DatePicker(placeholder="选择日期", allow_clear=True, on_change=record("生日")),
        ),
        FormItem(
            name="meeting",
            label="会议时间（DatePicker + show_time）",
            child=DatePicker(
                show_time=True,
                value="2024-06-15 13:45:30",
                need_confirm=True,
                placeholder="选择日期时间",
                on_change=record("会议时间"),
            ),
        ),
        FormItem(
            name="period",
            label="统计周期（RangePicker）",
            child=RangePicker(
                presets=[{"label": "本月", "value": (date(2026, 12, 1), date(2026, 12, 17))}],
                placeholder=("开始日期", "结束日期"),
                on_change=lambda start, end: set_result(f"统计周期：{start} ~ {end}"),
            ),
        ),
        FormItem(
            name="remind_at",
            label="提醒时间（TimePicker）",
            child=TimePicker(
                value="09:30:00",
                placeholder="请选择时间",
                format="HH:mm:ss",
                minute_step=15,
                on_change=record("提醒时间"),
            ),
        ),
        FormItem(
            name="region",
            label="所在地区（Cascader）",
            child=Cascader(
                options=REGION_OPTIONS,
                placeholder="请选择省 / 市 / 区",
                allow_clear=True,
                show_search=True,
                on_change=record("所在地区"),
            ),
        ),
        FormItem(
            name="office",
            label="办事处（TreeSelect）",
            child=TreeSelect(
                tree_data=ORG_TREE,
                placeholder="请选择办事处",
                allow_clear=True,
                show_search=True,
                default_expand_all=True,
                on_change=record("办事处"),
            ),
        ),
        FormItem(
            name="permissions",
            label="权限（Transfer）",
            value_prop="target_keys",
            child=Transfer(
                data_source=[
                    TransferItem("read", "查看权限"),
                    TransferItem("write", "编辑权限"),
                    TransferItem("delete", "删除权限"),
                    TransferItem("admin", "管理权限", disabled=True),
                ],
                target_keys=["read"],
                titles=("可选权限", "已选权限"),
            ),
        ),
        FormItem(
            name="attachments",
            label="资料上传（Upload）",
            value_prop="file_list",
            child=upload,
        ),
        FormItem(
            name="inline_date",
            label="内联月历（Calendar）",
            child=Calendar(value=date(2024, 6, 15), on_change=record("月历")),
        ),
        FormItem(
            name="inline_time",
            label="时间列面板（TimePanel）",
            child=TimePanel(value=time(13, 45, 0), format="HH:mm:ss", on_change=record("时间列")),
        ),
    ]

    form_panel = Form(
        form=form,
        label_width=layout_mode,
        initial_values={"username": "admin", "role": "admin"},
        on_values_change=lambda changed, values: set_result(f"已修改：{changed}"),
        on_finish=lambda values: set_result(f"提交成功：{len(values)} 个字段已收集"),
        on_finish_failed=lambda errors: set_result(f"校验失败：{errors}"),
        children=items,
    )

    actions = Row(
        children=[
            Button(text="提交", type="primary", on_click=lambda e: form_panel.submit()),
            Button(text="重置", on_click=lambda e: (form.reset_fields(), set_result("已重置"))),
            Button(text="清空附件", on_click=lambda e: (upload.clear(), set_result("附件已清空"))),
            SizedBox(width=8),
            Text(text=result),
        ],
        spacing=8,
    )

    intro = Column(
        children=[
            Text(text="Form 表单体系 · 全量输入组件演示", font_size=24, strong=True),
            Text(
                text=(
                    "所有输入组件同处一张 Form(label_width=\"auto\")：列宽自动取最宽标签，"
                    "同时计入必填星号、冒号与间距，控件左缘对齐。"
                ),
                color="info",
                font_size=14,
                wrap=True,
            ),
            Text(
                text="布局切换（响应式绑定 form_panel.label_width）：",
                font_size=14,
                color="secondary",
            ),
            Row(
                children=[
                    Button(text="自动（auto）", size="small", on_click=lambda e: set_layout_mode("auto")),
                    Button(text="固定 96px", size="small", on_click=lambda e: set_layout_mode(96)),
                    Button(text="顶部标签（None）", size="small", on_click=lambda e: set_layout_mode(None)),
                ],
                spacing=8,
            ),
        ],
        spacing=8,
        cross_axis_align="start",
    )

    content = Column(
        children=[intro, SizedBox(height=12), form_panel, actions, SizedBox(height=32)],
        spacing=12,
        cross_axis_align="stretch",
    )

    window = Window(
        title="Form 表单体系演示 · 全量输入组件",
        width=900,
        height=960,
        children=[ListView(padding=24, child=content)],
    )
    return window


if __name__ == "__main__":
    print("=" * 70)
    print("Form 表单体系演示 · 全量输入组件 + label_width 自动最宽标签")
    print("=" * 70)
    print("演示内容：")
    print("  1. label_width='auto'：同一表单内同时演示全部输入组件，自动最宽标签列")
    print("  2. Input / InputNumber / Slider / Switch / Checkbox / Radio / Select / Rate / Segmented")
    print("  3. DatePicker / TimePicker / RangePicker / Cascader / TreeSelect / Transfer / Upload")
    print("  4. Calendar / TimePanel 内联面板；提交 / 重置与布局切换按钮")
    print("=" * 70)
    create_demo_window().run()
