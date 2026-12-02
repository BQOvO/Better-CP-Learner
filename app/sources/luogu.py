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
"""洛谷数据源。

洛谷没有公开 API。数据藏在页面里的
`<script id="lentille-context" type="application/json">...</script>` 这个块里。
不带登录 cookie 时：
  - 比赛列表能拿到（公开）
  - 题单列表能拿到（公开）
  - 题单详情能拿到题号，但题名/难度/标签是空的
  - 用户提交记录拿不到，必须登录

所以提交记录一定要 cookie。cookie 由内嵌浏览器登录后自动取出。
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

import requests

from app import config as cfg
from app.core.models import Contest, Problem, Submission, Training
from app.sources.http import get_text, make_session

BASE = "https://www.luogu.com.cn"

_LENTILLE_RE = re.compile(
    r'<script id="lentille-context" type="application/json">(.*?)</script>',
    re.DOTALL,
)

# 洛谷的判题状态 -> 我们的状态
VERDICT_MAP = {
    12: "AC",   # Accepted
    7: "WA",    # Wrong Answer
    6: "TLE",   # Time Limit Exceeded
    4: "MLE",   # Memory Limit Exceeded
    5: "RE",    # Runtime Error
    3: "CE",    # Compile Error
    1: "WA",    # Waiting / Judging 之外的其他
    2: "WA",    # Compiling
    14: "OLE",  # Output Limit Exceeded
    13: "PE",   # Presentation Error
}

STATUS_TEXT = {
    "AC": "Accepted",
    "WA": "Wrong Answer",
    "TLE": "Time Limit Exceeded",
    "MLE": "Memory Limit Exceeded",
    "RE": "Runtime Error",
    "CE": "Compile Error",
}


def extract_lentille(html: str) -> Optional[dict[str, Any]]:
    """从页面里抠出 lentille-context 那个 JSON。"""
    m = _LENTILLE_RE.search(html)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


def _difficulty_text(raw: Any) -> tuple[str, str]:
    """洛谷难度数字 -> (显示名, 原始值)。"""
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return "暂无评定", ""
    name, _ = cfg.LUOGU_DIFFICULTY.get(n, ("暂无评定", "#8b98a8"))
    return name, str(n)


class LuoguSource:
    """洛谷抓取。cookie 由外部注入。"""

    def __init__(self, uid: str = "", cookies: Optional[dict[str, str]] = None) -> None:
        self.uid = uid.strip()
        self.session: requests.Session = make_session()
        if cookies:
            self.set_cookies(cookies)

    def set_cookies(self, cookies: dict[str, str]) -> None:
        for k, v in cookies.items():
            if v:
                self.session.cookies.set(k, v, domain=".luogu.com.cn")

    def set_uid(self, uid: str) -> None:
        self.uid = uid.strip()

    def has_auth(self) -> bool:
        return bool(self.session.cookies.get("__client_id"))

    # -- 登录校验 ---------------------------------------------------------

    def check_login(self) -> tuple[bool, str]:
        """返回 (是否已登录, 说明)。"""
        if not self.has_auth():
            return False, "还没登录洛谷"
        try:
            html = get_text(self.session, f"{BASE}/user/{self.uid}"
                            if self.uid else f"{BASE}/")
        except Exception as e:  # noqa: BLE001
            return False, f"网络异常：{e}"
        data = extract_lentille(html)
        if data is None:
            return False, "洛谷返回的是空壳页面，cookie 可能已过期"
        user = data.get("user")
        if not user:
            return False, "登录态无效，请重新登录"
        return True, user.get("name", "已登录")

    def whoami(self) -> Optional[str]:
        """取当前登录用户的 uid。"""
        try:
            html = get_text(self.session, f"{BASE}/")
        except Exception:
            return None
        data = extract_lentille(html)
        if not data:
            return None
        user = data.get("user")
        if not user:
            return None
        return str(user.get("uid", "")) or None

    # -- 比赛 -------------------------------------------------------------

    def fetch_contests(self, pages: int = 3) -> list[Contest]:
        """比赛列表是公开的，翻几页够用了。"""
        out: list[Contest] = []
        for page in range(1, pages + 1):
            try:
                html = get_text(self.session, f"{BASE}/contest/list",
                                params={"page": page})
            except Exception:
                break
            data = extract_lentille(html)
            if not data:
                break
            block = data.get("data", {}).get("contests", {})
            results = block.get("result", [])
            if not results:
                break
            for row in results:
                start = int(row.get("startTime", 0))
                end = int(row.get("endTime", 0))
                rated_raw = row.get("rated", 0)
                out.append(Contest(
                    oj="luogu",
                    contest_id=str(row.get("id", "")),
                    name=row.get("name", ""),
                    start_time=start,
                    duration_seconds=max(0, end - start),
                    url=f"{BASE}/contest/{row.get('id', '')}",
                    rated=bool(rated_raw),
                    kind=self._contest_kind(row),
                    problem_count=int(row.get("problemCount", 0)),
                ))
            total = block.get("count", 0)
            if page * block.get("perPage", 20) >= total:
                break
        return out

    @staticmethod
    def _contest_kind(row: dict[str, Any]) -> str:
        name = row.get("name", "")
        for tag in ("Div.4", "Div.3", "Div.2", "Div.1", "LGR", "GLR",
                    "入门赛", "基础赛", "月赛"):
            if tag in name:
                return tag
        host = row.get("host") or {}
        if host.get("id") == 1000:
            return "官方"
        return ""

    # -- 题单 -------------------------------------------------------------

    def fetch_training_list(self, category: str = "") -> list[dict[str, Any]]:
        """题单列表（公开）。返回原始条目。"""
        params = {}
        if category:
            params["type"] = category
        html = get_text(self.session, f"{BASE}/training/list", params=params)
        data = extract_lentille(html)
        if not data:
            return []
        block = data.get("data", {}).get("trainings", {})
        return block.get("result", [])

    def fetch_training_categories(self) -> list[dict[str, str]]:
        html = get_text(self.session, f"{BASE}/training/list")
        data = extract_lentille(html)
        if not data:
            return []
        return data.get("data", {}).get("categories", [])

    def fetch_training(self, remote_id: str) -> Optional[dict[str, Any]]:
        """题单详情。带 cookie 时能拿到题名和标签。"""
        try:
            html = get_text(self.session, f"{BASE}/training/{remote_id}")
        except Exception:
            return None
        data = extract_lentille(html)
        if not data:
            return None
        training = data.get("data", {}).get("training")
        if not training:
            return None
        return training

    def training_to_problems(self, training: dict[str, Any]) -> list[Problem]:
        """题单详情 -> Problem 列表。"""
        out: list[Problem] = []
        for row in training.get("problems", []) or []:
            p = row.get("problem") or {}
            # 未登录时 problem 里只有 pid
            local_id = p.get("pid") or row.get("pid") or ""
            if not local_id:
                continue
            diff_text, diff_raw = _difficulty_text(p.get("difficulty"))
            tags = [t.get("name", "") for t in (p.get("tags") or []) if t.get("name")]
            out.append(Problem(
                pid=f"luogu-{local_id}",
                oj="luogu",
                local_id=local_id,
                title=p.get("title", ""),
                difficulty=diff_text,
                difficulty_raw=diff_raw,
                tags=tags,
            ))
        return out

    # -- 题目 -------------------------------------------------------------

    def fetch_problem(self, local_id: str) -> Optional[Problem]:
        """单题详情。带 cookie 才有题名。"""
        try:
            html = get_text(self.session, f"{BASE}/problem/{local_id}")
        except Exception:
            return None
        data = extract_lentille(html)
        if not data:
            return None
        node = data.get("data", {}).get("problem")
        if not node:
            return None

        title = node.get("title", "")
        if not title:
            # 题名在 translations 里
            tr = data.get("data", {}).get("translations", {})
            for lang in ("zh-CN", "zh", "en"):
                entry = tr.get(lang) if isinstance(tr, dict) else None
                if entry and entry.get("title"):
                    title = entry["title"]
                    break

        diff_text, diff_raw = _difficulty_text(node.get("difficulty"))
        tags = [t.get("name", "") for t in (node.get("tags") or []) if t.get("name")]
        return Problem(
            pid=f"luogu-{local_id}",
            oj="luogu",
            local_id=local_id,
            title=title,
            difficulty=diff_text,
            difficulty_raw=diff_raw,
            tags=tags,
        )

    # -- 提交 -------------------------------------------------------------

    def fetch_submissions(self, pages: int = 30) -> list[Submission]:
        """拉用户提交记录。必须登录。

        洛谷的提交记录在 /record/list 页面的 lentille 块里，
        结构是 records.result[]，每条有 problem.pid 和 status。
        """
        if not self.has_auth():
            raise RuntimeError("洛谷未登录，拿不到提交记录")
        if not self.uid:
            self.uid = self.whoami() or ""
        if not self.uid:
            raise RuntimeError("不知道你的洛谷 uid")

        out: list[Submission] = []
        for page in range(1, pages + 1):
            try:
                html = get_text(
                    self.session, f"{BASE}/record/list",
                    params={"page": page, "user": self.uid},
                )
            except Exception:
                break
            data = extract_lentille(html)
            if not data:
                break
            block = data.get("data", {}).get("records", {})
            rows = block.get("result", [])
            if not rows:
                break
            for row in rows:
                prob = row.get("problem") or {}
                local_id = prob.get("pid", "")
                if not local_id:
                    continue
                status = row.get("status")
                verdict = VERDICT_MAP.get(status, "")
                if not verdict:
                    continue
                ts = int(row.get("submitTime", 0))
                out.append(Submission(
                    oj="luogu",
                    local_id=local_id,
                    verdict=verdict,
                    submitted_at=ts,
                    title=prob.get("title", ""),
                ))
            total = block.get("count", 0)
            per = block.get("perPage", 50)
            if page * per >= total:
                break
        return out
