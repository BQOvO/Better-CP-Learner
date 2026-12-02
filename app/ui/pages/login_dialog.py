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
"""洛谷登录窗口：内嵌浏览器，登录后自动取 cookie。

这样拿到的登录态是软件自己产生的，不用读系统浏览器的数据，
也不用用户手动复制字符串。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QUrl, Signal, Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.theme import P

LOGIN_URL = "https://www.luogu.com.cn/auth/login"


class LuoguLoginDialog(QDialog):
    """登录成功后，cookies 里会有 __client_id。"""

    logged_in = Signal(dict)  # {cookie名: 值}

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("登录洛谷")
        self.resize(1000, 720)
        self.cookies: dict[str, str] = {}
        self._done = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(9)

        head = QHBoxLayout()
        tip = QLabel(
            "在这里正常登录洛谷就行。账号密码由你自己输入，软件只取登录凭证。"
        )
        tip.setStyleSheet(f"color:{P.dim}; font-size:11.5px;")
        head.addWidget(tip, 1)

        btn_clear = QPushButton("清空登录态")
        btn_clear.clicked.connect(self._clear_profile)
        head.addWidget(btn_clear)

        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.reject)
        head.addWidget(btn_close)
        lay.addLayout(head)

        self._view = self._make_view()
        if self._view is None:
            fail = QLabel(
                "这台机器上没找到 QtWebEngine 组件，内嵌浏览器起不来。\n"
                "可以在「设置」里手动粘贴 cookie，或者重装一下依赖。"
            )
            fail.setAlignment(Qt.AlignCenter)
            fail.setStyleSheet(f"color:{P.warn}; font-size:12px;")
            lay.addWidget(fail, 1)
        else:
            lay.addWidget(self._view, 1)

    def _make_view(self):
        try:
            from PySide6.QtWebEngineCore import QWebEngineProfile
            from PySide6.QtWebEngineWidgets import QWebEngineView
            from PySide6.QtWebEngineCore import QWebEngineCookieStore
        except Exception:  # noqa: BLE001
            return None

        view = QWebEngineView()

        # 用独立的持久化 profile，登录态存软件自己的目录，
        # 跟系统 Edge 完全隔离
        from PySide6.QtWebEngineCore import QWebEngineProfile

        profile = QWebEngineProfile("luogu-session", view)
        profile.setPersistentStoragePath(str(cfg.browser_data_dir() / "storage"))
        profile.setCachePath(str(cfg.browser_data_dir() / "cache"))
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.ForcePersistentCookies
        )
        view.setPage(self._make_page(profile, view))
        view.setUrl(QUrl(LOGIN_URL))
        view.loadFinished.connect(self._on_load)
        self._profile = profile
        return view

    def _make_page(self, profile, parent):
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWebEngineCore import QWebEnginePage

        dlg = self

        class _Page(QWebEnginePage):
            def __init__(self, prof, par) -> None:
                super().__init__(prof, par)
                prof.cookieStore().cookieAdded.connect(dlg._on_cookie)

        return _Page(profile, parent)

    def _on_cookie(self, cookie) -> None:
        name = bytes(cookie.name()).decode("utf-8", "ignore")
        value = bytes(cookie.value()).decode("utf-8", "ignore")
        domain = cookie.domain()
        if "luogu" not in domain:
            return
        if name:
            self.cookies[name] = value
            if name == "__client_id" and value and not self._done:
                self._done = True
                self.logged_in.emit(dict(self.cookies))

    def _on_load(self, ok: bool) -> None:
        """登录成功后洛谷会跳转，借这个时机检查一次。"""
        if not ok or not self._view:
            return
        url = self._view.url().toString()
        if "/auth/login" in url:
            return
        # 已经离开登录页，去 profile 里把 cookie 全捞一遍
        self._collect_cookies()

    def _collect_cookies(self) -> None:
        if not self._view or self._done:
            return
        try:
            store = self._profile.cookieStore()
            store.loadAllCookies()
        except Exception:  # noqa: BLE001
            pass

    def _clear_profile(self) -> None:
        try:
            self._profile.cookieStore().deleteAllCookies()
            self.cookies.clear()
            self._done = False
            self._view.setUrl(QUrl(LOGIN_URL))
        except Exception:  # noqa: BLE001
            pass
