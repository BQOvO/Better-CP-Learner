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
"""同步器：把两个 OJ 的数据拉下来写进库里。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from app.core.models import Problem, Submission
from app.sources.codeforces import CodeforcesSource
from app.sources.luogu import LuoguSource
from app.storage.store import Store

Progress = Callable[[str, int], None]  # (说明, 0~100)


@dataclass
class SyncResult:
    cf_submissions: int = 0
    luogu_submissions: int = 0
    contests: int = 0
    problems_cached: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        bits = []
        if self.cf_submissions:
            bits.append(f"CF {self.cf_submissions} 条")
        if self.luogu_submissions:
            bits.append(f"洛谷 {self.luogu_submissions} 条")
        if self.contests:
            bits.append(f"比赛 {self.contests} 场")
        if not bits:
            return "没有新数据"
        return "同步完成：" + "，".join(bits)


class Syncer:
    """一次同步的全流程。"""

    def __init__(self, store: Store) -> None:
        self.store = store
        # sync_luogu 跑完后，这里放着这次实际在用的 C3VK
        self.last_luogu_c3vk = ""

    # -- CF ---------------------------------------------------------------

    def sync_codeforces(self, handle: str,
                        progress: Optional[Progress] = None) -> SyncResult:
        result = SyncResult()
        if not handle:
            result.errors.append("还没填 CF 用户名")
            return result

        src = CodeforcesSource(handle)
        if progress:
            progress("正在拉 CF 提交记录…", 15)

        try:
            subs = src.fetch_submissions()
        except Exception as e:  # noqa: BLE001
            result.errors.append(f"CF 提交拉取失败：{e}")
            return result

        if progress:
            progress(f"写入 {len(subs)} 条提交…", 45)
        n = self.store.replace_submissions("codeforces", subs)
        result.cf_submissions = n

        if progress:
            progress("正在拉 CF rating…", 60)
        try:
            ratings = src.fetch_ratings()
            if ratings:
                self.store.upsert_cf_ratings(ratings)
        except Exception as e:  # noqa: BLE001
            result.errors.append(f"CF rating 拉取失败：{e}")

        if progress:
            progress("正在拉 CF 比赛…", 75)
        try:
            contests = src.fetch_contests()
            self.store.upsert_contests(contests)
            result.contests += len(contests)
        except Exception as e:  # noqa: BLE001
            result.errors.append(f"CF 比赛拉取失败：{e}")

        # 补题名：只补库里缺的，别每次都全拉
        if progress:
            progress("正在补题目标签…", 88)
        try:
            self._fill_cf_problems(subs)
        except Exception as e:  # noqa: BLE001
            result.errors.append(f"CF 题目信息补全失败：{e}")

        if progress:
            progress("完成", 100)
        result.problems_cached = len(self.store.get_problems({s.pid for s in subs}))
        return result

    def _fill_cf_problems(self, subs: list[Submission]) -> None:
        """从题库补题名和标签，只补缺的。"""
        need = {s.pid for s in subs}
        have = set(self.store.get_problems(need).keys())
        missing = need - have
        if not missing:
            return
        src = CodeforcesSource()
        try:
            all_problems = src.fetch_problemset()
        except Exception:
            return
        wanted = {p.pid: p for p in all_problems if p.pid in missing}
        for p in wanted.values():
            self.store.upsert_problem(p)

    # -- 洛谷 -------------------------------------------------------------

    def sync_luogu(self, uid: str, cookies: dict[str, str],
                   progress: Optional[Progress] = None,
                   pages: int = 30) -> SyncResult:
        result = SyncResult()
        src = LuoguSource(uid, cookies)
        # 同步时洛谷会换好几轮 C3VK，把最后在用的记下来，调用方可以存回去
        self.last_luogu_c3vk = ""

        if not src.has_auth():
            result.errors.append(
                "洛谷还没登录。去「设置」页点「登录洛谷」，"
                "在弹出来的窗口里登录一次。"
            )
            return result

        if src.is_guest():
            result.errors.append(
                "洛谷这边存的是一份游客凭据，拿不到任何提交记录。\n"
                "去「设置」页点「登录 / 重新登录」，真登一次就好。"
            )
            return result

        if progress:
            progress("正在验证洛谷登录态…", 10)
        ok, msg = src.check_login()
        if not ok:
            # 区分一下：是根本没登，还是登过但过期了
            hint = (
                "洛谷的登录态每过一段时间就会失效，重新登录一次就好。"
                "如果反复失败，可能是洛谷改版了，把现象告诉我。"
            )
            result.errors.append(f"洛谷登录态无效（{msg}）。\n{hint}")
            return result

        if not src.uid:
            src.uid = src.last_uid or src.whoami() or uid

        self.last_luogu_c3vk = src.last_c3vk

        if progress:
            progress("正在拉洛谷提交记录…", 25)
        try:
            subs = src.fetch_submissions(pages=pages)
        except Exception as e:  # noqa: BLE001
            result.errors.append(f"洛谷提交拉取失败：{e}")
            return result

        if progress:
            progress(f"写入 {len(subs)} 条提交…", 55)
        inserted = self.store.add_submissions(subs)
        result.luogu_submissions = len(subs)

        if progress:
            progress("正在拉洛谷比赛…", 70)
        try:
            contests = src.fetch_contests(pages=3)
            self.store.upsert_contests(contests)
            result.contests += len(contests)
        except Exception as e:  # noqa: BLE001
            result.errors.append(f"洛谷比赛拉取失败：{e}")

        # 补题名、难度、标签。只补库里还没有的，别每次都全抓一遍
        if progress:
            progress("正在补题目信息…", 82)
        try:
            filled = self._fill_luogu_problems(src, subs, progress)
            result.problems_cached = filled
        except Exception as e:  # noqa: BLE001
            result.errors.append(f"洛谷题目信息补全失败：{e}")

        if progress:
            progress("完成", 100)
        return result

    def _fill_luogu_problems(self, src: LuoguSource,
                             subs: list[Submission],
                             progress: Optional[Progress] = None) -> int:
        """给洛谷提交里出现过的题补上题名/难度/标签。

        洛谷单题页要逐题请求，所以只补「库里没有」的，而且设个上限，
        免得第一次同步就卡在那儿一两分钟。
        """
        need = sorted({s.pid for s in subs})
        have = set(self.store.get_problems(need).keys())
        missing = [pid for pid in need if pid not in have]
        if not missing:
            return len(have)

        MAX_FETCH = 300        # 一次同步最多补这么多
        done = 0
        total = min(len(missing), MAX_FETCH)

        for i, pid in enumerate(missing[:MAX_FETCH]):
            local_id = pid.split("-", 1)[1] if "-" in pid else pid
            try:
                p = src.fetch_problem(local_id)
            except Exception:  # noqa: BLE001
                p = None
            if p:
                self.store.upsert_problem(p)
                done += 1
            if progress and i % 10 == 0:
                pct = 82 + int(16 * (i / max(1, total)))
                progress(f"补题目信息 {i + 1}/{total}", pct)

        return len(have) + done

    # -- 题单 -------------------------------------------------------------

    def import_luogu_training(self, remote_id: str,
                              cookies: dict[str, str],
                              group_name: str = "",
                              progress: Optional[Progress] = None
                              ) -> tuple[Optional[int], str]:
        """把洛谷的题单整个搬进来。返回 (新题单 id, 说明)。"""
        src = LuoguSource("", cookies)
        if progress:
            progress("正在读取题单…", 30)
        training = src.fetch_training(remote_id)
        if not training:
            return None, "题单读取失败，可能是私密题单或需要登录"

        name = training.get("name", f"洛谷题单 {remote_id}")
        desc = training.get("description", "") or ""
        problems = src.training_to_problems(training)

        if progress:
            progress(f"正在导入 {len(problems)} 道题…", 65)

        # 题单可能已经导过，按 remote_id 找
        existing = [t for t in self.store.list_trainings()
                    if t.source == "luogu" and t.remote_id == str(remote_id)]
        if existing:
            tid = existing[0].id
        else:
            tid = self.store.create_training(
                name=name, description=_clean_desc(desc),
                group_name=group_name or "洛谷题单",
                source="luogu", remote_id=str(remote_id),
            )

        # 写题目属性
        for p in problems:
            if p.title:
                self.store.upsert_problem(p)

        added = self.store.add_training_items(tid, problems)
        self.store.refresh_training_verdicts(tid)

        if progress:
            progress("完成", 100)
        return tid, f"导入 {len(problems)} 道题，其中 {added} 道是新的"


def _clean_desc(desc: str) -> str:
    """把洛谷题单简介里的 markdown 图片和链接去掉，留纯文字。"""
    if not desc:
        return ""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", desc)          # 图片
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)      # 链接留文字
    text = re.sub(r"bilibili:[^\s)\]]*", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
