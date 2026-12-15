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
"""记录页：全部提交，虚拟化渲染。

之前每一条提交都建 5 个 QWidget，5000 条就是两万多个控件，
刷新一次要四秒。列表正确的做法是「只画看得见的那几十行」——
数据模型放在内存里，视图按滚动位置取，屏幕外的不建控件。

这里用 QListView + 自绘 delegate：
  - QAbstractListModel 持有全部记录（纯数据，不建控件）
  - QStyledItemDelegate 负责把一条记录画成一行
  - 日期分组做成「头行」，也放进同一个模型里
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from PySide6.QtCore import (
    QAbstractListModel, QModelIndex, QRect, QSize, Qt, QTimer,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QListView, QPushButton,
    QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.summarylist import ProblemSummaryView

ROW_HEIGHT = 30
HEAD_HEIGHT = 26


@dataclass
class Row:
    """列表里的一行：要么是日期头，要么是一条提交。"""

    kind: str            # "head" / "sub"
    text: str = ""
    sub_index: int = -1  # 指向 self.subs


class RecordModel(QAbstractListModel):
    """记录列表的数据模型。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.rows: list[Row] = []
        self.subs: list[Any] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        row = self.rows[index.row()]
        if role == Qt.DisplayRole:
            if row.kind == "head":
                return row.text
            s = self.subs[row.sub_index]
            return f"{s.local_id} {getattr(s, 'title', '') or ''}"
        if role == Qt.UserRole:
            return row
        if role == Qt.SizeHintRole:
            return QSize(0, HEAD_HEIGHT if row.kind == "head" else ROW_HEIGHT)
        return None

    def set_data(self, rows: list[Row], subs: list[Any]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.subs = subs
        self.endResetModel()


class RecordDelegate(QStyledItemDelegate):
    """把一条记录画成一行。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._font = QFont("Microsoft YaHei UI")
        self._font.setPointSize(9)
        self._mono = QFont("Consolas")
        self._mono.setPointSize(8)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        row = index.data(Qt.UserRole)
        h = HEAD_HEIGHT if row and row.kind == "head" else ROW_HEIGHT
        return QSize(0, h)

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: N802
        row = index.data(Qt.UserRole)
        if row is None:
            return

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect
        model: RecordModel = index.model()

        # 选中 / 悬停底色
        if option.state & QStyle.State_Selected:
            painter.fillRect(rect, QColor(P.accent_bg))
        elif option.state & QStyle.State_MouseOver:
            painter.fillRect(rect, QColor(P.panel2))

        if row.kind == "head":
            painter.setPen(QColor(P.dim2))
            f = QFont(self._font)
            f.setPointSize(8)
            painter.setFont(f)
            painter.drawText(
                rect.adjusted(6, 0, -6, 0),
                Qt.AlignLeft | Qt.AlignVCenter, row.text,
            )
            painter.setPen(QPen(QColor(P.line), 1))
            painter.drawLine(
                rect.left() + 6, rect.center().y() + 10,
                rect.right() - 6, rect.center().y() + 10,
            )
            painter.restore()
            return

        s = model.subs[row.sub_index]
        y = rect.top()
        h = rect.height()

        # 时间
        painter.setPen(QColor(P.dim2))
        f = QFont(self._font)
        f.setPointSize(8)
        painter.setFont(f)
        t_str = datetime.fromtimestamp(s.submitted_at).strftime("%H:%M")
        painter.drawText(QRect(rect.left() + 8, y, 38, h),
                         Qt.AlignLeft | Qt.AlignVCenter, t_str)

        # 状态块
        label, fg, bg = cfg.VERDICT_STYLE.get(s.verdict, (s.verdict, P.dim, P.panel2))
        badge = QRect(rect.left() + 50, y + (h - 18) // 2, 36, 18)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(badge, 4, 4)
        painter.setPen(QColor(fg))
        f2 = QFont(self._font)
        f2.setPointSize(7)
        f2.setBold(True)
        painter.setFont(f2)
        painter.drawText(badge, Qt.AlignCenter, label)

        # OJ 小方块
        oj_rect = QRect(rect.left() + 92, y + (h - 15) // 2, 15, 15)
        oj_color = P.luogu if s.oj == "luogu" else P.cf
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(oj_color))
        painter.drawRoundedRect(oj_rect, 3, 3)
        painter.setPen(QColor("#ffffff"))
        f3 = QFont(self._font)
        f3.setPointSize(6)
        f3.setBold(True)
        painter.setFont(f3)
        painter.drawText(oj_rect, Qt.AlignCenter, "洛" if s.oj == "luogu" else "CF")

        # 题号
        painter.setPen(QColor(P.dim))
        painter.setFont(self._mono)
        painter.drawText(QRect(rect.left() + 114, y, 76, h),
                         Qt.AlignLeft | Qt.AlignVCenter, s.local_id)

        # 题名
        title = getattr(s, "title", "") or ""
        if title:
            painter.setPen(QColor(P.txt))
            painter.setFont(self._font)
            avail = rect.width() - 200
            if avail > 20:
                metrics = painter.fontMetrics()
                shown = metrics.elidedText(title, Qt.ElideRight, avail)
                painter.drawText(QRect(rect.left() + 196, y, avail, h),
                                 Qt.AlignLeft | Qt.AlignVCenter, shown)
        else:
            painter.setPen(QColor(P.dim2))
            painter.setFont(self._font)
            painter.drawText(QRect(rect.left() + 196, y, 200, h),
                             Qt.AlignLeft | Qt.AlignVCenter, "—")

        # 底部分隔线
        painter.setPen(QPen(QColor(P.line2), 1))
        painter.drawLine(rect.left() + 8, rect.bottom(),
                         rect.right() - 8, rect.bottom())
        painter.restore()


class RecordsPage(QWidget):
    """记录页。"""

    PAGE = 200   # 一次只渲染这么多条，滚动到底自动加

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._filter_oj = "全部"
        self._filter_verdict = "全部"
        self._search = ""
        self._shown = self.PAGE
        self._mode = "subs"
        # 滚轮分批加载的节流标记，见 wheelEvent
        self._pending_more = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(11)

        bar = QHBoxLayout()
        bar.setSpacing(8)

        self.search = QLineEdit()
        self.search.setPlaceholderText("搜题号或题名…")
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(self._on_search)
        bar.addWidget(self.search)

        self.oj_combo = QComboBox()
        self.oj_combo.addItems(["全部", "洛谷", "Codeforces"])
        self.oj_combo.currentTextChanged.connect(self._on_oj)
        bar.addWidget(self.oj_combo)

        self.verdict_combo = QComboBox()
        self.verdict_combo.addItems(["全部", "AC", "WA", "TLE", "RE", "MLE", "CE"])
        self.verdict_combo.currentTextChanged.connect(self._on_verdict)
        bar.addWidget(self.verdict_combo)

        bar.addStretch(1)

        # 视图切换：按提交看流水账 / 按题目看结论
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("按提交", "subs")
        self.mode_combo.addItem("按题目", "problems")
        self.mode_combo.setToolTip(
            "按提交是流水账；按题目看这题试了几次、最后过没过")
        self.mode_combo.currentIndexChanged.connect(self._on_mode)
        bar.addWidget(self.mode_combo)

        self.btn_manual = QPushButton("记一题")
        self.btn_manual.setToolTip(
            "同步拿不到的题从这里记：校内 OJ、线下赛、纸面推导")
        self.btn_manual.clicked.connect(self._open_manual_log)
        bar.addWidget(self.btn_manual)

        self.count_label = QLabel("")
        self.count_label.setStyleSheet(f"color:{P.dim2}; font-size:11px;")
        bar.addWidget(self.count_label)

        outer.addLayout(bar)

        self.view = QListView()
        self.view.setUniformItemSizes(False)
        self.view.setMouseTracking(True)
        self.view.setSelectionMode(QListView.SingleSelection)
        self.view.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.view.setStyleSheet(f"""
            QListView {{
                background: {P.panel};
                border: 1px solid {P.line};
                border-radius: 8px;
                padding: 4px 0;
                outline: none;
            }}
        """)
        self.model = RecordModel(self)
        self.view.setModel(self.model)
        self.view.setItemDelegate(RecordDelegate(self))
        self.view.doubleClicked.connect(self._on_activated)
        outer.addWidget(self.view, 1)

        # 按题目聚合的视图，跟上面那个叠在同一个位置，切换显示
        self.summary_view = ProblemSummaryView(
            on_open=self.state.open_problem, parent=self)
        self.summary_view.setVisible(False)
        self.summary_view.doubleClicked.connect(self._on_summary_activated)
        outer.addWidget(self.summary_view, 1)

        self._all_rows: list[Row] = []
        self._all_subs: list[Any] = []

    # -- 筛选 ------------------------------------------------------------

    def _on_search(self, text: str) -> None:
        self._search = text.strip().lower()
        self._shown = self.PAGE
        self.refresh()

    def _on_oj(self, text: str) -> None:
        self._filter_oj = text
        self._shown = self.PAGE
        self.refresh()

    def _on_verdict(self, text: str) -> None:
        self._filter_verdict = text
        self._shown = self.PAGE
        self.refresh()

    def _on_activated(self, index: QModelIndex) -> None:
        row = index.data(Qt.UserRole)
        if row and row.kind == "sub":
            s = self.model.subs[row.sub_index]
            self.state.open_problem(s.oj, s.local_id)

    def _on_summary_activated(self, index: QModelIndex) -> None:
        r = index.data(Qt.UserRole)
        if r:
            self.state.open_problem(r.get("oj", ""), r.get("local_id", ""))

    def _on_mode(self) -> None:
        mode = self.mode_combo.currentData()
        self._mode = mode
        self.view.setVisible(mode == "subs")
        self.summary_view.setVisible(mode == "problems")
        # 「按题目」时，状态筛选的含义变了：过了 / 没过
        self.verdict_combo.clear()
        if mode == "problems":
            self.verdict_combo.addItems(["全部", "过了", "没过"])
        else:
            self.verdict_combo.addItems(
                ["全部", "AC", "WA", "TLE", "RE", "MLE", "CE"])
        self.refresh()

    def _open_manual_log(self) -> None:
        from app.ui.pages.manual_log import ManualLogDialog

        dlg = ManualLogDialog(self.state, self)
        if dlg.exec():
            self.refresh()

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        if self._mode == "problems":
            self._refresh_problems()
            return

        store = self.state.store
        subs = store.get_submissions()

        if self._filter_oj == "洛谷":
            subs = [s for s in subs if s.oj == "luogu"]
        elif self._filter_oj == "Codeforces":
            subs = [s for s in subs if s.oj == "codeforces"]

        if self._filter_verdict != "全部":
            subs = [s for s in subs if s.verdict == self._filter_verdict]

        # 只给要显示的那批补题名，别为几千条都查一遍
        window = subs[: self._shown]
        probs = store.get_problems({s.pid for s in window})
        for s in window:
            p = probs.get(s.pid)
            s.title = p.title if p else ""

        if self._search:
            window = [
                s for s in window
                if self._search in s.local_id.lower()
                or self._search in (s.title or "").lower()
            ]

        self.count_label.setText(
            f"{len(subs)} 条" + (f"，显示前 {self._shown}" if len(subs) > self._shown else "")
        )

        rows: list[Row] = []
        if not window:
            rows.append(Row(kind="head", text="没有符合条件的记录"))
        else:
            # 先把每一天的条数数一遍，再铺行。
            # 以前这里是把计数写在循环里的：
            #     cnt = sum(1 for x in window if 它的日期 == day)
            # 也就是每遇到一个日期头就重扫整个 window，n 段日期就是 n×n。
            # 实测 8000 条数据、翻到 2400 条时，一次 refresh 要 2113 ms；
            # 而滚轮每到底一次就会再调一次 refresh——滑快一点就是连着
            # 几次两秒的死等，界面直接「未响应」。
            per_day: dict[str, int] = {}
            for s in window:
                k = datetime.fromtimestamp(s.submitted_at).strftime("%Y-%m-%d")
                per_day[k] = per_day.get(k, 0) + 1

            last_day = ""
            for i, s in enumerate(window):
                day = datetime.fromtimestamp(s.submitted_at).strftime("%Y-%m-%d")
                if day != last_day:
                    last_day = day
                    d = datetime.strptime(day, "%Y-%m-%d")
                    wd = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][d.weekday()]
                    cnt = per_day.get(day, 0)
                    rows.append(Row(kind="head", text=f"{day} {wd}　·　{cnt} 条"))
                rows.append(Row(kind="sub", sub_index=i))

        self.model.set_data(rows, window)

    def _refresh_problems(self) -> None:
        """按题目聚合的刷新。"""
        store = self.state.store
        oj = ""
        if self._filter_oj == "洛谷":
            oj = "luogu"
        elif self._filter_oj == "Codeforces":
            oj = "codeforces"

        v = self._filter_verdict
        verdict = ""
        if v == "过了":
            verdict = "solved"
        elif v == "没过":
            verdict = "unsolved"
        elif v != "全部":
            verdict = ""   # 按题目时不支持单条状态筛选

        rows = store.problem_summary(oj=oj or None, verdict=verdict or None,
                                     search=self._search)
        self.summary_view.set_rows(rows)

        solved = sum(1 for r in rows if r["solved"])
        self.count_label.setText(
            f"{len(rows)} 道题，过了 {solved} 道"
            if rows else "没有符合条件的题"
        )

    def wheelEvent(self, event) -> None:  # noqa: N802
        """滚到底附近就再多加载一批。

        必须加节流：滚轮一格就发一次 event，到底附近时每一格都会
        `_shown += PAGE` + `refresh()`。快速滑一下能连发五六次，
        每次都把上千条重新分组、重置整个模型——看着就是卡死。
        现在一帧之内最多加一批，剩下的等下一次滚动再说。
        """
        super().wheelEvent(event)
        if self._shown >= 2000:
            return
        if self._pending_more:
            return
        bar = self.view.verticalScrollBar()
        if bar.value() > bar.maximum() - 200:
            self._shown += self.PAGE
            self._pending_more = True
            # 排到事件循环末尾：让这一轮滚轮事件先走完，
            # 别在一次事件里连着重算好几遍。
            QTimer.singleShot(0, self._load_more)

    def _load_more(self) -> None:
        self._pending_more = False
        if self._shown > 2000:
            self._shown = 2000
        self.refresh()


    def restyle(self) -> None:
        """换主题后重涂。"""
        try:
            self.view.setStyleSheet(f"""
                QListView {{
                    background: {P.panel};
                    border: 1px solid {P.line};
                    border-radius: 8px;
                    padding: 4px 0;
                    outline: none;
                }}
            """)
            self.count_label.setStyleSheet(
                f"color:{P.dim2}; font-size:11px;"
            )
            self.view.viewport().update()
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("restyle failed: %s", e)
