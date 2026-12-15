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
"""数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


def _ts_to_dt(ts: Optional[int]) -> Optional[datetime]:
    """Unix 时间戳 -> 本地 datetime。"""
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone()


@dataclass
class Problem:
    """一道题目。pid 是全局唯一标识，形如 luogu-P1328 / cf-1921C。"""

    pid: str                    # 全局 id，如 luogu-P1328
    oj: str                     # luogu / codeforces
    local_id: str               # P1328 / 1921C
    title: str = ""
    difficulty: str = ""        # 显示用，如「普及-」「1100」
    difficulty_raw: str = ""    # 原始值，洛谷是数字，CF 是分数
    tags: list[str] = field(default_factory=list)
    url: str = ""

    def __post_init__(self) -> None:
        if not self.url:
            self.url = make_problem_url(self.oj, self.local_id)


def make_problem_url(oj: str, local_id: str) -> str:
    """按 OJ 生成题目链接。"""
    if oj == "luogu":
        return f"https://www.luogu.com.cn/problem/{local_id}"
    if oj == "codeforces":
        # CF 的题号是 1921C，拆成 contest=1921, index=C
        contest = "".join(c for c in local_id if c.isdigit())
        index = "".join(c for c in local_id if c.isalpha())
        return f"https://codeforces.com/problemset/problem/{contest}/{index}"
    return ""


@dataclass
class Submission:
    """一次提交。"""

    oj: str
    local_id: str
    verdict: str                # AC / WA / TLE / RE ...
    submitted_at: int           # Unix 时间戳
    pid: str = ""
    title: str = ""

    def __post_init__(self) -> None:
        if not self.pid:
            self.pid = f"{self.oj}-{self.local_id}"

    @property
    def submitted_dt(self) -> datetime:
        return _ts_to_dt(self.submitted_at)  # type: ignore[return-value]


@dataclass
class Contest:
    """一场比赛。"""

    oj: str
    contest_id: str
    name: str
    start_time: int
    duration_seconds: int
    url: str = ""
    rated: bool = False
    kind: str = ""              # Div.2 / ICPC / 洛谷月赛 ...
    problem_count: int = 0

    @property
    def start_dt(self) -> datetime:
        return _ts_to_dt(self.start_time)  # type: ignore[return-value]

    @property
    def end_time(self) -> int:
        return self.start_time + self.duration_seconds

    def status_at(self, now: Optional[datetime] = None) -> str:
        """返回 upcoming / live / finished。"""
        now = now or datetime.now(tz=timezone.utc)
        now_ts = int(now.timestamp())
        if now_ts < self.start_time:
            return "upcoming"
        if now_ts < self.end_time:
            return "live"
        return "finished"


@dataclass
class Training:
    """一个题单。"""

    id: int
    name: str
    description: str = ""
    group_name: str = ""        # 分组名，如「按书」「按专题」
    source: str = "local"       # local / luogu
    remote_id: str = ""         # 洛谷题单 id
    created_at: int = 0
    sort_order: int = 0


@dataclass
class TrainingItem:
    """题单里的一道题。"""

    training_id: int
    pid: str
    oj: str
    local_id: str
    sort_order: int = 0
    last_verdict: str = ""      # 最后一次提交状态，空字符串表示还没交过
    last_submit_at: int = 0
    note: str = ""
    title: str = ""
    difficulty: str = ""
    tags: list[str] = field(default_factory=list)
