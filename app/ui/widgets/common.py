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
    """带左边一条渐变色竖线的卡片，跟原型一致。"""

    def __init__(self, title: str = "", value: str = "",
                 note: str = "", note_color: str = "",
                 accent: Optional[str] = None,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._accent = accent or P.accent
        self.setObjectName("card")
        self.setStyleSheet(f"""
            QFrame#card {{
                background: {P.panel};
                border: 1px solid {P.line};
                border-radius: 10px;
            }}
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(17, 14, 16, 14)
        lay.setSpacing(0)

        self.lab = QLabel(title)
        self.lab.setStyleSheet(f"color:{P.dim}; font-size:11px; border:none;")
        lay.addWidget(self.lab)
        lay.addSpacing(8)

        self.val = QLabel(value)
        self.val.setStyleSheet(
            f"color:{P.txt}; font-size:28px; font-weight:600; border:none;"
        )
        lay.addWidget(self.val)
        lay.addSpacing(7)

        self.note = QLabel(note)
        col = note_color or P.dim2
        self.note.setStyleSheet(f"color:{col}; font-size:11px; border:none;")
        lay.addWidget(self.note)

    def set_value(self, value: str) -> None:
        self.val.setText(value)

    def set_note(self, note: str, color: str = "") -> None:
        self.note.setText(note)
        self.note.setStyleSheet(
            f"color:{color or P.dim2}; font-size:11px; border:none;"
        )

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
            pen = QPen(QColor("#33415a"), 1, Qt.DashLine)
            painter.setPen(pen)
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
            painter.setPen(QColor(P.dim2))
            f = QFont(painter.font())
            f.setPointSize(7)
            painter.setFont(f)
            painter.drawText(rect, Qt.AlignCenter, "未提交")
            painter.end()
            return

        label, fg, bg = cfg.VERDICT_STYLE.get(v, (v, P.dim, "rgba(139,152,168,.15)"))
        c = QColor(bg)
        if bg.startswith("rgba"):
            # rgba 字符串手工拆
            inside = bg[bg.index("(") + 1 : bg.rindex(")")]
            r, g, b, a = [float(x) for x in inside.split(",")]
            c = QColor(int(r), int(g), int(b), int(a * 255))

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
    """一条细分隔线。"""

    def __init__(self, color: str = P.line2, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background:{color}; border:none;")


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
    """一个面板容器，统一圆角和内边距。"""

    def __init__(self, parent: Optional[QWidget] = None,
                 padding: int = 16) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self.setStyleSheet(f"""
            QFrame#panel {{
                background: {P.panel};
                border: 1px solid {P.line};
                border-radius: 10px;
            }}
        """)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(12)


def make_label(text: str, color: str = P.txt, size: int = 12,
               bold: bool = False) -> QLabel:
    lab = QLabel(text)
    weight = "600" if bold else "400"
    lab.setStyleSheet(f"color:{color}; font-size:{size}px; font-weight:{weight};")
    return lab
