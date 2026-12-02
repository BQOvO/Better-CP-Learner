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
"""分屏：把练题台和浏览器并排摆。

为什么不是「嵌进面板」：试过 SetParent，Edge 多进程架构下窗口归属很难
稳定拿到，而且 Edge 一更新就可能挂。并排摆放能拿到同样的观感，
但稳稳当当——油猴、扩展、登录态全是你现成的那套。

做法：
  1. 打开题目链接（用系统默认浏览器，通常就是 Edge）
  2. 找到浏览器的窗口句柄
  3. 把屏幕分成两半，左边练题台，右边浏览器

用户拖过窗口之后就不要硬摆了，记一个开关。
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Optional

if sys.platform == "win32":
    user32 = ctypes.windll.user32
else:
    user32 = None

# 浏览器主窗口的类名（Chromium 系都是这个）
BROWSER_CLASSES = (
    "Chrome_WidgetWin_1",
    "Chrome_WidgetWin_0",
    "MozillaWindowClass",     # Firefox
    "ApplicationFrameWindow", # UWP 包壳
)


def _screen_workarea() -> tuple[int, int, int, int]:
    """任务栏之外的可视区域。"""
    if user32 is None:
        return 0, 0, 1920, 1080
    rect = wintypes.RECT()
    # SPI_GETWORKAREA = 0x0030
    if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def _browser_pids() -> set[int]:
    """当前所有浏览器进程的 PID。"""
    names = ("msedge.exe", "chrome.exe", "firefox.exe", "brave.exe")
    pids: set[int] = set()
    if sys.platform != "win32":
        return pids
    try:
        out = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, timeout=8,
        ).stdout.decode("gbk", "replace")
        for line in out.splitlines():
            parts = line.strip('"').split('","')
            if len(parts) >= 2 and parts[0].lower() in names:
                try:
                    pids.add(int(parts[1]))
                except ValueError:
                    pass
    except Exception:  # noqa: BLE001
        pass
    return pids


def find_browser_window(prefer_pid: Optional[int] = None) -> int:
    """找浏览器的主窗口句柄。

    优先找 prefer_pid 这个进程的（刚启动的那个），
    否则取面积最大的可见浏览器窗口。
    """
    if user32 is None:
        return 0

    pids = _browser_pids()
    if not pids:
        return 0

    found: list[tuple[int, int, int]] = []   # (面积, hwnd, pid)

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, lparam):
        wpid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
        if wpid.value not in pids:
            return True
        if not user32.IsWindowVisible(hwnd):
            return True

        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if cls.value not in BROWSER_CLASSES:
            return True

        # 跳过工具窗口
        GWL_EXSTYLE = -20
        WS_EX_TOOLWINDOW = 0x00000080
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True

        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w > 200 and h > 200:
            found.append((w * h, hwnd, wpid.value))
        return True

    user32.EnumWindows(cb, 0)

    if not found:
        return 0

    if prefer_pid is not None:
        mine = [f for f in found if f[2] == prefer_pid]
        if mine:
            mine.sort(reverse=True)
            return mine[0][1]

    found.sort(reverse=True)
    return found[0][1]


def move_window(hwnd: int, x: int, y: int, w: int, h: int,
                maximize: bool = False) -> bool:
    """摆窗口位置。"""
    if user32 is None or not hwnd:
        return False
    try:
        if maximize:
            user32.ShowWindow(hwnd, 3)   # SW_MAXIMIZE
        else:
            user32.ShowWindow(hwnd, 9)   # SW_RESTORE
        user32.MoveWindow(hwnd, x, y, w, h, True)
        return True
    except Exception:  # noqa: BLE001
        return False


def arrange_side_by_side(app_hwnd: int, browser_hwnd: int,
                         app_ratio: float = 0.45) -> bool:
    """把两个窗口摆成左右分屏。

    app_ratio 是练题台占的宽度比例。0.45 表示左边 45%，右边 55%
    —— 题目页内容多，给浏览器多一点。
    """
    if user32 is None:
        return False
    if not app_hwnd or not browser_hwnd:
        return False

    x, y, w, h = _screen_workarea()
    app_w = int(w * app_ratio)

    ok1 = move_window(app_hwnd, x, y, app_w, h)
    ok2 = move_window(browser_hwnd, x + app_w, y, w - app_w, h)
    return ok1 and ok2


def restore_window(hwnd: int) -> bool:
    """把窗口还原（退出分屏时用）。"""
    if user32 is None or not hwnd:
        return False
    try:
        user32.ShowWindow(hwnd, 9)   # SW_RESTORE
        return True
    except Exception:  # noqa: BLE001
        return False
