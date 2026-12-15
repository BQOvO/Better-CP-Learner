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
"""比赛页：倒计时 + 按天分组的比赛列表。"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from app.core.models import Contest
from app.ui.reminder import format_remaining
from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.layoututil import clear_layout
from app.ui.widgets.common import HLine, Panel, SectionTitle, make_label


def fmt_remaining(seconds: int) -> str:
    if seconds <= 0:
        return "已结束"
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d > 0:
        return f"{d}天{h:02d}:{m:02d}"
    return f"{h:02d}:{m:02d}"


class ContestRow(QFrame):
    """一场比赛。"""

    def __init__(self, contest: Contest, on_remind, on_open,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.contest = contest
        status = contest.status_at()

        self.setCursor(Qt.PointingHandCursor)

        # 外观全部交给全局样式表，靠属性区分状态。
        # 逐行 setStyleSheet 会触发 Qt 重新解析整张表，几十行叠起来很贵。
        self.setObjectName("contestRow")
        if status == "live":
            self.setProperty("live", "true")
        elif status == "upcoming":
            start_dt = contest.start_dt
            if (start_dt - datetime.now(tz=start_dt.tzinfo)).total_seconds() < 86400:
                self.setProperty("soon", "true")
        self.setMinimumHeight(66)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(17, 12, 16, 12)
        lay.setSpacing(14)

        # 时间
        timebox = QVBoxLayout()
        timebox.setSpacing(2)
        start_txt = QLabel(contest.start_dt.strftime("%H:%M"))
        start_txt.setStyleSheet(f"color:{P.txt}; font-size:15px; font-weight:600; border:none;")
        timebox.addWidget(start_txt)
        dur_h = contest.duration_seconds / 3600
        dur_txt = QLabel(f"{dur_h:.1f} 小时" if dur_h < 24 else f"{dur_h / 24:.0f} 天")
        dur_txt.setStyleSheet(f"color:{P.dim2}; font-size:10px; border:none;")
        timebox.addWidget(dur_txt)
        tb = QWidget()
        tb.setLayout(timebox)
        tb.setFixedWidth(64)
        tb.setStyleSheet("background:transparent; border:none;")
        lay.addWidget(tb)

        # 信息
        info = QVBoxLayout()
        info.setSpacing(5)
        title = QLabel(contest.name)
        title.setStyleSheet(
            f"color:{P.txt}; font-size:13px; background:transparent;"
        )
        title.setTextInteractionFlags(Qt.NoTextInteraction)
        title.setWordWrap(False)
        info.addWidget(title)

        pills = QHBoxLayout()
        pills.setSpacing(7)

        oj = QLabel("洛谷" if contest.oj == "luogu" else "CF")
        oj.setStyleSheet(
            f"background:{P.luogu if contest.oj == 'luogu' else P.cf};"
            f"color:#fff; font-size:9px; padding:1.5px 7px; border-radius:3px;"
        )
        pills.addWidget(oj)

        if contest.kind:
            k = QLabel(contest.kind)
            k.setStyleSheet(
                f"background:{P.panel2}; color:{P.dim}; font-size:9.5px;"
                f"padding:1.5px 7px; border-radius:3px;"
            )
            pills.addWidget(k)

        if contest.rated:
            r = QLabel("Rated")
            r.setStyleSheet(
                f"background:{P.warn_bg}; color:{P.warn}; font-size:9.5px;"
                f"padding:1.5px 7px; border-radius:3px;"
            )
            pills.addWidget(r)

        if status == "live":
            lv = QLabel("进行中")
            lv.setStyleSheet(
                f"background:{P.ok_bg}; color:{P.ok}; font-size:9.5px;"
                f"padding:1.5px 7px; border-radius:3px;"
            )
            pills.addWidget(lv)

        pills.addStretch(1)
        info.addLayout(pills)
        lay.addLayout(info, 1)

        # 剩余时间 + 铃铛
        rem = QVBoxLayout()
        rem.setSpacing(4)
        now = int(datetime.now().timestamp())
        if status == "upcoming":
            secs = contest.start_time - now
            rem_lab = QLabel(fmt_remaining(secs) + "后")
            col = P.warn if secs < 86400 else P.dim
            rem_lab.setStyleSheet(f"color:{col}; font-size:11px; border:none;")
        elif status == "live":
            secs = contest.end_time - now
            rem_lab = QLabel(f"剩 {fmt_remaining(secs)}")
            rem_lab.setStyleSheet(f"color:{P.ok}; font-size:11px; border:none;")
        else:
            rem_lab = QLabel("已结束")
            rem_lab.setStyleSheet(f"color:{P.dim2}; font-size:11px; border:none;")
        rem_lab.setAlignment(Qt.AlignRight)
        rem.addWidget(rem_lab)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(6)
        btn_box.addStretch(1)

        result = on_remind(contest, check_only=True)
        remind = QPushButton("🔔" if result else "🔕")
        remind.setFixedSize(30, 26)
        remind.setCursor(Qt.PointingHandCursor)
        remind.setToolTip("已设置提醒，再点取消" if result else "到点提醒我")
        if result:
            remind.setStyleSheet(
                f"background:{P.accent_bg}; border:1px solid {P.accent};"
                f"color:{P.accent}; border-radius:6px; font-size:12px;"
                f"padding:0px;"
            )
        else:
            remind.setStyleSheet(
                f"background:{P.panel}; border:1px solid {P.line};"
                f"color:{P.dim2}; border-radius:6px; font-size:12px;"
                f"padding:0px;"
            )
        remind.clicked.connect(lambda: on_remind(contest))
        btn_box.addWidget(remind)

        rem.addLayout(btn_box)
        rb = QWidget()
        rb.setLayout(rem)
        rb.setFixedWidth(112)
        rb.setStyleSheet("background:transparent; border:none;")
        lay.addWidget(rb)

        self.mouseReleaseEvent = (  # type: ignore[method-assign]
            lambda e: on_open(contest) if e.button() == Qt.LeftButton else None
        )


class ContestsPage(QWidget):
    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.NoFrame)
        # 存成属性：点「提醒」后要恢复滚动位置，不然列表重建就跳到底
        self.scroll = scroll
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(0, 0, 8, 0)
        self.lay.setSpacing(12)

        # 倒计时区
        self.hero = Panel(padding=20)
        self.hero.setMinimumHeight(120)
        self.lay.addWidget(self.hero)

        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(8)
        self.lay.addLayout(self.list_box)
        self.lay.addStretch(1)

        # 每秒刷新倒计时
        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._update_countdown)
        self._tick.start()

        self._next: Optional[Contest] = None
        self._cd_label: Optional[QLabel] = None

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        contests = self.state.contests_upcoming(40)
        now = int(datetime.now().timestamp())

        # 找下一场
        upcoming = [c for c in contests if c.start_time > now]
        live = [c for c in contests if c.status_at() == "live"]
        self._next = live[0] if live else (upcoming[0] if upcoming else None)

        self._build_hero()
        self._build_list(contests)

    def _build_hero(self) -> None:
        clear_layout(self.hero.body)

        if not self._next:
            self.hero.body.addWidget(make_label(
                "最近没有比赛。同步一次就有了。", P.dim2, 12))
            return

        c = self._next
        status = c.status_at()

        lay = QHBoxLayout()
        lay.setSpacing(20)

        left = QVBoxLayout()
        left.setSpacing(7)

        oj_name = "洛谷" if c.oj == "luogu" else "Codeforces"
        if status == "live":
            kicker_text = f"正在进行 · {oj_name}"
        else:
            kicker_text = f"下一场 · {oj_name}"
        kicker = QLabel(kicker_text)
        kicker.setStyleSheet(
            f"color:{P.ok if status == 'live' else P.accent};"
            f"font-size:11px; letter-spacing:1.2px;"
        )
        left.addWidget(kicker)

        name = QLabel(c.name)
        name.setWordWrap(True)
        name.setStyleSheet(f"color:{P.txt}; font-size:18px; font-weight:600;")
        left.addWidget(name)

        start = c.start_dt
        dur_h = c.duration_seconds / 3600
        meta = QLabel(
            f"{start:%m-%d %H:%M} 开始　·　时长 {dur_h:.1f} 小时"
            + (f"　·　{c.problem_count} 题" if c.problem_count else "")
        )
        meta.setStyleSheet(f"color:{P.dim}; font-size:12px;")
        left.addWidget(meta)
        lay.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(6)
        self._cd_label = QLabel("")
        self._cd_label.setAlignment(Qt.AlignRight)
        self._cd_label.setStyleSheet(
            f"color:{P.accent}; font-size:30px; font-weight:600;"
        )
        right.addWidget(self._cd_label)

        lab = QLabel("距离开始" if status == "upcoming" else "剩余时间")
        lab.setAlignment(Qt.AlignRight)
        lab.setStyleSheet(f"color:{P.dim2}; font-size:10px; letter-spacing:.8px;")
        right.addWidget(lab)

        btns = QHBoxLayout()
        btns.setSpacing(7)
        btns.addStretch(1)
        go = QPushButton("去看看")
        go.clicked.connect(lambda: self.state.open_url(c.url))
        btns.addWidget(go)
        remind = QPushButton("提醒我")
        remind.setObjectName("primary")
        remind.clicked.connect(lambda: self._toggle_reminder(c))
        btns.addWidget(remind)
        right.addLayout(btns)

        lay.addLayout(right)
        self.hero.body.addLayout(lay)
        self._update_countdown()

    def _update_countdown(self) -> None:
        if not self._next or not self._cd_label:
            return
        # 页面不可见时没必要每秒刷新，省点 CPU
        if not self.isVisible():
            return
        now = int(datetime.now().timestamp())
        c = self._next
        if c.start_time > now:
            self._cd_label.setText(fmt_remaining(c.start_time - now))
        else:
            self._cd_label.setText(fmt_remaining(c.end_time - now))

    def showEvent(self, event) -> None:  # noqa: N802
        """切回本页时立刻刷新一次倒计时，别等下一秒。"""
        super().showEvent(event)
        self._update_countdown()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)

    MAX_ROWS = 20   # 列表最多显示这么多场，多了没人看

    def _build_list(self, contests: list[Contest]) -> None:
        clear_layout(self.list_box)

        if not contests:
            self.list_box.addWidget(make_label(
                "还没有比赛数据。点右上角「同步数据」。", P.dim2, 12))
            return

        # 每场一行、每行十来个控件，全画出来几百个就慢了。
        # 挑最近的 N 场（含正在进行和刚结束的），月份分组只在里面分。
        now_ts = int(datetime.now().timestamp())
        recent = [c for c in contests if c.end_time >= now_ts - 3600 * 6]
        recent.sort(key=lambda c: c.start_time)
        shown = recent[: self.MAX_ROWS]
        hidden = len(recent) - len(shown)

        # 按天分组
        groups: dict[str, list[Contest]] = {}
        for c in shown:
            key = c.start_dt.strftime("%m-%d")
            groups.setdefault(key, []).append(c)

        today = datetime.now().strftime("%m-%d")
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%m-%d")

        for day in sorted(groups.keys()):
            cs = groups[day]
            label_text = day
            weekday = cs[0].start_dt.strftime("%a")
            weekday_cn = {"Mon": "周一", "Tue": "周二", "Wed": "周三",
                          "Thu": "周四", "Fri": "周五", "Sat": "周六",
                          "Sun": "周日"}.get(weekday, weekday)
            if day == today:
                label_text = f"今天 · {day} {weekday_cn}"
            elif day == tomorrow:
                label_text = f"明天 · {day} {weekday_cn}"
            else:
                label_text = f"{day} {weekday_cn}"

            head = QHBoxLayout()
            hl = QLabel(label_text)
            color = P.accent if day == today else P.dim2
            hl.setStyleSheet(f"color:{color}; font-size:11px;")
            head.addWidget(hl)
            head.addStretch(1)
            self.list_box.addLayout(head)

            for c in cs:
                row = ContestRow(c, self._toggle_reminder,
                                 lambda x: self.state.open_url(x.url))
                self.list_box.addWidget(row)

        if hidden > 0:
            self.list_box.addWidget(make_label(
                f"还有 {hidden} 场更远的比赛没列出。", P.dim2, 10))



    # -- 提醒 ------------------------------------------------------------

    def _toggle_reminder(self, contest: Contest, check_only: bool = False):
        store = self.state.store
        existing = store.list_reminders()
        key = (contest.oj, contest.contest_id)
        has = key in existing

        if check_only:
            return has

        # 记下滚动位置。refresh() 会重建整个列表，不恢复的话
        # 点完提醒会「唰」地跳到底部——这就是之前说的「点提醒只让窗口
        # 滑到最底下」。
        bar = None
        try:
            bar = self.scroll.verticalScrollBar()
            pos = bar.value()
        except Exception:  # noqa: BLE001
            pos = None

        if has:
            store.remove_reminder(contest.oj, contest.contest_id)
            self.state.notify_toast(
                f"已取消提醒：{contest.name[:18]}", "info")
        else:
            store.set_reminder(contest.oj, contest.contest_id, 30)
            # 立刻给反馈。光写库不吭声，人会以为按钮坏了。
            left = contest.start_time - int(time.time())
            when = format_remaining(left) if left > 0 else "开赛后"
            self.state.notify_toast(
                f"提醒已设：{when}提前 30 分钟提醒", "ok")

        self.refresh()

        if pos is not None and bar is not None:
            try:
                self.scroll.verticalScrollBar().setValue(pos)
            except Exception:  # noqa: BLE001
                pass
        return not has


    def restyle(self) -> None:
        """换主题后重涂。"""
        try:
            self.refresh()
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("restyle failed: %s", e)
