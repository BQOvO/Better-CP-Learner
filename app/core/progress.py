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
"""进度：按题单看自己走到哪了。

这里刻意做得比参考项目小得多
------------------------------
参考项目有 110 个技能节点的 DAG 画布和 43 项成就。那套东西是给已经把
算法学完、在准备区域赛的人用的。对一个还在啃基础题的人，110 个节点
里有 100 个是灰的——那不是进度，那是压力。

这里只回答一个问题：**我正在刷的这几个题单，各自走到哪儿了。**

数据本来就长成这样：洛谷题单导入进来会带 `group_name`（比如「洛谷题单」
「深基第三章」），一个题单里就是一组题。所以进度 = 每个题单的完成度，
不需要另建一套知识体系。

三层状态，比「AC / 没 AC」细一档
--------------------------------
    blank    还没碰
    tried    提交过但没过（在跟它较劲）
    ac       过了

分出 tried 很重要：一道题交了十次还在挂，跟一道题压根没打开，
在「完成度」上都是 0，但在「你正卡在哪」上完全是两回事。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class SheetProgress:
    """一个题单的进度。"""

    training_id: int
    name: str
    group: str = ""
    total: int = 0
    ac: int = 0
    tried: int = 0        # 提交过但没过
    blank: int = 0        # 没碰过

    @property
    def done_ratio(self) -> float:
        return self.ac / self.total if self.total else 0.0

    @property
    def touched_ratio(self) -> float:
        """碰过的比例（含在跟它较劲的）。"""
        return (self.ac + self.tried) / self.total if self.total else 0.0

    @property
    def state(self) -> str:
        """整体状态，用来在界面上给个颜色。"""
        if self.total == 0:
            return "empty"
        if self.ac == self.total:
            return "done"
        if self.ac > 0 or self.tried > 0:
            return "active"
        return "idle"


def sheet_progress(store, training_id: int) -> Optional[SheetProgress]:
    """算一个题单的进度。"""
    t = store.get_training(training_id)
    if t is None:
        return None
    items = store.list_training_items(training_id)

    # 题单条目的 last_verdict 是同步时刷的，但可能过期。
    # 用 effective_verdicts 重新合成一遍，把手动覆盖也算上。
    pids = [it.pid for it in items]
    effective = store.effective_verdicts()
    # 被 clear 掉的题会从 effective 里消失，这时候不能回退到
    # 旧的 last_verdict——那样「撤回」就没用了。
    cleared = {pid for pid, o in store.get_overrides().items()
               if (o.get("status") or "").lower() == "clear"}

    sp = SheetProgress(training_id=training_id, name=t.name,
                       group=t.group_name, total=len(items))
    for it in items:
        verdict, _ts = effective.get(it.pid, ("", 0))
        v = (verdict or "").upper()
        if v == "AC":
            sp.ac += 1
        elif it.pid in cleared:
            # 明确撤回了：当没碰过
            sp.blank += 1
        elif v or it.last_verdict:
            # 有过提交记录（哪怕最近一次是 WA），算「在跟它较劲」
            sp.tried += 1
        else:
            sp.blank += 1
    return sp


def all_progress(store) -> list[SheetProgress]:
    """全部题单的进度，按「进行中优先、然后名字」排。

    排序理由：正在刷的题单应该在最上面，已经刷完的沉下去。
    """
    out = []
    for t in store.list_trainings():
        sp = sheet_progress(store, t.id)
        if sp is not None:
            out.append(sp)

    rank = {"active": 0, "idle": 1, "done": 2, "empty": 3}
    out.sort(key=lambda s: (rank.get(s.state, 9), -s.total, s.name))
    return out


def overall(store) -> dict[str, int]:
    """全部题单的合计。"""
    sheets = all_progress(store)
    return {
        "sheets": len(sheets),
        "total": sum(s.total for s in sheets),
        "ac": sum(s.ac for s in sheets),
        "tried": sum(s.tried for s in sheets),
        "blank": sum(s.blank for s in sheets),
        "done_sheets": sum(1 for s in sheets if s.state == "done"),
    }
