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
"""一个通用的虚拟化题目列表。

页面上常要「列出几百道题」。每道题建四五个 QWidget 的话，
几百道就是上千个控件，刷新一次几百毫秒，内存也吃。

这里用 QListView + QAbstractListModel + 自绘 delegate：
数据全在模型里，视图只画看得见的那十几行，控件数恒定在个位数。

用起来三行：
    lst = ProblemListView(on_open=self.state.open_problem)
    lst.set_problems([...])      # 每个元素是 dict 或对象
    lst.refresh_verdicts(store)  # 可选，补上最后状态
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QListView, QStyle, QStyledItemDelegate, QWidget,
)

from app import config as cfg
from app.ui.theme import P

ROW_H = 34


@dataclass
class ProblemRowData:
    """列表里一行的数据。"""

    oj: str
    local_id: str
    title: str = ""
    difficulty: str = ""
    verdict: str = ""
    pid: str = ""
    has_note: bool = False

    @classmethod
    def from_problem(cls, p: Any, verdict: str = "") -> "ProblemRowData":
        return cls(
            oj=getattr(p, "oj", ""),
            local_id=getattr(p, "local_id", ""),
            title=getattr(p, "title", "") or "",
            difficulty=getattr(p, "difficulty", "") or "",
            verdict=verdict,
            pid=getattr(p, "pid", ""),
            has_note=bool(getattr(p, "note", "") or ""),
        )


class ProblemListModel(QAbstractListModel):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.rows: list[ProblemRowData] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        r = self.rows[index.row()]
        if role == Qt.DisplayRole:
            return f"{r.local_id} {r.title}"
        if role == Qt.UserRole:
            return r
        if role == Qt.SizeHintRole:
            return QSize(0, ROW_H)
        return None

    def set_rows(self, rows: Sequence[ProblemRowData]) -> None:
        self.beginResetModel()
        self.rows = list(rows)
        self.endResetModel()


class ProblemDelegate(QStyledItemDelegate):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._f = QFont("Microsoft YaHei UI")
        self._f.setPointSize(9)
        self._mono = QFont("Consolas")
        self._mono.setPointSize(8)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(0, ROW_H)

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: N802
        r: Optional[ProblemRowData] = index.data(Qt.UserRole)
        if r is None:
            return

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect

        if option.state & QStyle.State_MouseOver:
            painter.fillRect(rect, QColor(P.panel2))

        x = rect.left() + 4
        cy = rect.center().y()

        # 状态块
        if r.verdict:
            label, fg, bg = cfg.VERDICT_STYLE.get(
                r.verdict, (r.verdict, P.dim, P.panel2))
            badge = QRect(x, cy - 9, 36, 18)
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
            badge = QRect(x, cy - 9, 36, 18)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#cdd5e0"), 1, Qt.DashLine))
            painter.drawRoundedRect(badge.adjusted(0, 0, -1, -1), 4, 4)
            painter.setPen(QColor(P.dim2))
            f = QFont(self._f)
            f.setPointSize(6)
            painter.setFont(f)
            painter.drawText(badge, Qt.AlignCenter, "未提交")

        x += 44

        # OJ 小方块
        oj = QRect(x, cy - 8, 16, 16)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(P.luogu if r.oj == "luogu" else P.cf))
        painter.drawRoundedRect(oj, 3, 3)
        painter.setPen(QColor("#ffffff"))
        f = QFont(self._f)
        f.setPointSize(6)
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(oj, Qt.AlignCenter, "洛" if r.oj == "luogu" else "CF")

        x += 24

        # 题号
        painter.setPen(QColor(P.dim))
        painter.setFont(self._mono)
        painter.drawText(QRect(x, rect.top(), 68, rect.height()),
                         Qt.AlignLeft | Qt.AlignVCenter, r.local_id)
        x += 74

        # 题名
        painter.setPen(QColor(P.txt))
        painter.setFont(self._f)
        right_reserve = 78 if r.difficulty else 8
        avail = rect.right() - x - right_reserve
        if avail > 20:
            metrics = painter.fontMetrics()
            shown = metrics.elidedText(
                r.title or "（题名未获取）", Qt.ElideRight, avail)
            painter.drawText(QRect(x, rect.top(), avail, rect.height()),
                             Qt.AlignLeft | Qt.AlignVCenter, shown)

        # 难度
        if r.difficulty:
            painter.setPen(QColor(P.dim2))
            painter.drawText(
                QRect(rect.right() - 74, rect.top(), 70, rect.height()),
                Qt.AlignRight | Qt.AlignVCenter, r.difficulty)

        # 有思路笔记的，右上角点一个小圆点
        if r.has_note:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(P.accent))
            dot_x = rect.right() - (78 if r.difficulty else 10)
            painter.drawEllipse(dot_x, cy - 2, 4, 4)

        # 分隔线
        painter.setPen(QPen(QColor(P.line2), 1))
        painter.drawLine(rect.left() + 6, rect.bottom(),
                         rect.right() - 6, rect.bottom())
        painter.restore()


class ProblemListView(QListView):
    """虚拟化的题目列表。"""

    def __init__(self, on_open: Optional[Callable[[str, str], Any]] = None,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._on_open = on_open

        self.setMouseTracking(True)
        self.setUniformItemSizes(True)      # 行高一致，滚动条算得准
        self.setSelectionMode(QListView.NoSelection)
        self.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QListView.NoFrame)
        self.setStyleSheet("QListView { background: transparent; outline: none; }")

        self._model = ProblemListModel(self)
        self.setModel(self._model)
        self.setItemDelegate(ProblemDelegate(self))
        self.clicked.connect(self._on_clicked)

    def set_problems(self, problems: Sequence[Any],
                     verdicts: Optional[dict[str, tuple[str, int]]] = None) -> None:
        """problems 可以是 Problem 对象，也可以是 ProblemRowData。"""
        rows: list[ProblemRowData] = []
        for p in problems:
            if isinstance(p, ProblemRowData):
                rows.append(p)
            else:
                pid = getattr(p, "pid", "")
                v = ""
                if verdicts and pid in verdicts:
                    v = verdicts[pid][0]
                rows.append(ProblemRowData.from_problem(p, v))
        self._model.set_rows(rows)
        self.setFixedHeight(min(len(rows) * ROW_H + 4, 420))
        self.setVisible(bool(rows))

    def set_empty_text(self) -> None:
        self._model.set_rows([])
        self.setVisible(False)

    def problem_count(self) -> int:
        return len(self._model.rows)

    def _on_clicked(self, index: QModelIndex) -> None:
        r: Optional[ProblemRowData] = index.data(Qt.UserRole)
        if r and self._on_open:
            self._on_open(r.oj, r.local_id)
