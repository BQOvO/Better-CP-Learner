# Copyright (C) 2026 BQ
#
# 本文件是「练题台 · Better CP Learner」的一部分。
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
"""布局清理。

页面上常要做「清空一块再重新填」。这里有两个坑：

1. 只调 deleteLater() 不够。它只是把删除排进事件队列，控件这一轮还活着，
   下一次 addWidget 时新旧控件会占同一个位置，视觉上就是文字重影。
   必须先 setParent(None) 让它同步脱离布局。

2. 递归清理时，子布局也要清，否则嵌套进去的控件会漏网。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QLayout, QWidget


def clear_layout(layout: Optional[QLayout]) -> None:
    """清空一个布局里的所有控件（递归处理子布局）。"""
    if layout is None:
        return
    while layout.count():
        item = layout.takeAt(0)
        if item is None:
            continue
        w = item.widget()
        if w is not None:
            _detach(w)
            continue
        child = item.layout()
        if child is not None:
            clear_layout(child)
            child.setParent(None)
            child.deleteLater()
            continue
        spacer = item.spacerItem()
        if spacer is not None:
            del spacer


def _detach(w: QWidget) -> None:
    """同步把控件从父级摘掉，再排队删除。"""
    w.setParent(None)
    w.hide()
    w.deleteLater()
