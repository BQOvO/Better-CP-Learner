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
"""能力画像页。

上半是六维雷达：稳定度、精准度、坚持度、速度、广度、持续性。
这些不是「知识点掌握度」，而是从提交行为里算出来的做事风格。

下半分两块：
  - 各维得分和解释（点一行看细节）
  - 按知识点统计的通过率（这块才是「哪类题总挂」）
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from app.core.abilities import AbilityScore, compute_abilities
from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.charts import ProgressRow
from app.ui.widgets.common import (
    HLine, OjChip, Panel, SectionTitle, VerdictBadge, make_label,
)
from app.ui.widgets.layoututil import clear_layout
from app.ui.widgets.problemlist import ProblemListView
from app.ui.widgets.radar import RadarChart


class _StubProblem:
    """题库里没有这道题时的占位。"""

    __slots__ = ("pid", "oj", "local_id", "title", "difficulty")

    def __init__(self, pid: str) -> None:
        self.pid = pid
        if "-" in pid:
            self.oj, self.local_id = pid.split("-", 1)
        else:
            self.oj, self.local_id = "luogu", pid
        self.title = ""
        self.difficulty = ""


class AbilitiesPage(QWidget):
    """能力画像。"""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._abilities: list[AbilityScore] = []
        self._ranked: list[tuple[str, int, int, list]] = []
        self._current_tag: Optional[str] = None

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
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

        # -- 雷达 --
        radar_panel = Panel()
        radar_panel.body.addWidget(
            SectionTitle("能力画像", "六维，越靠外越强")
        )
        self.radar = RadarChart()
        self.radar.setMinimumHeight(400)
        radar_panel.body.addWidget(self.radar)

        self.radar_note = QLabel("")
        self.radar_note.setWordWrap(True)
        self.radar_note.setStyleSheet(
            f"color:{P.dim2}; font-size:10px;"
        )
        radar_panel.body.addWidget(self.radar_note)
        self.lay.addWidget(radar_panel)

        # -- 六维明细 --
        detail_panel = Panel()
        detail_panel.body.addWidget(SectionTitle("各维得分", "鼠标移到条上看解释"))
        self.ability_box = QVBoxLayout()
        self.ability_box.setSpacing(3)
        detail_panel.body.addLayout(self.ability_box)
        detail_panel.body.addStretch(1)
        self.lay.addWidget(detail_panel)

        # -- 知识点通过率 --
        row = QHBoxLayout()
        row.setSpacing(11)

        self.rank_panel = Panel()
        self.rank_panel.body.addWidget(
            SectionTitle("按知识点看", "这块才是哪类题总挂"))
        self.rank_box = QVBoxLayout()
        self.rank_box.setSpacing(3)
        self.rank_panel.body.addLayout(self.rank_box)
        self.rank_panel.body.addStretch(1)
        row.addWidget(self.rank_panel, 1)

        self.detail_panel2 = Panel()
        self.detail_panel2.body.addWidget(SectionTitle("这个知识点的题"))
        self.detail_box = QVBoxLayout()
        self.detail_box.setSpacing(0)
        self.detail_panel2.body.addLayout(self.detail_box)

        self.detail_list = ProblemListView(
            on_open=self.state.open_problem, parent=self.detail_panel2
        )
        self.detail_list.setVisible(False)
        self.detail_panel2.body.addWidget(self.detail_list)
        self.detail_panel2.body.addStretch(1)
        row.addWidget(self.detail_panel2, 1)

        self.lay.addLayout(row)
        self.lay.addStretch(1)

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        store = self.state.store
        subs = store.get_submissions()

        clear_layout(self.summary.body)

        if not subs:
            self.summary.body.addWidget(make_label(
                "还没有提交记录，先去「设置」填账号，点右上角同步。", P.dim2, 12))
            self.radar.set_data([])
            clear_layout(self.ability_box)
            clear_layout(self.rank_box)
            return

        pids = {s.pid for s in subs}
        probs = store.get_problems(pids)
        tags_by_pid = {pid: (probs[pid].tags if pid in probs else [])
                       for pid in pids}

        # 汇总条
        ac_pids = {s.pid for s in subs if s.verdict == "AC"}
        total = len(pids)
        ac = len(ac_pids)
        ac_times = sum(1 for s in subs if s.verdict == "AC")
        items = [
            ("做过的题", f"{total}", P.txt),
            ("过了的", f"{ac}", P.ok),
            ("总提交", f"{len(subs)}", P.txt),
            ("AC 次数", f"{ac_times}", P.ok),
            ("通过率", f"{ac / total * 100:.0f}%" if total else "0%", P.txt),
        ]
        self._build_summary(items)

        # 六维
        self._abilities = compute_abilities(subs, tags_by_pid)
        self.radar.set_data([
            (a.name, a.value, 0) for a in self._abilities
        ])
        self._fill_abilities()

        weakest = min(self._abilities, key=lambda a: a.value)
        self.radar_note.setText(
            f"这六个维度是从你的提交记录里算的，不是知识点掌握度。"
            f"最弱的是「{weakest.name}」：{weakest.detail}"
        )

        # 知识点
        self._build_tags(subs, probs, ac_pids)

    def _build_summary(self, items) -> None:
        row = QHBoxLayout()
        row.setSpacing(0)
        for i, (k, v, color) in enumerate(items):
            cell = QWidget()
            cell.setStyleSheet("background: transparent;")
            cv = QVBoxLayout(cell)
            cv.setContentsMargins(17, 11, 17, 11)
            cv.setSpacing(5)
            kl = QLabel(k)
            kl.setStyleSheet(f"color:{P.dim2}; font-size:10.5px;")
            cv.addWidget(kl)
            vl = QLabel(v)
            vl.setStyleSheet(
                f"color:{color}; font-size:18px; font-weight:600;")
            cv.addWidget(vl)
            row.addWidget(cell, 1)
            if i < len(items) - 1:
                sep = QFrame()
                sep.setFixedWidth(1)
                sep.setStyleSheet(f"background:{P.line2}; border:none;")
                row.addWidget(sep)
        self.summary.body.addLayout(row)

    def _fill_abilities(self) -> None:
        clear_layout(self.ability_box)

        for a in self._abilities:
            if a.value < 0.4:
                c1, c2 = "#ef8a8a", P.bad
            elif a.value < 0.6:
                c1, c2 = "#f3c060", P.warn
            elif a.value < 0.8:
                c1, c2 = "#a8d97a", "#65a30d"
            else:
                c1, c2 = "#86d9a8", P.ok

            row = ProgressRow(a.name, a.value, f"{a.value * 100:.0f}%", c1, c2)
            row.setFixedHeight(28)
            row.setToolTip(f"{a.name}\n{a.detail}")
            self.ability_box.addWidget(row)
            self.ability_box.addSpacing(2)

    # -- 知识点 ----------------------------------------------------------

    def _build_tags(self, subs, probs, ac_pids) -> None:
        buckets: dict[str, list[tuple[str, bool]]] = {}
        untagged = 0
        for pid in {s.pid for s in subs}:
            p = probs.get(pid)
            ok = pid in ac_pids
            if not p or not p.tags:
                untagged += 1
                continue
            for tag in p.tags:
                buckets.setdefault(tag, []).append((pid, ok))

        ranked = []
        for tag, rows in buckets.items():
            ok_n = sum(1 for _, o in rows if o)
            ranked.append((tag, ok_n, len(rows), rows))
        ranked.sort(key=lambda x: (x[1] / x[2], -x[2]))
        self._ranked = ranked

        self._fill_rank(ranked)

        if ranked:
            keep = self._current_tag if self._current_tag in {
                r[0] for r in ranked
            } else ranked[0][0]
            self._current_tag = keep
            target = next(r for r in ranked if r[0] == keep)
            self._fill_tag_detail(target[0], target[3])
        else:
            clear_layout(self.detail_box)
            self.detail_box.addWidget(make_label(
                "题目标签还没抓到。洛谷题目的标签要逐题抓，"
                "同步时会慢慢补上。", P.dim2, 11))

        if untagged:
            self.rank_panel.body.addWidget(make_label(
                f"{untagged} 道题还没有标签，不进统计。", P.dim2, 10))

    def _fill_rank(self, ranked) -> None:
        clear_layout(self.rank_box)

        if not ranked:
            self.rank_box.addWidget(make_label(
                "同一类题至少做过一道才排得出来。", P.dim2, 11))
            return

        for tag, ok_n, total, rows in ranked[:14]:
            ratio = ok_n / total
            if ratio < 0.5:
                c1, c2 = "#ef8a8a", P.bad
            elif ratio < 0.7:
                c1, c2 = "#f3c060", P.warn
            else:
                c1, c2 = "#86d9a8", P.ok

            row = ProgressRow(tag, ratio, f"{ratio * 100:.0f}%", c1, c2)
            row.setFixedHeight(28)
            row.setToolTip(f"{tag}：{total} 道题，过了 {ok_n} 道")
            row.setCursor(Qt.PointingHandCursor)
            row.mouseReleaseEvent = (  # type: ignore[method-assign]
                lambda e, t=tag, r=rows: self._select_tag(t, r)
            )
            self.rank_box.addWidget(row)

    def _select_tag(self, tag: str, rows) -> None:
        self._current_tag = tag
        self._fill_tag_detail(tag, rows)

    def _fill_tag_detail(self, tag: str, rows) -> None:
        store = self.state.store
        pids = [pid for pid, _ in rows]
        probs = store.get_problems(pids)
        latest = store.last_verdict_map(pids)

        clear_layout(self.detail_box)

        head = QLabel(f"{tag}　{len(rows)} 道")
        head.setStyleSheet(
            f"color:{P.accent}; font-size:12px; padding-bottom:4px;")
        self.detail_box.addWidget(head)

        ordered = sorted(rows, key=lambda x: (x[1], x[0]))
        objs = []
        for pid, _ok in ordered:
            p = probs.get(pid)
            objs.append(p if p else _StubProblem(pid))

        self.detail_list.set_problems(objs, verdicts=latest)

    # -- 换主题 ----------------------------------------------------------

    def restyle(self) -> None:
        """换主题后重涂。"""
        try:
            self.refresh()
        except Exception as e:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).warning("restyle failed: %s", e)
            return
        if hasattr(self.radar, "repaint_theme"):
            self.radar.repaint_theme()
