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
"""时间估算：从提交时间戳推算每次练习坐了多久。

两个 OJ 都只给提交时刻，不给时长，所以只能推算。规则：
  1. 把同一天的提交按时间排开；
  2. 相邻间隔 ≤ SESSION_GAP_MINUTES 就算同一段，否则断开；
  3. 一段的时长 = 最后一次 - 第一次，再加一个尾巴（单条提交占用时间）；
  4. 单条提交至少算 MIN_SUBMIT_MINUTES。

这是估算，别当精确值用。界面上会标「推算」。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Sequence

from app import config as cfg


@dataclass
class Session:
    """一次连续练习。"""

    start: datetime
    end: datetime
    count: int

    @property
    def minutes(self) -> float:
        return (self.end - self.start).total_seconds() / 60.0


def estimate_sessions(
    timestamps: Sequence[int],
    gap_minutes: int = cfg.SESSION_GAP_MINUTES,
    min_minutes: int = cfg.MIN_SUBMIT_MINUTES,
) -> list[Session]:
    """把一串提交时间戳切成若干连续段。"""
    if not timestamps:
        return []

    ts = sorted(timestamps)
    gap = gap_minutes * 60
    sessions: list[Session] = []

    seg_start = ts[0]
    seg_end = ts[0]
    seg_count = 1

    for t in ts[1:]:
        if t - seg_end <= gap:
            seg_end = t
            seg_count += 1
        else:
            sessions.append(_make_session(seg_start, seg_end, seg_count))
            seg_start = seg_end = t
            seg_count = 1
    sessions.append(_make_session(seg_start, seg_end, seg_count))
    return [_pad_minimum(s, min_minutes) for s in sessions]


def _make_session(start_ts: int, end_ts: int, count: int) -> Session:
    return Session(
        start=datetime.fromtimestamp(start_ts),
        end=datetime.fromtimestamp(end_ts),
        count=count,
    )


def _pad_minimum(s: Session, min_minutes: int) -> Session:
    """单段时长为 0（只有一条提交）时补一个尾巴。"""
    if (s.end - s.start).total_seconds() / 60.0 < min_minutes:
        return Session(start=s.start, end=s.start + timedelta(minutes=min_minutes),
                       count=s.count)
    return s


def total_minutes(timestamps: Iterable[int]) -> float:
    return sum(s.minutes for s in estimate_sessions(list(timestamps)))


def daily_minutes(timestamps: Iterable[int]) -> dict[str, float]:
    """按日期汇总分钟数。"""
    buckets: dict[str, list[int]] = {}
    for t in timestamps:
        key = datetime.fromtimestamp(t).strftime("%Y-%m-%d")
        buckets.setdefault(key, []).append(t)
    return {k: total_minutes(v) for k, v in buckets.items()}


def streak_days(days: Sequence[str]) -> tuple[int, int]:
    """算连续天数。

    返回 (当前连续, 历史最长)。days 是 'YYYY-MM-DD' 字符串。
    """
    if not days:
        return 0, 0
    uniq = sorted({datetime.strptime(d, "%Y-%m-%d").date() for d in days})

    longest = 1
    cur = 1
    for prev, now in zip(uniq, uniq[1:]):
        if (now - prev).days == 1:
            cur += 1
            longest = max(longest, cur)
        else:
            cur = 1

    # 当前连续：从最后一天往回数，允许「今天还没练」不算断
    today = datetime.now().date()
    last = uniq[-1]
    if (today - last).days > 1:
        return 0, longest

    run = 1
    for prev, now in zip(reversed(uniq[:-1]), reversed(uniq)):
        if (now - prev).days == 1:
            run += 1
        else:
            break
    return run, longest
