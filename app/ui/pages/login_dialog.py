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
"""洛谷登录窗口：内嵌浏览器，登录后自动取 cookie。

几个容易踩的点，都在这儿处理了：

1. QWebEngineProfile 必须有人持着引用。设了父对象还不够——如果父对象
   是临时控件，profile 会跟着一起没，页面就崩。所以这里挂到 self 上。

2. cookieStore().cookieAdded 只在「新 cookie 被加进来」时触发。如果用户
   之前登录过、cookie 已经落在 profile 的磁盘里，登录页一打开根本不会有
   cookieAdded 事件。所以进来先主动 loadAllCookies() 捞一遍。

3. 打包成 exe 后，默认 UA 里会带 "QtWebEngine"，有些站点会挡。手动改成
   正常 Chrome 的 UA。

4. 判断「登录成功」不能只看有没有 __client_id。**洛谷给每个游客都发
   一个 __client_id**，登录页一加载它就来了。之前就是靠它判定，结果
   在用户输密码之前就把「登录成功」报上去了，存进库里的是一张游客票，
   验证时当然不认，界面就一直显示「凭据已失效」。

   真正的判据是 `_uid`：游客是 "0"，登录后是真实 uid。

5. 上报过一次不等于结束。之前有个 `if self._done: return`，导致真正
   登录后新来的 cookie 直接被吞掉。现在按 cookie 指纹去重：值变了就
   再报一次，取最后的那个。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QTimer, QUrl, Signal, Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.theme import P

LOGIN_URL = "https://www.luogu.com.cn/auth/login"
HOME_URL = "https://www.luogu.com.cn/"

# 用正常 Chrome 的 UA，别让站点看出是内嵌浏览器
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


class LuoguLoginDialog(QDialog):
    """登录成功后，logged_in 会带上 cookie 字典。"""

    logged_in = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("登录洛谷")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.resize(1000, 740)
        self.cookies: dict[str, str] = {}
        self._done = False
        self._profile = None
        self._view = None
        # 上一次报给外面的指纹。用来分辨「同一份游客票」和「真登录后的新票」
        self._reported_sig = ""
        # 第一次见到的游客 __client_id。登录后这个值会变
        self._guest_cid = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(9)

        head = QHBoxLayout()
        head.setSpacing(9)
        tip = QLabel(
            "在这里正常登录洛谷就行。账号密码由你自己输入，软件只取登录凭证，"
            "存在软件自己的目录里，不碰系统浏览器。"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color:{P.dim}; font-size:11.5px;")
        head.addWidget(tip, 1)

        btn_clear = QPushButton("清空登录态")
        btn_clear.setToolTip("清掉已经保存的洛谷 cookie，重新登一次")
        btn_clear.clicked.connect(self._clear_profile)
        head.addWidget(btn_clear)

        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.reject)
        head.addWidget(btn_close)
        lay.addLayout(head)

        self.status = QLabel("正在加载登录页…")
        self.status.setStyleSheet(f"color:{P.dim2}; font-size:11px;")
        lay.addWidget(self.status)

        ok = self._build_view()
        if not ok:
            fail = QLabel(
                "这台机器上起不来内嵌浏览器（QtWebEngine 组件不全）。\n\n"
                "可以退而求其次：在系统浏览器里登录洛谷，按 F12 打开开发者工具，\n"
                "在 Application → Cookies 里找 __client_id，粘到「设置」页的手动输入框。"
            )
            fail.setAlignment(Qt.AlignCenter)
            fail.setWordWrap(True)
            fail.setStyleSheet(f"color:{P.warn}; font-size:12px; line-height:180%;")
            lay.addWidget(fail, 1)
        else:
            lay.addWidget(self._view, 1)

        # 等页面稳定后主动捞一次已有 cookie
        QTimer.singleShot(2500, self._collect_all_cookies)

    # -- 构建浏览器 ------------------------------------------------------

    def _build_view(self) -> bool:
        try:
            from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
            from PySide6.QtWebEngineWidgets import QWebEngineView
        except Exception:  # noqa: BLE001
            return False

        try:
            # profile 挂 self，保证活到窗口关掉
            profile = QWebEngineProfile("luogu-session", self)
            profile.setPersistentStoragePath(
                str(cfg.browser_data_dir() / "storage")
            )
            profile.setCachePath(str(cfg.browser_data_dir() / "cache"))
            profile.setHttpUserAgent(UA)
            profile.setPersistentCookiesPolicy(
                QWebEngineProfile.ForcePersistentCookies
            )

            dialog = self

            class _Page(QWebEnginePage):
                def __init__(self, prof, parent) -> None:
                    super().__init__(prof, parent)
                    prof.cookieStore().cookieAdded.connect(dialog._on_cookie)

                def javaScriptConsoleMessage(self, level, msg, line, src):  # noqa: D102, N802
                    # 页面里的 JS 报错刷屏，压掉
                    pass

            view = QWebEngineView(self)
            view.setPage(_Page(profile, view))
            view.setUrl(QUrl(LOGIN_URL))
            view.loadFinished.connect(self._on_load)

            self._profile = profile
            self._view = view
            return True
        except Exception:  # noqa: BLE001
            return False

    # -- cookie ----------------------------------------------------------

    def _on_cookie(self, cookie) -> None:
        """新 cookie 加进来时的回调。"""
        try:
            name = bytes(cookie.name()).decode("utf-8", "ignore")
            value = bytes(cookie.value()).decode("utf-8", "ignore")
            domain = cookie.domain()
        except Exception:  # noqa: BLE001
            return

        if "luogu" not in domain or not name:
            return

        self.cookies[name] = value
        self._maybe_report()

    def _collect_all_cookies(self) -> None:
        """把 profile 里已有的 cookie 全捞一遍。

        cookieAdded 只对「之后新加的」有效，所以磁盘里已有的要靠这个。
        loadAllCookies() 会异步地把每条 cookie 走一遍 cookieAdded。
        """
        if not self._profile:
            return
        try:
            self._profile.cookieStore().loadAllCookies()
        except Exception:  # noqa: BLE001
            pass

    def _maybe_report(self) -> None:
        """判断现在这份 cookie 是不是「真登录」，是就报上去。

        主判据是 _uid：没登录时洛谷给的 _uid 是 "0"，登录后才是真 uid
        （一串数字）。只看 __client_id 会把游客票当成登录票。

        兜底判据：万一哪天洛谷不在 cookie 里改 _uid 了，就退一步看
        「__client_id 变了 + 已经不在登录页」。这一步可能误判，但因为
        拿到凭据之后会**先验证再保存**，误判的代价只是多弹一句
        「没验过」，比登完了一直不反应强。
        """
        cid = self.cookies.get("__client_id", "")
        if not cid:
            return

        uid = (self.cookies.get("_uid") or "").strip()
        if uid and uid != "0":
            self._report(cid, uid)
            return

        # 游客票。把第一次见到的那个 id 记下来，后面好比较
        if not self._guest_cid:
            self._guest_cid = cid

        url = self._view.url().toString() if self._view else ""
        off_login = bool(url) and "auth/login" not in url
        if off_login and cid != self._guest_cid:
            # id 换了而且已经离开登录页——当成登录了，交给验证去判断
            self._report(cid, uid or "?")
            return

        if not self._done:
            self.status.setText("还没登录，在下面正常登录就行")
            self.status.setStyleSheet(f"color:{P.dim2}; font-size:11px;")

    def _report(self, cid: str, uid: str) -> None:
        sig = f"{cid}|{uid}"
        if sig == self._reported_sig:
            return
        self._reported_sig = sig
        self._done = True
        self.status.setText("登录成功，正在保存凭据…")
        self.status.setStyleSheet(f"color:{P.ok}; font-size:11px;")
        self.logged_in.emit(dict(self.cookies))

    def _on_load(self, ok: bool) -> None:
        if not ok:
            self.status.setText("页面没加载出来，检查一下网络")
            self.status.setStyleSheet(f"color:{P.warn}; font-size:11px;")
            return

        url = self._view.url().toString() if self._view else ""
        self.status.setText("登录成功后会自动跳转，不用手动关窗口")
        self.status.setStyleSheet(f"color:{P.dim2}; font-size:11px;")

        # 每次加载完都捞一遍，覆盖「cookie 早就存在磁盘里」的情况
        self._collect_all_cookies()

    # -- 清空 ------------------------------------------------------------

    def _clear_profile(self) -> None:
        if not self._profile:
            return
        try:
            self._profile.cookieStore().deleteAllCookies()
            self.cookies.clear()
            self._done = False
            self._reported_sig = ""
            self._guest_cid = ""
            self.status.setText("已清空，重新登录一次")
            self.status.setStyleSheet(f"color:{P.dim}; font-size:11px;")
            if self._view:
                self._view.setUrl(QUrl(LOGIN_URL))
        except Exception:  # noqa: BLE001
            pass

    def closeEvent(self, event) -> None:  # noqa: N802
        """收拾干净再关。

        QtWebEngine 的顺序很讲究：
          1. 先把页面从 view 上摘下来（否则 view 析构时还在用 page）
          2. 删 page
          3. 最后才让 profile 被回收
        顺序错了会有 "Release of profile requested but WebEnginePage
        still not deleted" 警告，严重时 QtWebEngineProcess 子进程退不出去，
        整个程序卡在后台。
        """
        self._teardown()
        super().closeEvent(event)

    def reject(self) -> None:  # noqa: N802
        self._teardown()
        super().reject()

    def accept(self) -> None:  # noqa: N802
        self._teardown()
        super().accept()

    def _teardown(self) -> None:
        if getattr(self, "_torndown", False):
            return
        self._torndown = True

        view = self._view
        profile = self._profile
        self._view = None
        self._profile = None

        if view is not None:
            try:
                page = view.page()
                view.setPage(None)
                view.setUrl(QUrl("about:blank"))
                if page is not None:
                    page.deleteLater()
                view.deleteLater()
            except Exception:  # noqa: BLE001
                pass

        if profile is not None:
            try:
                profile.cookieStore().deleteAllCookies()
            except Exception:  # noqa: BLE001
                pass
            try:
                profile.deleteLater()
            except Exception:  # noqa: BLE001
                pass
