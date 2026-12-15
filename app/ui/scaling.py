# Copyright (C) 2026 BQ
#
# 本文件是「Better CPP Learner」的一部分。
#
# 本项目是自由软件：你可以依据 GNU Affero 通用公共许可证（AGPL-3.0）
# 的条款重新分发和/或修改它，无论是许可证的第 3 版，还是（按你的选择）
# 任何更新的版本。
#
# 本项目基于「有用」的希望分发，但不提供任何担保，甚至不包含适销性
# 或特定用途适用性的默示担保。详见 GNU Affero 通用公共许可证。
#
# 你应该已经随本项目收到了 GNU Affero 通用公共许可证的副本。
# 如果没有，见 <https://www.gnu.org/licenses/>。
"""界面缩放。

Qt 没有「全局缩放因子」这种开关，得自己算。这里的做法：

1. 基准字号 BASE_PT，按缩放比例算出实际字号，用 app.setFont() 全局生效；
2. 样式表生成时所有 px 尺寸乘上比例；
3. 窗口初始尺寸也乘比例。

为什么不动 QApplication.setAttribute(AA_EnableHighDpiScaling)：
那个是处理系统 DPI 的，跟我们自己的缩放是两回事，混在一起会二次放大。

缩放取值限制在 0.8~1.6 之间，太小字糊、太大一个窗口放不下两栏。
"""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

# 基准字号（点）。13px ≈ 9.75pt，取 10pt 让中文行距舒服一点
BASE_PT = 10.0

# 允许的缩放范围
MIN_SCALE = 0.8
MAX_SCALE = 1.6

_current = 1.0


def clamp(scale: float) -> float:
    try:
        s = float(scale)
    except (TypeError, ValueError):
        return 1.0
    if s <= 0:
        return 1.0
    return max(MIN_SCALE, min(MAX_SCALE, s))


def current() -> float:
    return _current


def px(value: float) -> int:
    """把一个设计稿上的 px 换算成当前缩放下的 px。"""
    return max(1, int(round(value * _current)))


def apply_to(app: QApplication, scale: float) -> float:
    """设定缩放并应用到全局字体。返回实际生效的值。"""
    global _current
    _current = clamp(scale)

    font = QFont(app.font())
    font.setFamily("Microsoft YaHei UI")
    font.setPointSizeF(BASE_PT * _current)
    app.setFont(font)
    return _current


def scaled_stylesheet(builder, palette) -> str:
    """生成样式表，顺便把里面的 px 数字按比例放大。

    做法是在生成后做一次正则替换：`12px` -> `int(12*scale)px`。
    比起把每个数字都改成 px(12)，这样改动面小得多，也不用动所有页面。

    有几种 px 不放大：
      - border / outline 的 1px、2px、3px（细线放大反而糊）
      - 已经处理过的
    """
    import re

    css = builder(palette)
    if abs(_current - 1.0) < 0.01:
        return css

    def repl(m: "re.Match[str]") -> str:
        num = int(m.group(1))
        # 细线保持原样，放大后边框会变粗、圆角会怪
        if num <= 3:
            return m.group(0)
        return f"{max(1, int(round(num * _current)))}px"

    return re.sub(r"\b(\d+)px\b", repl, css)
