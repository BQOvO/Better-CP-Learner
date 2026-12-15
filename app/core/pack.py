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
"""题目包：导入 / 导出。

为什么需要
----------
「Better CPP Learner」默认只有一条数据来路：从 OJ 同步。但现实里进度
不止那里：

  - 你在学校 OJ 上刷的
  - 线下模拟赛做的
  - 书上的题、纸面推的
  - 别人（同学、老师）整理的题单和进度

所以需要两个方向的能力：把本地进度打成包给出去，把别人的包接进来。

文件长什么样
------------
一个纯 JSON 文件，后缀 `.cplpack.json`。人能读、能改、能进 Git。
没压缩成 zip——几千道题的 JSON 也就几十 KB，而且坏了能手工修。

**最小可用**（只有题目清单，别的都能省）：

    {
      "format": "cpl-pack",
      "version": 1,
      "problems": [
        {"oj": "luogu", "local_id": "P1000"},
        {"oj": "codeforces", "local_id": "1921C"}
      ]
    }

**完整**：

    {
      "format": "cpl-pack",
      "version": 1,
      "name": "深基第三章",
      "author": "BQ",
      "created_at": "2026-12-05",
      "problems": [
        {"pid": "luogu-P1000", "oj": "luogu", "local_id": "P1000",
         "title": "超级玛丽游戏", "difficulty": "入门",
         "tags": ["字符串"], "note": "一次过"}
      ],
      "progress": [
        {"pid": "luogu-P1000", "status": "ac",
         "day": "2026-12-01", "note": "一次过"}
      ]
    }

字段
----
顶层：

    format      必填，必须是 "cpl-pack"
    version     必填，目前只有 1
    name        包名，缺省「未命名题包」
    author      作者，可空
    created_at  创建日期 YYYY-MM-DD
    problems    必填，题目数组
    progress    可选，进度数组

problems[] 每一项：

    oj          必填，"luogu" 或 "codeforces"
    local_id    必填，洛谷题号（P1000）或 CF 题号（1921C）
    pid         可选，不给就由 oj 和 local_id 拼（luogu-P1000）
    title       可选，题名
    difficulty  可选，难度（洛谷是「入门」「普及-」，CF 是分数）
    tags        可选，标签字符串数组
    note        可选，这道题的思路

progress[] 每一项：

    pid         必填（也可以用 oj + local_id 代替）
    status      必填，ac / upsolved / attempted / todo
                ac=过了　upsolved=事后补的　attempted=试过没过　todo=打算做
    day         可选，YYYY-MM-DD，不给就算今天
    note        可选

合并策略
--------
导入时**不覆盖已有数据**，只补缺的。包是别人的，本地的是你自己的，
真覆盖了辛苦攒的记录就没了。

  - 题目：本地有就跳过，没有才加
  - 进度：同一题、同一天、同一状态算重复，跳过
  - 题目信息（题名、难度、标签）：缺的补上，已有的不动
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Optional

from app.core.models import Problem

FORMAT = "cpl-pack"
FORMAT_VERSION = 1
EXT = ".cplpack.json"

# progress 里 status 允许的四种值
VALID_STATUS = ("ac", "upsolved", "attempted", "todo")


class PackError(Exception):
    """包里有什么不对。消息要能直接给人看。"""


def _pid(oj: str, local_id: str) -> str:
    return f"{oj}-{local_id}"


def _resolve_pid(item: dict[str, Any]) -> str:
    """从一条记录里认出 pid。

    优先用 `pid`，没有就用 `oj` + `local_id` 拼。
    手写题包时少写一个字段就少出错一次，两种都认。
    """
    pid = str(item.get("pid") or "").strip()
    if pid:
        return pid
    oj = str(item.get("oj") or "").strip()
    lid = str(item.get("local_id") or "").strip()
    if oj and lid:
        return _pid(oj, lid)
    return ""


# ---------------------------------------------------------------------------
# 导出
# ---------------------------------------------------------------------------

def build_pack(store, name: str = "", author: str = "",
               pids: Optional[list[str]] = None,
               include_progress: bool = True) -> dict[str, Any]:
    """把本地数据打成一个包。

    pids 为 None 表示导出全部。给了就只导这些题（比如只导一个题单）。
    """
    if pids is None:
        pids = sorted({s.pid for s in store.get_submissions()})
        pids += [m["pid"] for m in store.list_manual_logs()]
        pids = sorted(set(pids))

    probs = store.get_problems(pids)

    problems = []
    for pid in pids:
        p = probs.get(pid)
        if p is None:
            # 没有题目信息的也导出去，至少有 pid
            oj, _, lid = pid.partition("-")
            problems.append({"pid": pid, "oj": oj, "local_id": lid,
                             "title": "", "difficulty": "", "tags": []})
            continue
        problems.append({
            "pid": p.pid, "oj": p.oj, "local_id": p.local_id,
            "title": p.title, "difficulty": p.difficulty,
            "tags": list(p.tags or []),
        })

    pack: dict[str, Any] = {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "name": name or "未命名题包",
        "author": author,
        "created_at": date.today().strftime("%Y-%m-%d"),
        "problems": problems,
    }

    if include_progress:
        want = set(pids)
        prog = []
        # 同步来的提交：只导出结论（每题最后状态 + 最后时间），
        # 不导全部提交明细——那些是流水账，包会很臃肿
        latest = store.last_verdict_map(pids)
        for pid, (verdict, ts) in latest.items():
            if not verdict:
                continue
            prog.append({
                "pid": pid, "status": verdict.lower(),
                "day": (date.fromtimestamp(ts).strftime("%Y-%m-%d")
                        if ts else ""),
                "note": "",
            })
        # 手动记录的
        for m in store.list_manual_logs(limit=10000):
            if m["pid"] not in want:
                continue
            prog.append({
                "pid": m["pid"], "status": m["status"],
                "day": m["day"], "note": m["note"],
            })
        pack["progress"] = prog

    return pack


def write_pack(pack: dict[str, Any], path: Path) -> Path:
    """写盘。UTF-8，缩进 2，人能看。"""
    path = Path(path)
    if not path.name.lower().endswith(EXT):
        path = path.with_name(path.name + EXT)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(pack, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


# ---------------------------------------------------------------------------
# 导入
# ---------------------------------------------------------------------------

def read_pack(path: Path) -> dict[str, Any]:
    """读盘并校验。不带病往下走。"""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except OSError as e:
        raise PackError(f"读不了这个文件：{e}") from e

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise PackError(f"不是合法的 JSON（第 {e.lineno} 行）：{e.msg}") from e

    if not isinstance(data, dict):
        raise PackError("包的最外层应该是一个对象")
    if data.get("format") != FORMAT:
        raise PackError(
            f"这不像是一个 Better CPP Learner 的题包（format={data.get('format')!r}）"
        )
    ver = data.get("version")
    if not isinstance(ver, int) or ver > FORMAT_VERSION:
        raise PackError(
            f"包格式版本 {ver} 比这个版本的程序新，升级Better CPP Learner再试"
        )
    if not isinstance(data.get("problems"), list):
        raise PackError("包里没有题目列表")
    return data


class ImportSummary:
    """导入了什么，说清楚。"""

    def __init__(self) -> None:
        self.problems_added = 0
        self.problems_skipped = 0
        self.progress_added = 0
        self.progress_skipped = 0
        self.errors: list[str] = []

    @property
    def ok(self) -> bool:
        return not self.errors

    def text(self) -> str:
        bits = []
        if self.problems_added or self.problems_skipped:
            bits.append(f"题目 新增 {self.problems_added} / 已有 "
                        f"{self.problems_skipped}")
        if self.progress_added or self.progress_skipped:
            bits.append(f"进度 新增 {self.progress_added} / 跳过 "
                        f"{self.progress_skipped}")
        if not bits:
            return "什么都没导进来"
        return "；".join(bits)


def import_pack(store, pack: dict[str, Any],
                do_progress: bool = True) -> ImportSummary:
    """把包合并进库里。不覆盖已有数据。"""
    s = ImportSummary()

    # 1. 题目
    for item in pack.get("problems") or []:
        try:
            pid = str(item.get("pid") or "")
            if not pid:
                oj = str(item.get("oj") or "")
                lid = str(item.get("local_id") or "")
                if not oj or not lid:
                    s.errors.append("有一条题目既没有 pid 也没有 oj/local_id")
                    continue
                pid = _pid(oj, lid)

            if store.get_problem(pid) is not None:
                s.problems_skipped += 1
                continue

            oj = str(item.get("oj") or pid.split("-", 1)[0])
            lid = str(item.get("local_id") or pid.split("-", 1)[-1])
            tags = item.get("tags")
            p = Problem(
                pid=pid, oj=oj, local_id=lid,
                title=str(item.get("title") or lid),
                difficulty=str(item.get("difficulty") or ""),
                tags=[str(t) for t in tags] if isinstance(tags, list) else [],
            )
            store.upsert_problem(p)
            s.problems_added += 1
        except Exception as e:  # noqa: BLE001
            s.errors.append(f"题目导入失败：{e}")

    # 2. 进度
    if do_progress:
        for item in pack.get("progress") or []:
            try:
                # pid 可以不给，用 oj + local_id 拼也行。
                # 手写题包的时候少写一个字段就少出错一次。
                pid = _resolve_pid(item)
                if not pid:
                    s.errors.append(
                        "有一条进度既没有 pid 也没有 oj/local_id")
                    continue

                status = str(item.get("status") or "ac").lower()
                if status not in VALID_STATUS:
                    s.errors.append(
                        f"{pid} 的状态 {status!r} 不认识，"
                        f"只能是 {'/'.join(VALID_STATUS)}")
                    continue

                day = str(item.get("day") or "")
                note = str(item.get("note") or "")
                oj = pid.split("-", 1)[0]
                lid = pid.split("-", 1)[1] if "-" in pid else pid
                before = len(store.list_manual_logs(limit=100000))
                store.add_manual_log(pid, oj, lid, status=status,
                                     day=day, note=note)
                after = len(store.list_manual_logs(limit=100000))
                if after > before:
                    s.progress_added += 1
                else:
                    s.progress_skipped += 1
            except Exception as e:  # noqa: BLE001
                s.errors.append(f"进度导入失败：{e}")

    return s
