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
"""知识点页。

只看一件事：哪些知识点的题你总挂。

上半是汇总（做了多少、过了多少、通过率），
下半左边是按通过率排的榜，右边是选中那类题的具体列表。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.charts import ProgressRow
from app.ui.widgets.common import Panel, SectionTitle, make_label
from app.ui.widgets.layoututil import clear_layout
from app.ui.widgets.problemlist import ProblemListView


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


class TopicsPage(QWidget):
    """知识点通过率页。"""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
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

        row = QHBoxLayout()
        row.setSpacing(11)

        self.rank_panel = Panel()
        self.rank_panel.body.addWidget(
            SectionTitle("按知识点看", "最上面就是总挂的"))
        self.rank_box = QVBoxLayout()
        self.rank_box.setSpacing(3)
        self.rank_panel.body.addLayout(self.rank_box)
        self.rank_panel.body.addStretch(1)
        row.addWidget(self.rank_panel, 1)

        self.detail_panel = Panel()
        self.detail_panel.body.addWidget(SectionTitle("这个知识点的题"))
        self.detail_box = QVBoxLayout()
        self.detail_box.setSpacing(0)
        self.detail_panel.body.addLayout(self.detail_box)

        self.detail_list = ProblemListView(
            on_open=self.state.open_problem, parent=self.detail_panel
        )
        self.detail_list.setVisible(False)
        self.detail_panel.body.addWidget(self.detail_list)
        self.detail_panel.body.addStretch(1)
        row.addWidget(self.detail_panel, 1)

        self.lay.addLayout(row)
        self.lay.addStretch(1)

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        from app.core.analysis import compute_weakness, today_str

        store = self.state.store
        subs = store.get_submissions()

        clear_layout(self.summary.body)

        if not subs:
            self.summary.body.addWidget(make_label(
                "还没有提交记录，先去「设置」填账号，点右上角同步。",
                P.dim2, 12))
            clear_layout(self.rank_box)
            clear_layout(self.detail_box)
            return

        pids = {s.pid for s in subs}
        probs = store.get_problems(pids)
        ac_pids = {s.pid for s in subs if s.verdict == "AC"}

        report = compute_weakness(subs, probs)

        total = len(pids)
        ac = len(ac_pids)
        items = [
            ("做过的题", f"{total}", P.txt),
            ("过了的", f"{ac}", P.ok),
            ("没过", f"{total - ac}", P.bad),
            ("知识点", f"{len(report.tags)}", P.txt),
            ("总提交", f"{len(subs)}", P.txt),
        ]
        self._build_summary(items)

        self.summary.body.addWidget(make_label(
            "下面每题数是「为这个知识点做过多少道不同的题」，"
            "条的长短按最多的那一类比。颜色看 AC 率：绿=顺、黄=一般、红=卡。",
            P.dim2, 10))

        self._ranked = report.tags
        self._fill_rank(report.tags, report.overall_rate)

        if report.tags:
            keep = self._current_tag if self._current_tag in {
                r.tag for r in report.tags
            } else report.tags[0].tag
            self._current_tag = keep
            target = next(r for r in report.tags if r.tag == keep)
            self._fill_tag_from_stat(target)
        else:
            clear_layout(self.detail_box)
            self.detail_box.addWidget(make_label(
                "同一类题至少做过几次才排得出来。"
                "题目标签还没抓到的也不进统计。", P.dim2, 11))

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

    def _fill_rank(self, ranked, overall: float = 0.0) -> None:
        """每个知识点做了多少道题。

        以前这里显示的是真实 AC 率百分比。但百分比有个问题：它回答的是
        「我过得顺不顺」，不是你问的「我为这个知识点刷了多少题」。
        对着一个 30% 的条，你看不出那背后是 3 道还是 30 道——而这两件事
        对「该不该继续练这个知识点」的结论完全不同。

        现在显示题数，条的长度按「最多的那个知识点」归一化，颜色仍然
        反映 AC 率（绿=顺，黄=一般，红=卡）。
        """
        clear_layout(self.rank_box)

        if not ranked:
            self.rank_box.addWidget(make_label(
                "同一类题至少做过几次才排得出来。", P.dim2, 11))
            return

        shown = ranked[:14]
        # 条长按最多的那类归一化，这样一眼能看出「哪一类刷得最多」
        most = max(len(s.problems) for s in shown) or 1

        for st in shown:
            n_prob = len(st.problems)
            n_solved = len(st.solved)
            rate = st.ac_rate

            # 颜色反映的是「过得顺不顺」，不是题数
            if rate < 0.4:
                c1, c2 = "#ef8a8a", P.bad
            elif rate < overall:
                c1, c2 = "#f3c060", P.warn
            else:
                c1, c2 = "#86d9a8", P.ok

            ratio = n_prob / most
            row = ProgressRow(
                st.tag, ratio,
                f"{n_prob} 道", c1, c2)
            row.setFixedHeight(28)

            gap_pp = (overall - rate) * 100
            hint = (
                f"{st.tag}：做过 {n_prob} 道，过了 {n_solved} 道\n"
                f"{st.attempts} 次提交，AC {st.ac} 次"
                f"（真实 AC 率 {rate * 100:.0f}%）\n"
            )
            if gap_pp > 1:
                hint += f"比你平均低 {gap_pp:.0f} 个百分点"
            elif gap_pp < -1:
                hint += f"比你平均高 {-gap_pp:.0f} 个百分点"
            else:
                hint += "跟你的平均差不多"
            row.setToolTip(hint)
            row.setCursor(Qt.PointingHandCursor)
            row.mouseReleaseEvent = (  # type: ignore[method-assign]
                lambda e, s=st: self._select_stat(s)
            )
            self.rank_box.addWidget(row)

    def _select_stat(self, st) -> None:
        self._current_tag = st.tag
        self._fill_tag_from_stat(st)

    def _fill_tag_from_stat(self, st) -> None:
        """某个知识点下的题目列表。"""
        store = self.state.store
        pids = sorted(st.problems)
        probs = store.get_problems(pids)
        latest = store.last_verdict_map(pids)

        clear_layout(self.detail_box)

        head = QLabel(
            f"{st.tag}　做过 {len(pids)} 道，过了 {len(st.solved)} 道")
        head.setStyleSheet(
            f"color:{P.accent}; font-size:12px; padding-bottom:4px;")
        self.detail_box.addWidget(head)

        objs = []
        # 没过过的排前面——先看不会的
        for pid in sorted(pids, key=lambda k: (k in st.solved, k)):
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
