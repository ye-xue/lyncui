"""Modal 服务（O3.4）

``window.modal`` 是 per-window 的命令式对话框 facade：

- ``confirm`` / ``info`` / ``success`` / ``warning`` / ``error``：
  创建单组件 ``Modal``（modal 层）并返回 ``OverlayHandle``，结果通过
  ``on_ok`` / ``on_cancel`` / ``after_open_change`` 回调；既支持
  ``confirm({"title": ..., "content": ...})`` 单配置对象，也保留关键字调用；
- ``create(child, ...)``：自定义内容对话框（lyncui 扩展，antd Modal.method
  无对应入口），``child`` 优先于 ``content``；
- 与自定义 ``Modal`` 组件共用同一 ``"modal"`` 命名层与 z 序；
- ``owner`` 默认 Window（跨页面）；页面级浮层传 ``owner=page``，页面卸载即销毁。

不引入 asyncio / Future：需要"等待结果"时用回调。
"""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Union

from ...core.logger import logger
from ..core import Component
from ..enums import ButtonColor
from .base import OverlayService

if TYPE_CHECKING:  # pragma: no cover
    from ..feedback.dialog import Modal
    from ..overlay import OverlayHandle

#: 服务层 config 键（单配置对象 / 关键字调用共用）
_CONFIRM_KEYS = {
    "title",
    "content",
    "on_ok",
    "on_cancel",
    "ok_text",
    "cancel_text",
    "ok_type",
    "ok_button_props",
    "cancel_button_props",
    "after_open_change",
    "owner",
}
_SINGLE_KEYS = {
    "title",
    "content",
    "on_ok",
    "ok_text",
    "ok_type",
    "ok_button_props",
    "after_open_change",
    "owner",
}
#: 透传给 Modal 组件的扩展键（lyncui 扩展，不属于 AntD 配置对象）
_MODAL_PASSTHROUGH_KEYS = {"panel_width", "mask_closable", "keyboard", "closable", "footer"}

_CALLBACK_KEYS = {"on_ok", "on_cancel", "after_open_change"}
_DICT_KEYS = {"ok_button_props", "cancel_button_props"}


def _normalize_dialog_config(
    first: Union[str, Mapping, None],
    kwargs: Dict[str, Any],
    *,
    allowed: set,
    method: str,
    default_title: str,
) -> Dict[str, Any]:
    """把「单配置对象」或「位置内容 + 关键字」统一成 config 字典。"""
    if isinstance(first, Mapping):
        config = dict(first)
        config.update(kwargs)
    else:
        config = dict(kwargs)
        if first is not None:
            if "content" in config:
                raise TypeError(f"modal.{method}() 的 content 不能同时作为位置参数与关键字参数传入")
            config["content"] = first
    config.setdefault("content", "")
    config.setdefault("title", default_title)
    config.setdefault("ok_text", "确定")
    if "cancel_text" in allowed:
        config.setdefault("cancel_text", "取消")

    unknown = set(config) - allowed - _MODAL_PASSTHROUGH_KEYS
    if unknown:
        raise ValueError(
            f"modal.{method}() 不支持参数 {sorted(unknown)}，可用: {sorted(allowed)}"
        )
    for key in _CALLBACK_KEYS & set(config):
        if config[key] is not None and not callable(config[key]):
            raise TypeError(f"modal.{method}() 的 {key} 必须是可调用对象")
    for key in _DICT_KEYS & set(config):
        value = config[key]
        if value is not None and not isinstance(value, Mapping):
            raise TypeError(f"modal.{method}() 的 {key} 必须是 dict")
        if isinstance(value, Mapping):
            config[key] = dict(value)
    if config.get("ok_type") is not None:
        config["ok_type"] = Component.convert_enum(config["ok_type"], ButtonColor)
    return config


