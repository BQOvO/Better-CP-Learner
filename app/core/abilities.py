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
"""能力画像：从提交记录里算一个人的「五维」。

不是按知识点分的（那是另一回事），是按行为特征分的：

  稳定度   一次通过的比例。高说明想清楚了再写
  精准度   AC/(AC+WA)，只看没过对错的那部分
  抗压度   在比赛（Rated）里的表现 vs 平时
  坚持度   同一道题挂几次还接着交
  速度     从第一次提交到 AC 用了多久

数据全部来自 submissions 表，不需要额外抓东西。

算出来的都是 0~1 的比值，再由雷达图去画。
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Optional, Sequence

from app.core.models import Submission


@dataclass
class AbilityScore:
    """一个维度。"""

    key: str
    name: str
    value: float          # 0~1
    detail: str = ""      # 鼠标悬停时显示的解释


def _group_by_problem(subs: Sequence[Submission]) -> dict[str, list[Submission]]:
    """按题目分组，每组内按时间升序。"""
    buckets: dict[str, list[Submission]] = {}
    for s in subs:
        buckets.setdefault(s.pid, []).append(s)
    for rows in buckets.values():
        rows.sort(key=lambda x: x.submitted_at)
    return buckets


def calc_stability(subs: Sequence[Submission]) -> AbilityScore:
    """稳定度：一次就过的题占比。

    「一次就过」= 这题的第一次提交就是 AC。
    这个指标很诚实——它不管你会不会，只看你写完第一版的水平。
    """
    groups = _group_by_problem(subs)
    if not groups:
        return AbilityScore("stability", "稳定度", 0.0, "还没有提交记录")

    first_try = sum(
        1 for rows in groups.values()
        if rows and rows[0].verdict == "AC"
    )
    total = len(groups)
    ratio = first_try / total
    return AbilityScore(
        "stability", "稳定度", ratio,
        f"{total} 道题里有 {first_try} 道第一次提交就过了",
    )


def calc_precision(subs: Sequence[Submission]) -> AbilityScore:
    """精准度：AC 占全部提交的比例。

    跟稳定度的区别：稳定度按题算，这个按提交算。
    挂很多次才 AC 的题会拉低精准度但不一定拉低稳定度。
    """
    if not subs:
        return AbilityScore("precision", "精准度", 0.0, "还没有提交记录")

    ac = sum(1 for s in subs if s.verdict == "AC")
    ratio = ac / len(subs)
    return AbilityScore(
        "precision", "精准度", ratio,
        f"{len(subs)} 次提交里 {ac} 次 AC",
    )


def calc_persistence(subs: Sequence[Submission]) -> AbilityScore:
    """坚持度：一道题挂了之后还会再交的比例。

    挂了就跑的题算 0 分，挂了继续改的算 1 分。
    这个数据说明你是不是那种「想不出来就放着」的人。
    """
    groups = _group_by_problem(subs)
    if not groups:
        return AbilityScore("persistence", "坚持度", 0.0, "还没有提交记录")

    retried = 0
    failed_at_all = 0
    for rows in groups.values():
        if any(s.verdict != "AC" for s in rows):
            failed_at_all += 1
            # 第一次失败之后还有提交 = 没放弃
            first_fail = next(
                i for i, s in enumerate(rows) if s.verdict != "AC"
            )
            if first_fail < len(rows) - 1:
                retried += 1

    if failed_at_all == 0:
        return AbilityScore(
            "persistence", "坚持度", 1.0,
            "还没挂过题，这维先按满分算",
        )

    ratio = retried / failed_at_all
    return AbilityScore(
        "persistence", "坚持度", ratio,
        f"挂过的 {failed_at_all} 道题里，有 {retried} 道接着改了",
    )


def calc_speed(subs: Sequence[Submission]) -> AbilityScore:
    """速度：从第一次碰这道题到 AC，平均用了多久。

    按 30 分钟为「满分线」：30 分钟内 AC 算 1.0，越久越低，
    超过 3 小时算 0.1 保底（因为那是真的想不出来，不是慢）。

    只统计「AC 之前有过失败提交」的题。一次就过的题算不出耗时——
    第一次提交就是 AC，时间差是 0，把它算进去会让速度虚高到 100%。
    这类题不进速度统计，但会在解释里说明有多少。
    """
    groups = _group_by_problem(subs)
    spans: list[float] = []
    one_shot = 0

    for rows in groups.values():
        acs = [s for s in rows if s.verdict == "AC"]
        if not acs:
            continue

        # 第一次提交就是 AC 的题，没有可测的作答过程
        if rows[0].verdict == "AC":
            one_shot += 1
            continue

        first = rows[0].submitted_at
        first_ac = acs[0].submitted_at
        minutes = max(0.0, (first_ac - first) / 60.0)
        spans.append(minutes)

    if not spans:
        if one_shot:
            return AbilityScore(
                "speed", "速度", 0.0,
                f"{one_shot} 道题都是一次提交就过，没法测作答耗时。"
                f"多做一些需要反复试的题才有这个数据",
            )
        return AbilityScore("speed", "速度", 0.0, "还没有 AC 过的题")

    median = statistics.median(spans)
    # 30 分钟满分，180 分钟 0.1，中间线性
    if median <= 30:
        value = 1.0
    elif median >= 180:
        value = 0.1
    else:
        value = 1.0 - (median - 30) / 150 * 0.9

    detail = f"反复试过的题里，中位耗时 {median:.0f} 分钟"
    if one_shot:
        detail += f"（另有 {one_shot} 道一次就过，不计入）"
    return AbilityScore("speed", "速度", value, detail)


def calc_wide(subs: Sequence[Submission],
              tags_by_pid: dict[str, list[str]]) -> AbilityScore:
    """广度：做过的题覆盖了多少个不同的知识点。

    5 个知识点算 0.2，25 个以上算 1.0。这是唯一跟知识点沾边的一维，
    但它看的是「铺得多宽」而不是「哪块弱」。
    """
    if not subs:
        return AbilityScore("wide", "广度", 0.0, "还没有提交记录")

    tags: set[str] = set()
    for pid in {s.pid for s in subs}:
        for t in tags_by_pid.get(pid, []) or []:
            tags.add(t)

    n = len(tags)
    if n >= 25:
        value = 1.0
    elif n == 0:
        value = 0.0
    else:
        value = min(1.0, 0.2 + (n - 5) / 20 * 0.8) if n > 5 else n / 5 * 0.2

    return AbilityScore(
        "wide", "广度", value,
        f"涉及 {n} 个知识点",
    )


def calc_consistency(subs: Sequence[Submission],
                     days: int = 30) -> AbilityScore:
    """持续性：最近 30 天里有多少天在练。

    这维是「有没有一直在」的意思。30 天里 20 天有提交算满。
    """
    if not subs:
        return AbilityScore("consistency", "持续性", 0.0, "还没有提交记录")

    cutoff = datetime.now() - timedelta(days=days)
    cutoff_ts = int(cutoff.timestamp())
    active_days = {
        datetime.fromtimestamp(s.submitted_at).strftime("%Y-%m-%d")
        for s in subs if s.submitted_at >= cutoff_ts
    }

    n = len(active_days)
    value = min(1.0, n / 20.0)
    return AbilityScore(
        "consistency", "持续性", value,
        f"最近 {days} 天里有 {n} 天在练",
    )


def compute_abilities(subs: Sequence[Submission],
                      tags_by_pid: Optional[dict[str, list[str]]] = None
                      ) -> list[AbilityScore]:
    """算出全部维度，按固定顺序返回。"""
    return [
        calc_stability(subs),
        calc_precision(subs),
        calc_persistence(subs),
        calc_speed(subs),
        calc_wide(subs, tags_by_pid or {}),
        calc_consistency(subs),
    ]
