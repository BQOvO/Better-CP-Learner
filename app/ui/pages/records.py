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
"""记录页：全部提交，可以筛选和搜索。"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.common import (
    HLine, OjChip, Panel, SectionTitle, VerdictBadge, make_label,
)


class RecordsPage(QWidget):
    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._filter_oj = "全部"
        self._filter_verdict = "全部"
        self._search = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(11)

        # 工具条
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
        self.count_label = QLabel("")
        self.count_label.setStyleSheet(f"color:{P.dim2}; font-size:11px;")
        bar.addWidget(self.count_label)

        outer.addLayout(bar)

        # 列表
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        body = QWidget()
        scroll.setWidget(body)
        self.list_lay = QVBoxLayout(body)
        self.list_lay.setContentsMargins(0, 0, 8, 0)
        self.list_lay.setSpacing(0)
        outer.addWidget(scroll, 1)

    def _on_search(self, text: str) -> None:
        self._search = text.strip().lower()
        self._refresh_list()

    def _on_oj(self, text: str) -> None:
        self._filter_oj = text
        self._refresh_list()

    def _on_verdict(self, text: str) -> None:
        self._filter_verdict = text
        self._refresh_list()

    def refresh(self) -> None:
        self._refresh_list()

    def _refresh_list(self) -> None:
        while self.list_lay.count():
            it = self.list_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        store = self.state.store
        subs = store.get_submissions()

        if self._filter_oj == "洛谷":
            subs = [s for s in subs if s.oj == "luogu"]
        elif self._filter_oj == "Codeforces":
            subs = [s for s in subs if s.oj == "codeforces"]

        if self._filter_verdict != "全部":
            subs = [s for s in subs if s.verdict == self._filter_verdict]

        probs = store.get_problems({s.pid for s in subs})
        for s in subs:
            p = probs.get(s.pid)
            if p:
                s.title = p.title

        if self._search:
            subs = [
                s for s in subs
                if self._search in s.local_id.lower()
                or self._search in (s.title or "").lower()
            ]

        self.count_label.setText(f"{len(subs)} 条")

        if not subs:
            self.list_lay.addWidget(make_label(
                "没有符合条件的记录。", P.dim2, 12))
            self.list_lay.addStretch(1)
            return

        # 按天分组
        groups: dict[str, list] = {}
        for s in subs:
            key = datetime.fromtimestamp(s.submitted_at).strftime("%Y-%m-%d")
            groups.setdefault(key, []).append(s)

        for day in sorted(groups.keys(), reverse=True)[:60]:
            day_subs = groups[day]
            d = datetime.strptime(day, "%Y-%m-%d")
            weekday = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][d.weekday()]

            head = QLabel(f"{day} {weekday}　·　{len(day_subs)} 条")
            head.setStyleSheet(
                f"color:{P.dim2}; font-size:11px; padding:10px 2px 6px 2px;"
            )
            self.list_lay.addWidget(head)

            for s in day_subs:
                row = QWidget()
                row.setCursor(Qt.PointingHandCursor)
                row.setStyleSheet("QWidget:hover { background: #212b38; }")
                h = QHBoxLayout(row)
                h.setContentsMargins(10, 8, 10, 8)
                h.setSpacing(10)

                t = QLabel(datetime.fromtimestamp(s.submitted_at).strftime("%H:%M"))
                t.setStyleSheet(f"color:{P.dim2}; font-size:10.5px;")
                t.setFixedWidth(40)
                h.addWidget(t)

                h.addWidget(VerdictBadge(s.verdict))
                h.addWidget(OjChip(s.oj))

                pid = QLabel(s.local_id)
                pid.setStyleSheet(
                    f"color:{P.dim}; font-family:Consolas; font-size:11px;"
                )
                pid.setFixedWidth(76)
                h.addWidget(pid)

                name = QLabel(s.title or "—")
                name.setStyleSheet(f"color:{P.txt}; font-size:12px;")
                h.addWidget(name, 1)

                row.mouseReleaseEvent = (  # type: ignore[method-assign]
                    lambda e, o=s.oj, l=s.local_id:
                    self.state.open_problem(o, l)
                )
                self.list_lay.addWidget(row)
                self.list_lay.addWidget(HLine())

        self.list_lay.addStretch(1)
