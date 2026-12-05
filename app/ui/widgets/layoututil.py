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
"""布局清理。

页面上常要做「清空一块再重新填」。这里踩过两个坑，都留了教训：

坑一：只调 deleteLater() 不够。
它只是把删除排进事件队列，控件这一轮还活着，下一次 addWidget 时
新旧控件会占同一个位置，视觉上就是文字重影。必须先 setParent(None)
让它同步脱离布局。

坑二（更要命）：deleteLater 排的队，processEvents() 未必会执行。
实测反复「建 100 个控件 -> 清掉」十轮，存活控件从 101 一路涨到 1001，
内存每轮涨 2MB——因为 DeferredDelete 事件从来没被处理，对象一直挂着。
正确做法是清完之后显式 QuestCoreApplication.sendPostedEvents(
None, QEvent.DeferredDelete)，把队列里那些删除事件当场执行掉。

修好之后同样的循环，存活控件稳定在 1，内存不再涨。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QLayout, QWidget


def clear_layout(layout: Optional[QLayout]) -> None:
    """清空一个布局里的所有控件（递归处理子布局），并当场销毁。

    注意：这里会主动执行 DeferredDelete 事件。如果调用方的父窗口
    正处于奇怪状态（比如还没 show），也没关系，那些对象已经 setParent(None)
    脱离，删掉不影响任何人。
    """
    _clear(layout)
    flush_deletes()


def _clear(layout: Optional[QLayout]) -> None:
    if layout is None:
        return
    while layout.count():
        item = layout.takeAt(0)
        if item is None:
            continue

        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.hide()
            w.deleteLater()
            continue

        child = item.layout()
        if child is not None:
            _clear(child)
            child.setParent(None)
            child.deleteLater()
            continue

        # 弹簧之类的 spacer，Python 侧引用一断就没了
        spacer = item.spacerItem()
        if spacer is not None:
            del spacer


def flush_deletes() -> None:
    """把排队的 deleteLater 事件当场执行掉。

    这一句是关键。少了它，反复刷新页面会一直堆积不可见的控件，
    内存只涨不落。
    """
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def dispose(widget: Optional[QWidget]) -> None:
    """销毁单个控件，同步生效。"""
    if widget is None:
        return
    widget.setParent(None)
    widget.hide()
    widget.deleteLater()
    flush_deletes()
