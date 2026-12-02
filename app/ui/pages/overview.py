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
"""概览页：指标卡 + 热力图 + 每日投入 + rating + 最近提交。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from app.core.timeest import estimate_sessions, streak_days
from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.layoututil import clear_layout
from app.ui.widgets.charts import BarChart, HeatmapWidget, LineChart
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

        # 每日投入 + rating
        row2 = QHBoxLayout()
        row2.setSpacing(11)

        bar_panel = Panel()
        bar_panel.body.addWidget(SectionTitle("每日投入", "小时"))
        self.bars = BarChart()
        bar_panel.body.addWidget(self.bars)
        bar_panel.body.addWidget(make_label(
            "由同一天相邻提交的时间戳推算：间隔 25 分钟内归为一段，单条至少计 3 分钟。",
            P.dim2, 10,
        ))
        row2.addWidget(bar_panel, 1)

        rating_panel = Panel()
        self.rating_right = QLabel("")
        rh = SectionTitle("Codeforces Rating", "1479")
        rating_panel.body.addWidget(rh)
        self.rating_chart = LineChart()
        rating_panel.body.addWidget(self.rating_chart)
        row2.addWidget(rating_panel, 1)

        lay.addLayout(row2)

        # 弱点 + 最近
        row3 = QHBoxLayout()
        row3.setSpacing(11)

        weak_panel = Panel()
        weak_panel.body.addWidget(SectionTitle("总挂的知识点", "按通过率"))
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
        row = QHBoxLayout()
        row.setSpacing(11)
        self.card_today = Card("今天", "0 题", "", P.accent)
        self.card_week = Card("本周", "0 题", "", P.accent)
        self.card_streak = Card("连续", "0 天", "", P.ok)
        self.card_total = Card("累计投入", "0 小时", "推算值", P.warn)
        for c in (self.card_today, self.card_week,
                  self.card_streak, self.card_total):
            row.addWidget(c, 1)
        return row

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        store = self.state.store
        subs = store.get_submissions()
        timestamps = [s.submitted_at for s in subs]

        # 按天统计
        day_counts: dict[str, int] = {}
        for s in subs:
            key = datetime.fromtimestamp(s.submitted_at).strftime("%Y-%m-%d")
            day_counts[key] = day_counts.get(key, 0) + 1

        today = date.today()
        today_key = today.strftime("%Y-%m-%d")
        week_start = today - timedelta(days=today.weekday())
        week_count = sum(
            n for d, n in day_counts.items()
            if d >= week_start.strftime("%Y-%m-%d")
        )

        cur_streak, longest = streak_days(list(day_counts.keys()))

        total_min = 0.0
        if timestamps:
            total_min = sum(s.minutes for s in estimate_sessions(timestamps))

        self.card_today.set_value(f"{day_counts.get(today_key, 0)} 题")
        yesterday = (today - timedelta(days=1)).strftime("%Y-%m-%d")
        diff = day_counts.get(today_key, 0) - day_counts.get(yesterday, 0)
        if diff > 0:
            self.card_today.set_note(f"比昨天 +{diff}", P.ok)
        elif diff < 0:
            self.card_today.set_note(f"比昨天 {diff}", P.bad)
        else:
            self.card_today.set_note("跟昨天一样")

        self.card_week.set_value(f"{week_count} 题")
        days_passed = today.weekday() + 1
        self.card_week.set_note(f"日均 {week_count / days_passed:.1f} 题"
                                if week_count else "")

        self.card_streak.set_value(f"{cur_streak} 天")
        self.card_streak.set_note(f"最长 {longest} 天", P.ok)

        self.card_total.set_value(f"{total_min / 60:.1f} 小时")
        self.card_total.set_note("推算值 ±15%", P.warn)

        # 热力图
        self.heatmap.set_data(day_counts)
        active_days = len(day_counts)
        self.heat_right.setText(
            f"共 {len(subs)} 题 · 活跃 {active_days} 天" if subs else ""
        )

        # 今日详情
        self._fill_today(today_key, day_counts)

        # 每日投入（近 28 天）
        # 不能每个日期都把 subs 从头扫一遍——5000 条提交 × 28 天就是
        # 十四万次 datetime 转换。先一次性按天分桶，再查表。
        by_day: dict[str, list[int]] = {}
        for s in subs:
            key = datetime.fromtimestamp(s.submitted_at).strftime("%Y-%m-%d")
            by_day.setdefault(key, []).append(s.submitted_at)

        bars: list[tuple[str, float]] = []
        for i in range(27, -1, -1):
            key = (today - timedelta(days=i)).strftime("%Y-%m-%d")
            ts = by_day.get(key, ())
            mins = sum(x.minutes for x in estimate_sessions(ts)) if ts else 0.0
            bars.append((key, mins / 60.0))
        self.bars.set_data(bars)

        # rating
        ratings = store.list_cf_ratings()
        if ratings:
            pts = [(str(r["contest_id"]), float(r["new_rating"])) for r in ratings]
            self.rating_chart.set_data(pts)
            latest = ratings[-1]["new_rating"]
            # 更新标题里的分数
            head = self.rating_chart.parentWidget()
            for child in head.findChildren(QLabel):
                if "Rating" in child.text():
                    child.setText("Codeforces Rating")
        else:
            self.rating_chart.set_data([])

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
        ac = sum(1 for s in subs if s.verdict == "AC")
        bad = len(subs) - ac
        ts = [s.submitted_at for s in subs]
        mins = sum(x.minutes for x in estimate_sessions(ts)) if ts else 0.0

        self.today_stat.setText(
            f'<div style="line-height:2">'
            f'AC <b style="color:{P.ok}">{ac}</b> 题　'
            f'未过 <b style="color:{P.bad}">{bad}</b> 题<br>'
            f'用时 <b style="color:{P.txt}">{mins / 60:.1f}</b> 小时 '
            f'<span style="font-size:10px;color:{P.dim2}">推算</span>'
            f'</div>'
        )


    def _fill_weak(self) -> None:
        clear_layout(self.weak_box)

        stats = self._tag_stats()
        if not stats:
            self.weak_box.addWidget(make_label("数据还不够，多刷几题就有了。", P.dim2, 11))
            return

        from app.ui.widgets.charts import ProgressRow

        for name, (ac, total) in stats[:6]:
            ratio = ac / total if total else 0
            if ratio < 0.5:
                c1, c2 = "#ef8a8a", P.bad
            elif ratio < 0.7:
                c1, c2 = "#f3c060", P.warn
            else:
                c1, c2 = "#86d9a8", P.ok
            row = ProgressRow(name, ratio, f"{ratio * 100:.0f}%", c1, c2)
            row.setFixedHeight(28)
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
                self.recent_box.addWidget(HLine())


    def restyle(self) -> None:
        """换主题后重涂。"""
        try:
            self.refresh()
        except Exception as e:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).warning("restyle failed: %s", e)
            return

        # 自绘控件在数据没变时不会自己重画，得显式戳一下
        for w in (self.heatmap, self.bars, self.rating_chart):
            if hasattr(w, "repaint_theme"):
                w.repaint_theme()
