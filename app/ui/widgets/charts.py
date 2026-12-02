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
"""自绘图表组件。

原来想引 matplotlib / pyecharts，但你这机器上都没装，装了打包也大一圈。
Qt 的 QPainter 足够画这些图，还能完全控制视觉。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional, Sequence

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QMouseEvent, QPainter,
    QPainterPath, QPen,
)
from PySide6.QtWidgets import QWidget

from app.ui.theme import P

CELL = 13
GAP = 3


class HeatmapWidget(QWidget):
    """练题热力图，一年视图，仿 GitHub 那种。

    一列是一周。行是周一到周日。
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._data: dict[date, int] = {}
        self._weeks = 53
        self.setMouseTracking(True)
        self._hover: Optional[tuple[date, int, int, int]] = None
        self._refresh_geometry()

    def repaint_theme(self) -> None:
        """换主题后强制重画。

        set_data 只在数据变的时候才 update()，数据没变的话换了配色
        也不会重画，格子还是旧颜色。这个方法用来显式触发。
        """
        self.update()

    def _refresh_geometry(self) -> None:
        self.setMinimumHeight(7 * (CELL + GAP))
        self.setMinimumWidth(self._weeks * (CELL + GAP))

    def set_data(self, counts: dict[str, int], weeks: int = 53) -> None:
        """counts 的键是 'YYYY-MM-DD'。"""
        self._weeks = weeks
        self._data = {}
        for k, v in counts.items():
            try:
                d = datetime.strptime(k, "%Y-%m-%d").date()
            except ValueError:
                continue
            self._data[d] = v
        self._refresh_geometry()
        self.update()

    def _level(self, n: int) -> int:
        if n <= 0:
            return 0
        if n <= 1:
            return 1
        if n <= 3:
            return 2
        if n <= 6:
            return 3
        return 4

    def _layout(self) -> tuple[date, list[list[Optional[date]]]]:
        """算出网格：每列是周，每行是星期几。"""
        today = date.today()
        # 对齐到本周周日
        end = today + timedelta(days=(6 - today.weekday()) % 7)
        start = end - timedelta(days=self._weeks * 7 - 1)
        # 再往前挪到周一
        start -= timedelta(days=start.weekday())

        grid: list[list[Optional[date]]] = []
        cur = start
        for _ in range(self._weeks):
            col: list[Optional[date]] = []
            for _d in range(7):
                col.append(cur if cur <= today else None)
                cur += timedelta(days=1)
            grid.append(col)
        return start, grid

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # 先铺卡片底色。不铺的话控件会用系统默认浅灰，
        # 深色主题下就成一块白板。
        painter.fillRect(self.rect(), QColor(P.panel))

        start, grid = self._layout()
        colors = [P.heat0, P.heat1, P.heat2, P.heat3, P.heat4]

        for w, col in enumerate(grid):
            for d, day in enumerate(col):
                if day is None:
                    continue
                x = w * (CELL + GAP)
                y = d * (CELL + GAP)
                rect = QRectF(x, y, CELL, CELL)
                n = self._data.get(day, 0)
                lv = self._level(n)
                c = QColor(colors[lv])
                if self._hover and self._hover[0] == day:
                    c = c.lighter(150)
                painter.setBrush(QBrush(c))
                painter.setPen(Qt.NoPen)
                painter.drawRoundedRect(rect, 2.5, 2.5)

        painter.end()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pos = event.position()
        w = int(pos.x() // (CELL + GAP))
        d = int(pos.y() // (CELL + GAP))
        start, grid = self._layout()
        if 0 <= w < len(grid) and 0 <= d < 7:
            day = grid[w][d]
            if day is not None:
                n = self._data.get(day, 0)
                self._hover = (day, n, w, d)
                self.setToolTip(f"{day:%Y-%m-%d}　{n} 题")
                self.update()
                return
        self._hover = None
        self.setToolTip("")
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = None
        self.setToolTip("")
        self.update()


class BarChart(QWidget):
    """每日投入柱状图。"""

    def repaint_theme(self) -> None:
        """换主题后强制重画。"""
        self.update()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._values: list[tuple[str, float]] = []
        self._highlight_last = True
        self.setMinimumHeight(92)

    def set_data(self, values: Sequence[tuple[str, float]]) -> None:
        self._values = list(values)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        if not self._values:
            painter.setPen(QColor(P.dim2))
            painter.drawText(self.rect(), Qt.AlignCenter, "还没有数据")
            painter.end()
            return

        n = len(self._values)
        w = self.width()
        h = self.height() - 16
        maxv = max((v for _, v in self._values), default=1) or 1
        gap = 3
        bw = max(2.0, (w - gap * (n - 1)) / n)

        for i, (label, v) in enumerate(self._values):
            x = i * (bw + gap)
            bh = max(2.0, (v / maxv) * h) if v > 0 else 2.0
            y = h - bh

            if v <= 0:
                painter.setBrush(QBrush(QColor(P.heat0)))
                painter.setPen(Qt.NoPen)
            elif self._highlight_last and i == n - 1:
                grad = QLinearGradient(x, y, x, h)
                grad.setColorAt(0, QColor("#f0b429"))
                grad.setColorAt(1, QColor("#d97706"))
                painter.setBrush(QBrush(grad))
                painter.setPen(Qt.NoPen)
            else:
                grad = QLinearGradient(x, y, x, h)
                grad.setColorAt(0, QColor("#7ba6ec"))
                grad.setColorAt(1, QColor("#2563eb"))
                painter.setBrush(QBrush(grad))
                painter.setPen(Qt.NoPen)

            painter.drawRoundedRect(QRectF(x, y, bw, bh), 2, 2)

        painter.end()


class LineChart(QWidget):
    """折线图，用来画 CF rating。"""

    def repaint_theme(self) -> None:
        """换主题后强制重画。"""
        self.update()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._points: list[tuple[str, float]] = []
        self._pad_l = 34
        self._pad_r = 14
        self._pad_t = 14
        self._pad_b = 18
        self.setMinimumHeight(150)

    def set_data(self, points: Sequence[tuple[str, float]]) -> None:
        self._points = list(points)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        if len(self._points) < 2:
            painter.setPen(QColor(P.dim2))
            painter.drawText(self.rect(), Qt.AlignCenter, "还没有比赛记录")
            painter.end()
            return

        w, h = self.width(), self.height()
        vals = [v for _, v in self._points]
        vmin, vmax = min(vals), max(vals)
        span = vmax - vmin or 1
        vmin -= span * 0.15
        vmax += span * 0.15
        rng = vmax - vmin or 1

        plot_w = w - self._pad_l - self._pad_r
        plot_h = h - self._pad_t - self._pad_b
        n = len(self._points)

        def px(i: int) -> float:
            return self._pad_l + (i / (n - 1)) * plot_w

        def py(v: float) -> float:
            return self._pad_t + (1 - (v - vmin) / rng) * plot_h

        # 网格
        painter.setPen(QPen(QColor(P.line), 1, Qt.DashLine))
        for k in range(4):
            gv = vmin + rng * (k / 3)
            y = py(gv)
            painter.drawLine(QPointF(self._pad_l, y), QPointF(w - self._pad_r, y))
            painter.setPen(QColor(P.dim2))
            f = QFont(painter.font())
            f.setPointSize(7)
            painter.setFont(f)
            painter.drawText(QRectF(0, y - 8, self._pad_l - 5, 16),
                             Qt.AlignRight | Qt.AlignVCenter, str(int(gv)))
            painter.setPen(QPen(QColor(P.line), 1, Qt.DashLine))

        # 面积
        path = QPainterPath()
        path.moveTo(px(0), py(vals[0]))
        for i in range(1, n):
            path.lineTo(px(i), py(vals[i]))
        area = QPainterPath(path)
        area.lineTo(px(n - 1), self._pad_t + plot_h)
        area.lineTo(px(0), self._pad_t + plot_h)
        area.closeSubpath()

        grad = QLinearGradient(0, self._pad_t, 0, self._pad_t + plot_h)
        grad.setColorAt(0, QColor(79, 195, 247, 70))
        grad.setColorAt(1, QColor(79, 195, 247, 0))
        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.NoPen)
        painter.drawPath(area)

        # 线
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(P.accent), 1.7))
        painter.drawPath(path)

        # 点：涨绿跌红
        for i, (_, v) in enumerate(self._points):
            if i == 0:
                c = QColor(P.accent)
            elif v > vals[i - 1]:
                c = QColor(P.ok)
            elif v < vals[i - 1]:
                c = QColor(P.bad)
            else:
                c = QColor(P.dim)
            painter.setBrush(QBrush(c))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(px(i), py(v)), 2.4, 2.4)

        painter.end()


