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
"""处理浏览器推过来的数据。

脚本推上来的东西长这样（字段都可以缺，能认多少认多少）：

    {
      "type": "verdict",              // verdict | note | open | ping
      "oj": "luogu",
      "local_id": "P1328",
      "title": "生活大爆炸版石头剪刀布",
      "verdict": "AC",
      "submitted_at": 1730000000,
      "difficulty": "普及-",
      "tags": ["模拟"],
      "note": "这题的表抄错了三次…"
    }

设计原则：**推过来的东西只信它自己声明的，别去猜**。认不出来就报错
回给脚本，让人在控制台里看见，而不是悄悄丢掉。
"""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

from app.core.bridge import PushResult
from app.core.models import Problem, Submission

log = logging.getLogger(__name__)

# 认得出的判题状态。脚本可能传洛谷的数字码，也可能传英文
VERDICT_ALIASES = {
    "ac": "AC", "accepted": "AC",
    "wa": "WA", "wrong answer": "WA",
    "tle": "TLE", "time limit exceeded": "TLE",
    "mle": "MLE", "memory limit exceeded": "MLE",
    "re": "RE", "runtime error": "RE",
    "ce": "CE", "compile error": "CE",
    "ole": "OLE", "pe": "PE",
}
# 洛谷的状态码（跟 sources/luogu.py 的 VERDICT_MAP 对齐，这里放宽）
LUOGU_STATUS = {
    1: "WA", 2: "WA", 3: "CE", 4: "MLE", 5: "RE", 6: "TLE",
    7: "WA", 12: "AC", 13: "PE", 14: "OLE",
}


def normalize_verdict(raw: Any) -> str:
    """把各种写法的判题状态收敛成 AC/WA/TLE/... 认不出就返回空串。"""
    if raw is None:
        return ""
    if isinstance(raw, int):
        return LUOGU_STATUS.get(raw, "")
    s = str(raw).strip()
    if not s:
        return ""
    if s.isdigit():
        return LUOGU_STATUS.get(int(s), "")
    return VERDICT_ALIASES.get(s.lower(), s.upper() if len(s) <= 4 else "")


