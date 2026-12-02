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
"""全局配置与路径。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from app import __app_name_en__, __version__


def is_frozen() -> bool:
    """是否运行在 PyInstaller 打包后的环境里。"""
    return getattr(sys, "frozen", False)


def app_root() -> Path:
    """程序自身所在目录（打包后是 exe 所在目录）。"""
    if is_frozen():
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """用户数据目录，放数据库、登录态、日志。

    不放在程序目录里，一是避免 Program Files 的写权限问题，
    二是重装程序时数据不会跟着丢。
    """
    base = os.environ.get("LOCALAPPDATA")
    if base:
        d = Path(base) / __app_name_en__
    else:
        d = Path.home() / f".{__app_name_en__.lower()}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    return data_dir() / "learner.db"


def log_dir() -> Path:
    d = data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def browser_data_dir() -> Path:
    """内嵌浏览器的独立数据目录。

    单独放一份，跟系统 Edge 完全隔离：读不到系统浏览器的 cookie，
    系统浏览器也读不到这里的。
    """
    d = data_dir() / "browser"
    d.mkdir(parents=True, exist_ok=True)
    return d


def resource_path(relative: str) -> Path:
    """取打包进来的资源（图标、油猴脚本等）。

    打包后从 _MEIPASS 找（spec 里 datas 的落点就是那里）。源码模式下
    两个地方都试：先看 app/ 里（原来的约定），再看仓库根
    （userscript/ 这种放在根上的)。
    """
    if is_frozen():
        base = Path(getattr(sys, "_MEIPASS", app_root()))
        return base / relative

    app_dir = Path(__file__).resolve().parent
    cand = app_dir / relative
    if cand.exists():
        return cand
    return app_dir.parent / relative


# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

APP_NAME = "练题台"
APP_NAME_EN = __app_name_en__
VERSION = __version__

# GitHub 仓库，更新器从这里查新版
GITHUB_OWNER = "BQOvO"
GITHUB_REPO = "Better-CP-Learner"
GITHUB_API = "https://api.github.com"

# 时间估算：同一天里相邻提交间隔小于这个值就归成一段
SESSION_GAP_MINUTES = 25
# 单条提交至少算这么多分钟，避免一条提交算出 0
MIN_SUBMIT_MINUTES = 3

# 洛谷难度编号 -> (显示名, 主色)。浅色主题下取中深蓝紫渐变。
LUOGU_DIFFICULTY = {
    0: ("暂无评定", "#98a2b3"),
    1: ("入门", "#e8a33d"),
    2: ("普及-", "#e07a3f"),
    3: ("普及/提高-", "#d9534f"),
    4: ("普及+/提高", "#8b5cf6"),
    5: ("提高+/省选-", "#4f72e0"),
    6: ("省选/NOI-", "#2563eb"),
    7: ("NOI/NOI+/CTSC", "#1e3a8a"),
}

# 提交状态显示：(标签, 前景色, 背景色)
VERDICT_STYLE = {
    "AC": ("AC", "#16a34a", "#e9f8ef"),
    "WA": ("WA", "#dc2626", "#fdecec"),
    "TLE": ("TLE", "#d97706", "#fef5e7"),
    "RE": ("RE", "#7c3aed", "#f3edfe"),
    "MLE": ("MLE", "#c2410c", "#fdf0e8"),
    "CE": ("CE", "#64748b", "#f1f4f8"),
    "OLE": ("OLE", "#64748b", "#f1f4f8"),
    "PE": ("PE", "#64748b", "#f1f4f8"),
}
