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
"""全局配置与路径。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from app import __app_name_en__, __app_short__, __version__


def is_frozen() -> bool:
    """是否运行在 PyInstaller 打包后的环境里。"""
    return getattr(sys, "frozen", False)


def app_root() -> Path:
    """程序自身所在目录（打包后是 exe 所在目录）。"""
    if is_frozen():
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


# 改过名。旧目录里的数据要自动搬过来，不能让人重装一次就丢题单。
_OLD_DIR_NAMES = ("Better CPP Learner", "Better CPP Learner")


def _migrate_old_data(base: Path, target: Path) -> None:
    """把旧名字的数据目录搬过来。

    只在**新目录里还没有数据库**的时候搬——已经用过新版了就别再覆盖，
    否则第二次启动会把旧数据糊到新数据上。

    用 move 而不是 copy：数据可能有几百 MB（含内嵌浏览器缓存），
    搬完就删旧的，顺便不留下两套互相打架的数据。
    """
    db = target / "learner.db"
    if db.exists():
        return

    import logging
    import shutil

    log = logging.getLogger(__name__)

    for old_name in _OLD_DIR_NAMES:
        old = base / old_name
        if not old.is_dir() or old.resolve() == target.resolve():
            continue
        if not (old / "learner.db").exists():
            continue

        log.info("迁移旧数据目录 %s -> %s", old, target)
        try:
            # 逐个搬，别整个目录 move：新目录可能已经有 logs 这类空壳
            for item in old.iterdir():
                dest = target / item.name
                if dest.exists():
                    continue
                shutil.move(str(item), str(dest))
            # 剩下的空壳删掉
            try:
                if not any(old.iterdir()):
                    old.rmdir()
            except OSError:
                pass
            return
        except Exception as e:  # noqa: BLE001
            log.warning("迁移失败（不影响使用）：%s", e)
            return


def data_dir() -> Path:
    """用户数据目录，放数据库、登录态、日志。

    不放在程序目录里，一是避免 Program Files 的写权限问题，
    二是重装程序时数据不会跟着丢。
    """
    base = os.environ.get("LOCALAPPDATA")
    if base:
        root = Path(base)
        d = root / __app_name_en__
    else:
        root = Path.home()
        d = root / f".{__app_name_en__.lower()}"
    d.mkdir(parents=True, exist_ok=True)
    _migrate_old_data(root, d)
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
    """取打包进来的资源（图标等）。

    打包后 spec 里 datas 的落点是 `app/resources`，也就是
    `_MEIPASS/app/resources/`。所以拼路径时**要带上 app 这一层**，
    而不是直接用 `_MEIPASS / relative`。

    这个差一层的问题很阴：源码模式两个位置都试，照样能找到；
    打包后找不到就静默退回兜底分支（画个「练」字），
    表现成「图标没换」，很难想到是路径。
    """
    if is_frozen():
        base = Path(getattr(sys, "_MEIPASS", app_root()))
        for cand in (base / "app" / relative, base / relative):
            if cand.exists():
                return cand
        return base / "app" / relative

    app_dir = Path(__file__).resolve().parent
    cand = app_dir / relative
    if cand.exists():
        return cand
    return app_dir.parent / relative


# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

APP_NAME = "Better CPP Learner"
APP_NAME_EN = __app_name_en__
# 侧栏顶部那个位置窄，用缩写
APP_SHORT = __app_short__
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


# ---------------------------------------------------------------------------
# Codeforces 段位
# ---------------------------------------------------------------------------
# CF 的 rating 是有明确档位的，但界面上光显示一个数字（比如 1479），
# 不打竞赛的人根本不知道这算好还是差。所以把档位和颜色都定出来。

from dataclasses import dataclass as _dc


@_dc(frozen=True)
class RatingTier:
    score: int      # 这个档位的起点
    name: str       # 段位名
    cn: str         # 中文说明
    color: str      # 主色（跟 CF 官网一致）


RATING_TIERS: list[RatingTier] = [
    RatingTier(0, "Newbie", "灰", "#808080"),
    RatingTier(1200, "Pupil", "绿", "#008000"),
    RatingTier(1400, "Specialist", "青", "#03a89e"),
    RatingTier(1600, "Expert", "蓝", "#0000ff"),
    RatingTier(1900, "Candidate Master", "紫", "#aa00aa"),
    RatingTier(2100, "Master", "橙", "#ff8c00"),
    RatingTier(2300, "International Master", "橙", "#ff8c00"),
    RatingTier(2400, "Grandmaster", "红", "#ff0000"),
    RatingTier(2600, "International Grandmaster", "红", "#ff0000"),
    RatingTier(3000, "Legendary Grandmaster", "暗红", "#8b0000"),
]


def rating_tier(score: int) -> RatingTier:
    """分数 -> 段位。低于 0 或者没分数按最低档算。"""
    tier = RATING_TIERS[0]
    for t in RATING_TIERS:
        if score >= t.score:
            tier = t
        else:
            break
    return tier


def rating_color(score: int) -> str:
    return rating_tier(score).color


def rating_label(score: int) -> str:
    """给界面用的一句话，比如「1479 · Specialist (青)」。"""
    t = rating_tier(score)
    return f"{score} · {t.name}（{t.cn}）"
