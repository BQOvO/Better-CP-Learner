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
"""按题目聚合的列表。

一条条看提交，只能知道「什么时候交了」。这个视图回答的是另一个
问题：**这道题我试了几次、最后过没过、熬了多久**。

这两件事很不一样。一道题挂九次才过，在提交列表里是十行，看不出
「熬」；在这里是一行，写着「10 次提交 · 过了」。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Optional

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QListView, QStyle, QStyledItemDelegate, QWidget,
)

from app import config as cfg
from app.ui.theme import FONT_MONO, P

ROW_H = 38


class ProblemSummaryModel(QAbstractListModel):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.rows: list[dict[str, Any]] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        r = self.rows[index.row()]
        if role == Qt.DisplayRole:
            return f"{r['local_id']} {r.get('title') or ''}"
        if role == Qt.UserRole:
            return r
        if role == Qt.SizeHintRole:
            return QSize(0, ROW_H)
        return None

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()


class ProblemSummaryDelegate(QStyledItemDelegate):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._f = QFont("Microsoft YaHei UI")
        self._f.setPointSize(9)
        self._mono = QFont(FONT_MONO)
        self._mono.setPointSize(8)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(0, ROW_H)

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: N802
        r = index.data(Qt.UserRole)
        if r is None:
            return

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect

        if option.state & QStyle.State_Selected:
            painter.fillRect(rect, QColor(P.selected))
        elif option.state & QStyle.State_MouseOver:
            painter.fillRect(rect, QColor(P.panel2))

        x = rect.left() + 10
        cy = rect.center().y()

        # 状态：过了 / 没过。用一个小色块，不用大字
        solved = r.get("solved")
        dot = QColor(P.ok if solved else P.bad)
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot)
        painter.drawEllipse(x, cy - 3, 6, 6)
        x += 14

        # OJ 小标记
        oj = r.get("oj", "")
        if oj:
            chip = QRect(x, cy - 7, 16, 14)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(P.luogu if oj == "luogu" else P.cf))
            painter.drawRoundedRect(chip, 3, 3)
            painter.setPen(QColor("#ffffff"))
            f = QFont(self._f)
            f.setPointSize(6)
            f.setBold(True)
            painter.setFont(f)
            painter.drawText(chip, Qt.AlignCenter,
                             "洛" if oj == "luogu" else "CF")
        x += 22

        # 题号
        painter.setPen(QColor(P.dim))
        painter.setFont(self._mono)
        painter.drawText(QRect(x, rect.top(), 72, rect.height()),
                         Qt.AlignLeft | Qt.AlignVCenter, r.get("local_id", ""))
        x += 78

        # 题名
        painter.setPen(QColor(P.txt))
        painter.setFont(self._f)

        # 右边留给「次数 + 最后状态 + 时间」
        right_w = 190
        avail = rect.right() - x - right_w
        if avail > 40:
            metrics = painter.fontMetrics()
            shown = metrics.elidedText(
                r.get("title") or "（题名未获取）", Qt.ElideRight, avail)
            painter.drawText(QRect(x, rect.top(), avail, rect.height()),
                             Qt.AlignLeft | Qt.AlignVCenter, shown)

        # 右：尝试次数（这个视图的核心信息）
        attempts = r.get("attempts", 0)
        acs = r.get("acs", 0)
        cnt_txt = f"{attempts} 次"
        painter.setPen(QColor(P.dim if attempts < 5 else P.warn))
        painter.setFont(self._mono)
        painter.drawText(
            QRect(rect.right() - 186, rect.top(), 54, rect.height()),
            Qt.AlignRight | Qt.AlignVCenter, cnt_txt)

        # 最后状态徽章
        lv = r.get("last_verdict", "")
        if lv:
            label, fg, bg = cfg.VERDICT_STYLE.get(
                lv, (lv, P.dim, P.panel2))
            badge = QRect(rect.right() - 120, cy - 9, 38, 18)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(bg))
            painter.drawRoundedRect(badge, 4, 4)
            painter.setPen(QColor(fg))
            f = QFont(self._f)
            f.setPointSize(7)
            f.setBold(True)
            painter.setFont(f)
            painter.drawText(badge, Qt.AlignCenter, label)
        else:
            painter.setPen(QColor(P.dim2))
            f = QFont(self._f)
            f.setPointSize(7)
            painter.setFont(f)
            painter.drawText(QRect(rect.right() - 120, rect.top(), 38,
                                   rect.height()),
                             Qt.AlignCenter, "—")

        # 最近一次时间
        ts = r.get("last_at", 0)
        if ts:
            painter.setPen(QColor(P.dim2))
            painter.setFont(self._mono)
            day = datetime.fromtimestamp(ts).strftime("%m-%d")
            painter.drawText(
                QRect(rect.right() - 74, rect.top(), 64, rect.height()),
                Qt.AlignRight | Qt.AlignVCenter, day)

        # 底部分隔线
        painter.setPen(QPen(QColor(P.line2), 1))
        painter.drawLine(rect.left() + 6, rect.bottom(),
                         rect.right() - 6, rect.bottom())
        painter.restore()


class ProblemSummaryView(QListView):
    """按题目聚合的列表。"""

    def __init__(self, on_open: Optional[Callable[[str, str], Any]] = None,
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._on_open = on_open

        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QListView.NoSelection)
        self.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QListView.NoFrame)
        self.setStyleSheet(
            f"QListView {{ background: {P.panel}; border: none; outline: none; }}")

        self._model = ProblemSummaryModel(self)
        self.setModel(self._model)
        self.setItemDelegate(ProblemSummaryDelegate(self))
        self.clicked.connect(self._on_clicked)

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        self._model.set_rows(rows)

    def _on_clicked(self, index: QModelIndex) -> None:
        r = index.data(Qt.UserRole)
        if r and self._on_open:
            self._on_open(r.get("oj", ""), r.get("local_id", ""))
