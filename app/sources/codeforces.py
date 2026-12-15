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
"""Codeforces 数据源。

CF 的 API 是公开的，不需要登录：
  - user.status   某人的全部提交
  - user.rating   rating 变化历史
  - contest.list  全部比赛（含未来场次）
  - problemset.problems  题库（拿题名/标签/难度）
"""

from __future__ import annotations

from typing import Any, Optional

import requests

from app.core.models import Contest, Problem, Submission
from app.sources.http import get_json, make_session

BASE = "https://codeforces.com/api"

# CF 的 verdict 映射到我们自己的四个状态 + 其他
VERDICT_MAP = {
    "OK": "AC",
    "WRONG_ANSWER": "WA",
    "TIME_LIMIT_EXCEEDED": "TLE",
    "MEMORY_LIMIT_EXCEEDED": "MLE",
    "RUNTIME_ERROR": "RE",
    "COMPILATION_ERROR": "CE",
    "IDLENESS_LIMIT_EXCEEDED": "TLE",
    "SECURITY_VIOLATED": "RE",
    "CRASHED": "RE",
    "FAILED": "WA",
    "PARTIAL": "WA",
    "OUTPUT_LIMIT_EXCEEDED": "OLE",
    "PRESENTATION_ERROR": "PE",
}

# CF 的 tag 是英文，翻成中文，跟洛谷的标签对齐
TAG_CN = {
    "implementation": "模拟",
    "math": "数学",
    "greedy": "贪心",
    "dp": "动态规划",
    "data structures": "数据结构",
    "brute force": "暴力",
    "constructive algorithms": "构造",
    "graphs": "图论",
    "sortings": "排序",
    "binary search": "二分",
    "trees": "树",
    "strings": "字符串",
    "number theory": "数论",
    "combinatorics": "组合数学",
    "geometry": "几何",
    "bitmasks": "位运算",
    "two pointers": "双指针",
    "dsu": "并查集",
    "shortest paths": "最短路",
    "dfs and similar": "搜索",
    "divide and conquer": "分治",
    "hashing": "哈希",
    "games": "博弈",
    "matrices": "矩阵",
    "probabilities": "概率",
    "flows": "网络流",
    "graph matchings": "图匹配",
    "interactive": "交互",
    "schedules": "调度",
    "ternary search": "三分",
    "meet-in-the-middle": "折半搜索",
    "fft": "FFT",
    "2-sat": "2-SAT",
    "string suffix structures": "后缀结构",
    "expression parsing": "表达式解析",
    "chinese remainder theorem": "中国剩余定理",
    "schedules ": "调度",
}


def translate_tag(tag: str) -> str:
    return TAG_CN.get(tag.strip().lower(), tag)


