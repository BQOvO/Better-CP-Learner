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
"""后台任务：把会卡住界面的活儿挪出 UI 线程。

为什么要有这个
--------------
界面上只要有一个按钮在 UI 线程里等网络，整个窗口就会「未响应」——
Windows 会在标题栏写「无响应」，鼠标点哪儿都没反应。这不是慢，
是死了。用户看到的就是「点了按钮就卡死」。

以前各处都是直接调：

    err = CodeforcesSource(handle).check_handle()     # 网络
    ok, msg = self.state.verify_luogu()               # 网络
    path = updater.download(info, progress=...)       # 网络 + 写盘

每一次都可能挂十几秒（超时 + 重试叠加更久）。这里统一成
「扔到线程里跑，跑完发信号」。

用法：

    run_async(
        lambda: CodeforcesSource(handle).check_handle(),
        on_done=self._on_cf_checked,     # 回 UI 线程执行
        parent=self,
    )

回调一定在 UI 线程里执行（信号是跨线程排队的），所以回调里可以
放心碰控件。任务对象挂到 parent 上，控件没了它也跟着没，不会泄漏。
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QThread, Signal


class _Task(QThread):
    """跑一个无参函数，把返回值或异常发回来。"""

    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[], Any],
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:  # noqa: D102
        try:
            result = self._fn()
        except Exception as e:  # noqa: BLE001
            # 异常不能从 run() 里冒出去：QThread 里未捕获的异常会让
            # 线程直接结束而不发 finished 信号，调用方就永远等不到回调。
            self.failed.emit(str(e) or e.__class__.__name__)
            return
        self.done.emit(result)


# parent -> 还在跑的任务列表。防的是「任务对象被 Python 回收，
# 线程还在跑，结果信号发不出去」——那正是按钮永远转圈的原因。
_running: dict[int, list[_Task]] = {}


def run_async(
    fn: Callable[[], Any],
    on_done: Optional[Callable[[Any], None]] = None,
    on_error: Optional[Callable[[str], None]] = None,
    parent: Optional[QObject] = None,
) -> _Task:
    """在后台线程跑 fn，结束后回到 UI 线程回调。

    on_done 收到 fn 的返回值；on_error 收到异常文本。
    返回任务对象，一般不用管它。
    """
    task = _Task(fn, parent)
    key = id(parent) if parent is not None else 0
    _running.setdefault(key, []).append(task)

    def _cleanup(_task=task, _key=key) -> None:
        bucket = _running.get(_key)
        if bucket and _task in bucket:
            bucket.remove(_task)
        if bucket is not None and not bucket:
            _running.pop(_key, None)

    if on_done is not None:
        task.done.connect(on_done)
    if on_error is not None:
        task.failed.connect(on_error)
    task.finished.connect(_cleanup)
    task.start()
    return task


def cancel_all(parent: Optional[QObject]) -> None:
    """父控件要销毁时，把还在跑的任务请求中断。

    只是 requestInterruption；线程里等在 socket 上的话还是要等它自己
    超时，但至少不会再往回发信号打到已销毁的控件上。
    """
    key = id(parent) if parent is not None else 0
    for task in _running.pop(key, []):
        try:
            task.requestInterruption()
        except Exception:  # noqa: BLE001
            pass
