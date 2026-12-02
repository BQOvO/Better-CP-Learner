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
"""设置页。

分成几块：
  外观    —— 主题、缩放、动画
  账号    —— CF 用户名、洛谷登录
  同步    —— 自动同步间隔、洛谷补题上限
  更新    —— 检查与安装
  数据    —— 数据库位置、清缓存、关于
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.layoututil import clear_layout


class SettingCard(QFrame):
    """一块设置卡片：标题 + 说明 + 内容。"""

    def __init__(self, title: str, desc: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("settingCard")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 18)
        lay.setSpacing(0)

        head = QLabel(title)
        head.setProperty("cls", "cardhead")
        lay.addWidget(head)

        if desc:
            d = QLabel(desc)
            d.setWordWrap(True)
            d.setProperty("cls", "carddesc")
            lay.addSpacing(4)
            lay.addWidget(d)

        lay.addSpacing(14)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        lay.addLayout(self.body)


class SettingRow(QWidget):
    """一行：左边标题和说明，右边控件。"""

    def __init__(self, title: str, desc: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(3)
        t = QLabel(title)
        t.setStyleSheet(
            f"color:{P.txt}; font-size:12.5px; background:transparent;"
        )
        left.addWidget(t)
        if desc:
            d = QLabel(desc)
            d.setWordWrap(True)
            d.setStyleSheet(
                f"color:{P.dim2}; font-size:10.5px; background:transparent;"
            )
            left.addWidget(d)
        h.addLayout(left, 1)

        self.right = QHBoxLayout()
        self.right.setSpacing(8)
        h.addLayout(self.right)


class SettingsPage(QWidget):
    theme_changed = Signal(str)   # "light" / "dark"
    ui_changed = Signal()         # 需要重设样式

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._release_info = None
        self._update_worker = None

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(0, 0, 8, 0)
        self.lay.setSpacing(12)

        self.lay.addWidget(self._build_appearance())
        self.lay.addWidget(self._build_account())
        self.lay.addWidget(self._build_luogu())
        self.lay.addWidget(self._build_bridge())
        self.lay.addWidget(self._build_sync())
        self.lay.addWidget(self._build_update())
        self.lay.addWidget(self._build_data())
        self.lay.addWidget(self._build_antivirus())
        self.lay.addStretch(1)

    # -- 外观 ------------------------------------------------------------

    def _build_appearance(self) -> SettingCard:
        card = SettingCard(
            "外观", "改完立刻生效。深色适合晚上刷题，浅色白天更清楚。"
        )

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("浅色", "light")
        self.theme_combo.addItem("深色", "dark")
        cur = self.state.store.get_setting("theme", "light")
        self.theme_combo.setCurrentIndex(0 if cur == "light" else 1)
        self.theme_combo.currentIndexChanged.connect(self._on_theme)
        self.theme_combo.setFixedWidth(120)

        row = SettingRow("主题", "整体配色")
        row.right.addWidget(self.theme_combo)
        card.body.addWidget(row)

        # 界面缩放
        self.scale_combo = QComboBox()
        for label, val in [("100%", "1.0"), ("110%", "1.1"),
                           ("125%", "1.25"), ("150%", "1.5")]:
            self.scale_combo.addItem(label, val)
        cur_scale = self.state.store.get_setting("ui_scale", "1.0")
        idx = max(0, self.scale_combo.findData(cur_scale))
        self.scale_combo.setCurrentIndex(idx)
        self.scale_combo.setFixedWidth(120)
        self.scale_combo.currentIndexChanged.connect(self._on_scale)

        row2 = SettingRow("界面缩放", "改完立刻生效，字太小看不清就放大一点")
        row2.right.addWidget(self.scale_combo)
        card.body.addWidget(row2)

        # 动画
        self.anim_check = QCheckBox()
        self.anim_check.setChecked(
            self.state.store.get_setting("animations", "1") == "1"
        )
        self.anim_check.toggled.connect(self._on_anim)

        row3 = SettingRow(
            "界面动画", "关掉能少占一点 CPU，低配机器上更顺"
        )
        row3.right.addWidget(self.anim_check)
        card.body.addWidget(row3)

        return card

    # -- 账号 ------------------------------------------------------------

    def _build_account(self) -> SettingCard:
        card = SettingCard(
            "Codeforces",
            "CF 的数据是公开的，不用登录，填用户名就行。"
            "填错了或者想换账号，改完点「保存」再点「验证」。",
        )

        self.cf_status = QLabel("")
        self.cf_status.setWordWrap(True)
        self.cf_status.setStyleSheet("font-size:11.5px; background:transparent;")
        card.body.addWidget(self.cf_status)

        row = SettingRow("用户名", "比如 tourist")
        self.cf_handle = QLineEdit()
        self.cf_handle.setPlaceholderText("你的 CF 用户名")
        self.cf_handle.setText(self.state.cf_handle)
        self.cf_handle.setFixedWidth(240)
        row.right.addWidget(self.cf_handle)

        btn = QPushButton("保存")
        btn.clicked.connect(self._save_cf)
        row.right.addWidget(btn)

        btn_test = QPushButton("验证")
        btn_test.clicked.connect(self._test_cf)
        row.right.addWidget(btn_test)

        # 换账号用：清掉现在的，从头填
        btn_reset = QPushButton("清除")
        btn_reset.setToolTip("把用户名清空，从头填一个")
        btn_reset.clicked.connect(self._reset_cf)
        row.right.addWidget(btn_reset)
        card.body.addWidget(row)

        self._refresh_cf_status()
        return card

    def _refresh_cf_status(self) -> None:
        handle = self.state.cf_handle
        if handle:
            self.cf_status.setText(
                f'<span style="color:{P.ok}; font-weight:600;">● 已设置</span>'
                f'　{handle}'
            )
        else:
            self.cf_status.setText(
                f'<span style="color:{P.dim2};">○ 还没填</span>　'
                f'不填就拿不到 CF 的数据'
            )

    def _reset_cf(self) -> None:
        self.cf_handle.clear()
        self.state.cf_handle = ""
        self._refresh_cf_status()

    # -- 洛谷 ------------------------------------------------------------

    def _build_luogu(self) -> SettingCard:
        card = SettingCard("洛谷", "提交记录必须登录才能拿。")

        # 状态行
        self.luogu_status = QLabel("")
        self.luogu_status.setWordWrap(True)
        self.luogu_status.setStyleSheet("font-size:12px; background:transparent;")
        card.body.addWidget(self.luogu_status)

        # 操作按钮单独一行，不会被右边的输入框挤成一条缝
        ops = QWidget()
        ops.setStyleSheet("background: transparent;")
        oh = QHBoxLayout(ops)
        oh.setContentsMargins(0, 6, 0, 0)
        oh.setSpacing(9)

        self.btn_luogu_login = QPushButton("登录 / 重新登录")
        self.btn_luogu_login.setObjectName("primary")
        self.btn_luogu_login.clicked.connect(self._login_luogu)
        oh.addWidget(self.btn_luogu_login)

        self.btn_luogu_verify = QPushButton("验证一下")
        self.btn_luogu_verify.setToolTip("真的去洛谷试一次，确认凭据还有效")
        self.btn_luogu_verify.clicked.connect(self._verify_luogu)
        oh.addWidget(self.btn_luogu_verify)

        self.btn_luogu_logout = QPushButton("清除凭据")
        self.btn_luogu_logout.setToolTip("把存着的登录信息删掉")
        self.btn_luogu_logout.clicked.connect(self._logout_luogu)
        oh.addWidget(self.btn_luogu_logout)

        oh.addStretch(1)
        card.body.addWidget(ops)

        # UID（一般不用手填）
        uid_row = SettingRow("洛谷 UID", "登录成功后自动填，也可以手动填")
        self.luogu_uid = QLineEdit()
        self.luogu_uid.setPlaceholderText("数字，比如 123456")
        self.luogu_uid.setText(self.state.luogu_uid)
        self.luogu_uid.setFixedWidth(180)
        uid_row.right.addWidget(self.luogu_uid)

        btn_uid = QPushButton("保存")
        btn_uid.clicked.connect(self._save_luogu_uid)
        uid_row.right.addWidget(btn_uid)
        card.body.addWidget(uid_row)

        # 手动粘 cookie（兜底）
        self.manual_box = QWidget()
        self.manual_box.setStyleSheet("background: transparent;")
        mv = QVBoxLayout(self.manual_box)
        mv.setContentsMargins(0, 10, 0, 0)
        mv.setSpacing(8)

        tip = QLabel(
            "内嵌浏览器起不来时的后路：在浏览器里登录洛谷，按 F12 → "
            "Application → Cookies，把 __client_id 和 _uid 抄过来"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet(
            f"color:{P.dim2}; font-size:10.5px; background:transparent;")
        mv.addWidget(tip)

        row2 = QWidget()
        row2.setStyleSheet("background: transparent;")
        h2 = QHBoxLayout(row2)
        h2.setContentsMargins(0, 0, 0, 0)
        h2.setSpacing(9)

        self.client_id = QLineEdit()
        self.client_id.setPlaceholderText("__client_id")
        self.client_id.setText(self.state.luogu_client_id)
        h2.addWidget(self.client_id, 1)

        self.uid_cookie = QLineEdit()
        self.uid_cookie.setPlaceholderText("_uid（登录后是数字，游客是 0）")
        self.uid_cookie.setText(self.state.luogu_stored_uid)
        h2.addWidget(self.uid_cookie, 1)

        self.c3vk = QLineEdit()
        self.c3vk.setPlaceholderText("C3VK（可以不填）")
        self.c3vk.setText(self.state.luogu_c3vk)
        h2.addWidget(self.c3vk, 1)

        btn_save = QPushButton("保存")
        btn_save.clicked.connect(self._save_luogu_manual)
        h2.addWidget(btn_save)
        mv.addWidget(row2)
        card.body.addWidget(self.manual_box)

        self._refresh_luogu_status()
        return card

    # -- 同步 ------------------------------------------------------------

    def _build_sync(self) -> SettingCard:
        card = SettingCard("同步", "控制数据多久拉一次、补题补到多深。")

        self.auto_combo = QComboBox()
        for label, val in [("不自动", "0"), ("15 分钟", "15"),
                           ("30 分钟", "30"), ("1 小时", "60"),
                           ("3 小时", "180")]:
            self.auto_combo.addItem(label, val)
        cur = self.state.store.get_setting("auto_sync_minutes", "30")
        self.auto_combo.setCurrentIndex(max(0, self.auto_combo.findData(cur)))
        self.auto_combo.setFixedWidth(120)
        self.auto_combo.currentIndexChanged.connect(self._on_auto_sync)

        row = SettingRow("自动同步", "软件开着的时候，隔多久自动拉一次新数据")
        row.right.addWidget(self.auto_combo)
        card.body.addWidget(row)

        # 补题上限
        self.fill_combo = QComboBox()
        for label, val in [("100 道", "100"), ("300 道", "300"),
                           ("全部", "9999")]:
            self.fill_combo.addItem(label, val)
        cur_fill = self.state.store.get_setting("fill_limit", "300")
        self.fill_combo.setCurrentIndex(max(0, self.fill_combo.findData(cur_fill)))
        self.fill_combo.setFixedWidth(120)
        self.fill_combo.currentIndexChanged.connect(self._on_fill_limit)

        row2 = SettingRow(
            "一次补多少题",
            "洛谷题目的标签要逐题抓，第一次同步会慢。调小能快点，但标签会不全",
        )
        row2.right.addWidget(self.fill_combo)
        card.body.addWidget(row2)

        btn_now = QPushButton("立刻同步一次")
        btn_now.setObjectName("primary")
        btn_now.clicked.connect(self._sync_now)

        row3 = SettingRow("手动同步", "跟右上角那个「同步数据」一样")
        row3.right.addWidget(btn_now)
        card.body.addWidget(row3)

        return card

    # -- 更新 ------------------------------------------------------------

    def _build_update(self) -> SettingCard:
        card = SettingCard("更新", "从 GitHub 取最新版本，下载后自动替换并重启。")

        row = SettingRow("版本", f"当前 {cfg.VERSION}")
        self.update_status = QLabel("还没检查过")
        self.update_status.setStyleSheet(
            f"color:{P.dim2}; font-size:11.5px; background:transparent;"
        )
        row.right.addWidget(self.update_status)

        self.btn_check = QPushButton("检查更新")
        self.btn_check.clicked.connect(self._check_update)
        row.right.addWidget(self.btn_check)

        self.btn_install = QPushButton("下载并安装")
        self.btn_install.setEnabled(False)
        self.btn_install.clicked.connect(self._install_update)
        row.right.addWidget(self.btn_install)
        card.body.addWidget(row)

        self.update_notes = QLabel("")
        self.update_notes.setWordWrap(True)
        self.update_notes.setStyleSheet(
            f"color:{P.dim}; font-size:11px; background:transparent;"
        )
        self.update_notes.setVisible(False)
        card.body.addWidget(self.update_notes)

        return card

    # -- 数据 ------------------------------------------------------------

    def _build_data(self) -> SettingCard:
        card = SettingCard("数据", "所有东西都存在本地，没有云端。")

        db_label = QLabel(f"数据库：{cfg.db_path()}")
        db_label.setWordWrap(True)
        db_label.setStyleSheet(
            f"color:{P.dim2}; font-size:10.5px; background:transparent;"
        )
        card.body.addWidget(db_label)

        row = SettingRow("文件操作", "")
        btn_open = QPushButton("打开数据文件夹")
        btn_open.clicked.connect(lambda: self.state.open_url(str(cfg.data_dir())))
        row.right.addWidget(btn_open)

        btn_clear = QPushButton("清空浏览器缓存")
        btn_clear.setToolTip("登录态不会丢，只清页面缓存，卡的时候用")
        btn_clear.clicked.connect(self._clear_browser_cache)
        row.right.addWidget(btn_clear)

        btn_about = QPushButton("关于")
        btn_about.clicked.connect(self._about)
        row.right.addWidget(btn_about)
        card.body.addWidget(row)

        return card

    # -- 外观回调 --------------------------------------------------------

    def _on_theme(self, index: int) -> None:
        key = self.theme_combo.itemData(index) or "light"
        self.state.store.set_setting("theme", key)
        self.theme_changed.emit(key)

    def _on_scale(self, index: int) -> None:
        val = self.scale_combo.itemData(index) or "1.0"
        # 走属性 setter，主窗口收到 scale_changed 会重建界面
        self.state.ui_scale = float(val)

    def _on_anim(self, on: bool) -> None:
        self.state.store.set_setting("animations", "1" if on else "0")

    # -- 账号回调 --------------------------------------------------------

    def _save_cf(self) -> None:
        self.state.cf_handle = self.cf_handle.text()
        self._refresh_cf_status()
        QMessageBox.information(
            self, "存好了",
            f"CF 用户名存成 {self.state.cf_handle or '（空）'}。\n\n"
            f"点「验证」可以确认这个名字在 CF 上存在。"
        )

    def _test_cf(self) -> None:
        from app.sources.codeforces import CodeforcesSource

        handle = self.cf_handle.text().strip()
        if not handle:
            QMessageBox.information(self, "先填用户名", "CF 用户名是空的。")
            return
        src = CodeforcesSource(handle)
        err = src.check_handle()
        if err:
            QMessageBox.warning(self, "验证没通过", err)
        else:
            QMessageBox.information(
                self, "验证通过", f"{handle} 这个用户在 CF 上存在。"
            )

    # -- 洛谷回调 --------------------------------------------------------

    def _refresh_luogu_status(self) -> None:
        """显示登录状态，并按状态调整按钮。

        关键：不能只看「存了没存 __client_id」，得看上次验证的结果。
        之前只判断有没有值，结果 cookie 早就失效了界面还显示已登录，
        点同步才发现没数据。

        三态：没存 / 存了但没验过 / 验过了（通过或失效）。中间那档不能
        跟「失效」合并——一升级或者手动粘完 cookie 就喊「已失效」，
        人会以为自己被登出了，其实只是没验过。
        """
        has = bool(self.state.luogu_client_id)
        st = self.state.luogu_verify_state

        if not has:
            self.luogu_status.setText(
                f'<span style="color:{P.dim2};">○ 还没登录洛谷</span><br>'
                f'<span style="color:{P.dim2}; font-size:10.5px;">'
                f'不登录也能看题单和比赛，但拿不到你的提交记录</span>'
            )
            self.btn_luogu_login.setText("登录洛谷")
            self.btn_luogu_verify.setEnabled(False)
            self.btn_luogu_logout.setEnabled(False)
            return

        if st == "ok":
            uid = self.state.luogu_uid or "未知"
            self.luogu_status.setText(
                f'<span style="color:{P.ok}; font-weight:600;">● 已登录</span>'
                f'　UID {uid}<br>'
                f'<span style="color:{P.dim2}; font-size:10.5px;">'
                f'上次验证是通过的。同步时提示失效的话，点「登录 / 重新登录」再来一次</span>'
            )
        elif self.state.luogu_is_guest:
            # 存下来的 _uid 是 0：这是洛谷发给没登录的人的游客票，
            # 长得跟真凭据一模一样，但它什么也拿不到
            self.luogu_status.setText(
                f'<span style="color:{P.warn}; font-weight:600;">'
                f'⚠ 存的是游客凭据</span><br>'
                f'<span style="color:{P.warn}; font-size:10.5px;">'
                f'洛谷给没登录的访客也会发一份凭据，但它拿不到任何数据。'
                f'点下面的「登录 / 重新登录」真登一次</span>'
            )
        elif st == "unknown":
            self.luogu_status.setText(
                f'<span style="color:{P.accent}; font-weight:600;">'
                f'● 存了凭据，还没验过</span><br>'
                f'<span style="color:{P.dim2}; font-size:10.5px;">'
                f'点「验证一下」确认它还能用。洛谷的登录态有期限，放久了会失效</span>'
            )
        else:
            self.luogu_status.setText(
                f'<span style="color:{P.warn}; font-weight:600;">'
                f'⚠ 凭据已失效</span><br>'
                f'<span style="color:{P.warn}; font-size:10.5px;">'
                f'存过登录信息，但洛谷那边不认了。点下面的「登录 / 重新登录」再登一次</span>'
            )

        self.btn_luogu_login.setText("登录 / 重新登录")
        self.btn_luogu_verify.setEnabled(True)
        self.btn_luogu_logout.setEnabled(True)

    def _login_luogu(self) -> None:
        from app.ui.pages.login_dialog import LuoguLoginDialog

        dlg = LuoguLoginDialog(self)

        def on_login(cookies: dict[str, str]) -> None:
            cid = cookies.get("__client_id", "")
            uid = (cookies.get("_uid") or "").strip()
            if not cid:
                return
            if uid == "0":
                # 游客票。窗口留着让人继续登，别把这张存进去
                QMessageBox.information(
                    self, "还没登录",
                    "窗口里还没登录成功。登进去之后会自动保存，不用手动关窗口。"
                )
                return

            # 关键顺序：先拿这份 cookie 去验，验过了才写进设置。
            # 以前是先存后验，验不过就留下一个坏凭据，
            # 界面从此一直喊「凭据已失效」。
            self.luogu_status.setText("正在验证登录态…")
            from PySide6.QtWidgets import QApplication

            QApplication.processEvents()
            ok, msg, src = self.state.verify_luogu_with(cookies, uid)

            if ok:
                self.state.commit_luogu(cookies, src)
                self.state.set_luogu_verified(True)
                self.client_id.setText(self.state.luogu_client_id)
                self.c3vk.setText(self.state.luogu_c3vk)
                if not self.state.luogu_uid:
                    self.state.luogu_uid = src.last_uid or uid
                self.luogu_uid.setText(self.state.luogu_uid)
                self._refresh_luogu_status()
                QMessageBox.information(
                    self, "登录好了",
                    f"洛谷登录态验证通过（{msg}）。可以点「同步数据」了。"
                )
                dlg.accept()
            else:
                # 没存，库里的还是原来那份
                self._refresh_luogu_status()
                QMessageBox.warning(
                    self, "登录好像没成",
                    f"拿到了登录信息，但洛谷那边不认：{msg}\n\n"
                    f"这次没有保存，设置里还是原来那份凭据。"
                    f"在窗口里再登一次试试。"
                )

        dlg.logged_in.connect(on_login)
        dlg.exec()

    def _logout_luogu(self) -> None:
        self.state.luogu_client_id = ""
        self.state.luogu_c3vk = ""
        self.state.luogu_stored_uid = ""
        self.state.clear_luogu_verified()
        self.client_id.clear()
        self.c3vk.clear()
        self._refresh_luogu_status()

    def _verify_luogu(self) -> None:
        """真的去洛谷试一次。"""
        self.luogu_status.setText("正在验证…")
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()

        ok, msg = self.state.verify_luogu()
        self.luogu_uid.setText(self.state.luogu_uid)
        self._refresh_luogu_status()
        if ok:
            QMessageBox.information(
                self, "验证通过", f"洛谷登录态有效：{msg}"
            )
        else:
            QMessageBox.warning(
                self, "验证没通过",
                f"{msg}\n\n可能是 cookie 过期了，点「登录 / 重新登录」再登一次。"
            )

    def _save_luogu_manual(self) -> None:
        cid = self.client_id.text().strip()
        uid_cookie = self.uid_cookie.text().strip()
        if cid and uid_cookie == "0":
            QMessageBox.warning(
                self, "这是游客凭据",
                "你复制过来的 _uid 是 0，说明那份 cookie 是没登录时洛谷发的，"
                "拿不到任何提交记录。\n\n"
                "先在浏览器里登录洛谷，再重新复制一次。"
            )
            return

        self.state.luogu_client_id = cid
        self.state.luogu_c3vk = self.c3vk.text().strip()
        self.state.luogu_stored_uid = uid_cookie
        # 换了凭据就回到「没验过」，别让上一次的结论继续挂着
        self.state.clear_luogu_verified()
        self._refresh_luogu_status()
        QMessageBox.information(
            self, "存好了",
            "洛谷凭据已保存。点「验证一下」确认能不能用。"
        )

    def _save_luogu_uid(self) -> None:
        self.state.luogu_uid = self.luogu_uid.text().strip()
        QMessageBox.information(
            self, "存好了",
            f"洛谷 UID 存成 {self.state.luogu_uid or '（空）'}"
        )

    # -- 同步回调 --------------------------------------------------------

    def _on_auto_sync(self, index: int) -> None:
        val = self.auto_combo.itemData(index) or "30"
        self.state.store.set_setting("auto_sync_minutes", val)
        self.state.auto_sync_changed.emit()

    def _on_fill_limit(self, index: int) -> None:
        val = self.fill_combo.itemData(index) or "300"
        self.state.store.set_setting("fill_limit", val)

    def _sync_now(self) -> None:
        win = self.window()
        if hasattr(win, "start_sync"):
            win.start_sync()

    # -- 更新回调 --------------------------------------------------------

    def _check_update(self) -> None:
        from app.ui.pages.sync_worker import UpdateCheckWorker
        from app.update.updater import Updater

        self.btn_check.setEnabled(False)
        self.update_status.setText("正在检查…")
        self.update_status.setStyleSheet(
            f"color:{P.dim}; font-size:11.5px; background:transparent;"
        )

        self._updater = Updater(cfg.VERSION)
        self._update_worker = UpdateCheckWorker(self._updater)
        self._update_worker.result.connect(self._on_update_checked)
        self._update_worker.start()

    def _on_update_checked(self, info) -> None:
        self.btn_check.setEnabled(True)
        if info is None:
            self.update_status.setText("检查失败：连不上 GitHub，或仓库还没发布版本")
            self.update_status.setStyleSheet(
                f"color:{P.warn}; font-size:11.5px; background:transparent;"
            )
            return

        from app.update.updater import is_newer

        if is_newer(info.version, cfg.VERSION):
            self._release_info = info
            self.update_status.setText(f"有新版本 {info.version}")
            self.update_status.setStyleSheet(
                f"color:{P.ok}; font-size:11.5px; background:transparent;"
            )
            self.btn_install.setEnabled(bool(info.asset_url))
            body = (info.body or "").strip()
            if len(body) > 500:
                body = body[:500] + "…"
            self.update_notes.setText(body)
            self.update_notes.setVisible(bool(body))
        else:
            self.update_status.setText(f"已经是最新版（{cfg.VERSION}）")
            self.update_status.setStyleSheet(
                f"color:{P.dim2}; font-size:11.5px; background:transparent;"
            )
            self.btn_install.setEnabled(False)
            self.update_notes.setVisible(False)

    def _install_update(self) -> None:
        info = self._release_info
        if not info:
            return

        from PySide6.QtWidgets import QApplication, QProgressDialog

        from app.update.updater import Updater

        updater = Updater(cfg.VERSION)
        dlg = QProgressDialog("正在下载更新…", "取消", 0, 100, self)
        dlg.setWindowTitle("更新")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)

        def on_progress(done: int, total: int, _text: str) -> None:
            if total > 0:
                dlg.setValue(int(done / total * 100))
                dlg.setLabelText(
                    f"正在下载更新… {done / 1048576:.1f} / {total / 1048576:.1f} MB"
                )
            else:
                dlg.setValue(0)
                dlg.setLabelText(f"正在下载更新… {done / 1048576:.1f} MB")

        try:
            path = updater.download(info, progress=on_progress)
        except Exception as e:  # noqa: BLE001
            dlg.close()
            QMessageBox.warning(self, "下载失败", str(e))
            return
        dlg.close()

        try:
            updater.install(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "安装失败", str(e))
            return

        r = QMessageBox.question(
            self, "准备重启",
            "更新已经准备好了。点「是」关掉程序，它会自动替换并重新打开。",
        )
        if r == QMessageBox.Yes:
            QApplication.quit()

    # -- 杀软 ------------------------------------------------------------

    def _build_antivirus(self) -> SettingCard:
        card = SettingCard(
            "安全软件",
            "内置浏览器会拉起一个 QtWebEngineProcess.exe 子进程，它没有代码签名，"
            "火绒这类国产杀软会拦它、弹窗要「通行密钥」。加进信任区就不拦了。",
        )

        row = SettingRow("检查与加白", "能自动加的会直接加，加不了的给你步骤")
        btn = QPushButton("检测并处理")
        btn.setObjectName("primary")
        btn.clicked.connect(self._handle_antivirus)
        row.right.addWidget(btn)
        card.body.addWidget(row)

        self.av_result = QLabel("")
        self.av_result.setWordWrap(True)
        self.av_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.av_result.setStyleSheet(
            f"color:{P.dim}; font-size:11px; line-height:170%;"
        )
        self.av_result.setVisible(False)
        card.body.addWidget(self.av_result)

        return card

    def _handle_antivirus(self) -> None:
        from PySide6.QtWidgets import QApplication

        from app.core.antivirus import build_report

        self.av_result.setText("正在检测…")
        self.av_result.setVisible(True)
        QApplication.processEvents()

        report = build_report()
        self.av_result.setText(report)
        self.av_result.setStyleSheet(
            f"color:{P.txt}; font-size:11px; line-height:170%;"
        )

        # 顺手把程序目录复制到剪贴板，方便用户粘贴到火绒里
        try:
            from PySide6.QtWidgets import QApplication as QA

            from app.core.antivirus import app_dir

            QA.clipboard().setText(str(app_dir()))
        except Exception:  # noqa: BLE001
            pass

    # -- 数据回调 --------------------------------------------------------

    def _clear_browser_cache(self) -> None:
        import shutil

        target = cfg.browser_data_dir() / "cache"
        if not target.exists():
            QMessageBox.information(self, "没什么可清的", "缓存目录还不存在。")
            return
        try:
            shutil.rmtree(target, ignore_errors=True)
            QMessageBox.information(
                self, "清完了", "浏览器缓存已清空，登录态保留着。"
            )
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "清不掉", str(e))

    def _about(self) -> None:
        QMessageBox.about(
            self, "关于",
            f"<b>{cfg.APP_NAME}</b> {cfg.VERSION}<br><br>"
            f"记录算法刷题过程的工作台。<br>"
            f"支持洛谷与 Codeforces。<br><br>"
            f'<a href="https://github.com/{cfg.GITHUB_OWNER}/{cfg.GITHUB_REPO}">'
            f"GitHub 仓库</a><br><br>"
            f"许可：AGPL-3.0",
        )

    # -- 浏览器推送 ------------------------------------------------------

    def _build_bridge(self) -> SettingCard:
        card = SettingCard(
            "浏览器推送",
            "在自己平常用的浏览器里做题，装一个脚本，AC 了自动推给练题台。"
            "这条路不用登录、不用内嵌浏览器，也不用等同步。",
        )

        self.bridge_status = QLabel("")
        self.bridge_status.setWordWrap(True)
        self.bridge_status.setStyleSheet(
            "font-size:12px; background:transparent;")
        card.body.addWidget(self.bridge_status)

        # 端口 + token 两行，各带复制
        row = SettingRow(
            "本机地址",
            "脚本往这个地址发数据。只监听本机，外面连不进来",
        )
        self.bridge_addr = QLineEdit()
        self.bridge_addr.setReadOnly(True)
        self.bridge_addr.setFixedWidth(230)
        row.right.addWidget(self.bridge_addr)

        btn_copy_addr = QPushButton("复制")
        btn_copy_addr.clicked.connect(
            lambda: self._copy(self.bridge_addr.text(), "地址"))
        row.right.addWidget(btn_copy_addr)
        card.body.addWidget(row)

        tok_row = SettingRow(
            "Token",
            "相当于口令。别的网页就算知道端口，没有它也推不进来",
        )
        self.bridge_token = QLineEdit()
        self.bridge_token.setReadOnly(True)
        self.bridge_token.setEchoMode(QLineEdit.Password)
        self.bridge_token.setFixedWidth(230)
        tok_row.right.addWidget(self.bridge_token)

        btn_copy_tok = QPushButton("复制")
        btn_copy_tok.clicked.connect(
            lambda: self._copy(self.bridge_token.text(), "Token"))
        tok_row.right.addWidget(btn_copy_tok)

        btn_new_tok = QPushButton("换一个")
        btn_new_tok.setToolTip("换完记得去脚本里更新，否则推不进来")
        btn_new_tok.clicked.connect(self._regen_token)
        tok_row.right.addWidget(btn_new_tok)
        card.body.addWidget(tok_row)

        # 开关 + 装脚本
        ops = QWidget()
        ops.setStyleSheet("background: transparent;")
        oh = QHBoxLayout(ops)
        oh.setContentsMargins(0, 8, 0, 0)
        oh.setSpacing(9)

        self.bridge_check = QCheckBox("开着")
        self.bridge_check.setChecked(
            self.state.store.get_setting("bridge_enabled", "1") == "1")
        self.bridge_check.toggled.connect(self._toggle_bridge)
        oh.addWidget(self.bridge_check)

        btn_script = QPushButton("保存脚本文件")
        btn_script.setToolTip("存成 .user.js，拖进油猴就能装")
        btn_script.clicked.connect(self._save_userscript)
        oh.addWidget(btn_script)

        btn_howto = QPushButton("怎么装")
        btn_howto.clicked.connect(self._bridge_howto)
        oh.addWidget(btn_howto)

        oh.addStretch(1)
        card.body.addWidget(ops)

        self._refresh_bridge()
        return card

    def _refresh_bridge(self) -> None:
        br = getattr(self.state, "bridge", None)
        running = bool(br and br.running)
        port = br.port if running else self.state.store.get_setting(
            "bridge_port", "23334")
        token = self.state.store.get_setting("bridge_token", "")

        self.bridge_addr.setText(f"http://127.0.0.1:{port}")
        self.bridge_token.setText(token)

        if running:
            self.bridge_status.setText(
                f'<span style="color:{P.ok}; font-weight:600;">'
                f'● 正在接收</span><br>'
                f'<span style="color:{P.dim2}; font-size:10.5px;">'
                f'装好脚本之后，在浏览器里做题就会自动推过来</span>'
            )
        else:
            self.bridge_status.setText(
                f'<span style="color:{P.dim2}; font-weight:600;">'
                f'○ 没开着</span><br>'
                f'<span style="color:{P.dim2}; font-size:10.5px;">'
                f'勾上下面那个「开着」，脚本才能连上来</span>'
            )

    def _toggle_bridge(self, on: bool) -> None:
        self.state.store.set_setting("bridge_enabled", "1" if on else "0")
        br = getattr(self.state, "bridge", None)
        if br is None:
            self._refresh_bridge()
            return
        if on:
            ok, info = br.start()
            if not ok:
                QMessageBox.warning(
                    self, "起不来",
                    f"本地端口开不了：{info}\n\n"
                    f"可能是被别的程序占了，或者杀软拦了。"
                )
            else:
                self.state.store.set_setting("bridge_port", str(br.port))
        else:
            br.stop()
        self._refresh_bridge()

    def _regen_token(self) -> None:
        from app.core.bridge import BridgeServer

        if QMessageBox.question(
            self, "换一个 Token",
            "换完之后脚本里的旧 Token 就失效了，得去更新一下。\n\n继续？"
        ) != QMessageBox.Yes:
            return
        tok = BridgeServer.new_token()
        self.state.store.set_setting("bridge_token", tok)
        br = getattr(self.state, "bridge", None)
        if br is not None:
            br.set_token(tok)
        self._refresh_bridge()
        QMessageBox.information(self, "换好了", "去脚本菜单里更新 Token。")

    def _copy(self, text: str, what: str) -> None:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(text)
        self._toast(f"{what}已复制")

    def _toast(self, msg: str) -> None:
        self.copied_hint = QLabel(msg)
        # 简单做法：直接弹个气泡，别引额外控件
        QMessageBox.information(self, "好了", msg)

    def _save_userscript(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        src = cfg.resource_path("userscript/cpl-push.user.js")
        if not src.is_file():
            src = cfg.app_root() / "userscript" / "cpl-push.user.js"
        default = str(cfg.data_dir() / "cpl-push.user.js")
        path, _ = QFileDialog.getSaveFileName(
            self, "保存脚本", default, "油猴脚本 (*.user.js)")
        if not path:
            return
        try:
            if src.is_file():
                data = src.read_bytes()
            else:
                data = b"// \xe6\x89\xbe\xe4\xb8\x8d\xe5\x88\xb0\xe8\x84\x9a\xe6\x9c\xac"
            with open(path, "wb") as f:
                f.write(data)
            QMessageBox.information(
                self, "存好了",
                f"存到：\n{path}\n\n"
                f"拖进 Edge 的扩展页就能装。装之前先在脚本菜单里"
                f"把地址和 Token 填上。"
            )
        except OSError as e:
            QMessageBox.warning(self, "存不了", str(e))

    def _bridge_howto(self) -> None:
        port = self.state.store.get_setting("bridge_port", "23334")
        QMessageBox.information(
            self, "怎么装",
            "1. 装 Tampermonkey 或 Violentmonkey 扩展\n"
            "2. 点上面的「保存脚本文件」，把 .user.js 拖进浏览器\n"
            "3. 装好后在脚本菜单里点「设置端口 / Token」\n"
            f"   端口填 {port}，Token 从这里复制\n"
            f"4. 去洛谷打开一道题，右下角会出现「练题台」小方块\n\n"
            f"连上了小圆点是绿的，连不上是红的。"
        )

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        self.cf_handle.setText(self.state.cf_handle)
        self.luogu_uid.setText(self.state.luogu_uid)
        self.client_id.setText(self.state.luogu_client_id)
        self.uid_cookie.setText(self.state.luogu_stored_uid)
        self.c3vk.setText(self.state.luogu_c3vk)
        self._refresh_cf_status()
        self._refresh_luogu_status()
        self._refresh_bridge()

    def restyle(self) -> None:
        """换主题后重涂。"""
        try:
            while self.lay.count():
                it = self.lay.takeAt(0)
                w = it.widget()
                if w is not None:
                    w.setParent(None)
                    w.deleteLater()

            self.lay.addWidget(self._build_appearance())
            self.lay.addWidget(self._build_account())
            self.lay.addWidget(self._build_luogu())
            self.lay.addWidget(self._build_bridge())
            self.lay.addWidget(self._build_sync())
            self.lay.addWidget(self._build_update())
            self.lay.addWidget(self._build_data())
            self.lay.addWidget(self._build_antivirus())
            self.lay.addStretch(1)

            from PySide6.QtCore import QCoreApplication, QEvent
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("restyle failed: %s", e)
