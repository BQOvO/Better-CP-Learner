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
"""右下角的小提示条。

为什么要自己写一个
------------------
QMessageBox 是模态的，挡着人必须先点「确定」才能继续。设个比赛提醒、
记一题这类操作，结果应该「看一眼就知道」，不该多一次点击。
QToolTip 又太弱，几秒就没了而且不能堆叠。

所以做一个贴在主窗口右下角的浮层：淡入、停 2.5 秒、淡出。不挡操作。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import (
    QEasingCurve, QPoint, QPropertyAnimation, Qt, QTimer,
)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget

from app.ui.theme import RADIUS, SIZE, SPACE, P

# 同时最多堆几条
MAX_STACK = 3
# 每条停留多久（毫秒）
DWELL_MS = 2600
# 淡入淡出时长
FADE_MS = 180


class Toast(QLabel):
    """一条提示。"""

    def __init__(self, text: str, kind: str, parent: QWidget) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignCenter)
        self.setMaximumWidth(420)

        color = {"ok": P.ok, "warn": P.warn}.get(kind, P.accent)
        bg = {"ok": P.ok_bg, "warn": P.warn_bg}.get(kind, P.accent_bg)
        self.setStyleSheet(f"""
            QLabel {{
                background: {bg};
                color: {color};
                border: 1px solid {color};
                border-radius: {RADIUS.SM}px;
                padding: {SPACE.MD}px {SPACE.LG}px;
                font-size: {SIZE.CAPTION}px;
            }}
        """)
        self.adjustSize()

        self._fx = QGraphicsOpacityEffect(self)
        self._fx.setOpacity(0.0)
        self.setGraphicsEffect(self._fx)

    def fade_in(self) -> None:
        self._anim = QPropertyAnimation(self._fx, b"opacity", self)
        self._anim.setDuration(FADE_MS)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.start()

    def fade_out(self, on_done) -> None:
        self._anim = QPropertyAnimation(self._fx, b"opacity", self)
        self._anim.setDuration(FADE_MS)
        self._anim.setStartValue(self._fx.opacity())
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(QEasingCurve.InCubic)
        self._anim.finished.connect(on_done)
        self._anim.start()


class ToastHost:
    """管理一叠提示，负责摆位置和回收。"""

    def __init__(self, window: QWidget) -> None:
        self.window = window
        self._items: list[Toast] = []

    def show(self, text: str, kind: str = "info") -> None:
        if not text:
            return
        # 太多就把最老的赶走
        while len(self._items) >= MAX_STACK:
            oldest = self._items.pop(0)
            oldest.deleteLater()

        t = Toast(text, kind, self.window)
        self._items.append(t)
        self._reposition()
        t.show()
        t.raise_()
        t.fade_in()

        QTimer.singleShot(DWELL_MS, lambda: self._dismiss(t))

    def _dismiss(self, t: Toast) -> None:
        if t not in self._items:
            return
        self._items.remove(t)

        def done() -> None:
            t.deleteLater()
            self._reposition()

        t.fade_out(done)

    def _reposition(self) -> None:
        """从右下角往上摞。"""
        margin = SPACE.XXL
        y = self.window.height() - margin
        for t in reversed(self._items):
            if not t.isVisible():
                t.adjustSize()
            w = min(t.sizeHint().width(), 420)
            h = t.sizeHint().height()
            x = self.window.width() - w - margin
            y -= h
            t.setGeometry(QPoint(x, y).x(), QPoint(x, y).y(), w, h)
            y -= SPACE.MD
