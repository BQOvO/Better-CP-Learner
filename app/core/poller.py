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

必须跑在线程里
--------------
这个类一开始是纯 QTimer 回调，也就是说**请求和写库都在 UI 线程**。
实测一次慢响应（2 秒）就能把主线程占满 2525 ms，期间界面一次都
不重绘——表现就是「用着用着卡死，标题栏变『未响应』」。而且它是
每 5 秒一次，赶上网络抽风就成片地卡。

现在改成：QTimer 只负责「到点了」，真正的活儿交给一个内部
QThread。UI 线程只做最后那几下——改计数、发信号。

间隔也不是死的：被测到「连着几次都没新数据」就自动拉长，
真有人交题（拿到新数据）就缩回来。这样空闲时不烧网络，
刷题时又跟得上。
"""

from __future__ import annotations

import time
from typing import Optional

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from app.core.models import Submission
from app.storage.store import Store

# 最短 / 最长间隔（秒）
MIN_INTERVAL = 5
MAX_INTERVAL = 120

# 连续几次没有新数据就开始拉长间隔
IDLE_STEPS = 3


class _PollWorker(QThread):
    """跑一轮轮询（网络 + 写库），结果发回 UI 线程。"""

    finished_round = Signal(int, str)   # (新增条数, 错误说明；没错就是空串)

    def __init__(self, poller: "FastPoller", parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._poller = poller

    def run(self) -> None:  # noqa: D102
        added = 0
        errors: list[str] = []
        try:
            added = self._poller._poll_round(errors)
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
        self.finished_round.emit(added, "；".join(errors[:2]))


class FastPoller(QObject):
    """后台的增量轮询。

    注意：**网络请求和写库都在内部线程里**，不要在这些函数里碰
    任何控件。要通知界面就发信号，主窗口连上了自然会刷。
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
        self._worker: Optional[_PollWorker] = None
        # 每个平台各自记「上次见到的最新时间戳」，避免重复处理
        self._last_ts: dict[str, int] = {}
        # 复用数据源对象。
        # 每轮都 new 一个 LuoguSource/CodeforcesSource 的话，每次都会
        # 建新的 requests.Session + SSL 上下文，实测每轮涨好几 MB
        # （82MB vs 62MB）。会话是可以反复用的，留着就行。
        #
        # 这几个只在工作线程里读写：不要从 UI 线程去动，requests
        # 的 Session 本来也不是线程安全的。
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

    def shutdown(self) -> None:
        """程序要退了：停定时器并等工作线程收尾。"""
        self.stop()
        worker = self._worker
        self._worker = None
        if worker is not None and worker.isRunning():
            worker.requestInterruption()
            # 不等它会出「QThread: Destroyed while thread is still running」。
            # 给它一点时间；请求还在飞的也得等 socket 超时，所以不能死等。
            worker.wait(3000)

    # -- 一轮 -------------------------------------------------------------

    def _tick(self) -> None:
        """定时器到点了：把活儿扔给线程，UI 线程立刻返回。"""
        if not self._running or self._busy:
            return
        self._busy = True

        worker = _PollWorker(self, self)
        worker.finished_round.connect(self._on_round_done)
        # 线程对象要有人拿着，不然 Python 一回收，信号就断在半路，
        # _busy 永远 True —— 轮询从此刻起彻底不再工作。
        self._worker = worker
        worker.start()

    def _on_round_done(self, added: int, err: str) -> None:
        """回到 UI 线程：只做记账和发信号。"""
        self._busy = False
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()

        if added > 0:
            self._idle_rounds = 0
            self._interval = MIN_INTERVAL
            if self._running:
                self._timer.start(self._interval * 1000)
            self.state.last_sync_time = time.strftime("%m-%d %H:%M")
            self.got_new.emit(added)
        else:
            self._idle_rounds += 1
            # 空闲久了就把间隔拉长，别一直 5 秒一次空转
            if self._idle_rounds >= IDLE_STEPS:
                self._interval = min(MAX_INTERVAL, self._interval * 2)
                self._idle_rounds = 0
                if self._running:
                    self._timer.start(self._interval * 1000)

        if err:
            self.failed.emit(err)

    def _poll_round(self, errors: list[str]) -> int:
        """真正的一轮：只在工作线程里跑。"""
        added = 0
        added += self._poll_luogu(errors)
        added += self._poll_cf(errors)

        if added > 0:
            # 有新数据：把题单状态重算一遍。
            # 这一步以前也压在 UI 线程上，几十个题单要两三百毫秒，
            # 跟着网络一块儿卡。现在一并挪进来。
            try:
                for t in self.store.list_trainings():
                    self.store.refresh_training_verdicts(t.id)
            except Exception:  # noqa: BLE001
                pass
        return added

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
