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
"""通用小部件。"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.theme import P


class Card(QFrame):
    """带左边一条渐变色竖线的卡片，跟原型一致。

    外观走全局样式表（QFrame#card），不在这里 setStyleSheet，
    否则换主题时卡片底色还是旧配色。
    """

    def __init__(self, title: str = "", value: str = "",
                 note: str = "", note_color: str = "",
                 accent: Optional[str] = None,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._accent = accent or P.accent
        self.setObjectName("card")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(17, 14, 16, 14)
        lay.setSpacing(0)

        self.lab = QLabel(title)
        self.lab.setProperty("cls", "dimtext")
        lay.addWidget(self.lab)
        lay.addSpacing(8)

        self.val = QLabel(value)
        self.val.setProperty("cls", "cardvalue")
        lay.addWidget(self.val)
        lay.addSpacing(7)

        self.note = QLabel(note)
        self.note.setProperty("cls", "dimtext")
        lay.addWidget(self.note)

    def set_value(self, value: str) -> None:
        self.val.setText(value)

    def set_note(self, note: str, color: str = "") -> None:
        self.note.setText(note)
        if color:
            # 只有需要动态颜色时才用 setStyleSheet
            self.note.setStyleSheet(f"color:{color}; font-size:11px;")
        else:
            self.note.setStyleSheet("")

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(self._accent)))
        # 左边一条 3px 的竖线，圆角只在上方
        painter.drawRoundedRect(QRectF(1, 1, 3, self.height() * 0.55), 1.5, 1.5)
        painter.end()


class VerdictBadge(QWidget):
    """状态小方块：AC / WA / TLE / RE / 未提交。"""

    def __init__(self, verdict: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._verdict = verdict
        self.setFixedSize(38, 22)

    def set_verdict(self, verdict: str) -> None:
        self._verdict = verdict
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0, 0, self.width(), self.height())

        v = self._verdict
        if not v:
            painter.setBrush(Qt.NoBrush)
            pen = QPen(QColor("#cdd5e0"), 1, Qt.DashLine)
            painter.setPen(pen)
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
            painter.setPen(QColor(P.dim2))
            f = QFont(painter.font())
            f.setPointSize(7)
            painter.setFont(f)
            painter.drawText(rect, Qt.AlignCenter, "未提交")
            painter.end()
            return

        label, fg, bg = cfg.VERDICT_STYLE.get(v, (v, P.dim, P.panel2))
        c = QColor(bg)

        painter.setBrush(QBrush(c))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(rect, 5, 5)

        painter.setPen(QColor(fg))
        f = QFont(painter.font())
        f.setPointSize(7)
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(rect, Qt.AlignCenter, label)
        painter.end()


class OjChip(QLabel):
    """洛谷 / CF 的小标签。"""

    def __init__(self, oj: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        text = "洛" if oj == "luogu" else "CF"
        color = P.luogu if oj == "luogu" else P.cf
        self.setText(text)
        self.setFixedSize(15, 15)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet(
            f"background:{color}; color:#fff; border-radius:3px;"
            f"font-size:8px; font-weight:700;"
        )


class ClickableRow(QFrame):
    """可点击的一行，点击后发 clicked 信号。"""

    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self._hover = False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._hover:
            painter.setBrush(QBrush(QColor(P.panel3)))
            painter.setPen(Qt.NoPen)
            painter.drawRect(self.rect())
        painter.end()
        super().paintEvent(event)


class HLine(QFrame):
    """一条细分隔线。

    两个坑：

    1. 默认参数不能写成 `color: str = P.line2`——那会在**函数定义时**就
       把颜色定死成当时那个主题的值，切到深色后还是浅色那条线的颜色。
       所以默认给 None，运行时再取。

    2. 别写 `background:`。QFrame 设了样式表背景后，Qt 会给它填一块不透明
       矩形；深色主题下全局 QWidget 背景是近黑，结果这条 1px 线看起来像
       一道黑杠。画边框（border-top）没有这个问题——边框只描边，不填底。
    """

    def __init__(self, color: Optional[str] = None,
                 parent: Optional[QWidget] = None,
                 margin: int = 0) -> None:
        super().__init__(parent)
        self.setFixedHeight(1)
        self._color = color
        self._margin = margin
        self._apply()

    def _apply(self) -> None:
        c = self._color or P.line2
        # margin 让线不顶到卡片边缘。卡片有 12px 圆角，线画满的话
        # 会从圆弧里伸出去，看着像卡片漏了。
        m = self._margin
        self.setStyleSheet(
            f"QFrame {{ background: transparent; border: none;"
            f" border-top: 1px solid {c};"
            f" margin-left: {m}px; margin-right: {m}px; }}")

    def restyle(self) -> None:
        """换主题后重新上色。"""
        self._apply()


class SectionTitle(QWidget):
    """面板标题：左边文字，右边可以挂个小标签。"""

    def __init__(self, text: str, tag: str = "",
                 right: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        self.title = QLabel(text)
        self.title.setStyleSheet(
            f"color:{P.dim}; font-size:12px; font-weight:500; letter-spacing:.5px;"
        )
        lay.addWidget(self.title)

        if tag:
            self.tag = QLabel(tag)
            self.tag.setStyleSheet(
                f"background:{P.panel2}; color:{P.accent}; font-size:10px;"
                f"padding:2px 7px; border-radius:4px;"
            )
            lay.addWidget(self.tag)
        lay.addStretch(1)

        if right:
            self.right = QLabel(right)
            self.right.setStyleSheet(f"color:{P.dim2}; font-size:11px;")
            lay.addWidget(self.right)


class Panel(QFrame):
    """一个面板容器，统一圆角和内边距。

    外观走全局样式表（QFrame#panel），换主题时自动跟着变。
    """

    def __init__(self, parent: Optional[QWidget] = None,
                 padding: int = 16) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(12)


def make_label(text: str, color: str = "", size: int = 12,
               bold: bool = False) -> QLabel:
    """建一个标签。

    color 留空表示用全局样式表里的默认色（跟着主题走）；
    只有需要动态颜色（比如通过率按比例变色）时才传。
    """
    lab = QLabel(text)
    if color:
        weight = "600" if bold else "400"
        lab.setStyleSheet(
            f"color:{color}; font-size:{size}px; font-weight:{weight};"
        )
    else:
        weight = "600" if bold else "400"
        lab.setStyleSheet(
            f"color:{P.txt}; font-size:{size}px; font-weight:{weight};"
        )
    return lab
