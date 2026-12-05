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
"""高频轮询。

刷题时最烦的是「刚 AC 了，界面上还是旧的」。手动点同步又累。
所以做一个短间隔的轮询。

但不能傻拉
----------
全量同步 CF 要拉 8573 条（3 秒多），洛谷要翻 30 页。每 10 秒跑一次
全量，网络和对方服务器都受不了，还容易被风控。

这里只做增量：
  - 只取最近的几十条（`fetch_recent`）
  - 带上次最新时间戳，更早的直接跳过
  - 没有新数据就什么都不做——不写库、不刷界面、不弹提示

间隔也不是死的：被测到「连着几次都没新数据」就自动拉长，
真有人交题（拿到新数据）就缩回来。这样空闲时不烧网络，
刷题时又跟得上。
"""

from __future__ import annotations

import time
from typing import Optional

from PySide6.QtCore import QObject, Signal, QTimer

from app.core.models import Submission
from app.storage.store import Store

# 最短 / 最长间隔（秒）
MIN_INTERVAL = 5
MAX_INTERVAL = 120

# 连续几次没有新数据就开始拉长间隔
IDLE_STEPS = 3


class FastPoller(QObject):
    """后台的增量轮询。

    跑在 UI 线程里，但每次请求都很短（1 秒左右），而且只在有变化时
    才发信号刷新界面——不阻塞输入。
    """

    # 有新提交了（新增条数）
    got_new = Signal(int)
    # 出错了（说明）
    failed = Signal(str)

    def __init__(self, state, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.store: Store = state.store

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._interval = MIN_INTERVAL
        self._idle_rounds = 0
        self._busy = False
        self._running = False
        # 每个平台各自记「上次见到的最新时间戳」，避免重复处理
        self._last_ts: dict[str, int] = {}
        # 复用数据源对象。
        # 每轮都 new 一个 LuoguSource/CodeforcesSource 的话，每次都会
        # 建新的 requests.Session + SSL 上下文，实测每轮涨好几 MB
        # （82MB vs 62MB）。会话是可以反复用的，留着就行。
        self._luogu_src = None
        self._cf_src = None
        self._cf_handle = ""
        self._load_marks()

    # -- 状态 -------------------------------------------------------------

    def interval(self) -> int:
        return self._interval

    @property
    def running(self) -> bool:
        return self._running

    def _load_marks(self) -> None:
        """从库里恢复各平台的最新提交时间，省得第一次全当新的。"""
        for oj in ("luogu", "codeforces"):
            row = self.store.conn.execute(
                "SELECT MAX(submitted_at) t FROM submissions WHERE oj=?",
                (oj,),
            ).fetchone()
            if row and row["t"]:
                self._last_ts[oj] = int(row["t"])

    # -- 生命周期 ---------------------------------------------------------

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._interval = MIN_INTERVAL
        self._idle_rounds = 0
        self._timer.start(self._interval * 1000)

    def stop(self) -> None:
        self._running = False
        self._timer.stop()

    def set_enabled(self, on: bool) -> None:
        if on:
            self.start()
        else:
            self.stop()

    # -- 一轮 -------------------------------------------------------------

    def _tick(self) -> None:
        if self._busy or not self._running:
            return
        self._busy = True

        added = 0
        errors: list[str] = []
        try:
            added += self._poll_luogu(errors)
            added += self._poll_cf(errors)
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
        finally:
            self._busy = False

        if added > 0:
            # 有新数据：刷新题单状态，通知界面
            try:
                for t in self.store.list_trainings():
                    self.store.refresh_training_verdicts(t.id)
            except Exception:  # noqa: BLE001
                pass
            self._idle_rounds = 0
            self._interval = MIN_INTERVAL
            self._timer.start(self._interval * 1000)
            self.state.last_sync_time = time.strftime("%m-%d %H:%M")
            self.got_new.emit(added)
        else:
            self._idle_rounds += 1
            # 空闲久了就把间隔拉长，别一直 5 秒一次空转
            if self._idle_rounds >= IDLE_STEPS:
                self._interval = min(MAX_INTERVAL, self._interval * 2)
                self._idle_rounds = 0
                self._timer.start(self._interval * 1000)

        if errors:
            self.failed.emit("；".join(errors[:2]))

    # -- 各平台 -----------------------------------------------------------

    def _poll_luogu(self, errors: list[str]) -> int:
        if not self.state.has_luogu_auth:
            return 0
        from app.sources.luogu import LuoguSource

        # 复用会话。cookie 变了才重建。
        cid = self.state.luogu_client_id
        if (self._luogu_src is None
                or getattr(self, "_lg_cid", "") != cid):
            self._luogu_src = LuoguSource(
                self.state.luogu_uid, self.state.luogu_cookies)
            self._lg_cid = cid
            try:
                self._luogu_src.get_html("/")
            except Exception:  # noqa: BLE001
                pass

        since = self._last_ts.get("luogu", 0)
        try:
            subs = self._luogu_src.fetch_recent(since_ts=since)
        except Exception as e:  # noqa: BLE001
            errors.append(f"洛谷：{e}")
            self._luogu_src = None
            return 0

        # 顺手把这次实际在用的 C3VK 存回去
        if (self._luogu_src.last_c3vk
                and self._luogu_src.last_c3vk != self.state.luogu_c3vk):
            self.state.luogu_c3vk = self._luogu_src.last_c3vk

        return self._store_new("luogu", subs)

    def _poll_cf(self, errors: list[str]) -> int:
        handle = self.state.cf_handle
        if not handle:
            return 0
        from app.sources.codeforces import CodeforcesSource

        if self._cf_src is None or self._cf_handle != handle:
            self._cf_src = CodeforcesSource(handle)
            self._cf_handle = handle

        since = self._last_ts.get("codeforces", 0)
        try:
            subs = self._cf_src.fetch_recent(since_ts=since)
        except Exception as e:  # noqa: BLE001
            errors.append(f"CF：{e}")
            self._cf_src = None
            return 0
        return self._store_new("codeforces", subs)

    def _store_new(self, oj: str, subs: list[Submission]) -> int:
        if not subs:
            return 0
        # 只留比上次更新的
        since = self._last_ts.get(oj, 0)
        fresh = [s for s in subs if s.submitted_at > since]
        if not fresh:
            return 0
        added = self.store.add_submissions(fresh)
        newest = max(s.submitted_at for s in fresh)
        if newest > since:
            self._last_ts[oj] = newest
        return added
