"""布局对齐数学共享工具。"""


def align_offset(container_size: float, child_size: float, factor: float) -> float:
    """3/9 点对齐偏移。

    factor：0 = 起端、0.5 = 居中、1 = 末端。
    居中用整除保持整数像素居中（与历史行为一致）。
    """
    if factor == 0.5:
        return (container_size - child_size) // 2
    return (container_size - child_size) * factor