class ProgressRow(QWidget):
    """一条带名字和百分比的进度条，弱点榜用。"""

    def __init__(self, name: str, ratio: float, right_text: str,
                 color_from: str, color_to: str,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._name = name
        self._ratio = max(0.0, min(1.0, ratio))
        self._right = right_text
        self._c1 = color_from
        self._c2 = color_to
        self.setMinimumHeight(28)
        self.setMaximumHeight(28)

    def sizeHint(self):  # noqa: N802
        from PySide6.QtCore import QSize

        return QSize(300, 28)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        mid = h / 2

        # 名字：先量宽度，超了就截断，别压到进度条上
        painter.setPen(QColor(P.txt))
        f = QFont(painter.font())
        f.setPointSize(9)
        painter.setFont(f)
        metrics = painter.fontMetrics()
        name_w = 78
        label = self._name
        if metrics.horizontalAdvance(label) > name_w - 6:
            while label and metrics.horizontalAdvance(label + "…") > name_w - 6:
                label = label[:-1]
            label = label + "…" if label else ""
        painter.drawText(QRectF(0, 0, name_w - 4, h),
                         Qt.AlignLeft | Qt.AlignVCenter, label)

        # 轨道
        track_x, track_w = 86.0, w - 86.0 - 46.0
        if track_w > 10:
            painter.setBrush(QBrush(QColor(P.heat0)))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(track_x, mid - 3.5, track_w, 7), 3.5, 3.5)

            # 填充
            fw = max(3.0, track_w * self._ratio)
            grad = QLinearGradient(track_x, 0, track_x + fw, 0)
            grad.setColorAt(0, QColor(self._c1))
            grad.setColorAt(1, QColor(self._c2))
            painter.setBrush(QBrush(grad))
            painter.drawRoundedRect(QRectF(track_x, mid - 3.5, fw, 7), 3.5, 3.5)

        # 右边百分比
        painter.setPen(QColor(P.dim))
        painter.drawText(QRectF(w - 44, 0, 44, h),
                         Qt.AlignRight | Qt.AlignVCenter, self._right)
        painter.end()
