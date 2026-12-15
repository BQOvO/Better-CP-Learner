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
"""概览页：指标卡 + 热力图 + 每日投入 + rating + 最近提交。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.state import AppState
from app.ui.theme import SIZE, P
from app.ui.widgets.layoututil import clear_layout
from app.ui.widgets.charts import HeatmapWidget, LineChart
from app.ui.widgets.common import Card, HLine, Panel, SectionTitle, make_label


class OverviewPage(QWidget):
    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(11)

        lay.addLayout(self._build_cards())

        # 热力图 + 今日
        row1 = QHBoxLayout()
        row1.setSpacing(11)

        heat_panel = Panel()
        heat_head = SectionTitle("练题热力图", "近一年")
        self.heat_right = QLabel("")
        self.heat_right.setStyleSheet(f"color:{P.dim2}; font-size:11px;")
        heat_head.layout().insertWidget(2, self.heat_right)
        heat_panel.body.addWidget(heat_head)

        self.heatmap = HeatmapWidget()
        # 给足高度。默认最小高度只有 63px，7 行格子挤成 7px 高，
        # 看着像一排虚线。110px 能让格子接近方形。
        self.heatmap.setMinimumHeight(110)
        heat_panel.body.addWidget(self.heatmap)

        legend = QHBoxLayout()
        legend.setSpacing(5)
        legend.addWidget(make_label("少", P.dim2, 10))
        for c in (P.heat0, P.heat1, P.heat2, P.heat3, P.heat4):
            sq = QLabel()
            sq.setFixedSize(10, 10)
            sq.setStyleSheet(f"background:{c}; border-radius:2px;")
            legend.addWidget(sq)
        legend.addWidget(make_label("多", P.dim2, 10))
        legend.addStretch(1)
        heat_panel.body.addLayout(legend)
        row1.addWidget(heat_panel, 1)

        today_panel = Panel()
        today_panel.body.addWidget(SectionTitle("今日"))
        self.today_stat = QLabel("")
        self.today_stat.setStyleSheet(
            f"color:{P.dim}; font-size:12px; line-height:180%;"
        )
        self.today_stat.setWordWrap(True)
        today_panel.body.addWidget(self.today_stat)
        today_panel.body.addStretch(1)
        w = 300
        today_panel.setFixedWidth(w)
        row1.addWidget(today_panel)

        lay.addLayout(row1)

        # rating 单独一行。
        # 原来左边是「每日投入」柱状图，已经删了——那个小时数是按提交
        # 时间戳推的，休息时间也算在里面，不准也没用。
        rating_panel = Panel()
        self.rating_right = QLabel("")
        # 标题用富文本，刷完数据后会填上「分数 · 段位」
        self.rating_title = QLabel("Codeforces Rating")
        self.rating_title.setTextFormat(Qt.RichText)
        self.rating_title.setStyleSheet(
            f"color:{P.dim}; font-size:{SIZE.BODY}px;")
        rating_panel.body.addWidget(self.rating_title)
        self.rating_chart = LineChart()
        rating_panel.body.addWidget(self.rating_chart)
        lay.addWidget(rating_panel)

        # 弱点 + 最近
        row3 = QHBoxLayout()
        row3.setSpacing(11)

        weak_panel = Panel()
        weak_panel.body.addWidget(SectionTitle("总挂的知识点", "按真实 AC 率"))
        self.weak_box = QVBoxLayout()
        self.weak_box.setSpacing(2)
        weak_panel.body.addLayout(self.weak_box)
        weak_panel.body.addStretch(1)
        row3.addWidget(weak_panel, 1)

        recent_panel = Panel()
        recent_panel.body.addWidget(SectionTitle("最近提交"))
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(0)
        recent_panel.body.addLayout(self.recent_box)
        recent_panel.body.addStretch(1)
        row3.addWidget(recent_panel, 1)

        lay.addLayout(row3)
        lay.addStretch(1)

    # -- 指标卡 ----------------------------------------------------------

    def _build_cards(self) -> QHBoxLayout:
        """四个数字卡，全是「做了多少」这类实实在在的量。

        不放连续天数、累计投入小时——那些是靠提交时间戳推的，既不准
        （休息时间也在里面），对刷题也没帮助。看一眼知道自己做了多少
        就够了。
        """
        row = QHBoxLayout()
        row.setSpacing(11)
        self.card_solved = Card("过了", "0 题", "", P.ok)
        self.card_tried = Card("做过的", "0 题", "", P.accent)
        self.card_subs = Card("提交总数", "0 次", "", P.accent)
        self.card_rate = Card("通过率", "0%", "", P.accent)
        for c in (self.card_solved, self.card_tried,
                  self.card_subs, self.card_rate):
            row.addWidget(c, 1)
        return row

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        from app.core.analysis import local_day

        store = self.state.store
        subs = store.get_submissions()

        # 每天过了几道（去重）。热力图要用，也顺便算「今天」。
        solved_by_day: dict[str, set[str]] = {}
        for s in subs:
            if s.verdict != "AC":
                continue
            key = local_day(s.submitted_at)
            solved_by_day.setdefault(key, set()).add(s.pid)
        day_counts: dict[str, int] = {
            d: len(v) for d, v in solved_by_day.items()
        }

        # 核心就这三个数：做过多少、过了多少、一共交了多少次
        tried_total = len({s.pid for s in subs})
        solved_total = len({s.pid for s in subs if s.verdict == "AC"})
        subs_total = len(subs)
        rate = (solved_total / tried_total * 100) if tried_total else 0.0

        self.card_solved.set_value(f"{solved_total} 题")
        self.card_solved.set_note(
            f"没过的还有 {tried_total - solved_total} 道"
            if tried_total > solved_total else "全过了", P.dim2)

        self.card_tried.set_value(f"{tried_total} 题")
        self.card_tried.set_note("碰过的不同题目", P.dim2)

        self.card_subs.set_value(f"{subs_total} 次")
        # 平均每题交几次，这个数能看出「卡不卡」
        avg = (subs_total / tried_total) if tried_total else 0
        self.card_subs.set_note(
            f"平均每题 {avg:.1f} 次" if tried_total else "", P.dim2)

        self.card_rate.set_value(f"{rate:.0f}%")
        self.card_rate.set_note("过了的 / 做过的", P.dim2)

        # 热力图：格子口径 = 当天 AC 的去重题数
        self.heatmap.set_data(day_counts)
        active_days = len(day_counts)
        self.heat_right.setText(
            f"过了 {solved_total} 道 · 活跃 {active_days} 天" if subs else ""
        )

        # 今日详情
        today_key = date.today().strftime("%Y-%m-%d")
        self._fill_today(today_key, day_counts)

        # rating
        ratings = store.list_cf_ratings()
        if ratings:
            pts = [(str(r["contest_id"]), float(r["new_rating"])) for r in ratings]
            self.rating_chart.set_data(pts)

            latest = int(ratings[-1]["new_rating"])
            peak = max(int(r["new_rating"]) for r in ratings)
            tier = cfg.rating_tier(latest)

            # 标题直接写「1479 · Specialist（青）」。
            # 只给一个数字没人看得懂这算好还是差——CF 的段位是硬信息。
            if hasattr(self, "rating_title"):
                self.rating_title.setText(
                    f'Codeforces Rating　'
                    f'<span style="color:{tier.color}; font-weight:600;">'
                    f'{latest} · {tier.name}</span>'
                    f'<span style="color:{P.dim2}; font-size:10px;">'
                    f'　{tier.cn}　最高 {peak}</span>'
                )
        else:
            self.rating_chart.set_data([])
            if hasattr(self, "rating_title"):
                self.rating_title.setText("Codeforces Rating")
                self.rating_title.setStyleSheet(
                    f"color:{P.dim}; font-size:{SIZE.BODY}px;")

        self._fill_weak()
        self._fill_recent()



    def _fill_today(self, today_key: str, day_counts: dict[str, int]) -> None:
        # 只查今天这一天的提交，别把全部记录再捞一遍
        store = self.state.store
        today_subs = store.get_submissions(since=int(
            datetime.strptime(today_key, "%Y-%m-%d").timestamp()
        ))
        subs = [
            s for s in today_subs
            if datetime.fromtimestamp(s.submitted_at).strftime("%Y-%m-%d") == today_key
        ]
        # 今天做了几「题」用去重 AC 数，提交数是另一回事
        solved = len({s.pid for s in subs if s.verdict == "AC"})
        attempts = len(subs)

        self.today_stat.setText(
            f'<div style="line-height:2">'
            f'过了 <b style="color:{P.ok}">{solved}</b> 道　'
            f'提交 <b style="color:{P.dim}">{attempts}</b> 次'
            f'</div>'
        )


    def _fill_weak(self) -> None:
        """总挂的知识点。

        用**真实 AC 率**（AC 提交数 / 总提交数），不是「这题最后过了没」。
        差别很大：一道题挂十次才 AC，按「最后过了」算它是 100% 通过，
        弱点被抹平；按提交算它是 10%，一眼看出这里在漏。
        """
        from app.core.analysis import compute_weakness
        from app.ui.widgets.charts import ProgressRow

        clear_layout(self.weak_box)

        store = self.state.store
        subs = store.get_submissions()
        if not subs:
            self.weak_box.addWidget(make_label(
                "数据还不够，多刷几题就有了。", P.dim2, 11))
            return

        probs = store.get_problems({s.pid for s in subs})
        report = compute_weakness(subs, probs)
        if not report.tags:
            self.weak_box.addWidget(make_label(
                "同一类题至少做过几次才排得出来。", P.dim2, 11))
            return

        # 概览上只放最弱的 5 个
        for st in report.tags[:5]:
            rate = st.ac_rate
            if rate < report.overall_rate * 0.6:
                c1, c2 = "#ef8a8a", P.bad
            elif rate < report.overall_rate:
                c1, c2 = "#f3c060", P.warn
            else:
                c1, c2 = "#86d9a8", P.ok
            row = ProgressRow(st.tag, rate, f"{rate * 100:.0f}%", c1, c2)
            row.setFixedHeight(28)
            row.setToolTip(
                f"{st.tag}：{st.attempts} 次提交，AC {st.ac} 次"
                f"（真实 AC 率 {rate * 100:.0f}%）\n"
                f"你的平均是 {report.overall_rate * 100:.0f}%")
            self.weak_box.addWidget(row)
            self.weak_box.addSpacing(2)

    def _tag_stats(self) -> list[tuple[str, tuple[int, int]]]:
        """按标签算通过率：该标签下 AC 过的题数 / 总题数。"""
        store = self.state.store
        subs = store.get_submissions()
        if not subs:
            return []
        pids = {s.pid for s in subs}
        probs = store.get_problems(pids)
        ac_pids = {s.pid for s in subs if s.verdict == "AC"}

        buckets: dict[str, list[bool]] = {}
        for pid, p in probs.items():
            if not p.tags:
                continue
            ok = pid in ac_pids
            for tag in p.tags:
                buckets.setdefault(tag, []).append(ok)

        out = []
        for tag, flags in buckets.items():
            if len(flags) < 2:
                continue
            out.append((tag, (sum(flags), len(flags))))
        out.sort(key=lambda x: (x[1][0] / x[1][1], -x[1][1]))
        return out

    def _fill_recent(self) -> None:
        clear_layout(self.recent_box)

        subs = self.state.recent_submissions(8)
        if not subs:
            self.recent_box.addWidget(
                make_label("还没有提交记录。去「设置」填账号，点「同步数据」。",
                           P.dim2, 11)
            )
            return

        from app.ui.widgets.common import OjChip, VerdictBadge

        for i, s in enumerate(subs):
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 7, 0, 7)
            h.setSpacing(10)

            h.addWidget(VerdictBadge(s.verdict))
            h.addWidget(OjChip(s.oj))

            pid = QLabel(s.local_id)
            pid.setStyleSheet(
                f"color:{P.dim}; font-family:Consolas; font-size:11px;"
            )
            pid.setFixedWidth(66)
            h.addWidget(pid)

            name = QLabel(s.title or "—")
            name.setStyleSheet(f"color:{P.txt}; font-size:12px;")
            h.addWidget(name, 1)

            t = QLabel(datetime.fromtimestamp(s.submitted_at).strftime("%H:%M"))
            t.setStyleSheet(f"color:{P.dim2}; font-size:10px;")
            h.addWidget(t)

            # 点一下跳题
            row.setCursor(Qt.PointingHandCursor)
            row.mouseReleaseEvent = (  # type: ignore[method-assign]
                lambda e, oj=s.oj, lid=s.local_id:
                self.state.open_problem(oj, lid)
            )
            self.recent_box.addWidget(row)
            if i < len(subs) - 1:
                self.recent_box.addWidget(HLine(margin=6))


    def restyle(self) -> None:
        """换主题后重涂。"""
        try:
            self.refresh()
        except Exception as e:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).warning("restyle failed: %s", e)
            return

        # 自绘控件在数据没变时不会自己重画，得显式戳一下
        for w in (self.heatmap, self.rating_chart):
            if hasattr(w, "repaint_theme"):
                w.repaint_theme()

        # 分隔线是建成时写死颜色的，换主题得重新上色
        for line in self.findChildren(HLine):
            if hasattr(line, "restyle"):
                line.restyle()
