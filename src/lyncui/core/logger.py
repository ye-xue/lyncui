"""
LyncUI 日志配置
提供统一的日志记录接口，替代 print 语句
"""

import logging

logger = logging.getLogger("lyncui")

if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(name)s] %(levelname)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.WARNING)
