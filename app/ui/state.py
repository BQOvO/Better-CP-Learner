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
"""应用状态：把 store、数据源、配置串在一起，页面都从这里拿。"""

from __future__ import annotations

import webbrowser
from typing import Optional

from PySide6.QtCore import QObject, Signal

from app import config as cfg
from app.core.models import Contest, Problem, Submission, Training
from app.storage.store import Store


class AppState(QObject):
    """全局状态。页面之间靠信号联动。"""

    data_changed = Signal()          # 数据有变化，页面该刷新了
    sync_started = Signal()
    sync_finished = Signal(bool, str)  # (成功?, 说明)
    auto_sync_changed = Signal()     # 自动同步间隔改了
    theme_changed = Signal(str)      # 主题变了
    scale_changed = Signal(float)    # 界面缩放变了

    def __init__(self, store: Store, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.store = store

    # -- 主题 -------------------------------------------------------------

    @property
    def theme(self) -> str:
        return self.store.get_setting("theme", "light")

    @theme.setter
    def theme(self, v: str) -> None:
        self.store.set_setting("theme", v)
        self.theme_changed.emit(v)

    @property
    def ui_scale(self) -> float:
        try:
            return float(self.store.get_setting("ui_scale", "1.0"))
        except ValueError:
            return 1.0

    @ui_scale.setter
    def ui_scale(self, v: float) -> None:
        self.store.set_setting("ui_scale", str(v))
        self.scale_changed.emit(v)

    @property
    def animations_on(self) -> bool:
        return self.store.get_setting("animations", "1") == "1"

    @property
    def auto_sync_minutes(self) -> int:
        try:
            return int(self.store.get_setting("auto_sync_minutes", "30"))
        except ValueError:
            return 30

    @property
    def fill_limit(self) -> int:
        try:
            return int(self.store.get_setting("fill_limit", "300"))
        except ValueError:
            return 300

    # -- 配置读写 ---------------------------------------------------------

    @property
    def cf_handle(self) -> str:
        return self.store.get_setting("cf_handle", "")

    @cf_handle.setter
    def cf_handle(self, v: str) -> None:
        self.store.set_setting("cf_handle", v.strip())

    @property
    def luogu_uid(self) -> str:
        return self.store.get_setting("luogu_uid", "")

    @luogu_uid.setter
    def luogu_uid(self, v: str) -> None:
        self.store.set_setting("luogu_uid", v.strip())

    @property
    def luogu_client_id(self) -> str:
        return self.store.get_setting("luogu_client_id", "")

    @luogu_client_id.setter
    def luogu_client_id(self, v: str) -> None:
        self.store.set_setting("luogu_client_id", v)

    @property
    def luogu_c3vk(self) -> str:
        return self.store.get_setting("luogu_c3vk", "")

    @luogu_c3vk.setter
    def luogu_c3vk(self, v: str) -> None:
        self.store.set_setting("luogu_c3vk", v)

    @property
    def luogu_cookies(self) -> dict[str, str]:
        return {
            "__client_id": self.luogu_client_id,
            "C3VK": self.luogu_c3vk,
        }

    @property
    def has_luogu_auth(self) -> bool:
        """是否「有」洛谷凭据。

        注意这只代表存过 __client_id，不代表它还有效。
        真正判断能不能用要调 verify_luogu()。
        同步流程不能拿它当闸门——cookie 过期了它照样 True，
        结果是「点了同步，只同步了 CF，洛谷那边一声不响」。
        """
        return bool(self.luogu_client_id)

    @property
    def luogu_verified(self) -> bool:
        """上次验证是否通过。设置页用这个显示状态。"""
        return self.store.get_setting("luogu_verified", "") == "1"

    @property
    def luogu_verify_state(self) -> str:
        """登录态三态：ok / fail / unknown。

        unknown 是「存了凭据但从来没验过」。它跟「验过且失败」必须分开——
        之前两者共用默认值 "0"，结果一升级、或者手动粘完 cookie，
        界面立刻喊「凭据已失效」，人以为自己被登出了，其实只是没验过。
        """
        raw = self.store.get_setting("luogu_verified", "")
        if raw == "1":
            return "ok"
        if raw == "0":
            return "fail"
        return "unknown"

    def set_luogu_verified(self, ok: bool) -> None:
        self.store.set_setting("luogu_verified", "1" if ok else "0")

    def clear_luogu_verified(self) -> None:
        """把验证结论抹掉，回到「没验过」。换凭据、退出登录时用。"""
        self.store.set_setting("luogu_verified", "")

    def verify_luogu(self) -> tuple[bool, str]:
        """真的去洛谷验一次登录态。

        返回 (是否有效, 说明)。会顺便把结果记下来。
        """
        from app.sources.luogu import LuoguSource

        if not self.luogu_client_id:
            self.set_luogu_verified(False)
            return False, "还没登录洛谷"

        src = LuoguSource(self.luogu_uid, self.luogu_cookies)
        try:
            ok, msg = src.check_login()
        except Exception as e:  # noqa: BLE001
            self.set_luogu_verified(False)
            return False, f"验证时出错：{e}"

        self.set_luogu_verified(ok)
        if ok and not self.luogu_uid:
            uid = src.whoami()
            if uid:
                self.luogu_uid = uid
        return ok, msg

    @property
    def last_sync_time(self) -> str:
        return self.store.get_setting("last_sync_at", "")

    @last_sync_time.setter
    def last_sync_time(self, v: str) -> None:
        self.store.set_setting("last_sync_at", v)

    # -- 题目链接 ---------------------------------------------------------

    @staticmethod
    def problem_url(oj: str, local_id: str) -> str:
        if oj == "codeforces":
            contest = "".join(c for c in local_id if c.isdigit())
            index = "".join(c for c in local_id if c.isalpha())
            return f"https://codeforces.com/problemset/problem/{contest}/{index}"
        return f"https://www.luogu.com.cn/problem/{local_id}"

    def open_problem(self, oj: str, local_id: str) -> bool:
        """打开题目：直接交给系统浏览器。"""
        return self.open_url(self.problem_url(oj, local_id))

    @staticmethod
    def open_url(url: str) -> bool:
        if not url:
            return False
        try:
            webbrowser.open(url)
            return True
        except Exception:  # noqa: BLE001
            return False

    # -- 便捷查询 ---------------------------------------------------------

    def all_submissions(self) -> list[Submission]:
        return self.store.get_submissions()

    def recent_submissions(self, limit: int = 8) -> list[Submission]:
        subs = self.store.get_submissions(limit=limit)
        # 补题名
        probs = self.store.get_problems(s.pid for s in subs)
        for s in subs:
            p = probs.get(s.pid)
            if p:
                s.title = p.title
        return subs

    def contests_upcoming(self, limit: int = 30) -> list[Contest]:
        import time

        now = int(time.time())
        rows = self.store.list_contests()
        future = [c for c in rows if c.start_time >= now - 7200]
        future.sort(key=lambda c: c.start_time)
        return future[:limit]

    def trainings(self) -> list[Training]:
        return self.store.list_trainings()
