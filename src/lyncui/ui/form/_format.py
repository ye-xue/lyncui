"""日期时间格式 token 与 strftime 的双向转换工具。"""

import re
import unicodedata
from datetime import datetime
from typing import Dict, Optional, Sequence

_FORMAT_TOKEN_RE = re.compile(r"YYYY|YY|MM|DD|HH|hh|mm|ss|A|a|H|h|m|s|M|D")

_TOKEN_TO_STRFTIME: Dict[str, str] = {
    "YYYY": "%Y",
    "YY": "%y",
    "MM": "%m",
    "M": "%m",
    "DD": "%d",
    "D": "%d",
    "HH": "%H",
    "H": "%H",
    "hh": "%I",
    "h": "%I",
    "mm": "%M",
    "m": "%M",
    "ss": "%S",
    "s": "%S",
    "A": "%p",
    "a": "%p",
}


def format_to_strftime(fmt: str) -> str:
    """antd 风格日期时间格式 → Python strftime 格式。

    已含 ``%`` 的格式视为 strftime 原生格式直接返回（兼容旧用法）；
    未识别的字符（分隔符、字面文本）原样保留。单次正则替换避免
    ``MM`` → ``%m`` 后被再次匹配为 ``m`` 的二次转换问题。
    """
    if "%" in fmt:
        return fmt
    return _FORMAT_TOKEN_RE.sub(lambda match: _TOKEN_TO_STRFTIME[match.group()], fmt)


def parse_with_format(text: str, fmt: str, fallbacks: Sequence[str] = ()) -> Optional[datetime]:
    """按 format（含回退格式）解析日期时间字符串，全部失败返回 None。

    解析前做 NFKC 归一化，使中文输入法下的全角数字 / 冒号 / 短横线等
    可直接参与解析（如 ``２０２４－０６－１５``）。
    """
    value = unicodedata.normalize("NFKC", text).strip()
    if not value:
        return None
    for pattern in (format_to_strftime(fmt), *fallbacks):
        try:
            return datetime.strptime(value, pattern)
        except ValueError:
            continue
    return None


__all__ = ["format_to_strftime", "parse_with_format"]