class ModalService(OverlayService):
    """window 级完整模态服务。"""

    default_layer = "modal"

    def __init__(self, window):
        super().__init__(window)
        self._modals: List["Modal"] = []

    # ==================== 公共 API ====================

    def confirm(
        self,
        content: Union[str, Mapping, None] = None,
        **kwargs,
    ) -> "OverlayHandle":
        """确认框（确认/取消双按钮）。

        支持 ``confirm({"title": ..., "content": ..., "ok_type": "danger"})``
        单配置对象，或 ``confirm("内容", title=..., on_ok=...)`` 关键字调用。
        """
        config = _normalize_dialog_config(
            content, kwargs, allowed=_CONFIRM_KEYS, method="confirm", default_title="确认"
        )
        return self._show("confirm", **config)

    def info(
        self,
        content: Union[str, Mapping, None] = None,
        **kwargs,
    ) -> "OverlayHandle":
        """提示框（单按钮）；支持单配置对象或关键字调用。"""
        config = _normalize_dialog_config(
            content, kwargs, allowed=_SINGLE_KEYS, method="info", default_title="提示"
        )
        return self._show("info", **config)

    def success(
        self,
        content: Union[str, Mapping, None] = None,
        **kwargs,
    ) -> "OverlayHandle":
        """成功提示框（单按钮）；支持单配置对象或关键字调用。"""
        config = _normalize_dialog_config(
            content, kwargs, allowed=_SINGLE_KEYS, method="success", default_title="成功"
        )
        return self._show("success", **config)

    def warning(
        self,
        content: Union[str, Mapping, None] = None,
        **kwargs,
    ) -> "OverlayHandle":
        """警告提示框（单按钮）；支持单配置对象或关键字调用。"""
        config = _normalize_dialog_config(
            content, kwargs, allowed=_SINGLE_KEYS, method="warning", default_title="警告"
        )
        return self._show("warning", **config)

    def error(
        self,
        content: Union[str, Mapping, None] = None,
        **kwargs,
    ) -> "OverlayHandle":
        """错误提示框（单按钮）；支持单配置对象或关键字调用。"""
        config = _normalize_dialog_config(
            content, kwargs, allowed=_SINGLE_KEYS, method="error", default_title="错误"
        )
        return self._show("error", **config)

    def create(
        self,
        child: "Component",
        *,
        title: str = "",
        on_ok: Optional[Callable] = None,
        on_cancel: Optional[Callable] = None,
        after_open_change: Optional[Callable] = None,
        ok_text: str = "确定",
        cancel_text: str = "取消",
        ok_type: Union[ButtonColor, str] = ButtonColor.PRIMARY,
        owner=None,
        **dialog_kwargs,
    ) -> "OverlayHandle":
        """自定义内容对话框（``child`` 优先于 ``content``）。"""
        return self._show(
            "info",
            title=title,
            content="",
            child=child,
            on_ok=on_ok,
            on_cancel=on_cancel,
            after_open_change=after_open_change,
            ok_text=ok_text,
            cancel_text=cancel_text,
            ok_type=ok_type,
            owner=owner,
            **dialog_kwargs,
        )

    # ==================== 内部 ====================

    def _show(
        self,
        modal_type: str,
        *,
        title: str,
        content: str = "",
        child: Optional["Component"] = None,
        on_ok: Optional[Callable] = None,
        on_cancel: Optional[Callable] = None,
        after_open_change: Optional[Callable] = None,
        ok_text: str = "确定",
        cancel_text: str = "取消",
        ok_type: Union[ButtonColor, str] = ButtonColor.PRIMARY,
        ok_button_props: Optional[Dict[str, Any]] = None,
        cancel_button_props: Optional[Dict[str, Any]] = None,
        owner=None,
        **dialog_kwargs,
    ) -> "OverlayHandle":
        if self._disposed:
            raise RuntimeError("ModalService is disposed; window is closing or closed")
        from ..feedback.dialog import Modal
        from ..overlay.component import schedule_overlay_destroy

        service = self

        def _wrapped_after_open_change(is_open: bool) -> None:
            if is_open:
                return
            # 先清账本 / 排期销毁，再回调用户：用户回调抛异常也不会留下僵尸条目
            service._forget(modal)
            schedule_overlay_destroy(self.window, modal)
            if after_open_change is not None:
                try:
                    after_open_change(False)
                except Exception:
                    logger.exception("ModalService.after_open_change 回调异常")

        modal = Modal(
            layer=self.default_layer,
            title=title,
            content=content,
            child=child,
            type=modal_type,
            ok_text=ok_text,
            cancel_text=cancel_text,
            ok_type=ok_type,
            ok_button_props=ok_button_props,
            cancel_button_props=cancel_button_props,
            on_ok=on_ok,
            on_cancel=on_cancel,
            after_open_change=_wrapped_after_open_change,
            **dialog_kwargs,
        )
        self._modals.append(modal)
        return self.adopt(modal, layer=self.default_layer, owner=owner)

    def _forget(self, dialog: "Modal") -> None:
        try:
            self._modals.remove(dialog)
        except ValueError:
            pass

    def on_dispose(self) -> None:
        for dialog in list(self._modals):
            self.dispose(dialog)
        self._modals.clear()


__all__ = ["ModalService"]
