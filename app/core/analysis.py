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
"""统计口径。

这个文件存在的唯一理由：**把「一个数字是怎么算出来的」写死在一个
地方，而且能测**。之前统计散在页面里，同一个「今天做了几题」在不同
页面可能给出不同的数，还没人说得清哪个对。

三条口径约定（跟参考项目 icpc-workbench 学的，它们那套很稳）：

1. **日子按本地日历切**。凌晨一点做的题算今天，不按 UTC 算——按 UTC
   的话东八区午夜到早上八点的提交会被算进前一天，热力图和日历会错位。

2. **热力图格子是「当天 AC 的去重题数」，不是提交次数**。同一道题提交
   十次才 AC，只点亮一格。提交次数另外记着，悬停时显示。用提交次数着色
   的话，一道难题反复调会变成「今天学了很多」，那是假的。

3. **弱项看真实 AC 率，不是「这题最后过了没」**。一道题挂十次才 AC，
   按「最后过了」算它是 100% 通过，弱点被抹平。真 AC 率 = AC 提交数 /
   总提交数，这才看得出「这个知识点我老是挂」。

第 3 条还有个关键点：**基准是相对你自己整体 AC 率的偏差**，不是绝对
阈值。有人整体 AC 率 45%，那他所有知识点都「低于 60%」，按绝对阈值
看全是弱项，等于没信息。只有明显低于**自己平均**的才算弱项。
"""

from __future__ import annotations

import math
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional

from app.core.models import Problem, Submission

# 样本太少的标签不出结论。洛谷的题一题常挂 5~10 次，
# 3 次以下统计没有说服力，排前面还会误导。
MIN_TAG_ATTEMPTS = 3

# 热力图分档：按当天非零分布的四分位数切，不是写死 1/3/5/10。
# 写死的问题：一个人每天刷 2 题，那四档全落空，热力图一片同色，
# 「今天练了没有」都读不出来。
HEATMAP_LEVELS = 4


# ---------------------------------------------------------------------------
# 日期工具
# ---------------------------------------------------------------------------

def local_day(ts: int) -> str:
    """时间戳 -> 本地日历日 `YYYY-MM-DD`。

    用 fromtimestamp（走本地时区），不是 utcfromtimestamp。
    后者在 Windows 上还要手工补时差，补错了就整天错位。
    """
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def today_str() -> str:
    return date.today().strftime("%Y-%m-%d")


def day_range(end: str, days: int) -> list[str]:
    """从 end 往前数 days 天（含 end），按时间正序。连续、不跳日。"""
    d = datetime.strptime(end, "%Y-%m-%d").date()
    out = [d - timedelta(days=i) for i in range(days - 1, -1, -1)]
    return [x.strftime("%Y-%m-%d") for x in out]


# ---------------------------------------------------------------------------
# 热力图
# ---------------------------------------------------------------------------

class HeatDay:
    """热力图里的一格。"""

    __slots__ = ("date", "attempts", "ac", "solved")

    def __init__(self, date: str) -> None:
        self.date = date
        self.attempts = 0     # 当天提交总数
        self.ac = 0           # 当天 AC 提交数
        self.solved: set[str] = set()   # 当天 AC 的去重题目

    @property
    def solved_count(self) -> int:
        return len(self.solved)


def compute_heatmap(subs: Iterable[Submission], days: int = 365,
                    end: Optional[str] = None) -> list[HeatDay]:
    """近 N 天逐日刷题情况。窗口内没有提交的日子补零，日期连续。"""
    end = end or today_str()
    dates = day_range(end, days)
    valid = set(dates)
    grid = {d: HeatDay(d) for d in dates}

    for s in subs:
        d = local_day(s.submitted_at)
        if d not in valid:
            continue
        cell = grid[d]
        cell.attempts += 1
        if s.verdict == "AC":
            cell.ac += 1
            cell.solved.add(s.pid)

    return [grid[d] for d in dates]