class CodeforcesSource:
    """CF 抓取。"""

    def __init__(self, handle: str = "") -> None:
        self.handle = handle.strip()
        self.session: requests.Session = make_session()

    # -- 账号 -------------------------------------------------------------

    def set_handle(self, handle: str) -> None:
        self.handle = handle.strip()

    def check_handle(self) -> Optional[str]:
        """验证 handle 是否存在，返回 None 表示正常，否则返回错误信息。"""
        if not self.handle:
            return "还没填 CF 用户名"
        try:
            data = get_json(self.session, f"{BASE}/user.info",
                            params={"handles": self.handle})
        except Exception as e:  # noqa: BLE001
            return str(e)
        if data.get("status") != "OK" or not data.get("result"):
            return "Codeforces 上找不到这个用户名"
        return None

    # -- 提交 -------------------------------------------------------------

    # CF 单次最多给这么多。刷题超过一万条的人（打了好几年）就会漏，
    # 所以下面按页拉。实测 tourist 5519 条、Benq 8605 条，
    # 一般人一次就够，但别指望所有人都够。
    PAGE_SIZE = 10000
    MAX_PAGES = 5

    def fetch_recent(self, since_ts: int = 0, limit: int = 30) -> list[Submission]:
        """只拉最近的几条，用于高频轮询。

        为什么要单独一个方法：`fetch_submissions()` 是全量（实测打
        8573 条、3 秒多）。每 10 秒跑一次全量，网络和 CF 那边都受不了。

        CF 的 user.status 是按时间倒序给的，所以取前 N 条，
        碰到比 since_ts 更早的就停——那说明后面没有新的了。
        """
        if not self.handle:
            return []

        data = get_json(
            self.session, f"{BASE}/user.status",
            params={"handle": self.handle, "from": 1, "count": max(1, limit)},
        )
        if data.get("status") != "OK":
            return []

        out: list[Submission] = []
        for row in data.get("result") or []:
            ts = int(row.get("creationTimeSeconds", 0))
            if since_ts and ts <= since_ts:
                break
            prob = row.get("problem", {})
            contest = prob.get("contestId")
            index = prob.get("index", "")
            if contest is None or not index:
                continue
            verdict = VERDICT_MAP.get(row.get("verdict", ""), "")
            if not verdict:
                continue
            out.append(Submission(
                oj="codeforces",
                local_id=f"{contest}{index}",
                verdict=verdict,
                submitted_at=ts,
                title=prob.get("name", ""),
            ))
        return out

    def fetch_submissions(self, progress=None) -> list[Submission]:
        """拉全部提交。一次能拿一万条，超了自动翻页。"""
        if not self.handle:
            return []

        rows: list[dict[str, Any]] = []
        for page in range(self.MAX_PAGES):
            start = page * self.PAGE_SIZE + 1
            data = get_json(
                self.session, f"{BASE}/user.status",
                params={"handle": self.handle, "from": start,
                        "count": self.PAGE_SIZE},
            )
            if data.get("status") != "OK":
                raise RuntimeError(data.get("comment", "CF 返回异常"))
            chunk = data.get("result") or []
            rows.extend(chunk)
            if progress:
                progress(f"CF 第 {page + 1} 页，{len(rows)} 条", 20 + page * 10)
            # 没满一页说明到头了
            if len(chunk) < self.PAGE_SIZE:
                break

        out: list[Submission] = []
        for row in rows:
            prob = row.get("problem", {})
            contest = prob.get("contestId")
            index = prob.get("index", "")
            if contest is None or not index:
                continue
            local_id = f"{contest}{index}"
            verdict_raw = row.get("verdict", "")
            verdict = VERDICT_MAP.get(verdict_raw, "")
            if not verdict:
                continue  # 测试中之类的中间状态，跳过
            out.append(Submission(
                oj="codeforces",
                local_id=local_id,
                verdict=verdict,
                submitted_at=int(row.get("creationTimeSeconds", 0)),
                title=prob.get("name", ""),
            ))
        return out

    # -- rating -----------------------------------------------------------

    def fetch_ratings(self) -> list[dict[str, Any]]:
        if not self.handle:
            return []
        try:
            data = get_json(self.session, f"{BASE}/user.rating",
                            params={"handle": self.handle})
        except Exception:
            return []
        if data.get("status") != "OK":
            return []
        return data["result"]

    # -- 比赛 -------------------------------------------------------------

    def fetch_contests(self) -> list[Contest]:
        data = get_json(self.session, f"{BASE}/contest.list")
        if data.get("status") != "OK":
            raise RuntimeError(data.get("comment", "CF 返回异常"))

        out: list[Contest] = []
        for row in data["result"]:
            name = row.get("name", "")
            kind = ""
            for tag in ("Div. 1 + Div. 2", "Div. 4", "Div. 3", "Div. 2",
                        "Div. 1", "Educational", "Kotlin", "ICPC", "Global"):
                if tag in name:
                    kind = tag
                    break
            out.append(Contest(
                oj="codeforces",
                contest_id=str(row.get("id", "")),
                name=name,
                start_time=int(row.get("startTimeSeconds", 0)),
                duration_seconds=int(row.get("durationSeconds", 0)),
                url=f"https://codeforces.com/contest/{row.get('id', '')}",
                rated=row.get("phase") == "FINISHED" or True,
                kind=kind,
            ))
        return out

    # -- 题目属性 ---------------------------------------------------------

    def fetch_problemset(self) -> list[Problem]:
        """拉全题库，用来补题名、标签、难度。数据量不小，只在需要时调。"""
        data = get_json(self.session, f"{BASE}/problemset.problems")
        if data.get("status") != "OK":
            raise RuntimeError(data.get("comment", "CF 返回异常"))

        result = data["result"]
        stats = {}
        for s in result.get("problemStatistics", []):
            stats[(s.get("contestId"), s.get("index"))] = s.get("solvedCount", 0)

        out: list[Problem] = []
        for p in result.get("problems", []):
            contest = p.get("contestId")
            index = p.get("index", "")
            if contest is None or not index:
                continue
            rating = p.get("rating", 0)
            out.append(Problem(
                pid=f"codeforces-{contest}{index}",
                oj="codeforces",
                local_id=f"{contest}{index}",
                title=p.get("name", ""),
                difficulty=str(rating) if rating else "未定级",
                difficulty_raw=str(rating) if rating else "",
                tags=[translate_tag(t) for t in p.get("tags", [])],
            ))
        return out


def rating_to_color(rating: int) -> str:
    """CF 分数对应的段位颜色。"""
    if rating < 1200:
        return "#9aa4b2"
    if rating < 1400:
        return "#3ddc97"
    if rating < 1600:
        return "#4fc3f7"
    if rating < 1900:
        return "#7c5cff"
    if rating < 2100:
        return "#ffb454"
    if rating < 2400:
        return "#ff8f6b"
    return "#ff4d4d"
