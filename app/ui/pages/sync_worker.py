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
"""后台同步线程。

网络请求不能放在 UI 线程，否则同步时会整个卡住。
"""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from app.core.syncer import Syncer
from app.ui.state import AppState


class SyncWorker(QThread):
    """一次同步。"""

    progress = Signal(str, int)        # (说明, 百分比)
    finished_ok = Signal(bool, str)    # (成功?, 说明)

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def _emit(self, text: str, pct: int) -> None:
        if not self._cancelled:
            self.progress.emit(text, pct)

    def run(self) -> None:  # noqa: D401
        store = self.state.store
        syncer = Syncer(store)
        errors: list[str] = []
        bits: list[str] = []
        steps: dict[str, str] = {}

        def collect(r) -> None:
            if r.cf_submissions:
                bits.append(f"CF {r.cf_submissions} 条")
            if r.luogu_submissions:
                bits.append(f"洛谷 {r.luogu_submissions} 条")
            errors.extend(r.errors)
            steps.update(r.steps)

        try:
            if self.state.cf_handle:
                self._emit("正在同步 Codeforces…", 5)
                collect(syncer.sync_codeforces(
                    self.state.cf_handle,
                    progress=lambda t, p: self._emit(t, int(p * 0.5)),
                ))
            else:
                steps["codeforces"] = "跳过：没填用户名"

            if self.state.has_luogu_auth and not self._cancelled:
                self._emit("正在同步洛谷…", 50)
                collect(syncer.sync_luogu(
                    self.state.luogu_uid,
                    self.state.luogu_cookies,
                    progress=lambda t, p: self._emit(t, 50 + int(p * 0.45)),
                ))
                # 同步过程里洛谷又换过几轮 C3VK，把最后在用的那个存回去。
                # 不然库里那份永远是上一轮的，下次冷启动第一请求就白撞。
                c3 = getattr(syncer, "last_luogu_c3vk", "")
                if c3 and c3 != self.state.luogu_c3vk:
                    self.state.luogu_c3vk = c3
            else:
                steps["luogu"] = "跳过：没登录"

            self._emit("正在刷新题单状态…", 96)
            for t in store.list_trainings():
                store.refresh_training_verdicts(t.id)

        except Exception as e:  # noqa: BLE001
            errors.append(str(e))

        # 把每个平台的结果记下来，设置页和提示窗都能看
        self.state.last_sync_steps = steps

        if self._cancelled:
            self.finished_ok.emit(False, "已取消")
            return

        if errors:
            detail = "\n".join(
                f"· {k}：{v}" for k, v in steps.items() if v
            )
            self.finished_ok.emit(
                False,
                "\n".join(errors[:5]) + ("\n\n各平台情况：\n" + detail if detail else ""),
            )
            return

        self._emit("完成", 100)
        msg = "，".join(bits) if bits else "没有新数据"
        self.finished_ok.emit(True, msg)


class UpdateCheckWorker(QThread):
    """后台查更新。"""

    result = Signal(object)  # ReleaseInfo | None

    def __init__(self, updater) -> None:
        super().__init__()
        self.updater = updater

    def run(self) -> None:
        try:
            self.result.emit(self.updater.check())
        except Exception:  # noqa: BLE001
            self.result.emit(None)


class UpdateDownloadWorker(QThread):
    """后台下载更新包。

    以前这个下载跑在 run_async 的通用任务里，进度靠 QTimer.singleShot
    从工作线程往 UI 线程递——**那个递不过去**：工作线程没有事件循环，
    singleShot 定的时器在它自己身上，线程一结束就没了，回调一次都
    不会执行。表现出来的就是进度条一直停在 0，看着像卡死。这里改成
    老老实实用信号，信号跨线程投递是 Qt 自己保证的。
    """

    progress = Signal(int, int)        # (已下载字节, 总字节)
    done = Signal(object)              # Path
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, updater, info) -> None:
        super().__init__()
        self.updater = updater
        self.info = info
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        from app.update.updater import DownloadCancelled

        try:
            path = self.updater.download(
                self.info,
                progress=lambda d, t, _s: self.progress.emit(d, t),
                should_stop=lambda: self._stop,
            )
        except DownloadCancelled:
            self.cancelled.emit()
            return
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e) or e.__class__.__name__)
            return
        if self._stop:
            # 取消得晚了一步，文件已经下完了。别把它当成功，
            # 否则取消了照样会弹「准备重启」。
            self.cancelled.emit()
            return
        self.done.emit(path)