def heatmap_thresholds(days: Iterable[HeatDay],
                       levels: int = HEATMAP_LEVELS) -> list[int]:
    """按非零天的分布算分档阈值。

    「每天 1~3 题」这种集中分布，如果阈值写死成 [1,3,5,10]，四档只用到
    两档，颜色几乎没差别。用四分位数切，哪怕全是 1 和 2 也能分出层次。

    返回的是上界列表，长度 levels-1。
    """
    vals = sorted(d.solved_count for d in days if d.solved_count > 0)
    if not vals:
        return []
    if len(vals) == 1:
        return [vals[0]] * (levels - 1)

    cuts: list[int] = []
    for i in range(1, levels):
        q = _percentile(vals, i / levels)
        cuts.append(max(1, int(round(q))))

    # 保证严格递增，否则相邻档同色
    out: list[int] = []
    prev = 0
    for c in cuts:
        c = max(c, prev + 1)
        out.append(c)
        prev = c
    return out


def level_of(value: int, thresholds: list[int]) -> int:
    """一个数值落在第几档（0 起）。thresholds 为空时按有没有值二分。"""
    if value <= 0:
        return -1          # 空格
    if not thresholds:
        return 0
    for i, c in enumerate(thresholds):
        if value <= c:
            return i
    return len(thresholds)


def _percentile(sorted_vals: list[int], p: float) -> float:
    """线性插值求分位数。输入必须已排序。"""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = (len(sorted_vals) - 1) * p
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


# ---------------------------------------------------------------------------
# 弱项
# ---------------------------------------------------------------------------

class TagStat:
    """一个知识点（标签）的统计。"""

    __slots__ = ("tag", "attempts", "ac", "solved", "problems", "gap")

    def __init__(self, tag: str) -> None:
        self.tag = tag
        self.attempts = 0        # 总提交数
        self.ac = 0              # AC 提交数
        self.solved: set[str] = set()   # 过了的题
        self.problems: set[str] = set()  # 碰过的题
        self.gap = 0.0           # 比整体 AC 率低多少

    @property
    def ac_rate(self) -> float:
        """真实 AC 率：AC 提交 / 总提交。"""
        return self.ac / self.attempts if self.attempts else 0.0

    @property
    def pass_rate(self) -> float:
        """题目的最终通过率：过了的题 / 碰过的题。

        跟 ac_rate 是两个东西，界面上别混着显示：
        ac_rate 低说明「反复挂」，pass_rate 低说明「有题没过」。
        """
        return len(self.solved) / len(self.problems) if self.problems else 0.0


class WeaknessReport:
    """弱项画像。"""

    __slots__ = ("overall_rate", "tags", "by_difficulty", "sample")

    def __init__(self) -> None:
        self.overall_rate = 0.0          # 整体真实 AC 率
        self.tags: list[TagStat] = []    # 已按「弱」排序
        self.by_difficulty: list[TagStat] = []
        self.sample = 0                  # 参与统计的提交数


