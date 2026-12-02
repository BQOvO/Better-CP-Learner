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
"""洛谷标签表。

洛谷有一份官方的标签字典：https://www.luogu.com.cn/_lfe/tags
505 条，每条有 id / name / type / parent。题目标签里给的是 id+name，
但不同接口给的形态不太一样，有时候只有 name，有时候只有 id。

有了这份表就能：
  - 把 id 翻译成中文名
  - 把英文标签对回中文（CF 的 tag 也靠自己的映射表处理）
  - 拿 parent 做二级分类，比如「图论」下面挂着「最短路」「最小生成树」

这份表缓存在数据库里，一天同步一次就够，不用每次抓题都去拉。
"""

from __future__ import annotations

import json
import time
from typing import Optional

from app.sources.http import get_json, make_session

TAGS_URL = "https://www.luogu.com.cn/_lfe/tags"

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


def normalize_tags(raw_tags) -> list[str]:
    """把各种形态的标签统一成中文名字符串列表。

    洛谷的标签在不同接口里长得不一样，实测见过三种：
      - [1, 31, 83]                整数 id（题目页、题单页都是这种）
      - {"id": 1, "name": "模拟"}   对象
      - "模拟"                      已经是字符串
    """
    if not raw_tags:
        return []

    name_map = tag_name_map()
    out: list[str] = []

    for t in raw_tags:
        name = ""

        if isinstance(t, bool):
            continue
        elif isinstance(t, int):
            # 最常见的一种：裸 id
            name = name_map.get(t, "")
        elif isinstance(t, str):
            s = t.strip()
            # 纯数字字符串也当 id 处理
            if s.isdigit():
                name = name_map.get(int(s), "")
            else:
                name = s
        elif isinstance(t, dict):
            name = (t.get("name") or "").strip()
            if not name and t.get("id") is not None:
                try:
                    name = name_map.get(int(t["id"]), "")
                except (TypeError, ValueError):
                    name = ""

        # 去掉空名和纯数字（那多半是年份、赛事编号，不是知识点）
        if name and name not in out and not name.isdigit():
            out.append(name)

    return out


def tag_own_name(tid: int) -> str:
    return tag_name_map().get(tid, "")
