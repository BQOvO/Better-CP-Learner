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
"""弱点页：雷达图 + 排行榜 + 明细。

雷达图的维度不固定，有几个知识点就画几边形。
默认展示通过率最低的若干个——那些正是「瘪下去」的方向。
可以切换成展示全部，或者只看题量最多的那几个。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.charts import ProgressRow
from app.ui.widgets.common import (
    HLine, OjChip, Panel, SectionTitle, VerdictBadge, make_label,
)
from app.ui.widgets.radar import RadarChart


class WeaknessPage(QWidget):
    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._ranked: list[tuple[str, int, int, list]] = []
        self._dim_mode = "最弱的 8 个"
        self._current_tag: Optional[str] = None

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(0, 0, 8, 0)
        self.lay.setSpacing(11)

        self.summary = Panel()
        self.lay.addWidget(self.summary)

        # 雷达图区
        radar_panel = Panel()
        head = QHBoxLayout()
        head.setSpacing(9)
        head.addWidget(SectionTitle("弱点雷达", "越靠内越弱"))

        self.dim_combo = QComboBox()
        self.dim_combo.addItems([
            "最弱的 8 个", "最弱的 12 个", "全部知识点", "题量最多的 8 个",
        ])
        self.dim_combo.currentTextChanged.connect(self._on_dim_change)
        head.addWidget(self.dim_combo)
        radar_panel.body.addLayout(head)

        self.radar = RadarChart()
        radar_panel.body.addWidget(self.radar)

        self.radar_note = QLabel("")
        self.radar_note.setWordWrap(True)
        self.radar_note.setStyleSheet(f"color:{P.dim2}; font-size:10px;")
        radar_panel.body.addWidget(self.radar_note)
        self.lay.addWidget(radar_panel)

        # 排行 + 明细
        row = QHBoxLayout()
        row.setSpacing(11)

        self.rank_panel = Panel()
        self.rank_panel.body.addWidget(
            SectionTitle("按通过率排", "点一个看具体题目"))
        self.rank_box = QVBoxLayout()
        self.rank_box.setSpacing(3)
        self.rank_panel.body.addLayout(self.rank_box)
        self.rank_panel.body.addStretch(1)
        row.addWidget(self.rank_panel, 1)

        self.detail_panel = Panel()
        self.detail_head = SectionTitle("这个知识点的题")
        self.detail_panel.body.addWidget(self.detail_head)
        self.detail_box = QVBoxLayout()
        self.detail_box.setSpacing(0)
        self.detail_panel.body.addLayout(self.detail_box)
        self.detail_panel.body.addStretch(1)
        row.addWidget(self.detail_panel, 1)

        self.lay.addLayout(row)
        self.lay.addStretch(1)

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        store = self.state.store
        subs = store.get_submissions()

        self._clear_layout(self.summary.body)

        if not subs:
            self.summary.body.addWidget(make_label(
                "还没有提交记录，先去「设置」填账号，点右上角同步。", P.dim2, 12))
            self.radar.set_data([])
            self._fill_rank([])
            self._fill_detail_empty("—")
            return

        pids = {s.pid for s in subs}
        probs = store.get_problems(pids)
        ac_pids = {s.pid for s in subs if s.verdict == "AC"}

        buckets: dict[str, list[tuple[str, bool]]] = {}
        untagged = 0
        for pid in pids:
            p = probs.get(pid)
            ok = pid in ac_pids
            if not p or not p.tags:
                untagged += 1
                continue
            for tag in p.tags:
                buckets.setdefault(tag, []).append((pid, ok))

        self._build_summary(pids, ac_pids, untagged)

        ranked = []
        for tag, rows in buckets.items():
            # 至少一道题就能上榜——只有一道也说明这个方向偏弱
            ok_n = sum(1 for _, o in rows if o)
            ranked.append((tag, ok_n, len(rows), rows))
        ranked.sort(key=lambda x: (x[1] / x[2], -x[2]))
        self._ranked = ranked

        self._update_radar()
        self._fill_rank(ranked)

        if ranked:
            keep = self._current_tag if self._current_tag in {
                r[0] for r in ranked
            } else ranked[0][0]
            self._current_tag = keep
            target = next(r for r in ranked if r[0] == keep)
            self._fill_detail(target[0], target[3])
        else:
            self._fill_detail_empty(
                "同一类题至少做过两道，才排得出通过率。\n多刷几道就有了。")

    def _build_summary(self, pids: set[str], ac_pids: set[str],
                       untagged: int) -> None:
        stat_row = QHBoxLayout()
        stat_row.setSpacing(0)
        total = len(pids)
        ac = len(ac_pids)
        items = [
            ("做过的题", f"{total}", P.txt),
            ("已经过了", f"{ac}", P.ok),
            ("还没过", f"{total - ac}", P.bad),
            ("通过率", f"{ac / total * 100:.0f}%" if total else "0%", P.txt),
            ("能分类的", f"{total - untagged}", P.dim),
        ]
        for i, (k, v, color) in enumerate(items):
            cell = QWidget()
            cv = QVBoxLayout(cell)
            cv.setContentsMargins(17, 11, 17, 11)
            cv.setSpacing(5)
            kl = QLabel(k)
            kl.setStyleSheet(f"color:{P.dim2}; font-size:10.5px; border:none;")
            cv.addWidget(kl)
            vl = QLabel(v)
            vl.setStyleSheet(
                f"color:{color}; font-size:18px; font-weight:600; border:none;")
            cv.addWidget(vl)
            stat_row.addWidget(cell, 1)
            if i < len(items) - 1:
                sep = QFrame()
                sep.setFixedWidth(1)
                sep.setStyleSheet(f"background:{P.line2}; border:none;")
                stat_row.addWidget(sep)
        self.summary.body.addLayout(stat_row)

        if untagged:
            self.summary.body.addWidget(make_label(
                f"有 {untagged} 道题没有标签（多半是洛谷没登录，或者题库没补全）。"
                f"这些不进雷达图。", P.dim2, 10))

    # -- 雷达图 ----------------------------------------------------------

    def _on_dim_change(self, text: str) -> None:
        self._dim_mode = text
        self._update_radar()

    def _update_radar(self) -> None:
        ranked = self._ranked
        if not ranked:
            self.radar.set_data([])
            self.radar_note.setText("")
            return

        mode = self._dim_mode
        if mode == "全部知识点":
            items = ranked
        elif mode == "题量最多的 8 个":
            items = sorted(ranked, key=lambda x: -x[2])[:8]
        elif mode == "最弱的 12 个":
            items = ranked[:12]
        else:
            items = ranked[:8]

        data = [(tag, ok_n / total, total) for tag, ok_n, total, _ in items]
        self.radar.set_data(data)
        n_total = len(ranked)

        weakest = data[0] if data else None
        note = f"这一圈是 {len(data)} 个知识点。"
        if weakest:
            note += (
                f"最瘪的是「{weakest[0]}」，通过率 {weakest[1] * 100:.0f}%，"
                f"{weakest[2]} 道题。"
            )
        if n_total < 3:
            note += "　知识点少于 3 个画不成多边形，多刷几类题就出来了。"
        elif len(ranked) > len(data):
            note += f"　还有 {len(ranked) - len(data)} 个没画进来，上面可以切换。"
        self.radar_note.setText(note)

    # -- 排行 ------------------------------------------------------------

    def _fill_rank(self, ranked) -> None:
        while self.rank_box.count():
            it = self.rank_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        if not ranked:
            self.rank_box.addWidget(make_label(
                "同一个知识点至少做过两道题，才排得出通过率。", P.dim2, 11))
            return

        for tag, ok_n, total, rows in ranked[:14]:
            ratio = ok_n / total
            if ratio < 0.5:
                c1, c2 = P.bad, "#ff8f6b"
            elif ratio < 0.7:
                c1, c2 = P.warn, "#ffd166"
            else:
                c1, c2 = "#7ad9a0", P.ok

            row = ProgressRow(tag, ratio, f"{ratio * 100:.0f}%", c1, c2)
            row.setToolTip(f"{tag}：{total} 道题，过了 {ok_n} 道")
            row.setCursor(Qt.PointingHandCursor)
            row.mouseReleaseEvent = (  # type: ignore[method-assign]
                lambda e, t=tag, r=rows: self._select_tag(t, r)
            )
            self.rank_box.addWidget(row)

    def _select_tag(self, tag: str, rows) -> None:
        self._current_tag = tag
        self._fill_detail(tag, rows)

    def _fill_detail(self, tag: str, rows) -> None:
        store = self.state.store
        pids = [pid for pid, _ in rows]
        probs = store.get_problems(pids)
        latest = store.last_verdict_map(pids)

        while self.detail_box.count():
            it = self.detail_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        head = QLabel(f"{tag}　{len(rows)} 道")
        head.setStyleSheet(
            f"color:{P.accent}; font-size:12px; padding-bottom:4px;")
        self.detail_box.addWidget(head)

        for pid, ok in sorted(rows, key=lambda x: (x[1], x[0])):
            p = probs.get(pid)
            oj = pid.split("-", 1)[0]
            lid = pid.split("-", 1)[1] if "-" in pid else pid

            row = QWidget()
            row.setCursor(Qt.PointingHandCursor)
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 6, 0, 6)
            h.setSpacing(9)

            verdict, _ = latest.get(pid, ("", 0))
            h.addWidget(VerdictBadge(verdict))
            h.addWidget(OjChip(oj))

            name = QLabel(f"{lid}　{p.title if p and p.title else ''}")
            name.setStyleSheet(f"color:{P.txt}; font-size:11.5px;")
            h.addWidget(name, 1)

            if p and p.difficulty:
                d = QLabel(p.difficulty)
                d.setStyleSheet(f"color:{P.dim2}; font-size:10px;")
                h.addWidget(d)

            row.mouseReleaseEvent = (  # type: ignore[method-assign]
                lambda e, o=oj, l=lid: self.state.open_problem(o, l)
            )
            self.detail_box.addWidget(row)
            self.detail_box.addWidget(HLine())

    def _fill_detail_empty(self, msg: str) -> None:
        while self.detail_box.count():
            it = self.detail_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.detail_box.addWidget(make_label(msg, P.dim2, 11))

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            it = layout.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()
            elif it.layout():
                WeaknessPage._clear_layout(it.layout())
