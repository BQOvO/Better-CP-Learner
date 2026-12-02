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
"""雷达图：多维弱点的可视化。

维度数不固定，有几个知识点就画几边形。维度太多会挤成一团，
所以支持只展示前 N 个（默认 8），其余可以在列表里翻。
"""

from __future__ import annotations

import math
from typing import Optional, Sequence

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from app.ui.theme import P


class RadarChart(QWidget):
    """雷达图。

    每一维是 0~1 的比例，画成从中心往外的距离。
    数据对比基准是「通过率」：越靠外越好，越靠内越弱。
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._items: list[tuple[str, float, int]] = []  # (名字, 比例, 题目数)
        self._hover_index: int = -1
        self.setMouseTracking(True)
        self.setMinimumHeight(420)
        self.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )

    def set_data(self, items: Sequence[tuple[str, float, int]]) -> None:
        """items: (标签, 通过率 0~1, 题数)"""
        self._items = list(items)
        self.update()

    # -- 绘制 ------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        n = len(self._items)
        if n < 3:
            painter.setPen(QColor(P.dim2))
            painter.drawText(self.rect(), Qt.AlignCenter,
                             "至少要有 3 个知识点才画得出雷达图")
            painter.end()
            return

        cx = self.width() / 2
        cy = self.height() / 2
        # 留出标签的地方；半径尽量撑满，浅色下细线更吃空间
        radius = min(self.width() / 2 - 88, self.height() / 2 - 46)
        radius = max(70.0, radius)

        # 角度：从正上方开始，顺时针
        start_angle = -math.pi / 2
        step = 2 * math.pi / n

        def point(i: int, ratio: float) -> QPointF:
            a = start_angle + i * step
            return QPointF(cx + math.cos(a) * radius * ratio,
                           cy + math.sin(a) * radius * ratio)

        # 1. 背景同心多边形
        for level in (1.0, 0.75, 0.5, 0.25):
            poly = QPolygonF([point(i, level) for i in range(n)])
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(P.line), 1,
                                Qt.SolidLine if level == 1.0 else Qt.DotLine))
            painter.drawPolygon(poly)

        # 2. 轴线
        painter.setPen(QPen(QColor(P.line), 1))
        for i in range(n):
            painter.drawLine(QPointF(cx, cy), point(i, 1.0))

        # 3. 数据多边形
        # 0% 的维度不能真的贴在圆心，否则整张图缩成一个点看不出形状；
        # 给一个下限，让「完全没通过」在视觉上还占一小块
        MIN_VIS = 0.12
        data_poly = QPolygonF([
            point(i, max(MIN_VIS, min(1.0, ratio)))
            for i, (_, ratio, _) in enumerate(self._items)
        ])
        painter.setBrush(QBrush(QColor(79, 195, 247, 46)))
        painter.setPen(QPen(QColor(P.accent), 1.8))
        painter.drawPolygon(data_poly)

        # 4. 顶点圆点，颜色按通过率分档
        for i, (_, ratio, _) in enumerate(self._items):
            p = point(i, max(MIN_VIS, min(1.0, ratio)))
            c = self._ratio_color(ratio)
            painter.setBrush(QBrush(c))
            painter.setPen(QPen(QColor(P.bg), 1.5))
            r = 4.5 if i == self._hover_index else 3.2
            painter.drawEllipse(p, r, r)

        # 5. 标签
        f = QFont(painter.font())
        f.setPointSize(8)
        painter.setFont(f)
        for i, (name, ratio, count) in enumerate(self._items):
            a = start_angle + i * step
            lx = cx + math.cos(a) * (radius + 26)
            ly = cy + math.sin(a) * (radius + 26)

            # 按象限决定对齐方式，别让字压到图形上
            cos_a = math.cos(a)
            if abs(cos_a) < 0.28:
                align = Qt.AlignHCenter
                lx = cx
            elif cos_a > 0:
                align = Qt.AlignLeft
            else:
                align = Qt.AlignRight

            is_hover = i == self._hover_index
            color = self._ratio_color(ratio) if is_hover else P.txt
            painter.setPen(QColor(color))
            text = f"{name} {ratio * 100:.0f}%"
            painter.drawText(QRectF(lx - 52, ly - 10, 104, 20), align, text)

        painter.end()

    @staticmethod
    def _ratio_color(ratio: float) -> QColor:
        """通过率越低越红，越高越绿。浅色下用中深度色，保证在白底上看得清。"""
        if ratio < 0.4:
            return QColor("#dc2626")
        if ratio < 0.55:
            return QColor("#ea580c")
        if ratio < 0.7:
            return QColor("#d97706")
        if ratio < 0.85:
            return QColor("#65a30d")
        return QColor("#16a34a")

    # -- 交互 ------------------------------------------------------------

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        n = len(self._items)
        if n < 3:
            return

        cx = self.width() / 2
        cy = self.height() / 2
        radius = min(self.width() / 2 - 88, self.height() / 2 - 46)
        radius = max(70.0, radius)

        pos = event.position()
        dx, dy = pos.x() - cx, pos.y() - cy
        if math.hypot(dx, dy) > radius + 40:
            if self._hover_index != -1:
                self._hover_index = -1
                self.setToolTip("")
                self.update()
            return

        ang = math.atan2(dy, dx)
        start = -math.pi / 2
        step = 2 * math.pi / n
        rel = (ang - start) % (2 * math.pi)
        idx = int(round(rel / step)) % n

        if idx != self._hover_index:
            self._hover_index = idx
            name, ratio, count = self._items[idx]
            self.setToolTip(
                f"{name}\n通过率 {ratio * 100:.0f}%　共 {count} 道题"
            )
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_index = -1
        self.setToolTip("")
        self.update()
