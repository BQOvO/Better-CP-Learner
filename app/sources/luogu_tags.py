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
"""洛谷标签表。

洛谷有一份官方的标签字典：https://www.luogu.com.cn/_lfe/tags
505 条，每条有 id / name / type / parent。

**type 是分层的，这一条以前没管，导致弱项统计一直是脏的：**

    type=2  知识点    模拟、贪心、动态规划 DP、图论、二分……
    type=3  赛事来源  NOIP 提高组、USACO、各省省选……
    type=4  年份      1997、2020……
    type=5  题目特性  交互题、提交答案、O2优化……
    type=6  分类目录  算法、数据结构、来源、时间……

题目的 tags 字段里这几类混在一起给。以前只过滤了「纯数字」，
于是「NOIP 提高组」「O2优化」全都进了知识点统计——「模拟」的通过率
被一堆赛事标签稀释掉，弱项排行自然不准。

现在按 type 区分：算知识点时只要 type=2 的（外加 parent 是知识点的
子标签）。别的类型留着有用（比如按赛事筛选），但不进弱项。
"""

from __future__ import annotations

import json
import time
from typing import Optional

from app.sources.http import get_json, make_session

TAGS_URL = "https://www.luogu.com.cn/_lfe/tags"

# 标签类型
TYPE_KNOWLEDGE = 2      # 知识点：模拟、贪心、DP……
TYPE_SOURCE = 3         # 赛事来源：NOIP 提高组、USACO……
TYPE_YEAR = 4           # 年份
TYPE_FEATURE = 5        # 题目特性：交互题、O2优化……
TYPE_CATEGORY = 6       # 分类目录：算法、数据结构……

# 本地兜底：万一网络挂了，至少这些常见标签能翻译
FALLBACK = {
    1: "模拟", 2: "字符串", 3: "动态规划 DP", 4: "搜索", 5: "数学",
    6: "贪心", 7: "分治", 8: "排序", 9: "前缀和", 10: "递归",
}

_cache: Optional[dict] = None
_cache_at: float = 0.0
CACHE_TTL = 24 * 3600


def fetch_tags(force: bool = False) -> list[dict]:
    """拉官方标签表。带内存缓存，一天拉一次。"""
    global _cache, _cache_at
    now = time.time()
    if not force and _cache is not None and now - _cache_at < CACHE_TTL:
        return _cache.get("tags", [])

    try:
        session = make_session({"Referer": "https://www.luogu.com.cn/"})
        data = get_json(session, TAGS_URL)
        _cache = data
        _cache_at = now
        return data.get("tags", [])
    except Exception:  # noqa: BLE001
        if _cache is not None:
            return _cache.get("tags", [])
        return []


def tag_type_map(force: bool = False) -> dict[int, int]:
    """id -> type。"""
    out: dict[int, int] = {}
    for t in fetch_tags(force):
        try:
            out[int(t["id"])] = int(t.get("type")) if t.get("type") is not None else -1
        except (TypeError, ValueError, KeyError):
            continue
    return out


def knowledge_ids(force: bool = False) -> set[int]:
    """哪些 id 是真正的知识点（type=2）。"""
    return {tid for tid, tp in tag_type_map(force).items() if tp == TYPE_KNOWLEDGE}


def tag_name_map(force: bool = False) -> dict[int, str]:
    """id -> 中文名。"""
    return {
        int(t["id"]): t.get("name", "")
        for t in fetch_tags(force)
        if t.get("id") is not None
    }


def tag_parent_map(force: bool = False) -> dict[int, int]:
    """id -> 父标签 id（没有父的就是它自己）。"""
    out: dict[int, int] = {}
    for t in fetch_tags(force):
        tid = t.get("id")
        pid = t.get("parent")
        if tid is not None and pid not in (None, "", 0):
            out[int(tid)] = int(pid)
    return out


def normalize_tags(raw_tags, knowledge_only: bool = True) -> list[str]:
    """把各种形态的标签统一成中文名字符串列表。

    洛谷的标签在不同接口里长得不一样，实测见过三种：
      - [1, 31, 83]                整数 id（题目页、题单页都是这种）
      - {"id": 1, "name": "模拟"}   对象
      - "模拟"                      已经是字符串

    knowledge_only=True 时只留知识点（type=2），把赛事来源、年份、
    题目特性滤掉——不然「NOIP 提高组」「2020」「O2优化」会混进
    知识点统计，把「模拟」的真实通过率稀释掉。
    """
    if not raw_tags:
        return []

    name_map = tag_name_map()
    keep: Optional[set[int]] = knowledge_ids() if knowledge_only else None
    out: list[str] = []
    seen: set[str] = set()

    for t in raw_tags:
        name = ""
        tid: Optional[int] = None

        if isinstance(t, bool):
            continue
        elif isinstance(t, int):
            tid = t
            name = name_map.get(t, "")
        elif isinstance(t, str):
            s = t.strip()
            if s.isdigit():
                tid = int(s)
                name = name_map.get(tid, "")
            else:
                name = s
        elif isinstance(t, dict):
            name = (t.get("name") or "").strip()
            raw_id = t.get("id")
            if raw_id is not None:
                try:
                    tid = int(raw_id)
                except (TypeError, ValueError):
                    tid = None
            if not name and tid is not None:
                name = name_map.get(tid, "")

        if not name or name.isdigit():
            continue

        # 拿到了 id 且要求只要知识点，就按 type 过一遍。
        # 名字是字符串、查不到 id 的（CF 翻译过来的标签）照留——
        # 那些本来就是知识点。
        if keep is not None and tid is not None and tid not in keep:
            continue

        if name not in seen:
            seen.add(name)
            out.append(name)

    return out


def tag_own_name(tid: int) -> str:
    return tag_name_map().get(tid, "")