class PushReceiver:
    """把推送变成数据库里的行。"""

    def __init__(self, state) -> None:
        self.state = state
        self.store = state.store
        # 每次收到东西都涨一下，界面可以据此刷新
        self.received = 0
        self.last_push_at = 0
        self.last_error = ""

    # -- 入口 -------------------------------------------------------------

    def __call__(self, payload: dict[str, Any]) -> PushResult:
        kind = str(payload.get("type") or "verdict").strip().lower()
        try:
            if kind == "ping":
                return PushResult(True, "练题台在")
            if kind == "open":
                return self._handle_open(payload)
            if kind == "note":
                return self._handle_note(payload)
            return self._handle_verdict(payload)
        except Exception as e:  # noqa: BLE001
            self.last_error = str(e)
            log.warning("推送处理出错: %s", e, exc_info=True)
            raise

    # -- 各类推送 ---------------------------------------------------------

    def _handle_verdict(self, payload: dict[str, Any]) -> PushResult:
        """一次提交结果。这是主路径。"""
        oj, local_id = self._oj_and_id(payload)
        if not oj or not local_id:
            return PushResult(False, "认不出是哪道题：要给 oj 和 local_id")

        verdict = normalize_verdict(payload.get("verdict") or payload.get("status"))
        if not verdict:
            return PushResult(False, f"认不出判题状态：{payload.get('verdict')!r}")

        ts = self._timestamp(payload)
        title = str(payload.get("title") or "").strip()

        # 先把题目存下来：题名/难度/标签有就更新，没有就保留原来的
        self._upsert_problem(oj, local_id, title, payload)

        sub = Submission(oj=oj, local_id=local_id, verdict=verdict,
                         submitted_at=ts, title=title)
        added = self.store.add_submissions([sub])

        # 刷一遍所有题单里这道题的状态，界面上立刻能看到
        try:
            for t in self.store.list_trainings():
                self.store.refresh_training_verdicts(t.id)
        except Exception:  # noqa: BLE001
            pass

        self.received += 1
        self.last_push_at = int(time.time())
        self.state.notify_push()

        if added:
            msg = f"{local_id} {verdict}"
        else:
            msg = f"{local_id} {verdict}（已经有了）"
        return PushResult(True, msg, {"pid": f"{oj}-{local_id}",
                                      "new": bool(added)})

    def _handle_note(self, payload: dict[str, Any]) -> PushResult:
        """给某道题记一段思路。落到题单条目的 note 上。

        没在题单里就建一个「收件箱」题单——不然记了没地方放。
        """
        oj, local_id = self._oj_and_id(payload)
        if not oj or not local_id:
            return PushResult(False, "认不出是哪道题：要给 oj 和 local_id")

        note = str(payload.get("note") or "").strip()
        if not note:
            return PushResult(False, "note 是空的")

        title = str(payload.get("title") or "").strip()
        self._upsert_problem(oj, local_id, title, payload)
        pid = f"{oj}-{local_id}"

        tid = self._find_training_with(pid)
        if tid is None:
            tid = self._inbox_training()
            p = self.store.get_problem(pid)
            if p is None:
                p = Problem(pid=pid, oj=oj, local_id=local_id, title=title)
                self.store.upsert_problem(p)
            self.store.add_training_items(tid, [p])

        self.store.set_training_item_note(tid, pid, note)
        self.received += 1
        self.last_push_at = int(time.time())
        self.state.notify_push()
        return PushResult(True, f"{local_id} 的思路已记下")

    def _handle_open(self, payload: dict[str, Any]) -> PushResult:
        """脚本告诉你「我现在打开这道题了」。

        不动数据库，只让界面跳到这道题——省得自己去搜。
        """
        oj, local_id = self._oj_and_id(payload)
        if not oj or not local_id:
            return PushResult(False, "认不出是哪道题")
        self.state.notify_push(focus=f"{oj}-{local_id}")
        return PushResult(True, f"已定位 {local_id}")

    # -- 小工具 -----------------------------------------------------------

    @staticmethod
    def _oj_and_id(payload: dict[str, Any]) -> tuple[str, str]:
        """从推送里认出 (oj, local_id)。

        oj 可以不给，从 local_id 的形态猜：P1234 是洛谷，
        1921C / 1921/C 是 CF。
        """
        oj = str(payload.get("oj") or "").strip().lower()
        lid = str(payload.get("local_id") or payload.get("pid") or "").strip()

        # 脚本可能把 "luogu-P1328" 整个丢过来
        if "-" in lid and not oj:
            head, _, tail = lid.partition("-")
            if head.lower() in ("luogu", "codeforces", "cf"):
                oj = "codeforces" if head.lower() in ("cf", "codeforces") else "luogu"
                lid = tail

        if not oj and lid:
            up = lid.upper()
            if up.startswith("P") or up.startswith("B") or up.startswith("CF"):
                oj = "luogu" if up.startswith(("P", "B")) else "codeforces"
            elif lid[0].isdigit():
                oj = "codeforces"

        if oj == "cf":
            oj = "codeforces"

        # CF 的 1921/C 收敛成 1921C
        if oj == "codeforces" and "/" in lid:
            lid = lid.replace("/", "")
        return oj, lid

    @staticmethod
    def _timestamp(payload: dict[str, Any]) -> int:
        """取提交时间。脚本可能给秒、毫秒、或者干脆不给。"""
        raw = payload.get("submitted_at") or payload.get("time")
        try:
            ts = int(float(raw))
        except (TypeError, ValueError):
            return int(time.time())
        # 毫秒
        if ts > 10_000_000_000:
            ts //= 1000
        # 明显不合理的（比如 1970 或未来），用现在
        now = int(time.time())
        if ts < 946684800 or ts > now + 86400:
            return now
        return ts

    def _upsert_problem(self, oj: str, local_id: str, title: str,
                        payload: dict[str, Any]) -> Problem:
        pid = f"{oj}-{local_id}"
        old = self.store.get_problem(pid)
        tags = payload.get("tags")
        if not isinstance(tags, list):
            tags = None
        diff = str(payload.get("difficulty") or "").strip()

        if old is None:
            p = Problem(pid=pid, oj=oj, local_id=local_id,
                        title=title or local_id,
                        difficulty=diff,
                        difficulty_raw=str(payload.get("difficulty_raw") or ""),
                        tags=[str(t) for t in (tags or [])])
            self.store.upsert_problem(p)
            return p

        # 只覆盖有内容的部分，别用空串把原来的题名打没了
        changed = False
        if title and title != old.title:
            old.title = title
            changed = True
        if diff and diff != old.difficulty:
            old.difficulty = diff
            changed = True
        if tags:
            new_tags = [str(t) for t in tags]
            if new_tags != old.tags:
                old.tags = new_tags
                changed = True
        if changed:
            self.store.upsert_problem(old)
        return old

    def _find_training_with(self, pid: str) -> Optional[int]:
        with self.store.tx() as c:
            row = c.execute(
                "SELECT training_id FROM training_items WHERE pid=? "
                "ORDER BY training_id LIMIT 1", (pid,),
            ).fetchone()
        return int(row["training_id"]) if row else None

    def _inbox_training(self) -> int:
        """找/建「收件箱」题单。笔记没处放时用。"""
        for t in self.store.list_trainings():
            if t.name == INBOX_NAME:
                return t.id
        return self.store.create_training(
            INBOX_NAME, "浏览器推过来的笔记和题目，没归类的先放这儿", "系统"
        )


INBOX_NAME = "收件箱"
