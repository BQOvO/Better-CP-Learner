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
    """取打包进来的资源（图标等）。"""
    if is_frozen():
        base = Path(getattr(sys, "_MEIPASS", app_root()))
    else:
        base = Path(__file__).resolve().parent
    return base / relative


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

# 洛谷难度编号 -> 显示名
LUOGU_DIFFICULTY = {
    0: ("暂无评定", "#8b98a8"),
    1: ("入门", "#ffd166"),
    2: ("普及-", "#ffb454"),
    3: ("普及/提高-", "#ff8f6b"),
    4: ("普及+/提高", "#c78cf0"),
    5: ("提高+/省选-", "#7c9cff"),
    6: ("省选/NOI-", "#4fc3f7"),
    7: ("NOI/NOI+/CTSC", "#2d7dd2"),
}

# 提交状态显示
VERDICT_STYLE = {
    "AC": ("AC", "#3ddc97", "rgba(61,220,151,.15)"),
    "WA": ("WA", "#ff6b6b", "rgba(255,107,107,.15)"),
    "TLE": ("TLE", "#ffb454", "rgba(255,180,84,.15)"),
    "RE": ("RE", "#c78cf0", "rgba(199,140,240,.15)"),
    "MLE": ("MLE", "#ff9f6b", "rgba(255,159,107,.15)"),
    "CE": ("CE", "#8b98a8", "rgba(139,152,168,.15)"),
    "OLE": ("OLE", "#8b98a8", "rgba(139,152,168,.15)"),
    "PE": ("PE", "#8b98a8", "rgba(139,152,168,.15)"),
}
