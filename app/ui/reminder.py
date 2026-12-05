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
"""比赛提醒。

存进数据库只是一个「登记」，真正响起来得有人定时去看。
这里做两件事：
  1. 每分钟扫一遍设置了提醒的比赛；
  2. 到点了弹通知（系统托盘气泡 + 窗口内提示），并把 fired 标上，避免重复弹。

提醒规则：
  - 提前 N 分钟（默认 30）提醒一次
  - 开赛那一刻再提醒一次（如果提前量已经过了）
  - 一场比赛最多提醒两次，之后不再骚扰
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from app.core.models import Contest
from app.storage.store import Store


class ContestReminder(QObject):
    """定时检查比赛提醒。"""

    # (比赛, 距开赛还有多少秒, 是不是刚刚开赛)
    due = Signal(object, int, bool)

    def __init__(self, store: Store, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.store = store
        self._fired: set[tuple[str, str, str]] = set()  # (oj, id, 阶段)
        self._timer = QTimer(self)
        self._timer.setInterval(60 * 1000)   # 每分钟
        self._timer.timeout.connect(self.check)

    def start(self) -> None:
        self._timer.start()
        # 启动后稍等一下再查，别跟窗口初始化抢
        QTimer.singleShot(3000, self.check)

    def stop(self) -> None:
        self._timer.stop()

    def check(self) -> None:
        """扫一遍，有到点的就发信号。"""
        reminders = self.store.list_reminders()
        if not reminders:
            return

        contests = {(c.oj, c.contest_id): c for c in self.store.list_contests()}
        now = int(time.time())

        for (oj, cid), lead_minutes in reminders.items():
            c = contests.get((oj, cid))
            if c is None:
                continue
            status = c.status_at()
            if status == "finished":
                continue

            remaining = c.start_time - now

            # 阶段一：提前提醒
            key_lead = (oj, cid, "lead")
            if (
                status == "upcoming"
                and key_lead not in self._fired
                and 0 < remaining <= lead_minutes * 60
            ):
                self._fired.add(key_lead)
                self.due.emit(c, remaining, False)
                continue

            # 阶段二：刚开赛（开赛 5 分钟内）
            key_start = (oj, cid, "start")
            if (
                status == "live"
                and key_start not in self._fired
                and -300 <= remaining <= 0
            ):
                self._fired.add(key_start)
                self.due.emit(c, remaining, True)
                continue

            # 开赛前就已经过了提前量才设的提醒，开赛时补一次
            key_start2 = (oj, cid, "start")
            if (
                status == "live"
                and key_start2 not in self._fired
                and key_lead not in self._fired
                and remaining < -300
            ):
                # 已经开了很久，就别补了，标记掉免得反复判断
                self._fired.add(key_start2)


def format_remaining(seconds: int) -> str:
    """把秒数说成人话。"""
    if seconds <= 0:
        return "已经开始"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} 分钟后"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} 小时 {minutes % 60} 分后"
    days = hours // 24
    return f"{days} 天 {hours % 24} 小时后"


def reminder_text(c: Contest, remaining: int, started: bool) -> tuple[str, str]:
    """生成通知的标题和正文。"""
    oj_name = "洛谷" if c.oj == "luogu" else "Codeforces"
    if started:
        title = f"{oj_name} 比赛开始了"
    else:
        title = f"{oj_name} 比赛 {format_remaining(remaining)}开始"

    body = c.name
    start = c.start_dt
    body += f"\n{start:%m-%d %H:%M}　时长 {c.duration_seconds / 3600:.1f} 小时"
    if c.rated:
        body += "　·　Rated"
    return title, body