def compute_weakness(subs: Iterable[Submission],
                     problems: dict[str, Problem],
                     min_attempts: int = MIN_TAG_ATTEMPTS) -> WeaknessReport:
    """算弱项。

    打分用的是 **gap = 整体 AC 率 - 该标签 AC 率**，正数越大越弱。
    不用绝对阈值的原因：有人整体 AC 率 45%，所有标签都低于 60%，
    按绝对阈值看全弱，等于没有信息。
    """
    subs = list(subs)
    report = WeaknessReport()
    report.sample = len(subs)
    if not subs:
        return report

    total_ac = sum(1 for s in subs if s.verdict == "AC")
    report.overall_rate = total_ac / len(subs)

    buckets: dict[str, TagStat] = defaultdict(lambda: TagStat(""))
    diff_buckets: dict[str, TagStat] = defaultdict(lambda: TagStat(""))

    for s in subs:
        p = problems.get(s.pid)
        is_ac = s.verdict == "AC"

        if p is not None and p.tags:
            for tag in p.tags:
                st = buckets[tag]
                st.tag = tag
                st.attempts += 1
                st.problems.add(s.pid)
                if is_ac:
                    st.ac += 1
                    st.solved.add(s.pid)
        if p is not None and p.difficulty:
            st = diff_buckets[p.difficulty]
            st.tag = p.difficulty
            st.attempts += 1
            st.problems.add(s.pid)
            if is_ac:
                st.ac += 1
                st.solved.add(s.pid)

    def finish(b: dict[str, TagStat], floor: int) -> list[TagStat]:
        out = []
        for st in b.values():
            # 样本太少不下结论——否则「提交 1 次挂了」会排到最前面
            if st.attempts < floor:
                continue
            st.gap = report.overall_rate - st.ac_rate
            out.append(st)
        # 差得最多（gap 最大）的排最上面
        out.sort(key=lambda x: (-x.gap, -x.attempts))
        return out

    report.tags = finish(buckets, min_attempts)
    report.by_difficulty = finish(diff_buckets, min_attempts)
    return report


# ---------------------------------------------------------------------------
# 时长（估算，且明确标出是估算）
# ---------------------------------------------------------------------------

class TimeEstimate:
    """一次估算的结果，连同它的可信度。"""

    __slots__ = ("minutes", "sessions", "confidence", "reason")

    def __init__(self) -> None:
        self.minutes = 0.0
        self.sessions = 0
        self.confidence = "low"   # low | medium | high
        self.reason = ""


def estimate_time(subs: Iterable[Submission],
                  gap_minutes: int = 25,
                  min_minutes: int = 3,
                  cap_minutes: int = 480) -> TimeEstimate:
    """从提交时间戳推「大概坐了多久」。

    这个数天生不可信：两个 OJ 都只给提交时刻，中间那五小时你是
    在思考还是在吃饭，数据里看不出来。所以做了三件事：

      1. 单段封顶，避免「下午一点提交、晚上十一点又提交」算成十小时；
      2. 按当天提交条数给可信度：一天就两三条，推出来的时长基本是猜的；
      3. 把 reason 带出去，界面上照实说。

    宁可在界面上写「这天数据太少，估不出来」，也不要给一个看着
    精确、其实瞎编的数字。
    """
    ts = sorted(s.submitted_at for s in subs)
    out = TimeEstimate()
    if not ts:
        out.reason = "没有提交记录"
        return out

    gap = gap_minutes * 60
    segs: list[list[int]] = [[ts[0]]]
    for t in ts[1:]:
        if t - segs[-1][-1] <= gap:
            segs[-1].append(t)
        else:
            segs.append([t])

    total = 0.0
    usable = 0
    for seg in segs:
        minutes = (seg[-1] - seg[0]) / 60.0
        minutes = max(minutes, min_minutes)
        if minutes > cap_minutes:
            minutes = cap_minutes
        total += minutes
        if len(seg) >= 3:
            usable += 1

    out.minutes = total
    out.sessions = len(segs)

    # 可信度看「有几条提交在支撑这个估算」。
    # 一开始我按「有足够提交的段数 ≥ 2」判，结果连续做一小时的 12 条
    # 提交（全在一段里）只能算中等——可那恰恰是最可信的情形。错在
    # 规则本身，改成看总量和最长的那一段。
    n = len(ts)
    longest = max(len(seg) for seg in segs)
    if n >= 10 and longest >= 5:
        out.confidence = "high"
        out.reason = f"{n} 条提交，{len(segs)} 段"
    elif n >= 4:
        out.confidence = "medium"
        out.reason = f"{n} 条提交，估算误差较大"
    else:
        out.confidence = "low"
        out.reason = f"只有 {n} 条提交，这个数不准"
    return out
