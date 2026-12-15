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
"""设置页。

分成几块：
  外观    —— 主题、缩放、动画
  账号    —— CF 用户名、洛谷登录
  同步    —— 自动同步间隔、洛谷补题上限
  更新    —— 检查与安装
  数据    —— 数据库位置、清缓存、关于
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.state import AppState
from app.ui.tasks import run_async
from app.ui.theme import CONTROL, RADIUS, SIZE, SPACE, P
from app.ui.widgets.layoututil import clear_layout


class SettingCard(QFrame):
    """一块设置卡片：标题 + 说明 + 内容。"""

    def __init__(self, title: str, desc: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("settingCard")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE.XXL, SPACE.XL, SPACE.XXL, SPACE.XL)
        lay.setSpacing(0)

        head = QLabel(title)
        head.setProperty("cls", "cardhead")
        lay.addWidget(head)

        if desc:
            d = QLabel(desc)
            d.setWordWrap(True)
            d.setProperty("cls", "carddesc")
            lay.addSpacing(SPACE.XS)
            lay.addWidget(d)

        lay.addSpacing(SPACE.LG)
        self.body = QVBoxLayout()
        # 行与行之间留够。太密的话有说明文字的行会看着糊成一团。
        self.body.setSpacing(SPACE.MD)
        lay.addLayout(self.body)


class SettingRow(QWidget):
    """一行：左边标题和说明，右边控件。

    上下要留内边距。以前是 (0,0,0,0)，行与行只有 body 的 10px 间距，
    结果「界面缩放 / 改完立刻生效…」这类带说明的行，看着就挤在一起，
    像所有字糊成一坨。给了 6px 之后每一行自己有个喘气的地方。
    """

    def __init__(self, title: str, desc: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")

        h = QHBoxLayout(self)
        h.setContentsMargins(0, SPACE.SM, 0, SPACE.SM)
        h.setSpacing(SPACE.XL)

        left = QVBoxLayout()
        left.setSpacing(SPACE.XS)
        t = QLabel(title)
        t.setStyleSheet(
            f"color:{P.txt}; font-size:{SIZE.CAPTION}px;"
            f"background:transparent;"
        )
        left.addWidget(t)
        if desc:
            d = QLabel(desc)
            d.setWordWrap(True)
            d.setStyleSheet(
                f"color:{P.dim2}; font-size:{SIZE.MICRO}px;"
                f"background:transparent;"
            )
            left.addWidget(d)
        h.addLayout(left, 1)

        self.right = QHBoxLayout()
        self.right.setSpacing(SPACE.MD)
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
        self.lay.addWidget(self._build_pack())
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
        for name, key in (("浅色", "light"), ("深色", "dark"),
                          ("蓝色大肥鱼", "whale"),
                          ("蓝色大肥鱼·深", "whale_dark")):
            self.theme_combo.addItem(name, key)
        cur = self.state.store.get_setting("theme", "light")
        self.theme_combo.setCurrentIndex(
            max(0, self.theme_combo.findData(cur)))
        self.theme_combo.currentIndexChanged.connect(self._on_theme)
        self.theme_combo.setFixedWidth(150)

        row = SettingRow("主题", "「蓝色大肥鱼」是照着表情包配的色")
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
        self.btn_test_cf = btn_test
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
        """洛谷。核心只有一个粘贴框。

        以前这里是「内嵌浏览器登录 + 手动粘贴 + 验证 + 重登」四套东西叠
        在一起，光看界面就不知道该点哪个。实际情况是：你的浏览器本来就
        登着洛谷，把 cookie 复制过来就行。所以这里只留最直接的那条路。
        """
        card = SettingCard(
            "洛谷",
            "提交记录必须登录才能拿。在你平常用的浏览器里打开洛谷"
            "（确保是登录状态），把 cookie 复制过来就行——"
            "程序自己认，不用管复制的是哪一段。",
        )

        # 状态行
        self.luogu_status = QLabel("")
        self.luogu_status.setWordWrap(True)
        self.luogu_status.setStyleSheet(
            f"font-size:{SIZE.CAPTION}px; background:transparent;")
        card.body.addWidget(self.luogu_status)

        # 主操作：粘贴框
        paste_label = QLabel("把 cookie 粘到这里")
        paste_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px;"
            f"background:transparent;")
        card.body.addWidget(paste_label)

        paste_row = QWidget()
        paste_row.setStyleSheet("background: transparent;")
        ph = QHBoxLayout(paste_row)
        ph.setContentsMargins(0, 0, 0, 0)
        ph.setSpacing(SPACE.MD)

        self.cookie_input = QLineEdit()
        self.cookie_input.setPlaceholderText(
            "__client_id=xxxx; _uid=123456        （整段粘也行）")
        self.cookie_input.setMinimumHeight(CONTROL.LG)
        self.cookie_input.returnPressed.connect(self._apply_cookie)
        ph.addWidget(self.cookie_input, 1)

        self.btn_apply_cookie = QPushButton("保存并验证")
        self.btn_apply_cookie.setObjectName("primary")
        self.btn_apply_cookie.setMinimumHeight(CONTROL.LG)
        self.btn_apply_cookie.setStyleSheet(
            f"QPushButton {{ background:{P.accent_solid};"
            f" color:#ffffff; border:1px solid {P.accent_solid};"
            f" border-radius:{RADIUS.SM}px; padding:0 14px; }}"
            f"QPushButton:hover {{ background:{P.accent_solid_hover};"
            f" border-color:{P.accent_solid_hover}; }}")
        self.btn_apply_cookie.clicked.connect(self._apply_cookie)
        ph.addWidget(self.btn_apply_cookie)
        card.body.addWidget(paste_row)

        # 粘贴结果 / 提示
        self.cookie_hint = QLabel("")
        self.cookie_hint.setWordWrap(True)
        self.cookie_hint.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px;"
            f"background:transparent;")
        card.body.addWidget(self.cookie_hint)

        # 怎么拿 cookie —— 折叠起来，需要才看
        self.btn_howto_cookie = QPushButton("怎么拿到这段 cookie？")
        self.btn_howto_cookie.setFlat(True)
        self.btn_howto_cookie.setCursor(Qt.PointingHandCursor)
        self.btn_howto_cookie.setStyleSheet(
            f"QPushButton {{ border:none; background:transparent;"
            f"color:{P.accent}; font-size:{SIZE.MICRO}px;"
            f"text-align:left; padding:0; }}")
        self.btn_howto_cookie.clicked.connect(self._show_cookie_howto)
        card.body.addWidget(self.btn_howto_cookie)

        # 次要操作：验证 / 清除
        ops = QWidget()
        ops.setStyleSheet("background: transparent;")
        oh = QHBoxLayout(ops)
        oh.setContentsMargins(0, SPACE.SM, 0, 0)
        oh.setSpacing(SPACE.MD)

        self.btn_luogu_verify = QPushButton("验证一下")
        self.btn_luogu_verify.setToolTip("去洛谷试一次，确认还能用")
        self.btn_luogu_verify.clicked.connect(self._verify_luogu)
        oh.addWidget(self.btn_luogu_verify)

        self.btn_luogu_logout = QPushButton("清除")
        self.btn_luogu_logout.setToolTip("把存着的登录信息删掉")
        self.btn_luogu_logout.clicked.connect(self._logout_luogu)
        oh.addWidget(self.btn_luogu_logout)

        # 内嵌浏览器留着，但收进「其他方式」里
        self.btn_luogu_login = QPushButton("用内嵌浏览器登录")
        self.btn_luogu_login.setToolTip("没有浏览器可用时的后路")
        self.btn_luogu_login.clicked.connect(self._login_luogu)
        oh.addWidget(self.btn_luogu_login)

        oh.addStretch(1)
        card.body.addWidget(ops)

        # 隐藏的旧控件：其他地方还在引用它们的值，保留但不显示
        self.client_id = QLineEdit()
        self.client_id.setText(self.state.luogu_client_id)
        self.client_id.setVisible(False)
        card.body.addWidget(self.client_id)

        self.uid_cookie = QLineEdit()
        self.uid_cookie.setText(self.state.luogu_stored_uid)
        self.uid_cookie.setVisible(False)
        card.body.addWidget(self.uid_cookie)

        self.c3vk = QLineEdit()
        self.c3vk.setText(self.state.luogu_c3vk)
        self.c3vk.setVisible(False)
        card.body.addWidget(self.c3vk)

        self.luogu_uid = QLineEdit()
        self.luogu_uid.setText(self.state.luogu_uid)
        self.luogu_uid.setVisible(False)
        card.body.addWidget(self.luogu_uid)

        self._refresh_luogu_status()
        return card

    def _show_cookie_howto(self) -> None:
        QMessageBox.information(
            self, "怎么拿 cookie",
            "推荐这条，一步到位：\n\n"
            "1. Edge 打开 www.luogu.com.cn，确认右上角是你的用户名\n"
            "2. 按 F12\n"
            "3. 切到「网络 / Network」，按 F5 刷新一次\n"
            "4. 点第一条请求，右边找「请求标头」里的 Cookie 那一行\n"
            "5. 右键 → 复制值，整行复制\n"
            "6. 立刻切回Better CPP Learner粘上，点「保存并验证」\n\n"
            "粘什么都行，程序自己挑：\n"
            "    __client_id=xxx; _uid=2067237; C3VK=xxx\n"
            "    只粘 __client_id 也行\n\n"
            "⚠ 一定要**立刻**粘。洛谷的 __client_id 会轮换，"
            "你复制完在那儿放几分钟，或者在浏览器里又刷新了几次页面，"
            "那份就作废了。这是「明明登录着却验不过」最常见的原因。\n\n"
            "别用控制台 document.cookie —— __client_id 是 httponly，"
            "JS 读不到它。"
        )

    def _apply_cookie(self) -> None:
        """解析粘贴内容，存下来并验证。"""
        from app.core.cookies import describe, extract_luogu

        raw = self.cookie_input.text().strip()
        if not raw:
            self.cookie_hint.setText("还没粘东西")
            self.cookie_hint.setStyleSheet(
                f"color:{P.warn}; font-size:{SIZE.MICRO}px;")
            return

        cookies, msg = extract_luogu(raw)
        if not cookies:
            self.cookie_hint.setText(msg or "没认出 cookie")
            self.cookie_hint.setStyleSheet(
                f"color:{P.bad}; font-size:{SIZE.MICRO}px;")
            return

        # 认出来了，先存
        self.state.luogu_client_id = cookies.get("__client_id", "")
        self.state.luogu_c3vk = cookies.get("C3VK", "")
        self.state.luogu_stored_uid = cookies.get("_uid", "")
        self.state.clear_luogu_verified()

        self.client_id.setText(self.state.luogu_client_id)
        self.c3vk.setText(self.state.luogu_c3vk)
        self.uid_cookie.setText(self.state.luogu_stored_uid)

        # 游客票直接拦下，别白跑一趟验证
        if self.state.luogu_stored_uid == "0":
            self.cookie_hint.setText(
                "认出来了，但这是游客凭据（_uid=0），拿不到提交记录。"
                "先在浏览器里登录，再复制一次。")
            self.cookie_hint.setStyleSheet(
                f"color:{P.warn}; font-size:{SIZE.MICRO}px;")
            self._refresh_luogu_status()
            return

        # 真的去验一次
        self.cookie_hint.setText(
            f"认出了 {describe(cookies)}，正在验证…")
        self.cookie_hint.setStyleSheet(
            f"color:{P.accent}; font-size:{SIZE.MICRO}px;")
        self.btn_apply_cookie.setEnabled(False)

        # 验证要打一次洛谷。以前这里用 QApplication.processEvents()
        # 硬顶一下再同步等——processEvents 只是把队列里的东西跑一遍，
        # 请求本身照样占着 UI 线程，网络一慢界面就定住。
        # 现在整个扔后台，回来再改界面。
        run_async(
            self.state.verify_luogu,
            on_done=self._on_cookie_verified,
            on_error=self._on_cookie_verify_failed,
            parent=self,
        )

    def _on_cookie_verified(self, result) -> None:
        self.btn_apply_cookie.setEnabled(True)
        ok, vmsg = result
        self.luogu_uid.setText(self.state.luogu_uid)

        if ok:
            self.cookie_hint.setText(f"好了，能用（{vmsg}）。")
            self.cookie_hint.setStyleSheet(
                f"color:{P.ok}; font-size:{SIZE.MICRO}px;")
            self.cookie_input.clear()
        else:
            self.cookie_hint.setText(
                f"验证没过：{vmsg}。\n"
                f"如果浏览器里明明是登录状态，八成是复制完放太久了——"
                f"洛谷的 __client_id 会轮换。重新复制一次，**别停**，"
                f"直接粘过来。")
            self.cookie_hint.setStyleSheet(
                f"color:{P.bad}; font-size:{SIZE.MICRO}px;")
        self._refresh_luogu_status()

    def _on_cookie_verify_failed(self, msg: str) -> None:
        self.btn_apply_cookie.setEnabled(True)
        self.cookie_hint.setText(f"验证时出错了：{msg}")
        self.cookie_hint.setStyleSheet(
            f"color:{P.bad}; font-size:{SIZE.MICRO}px;")
        self._refresh_luogu_status()

    # -- 同步 ------------------------------------------------------------

    def _build_sync(self) -> SettingCard:
        card = SettingCard("同步", "控制数据多久拉一次、补题补到多深。")

        # 高频轮询：刷题时最需要的东西。刚 AC 完，界面上马上就能看到。
        self.fast_check = QCheckBox()
        self.fast_check.setChecked(
            self.state.store.get_setting("fast_poll", "1") == "1")
        self.fast_check.toggled.connect(self._on_fast_poll)

        fast_row = SettingRow(
            "自动盯着新提交",
            "每 5 秒看一眼有没有新提交，有就立刻更新。"
            "只拉最近几十条，空闲时自动放慢到 2 分钟一次",
        )
        fast_row.right.addWidget(self.fast_check)
        card.body.addWidget(fast_row)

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
        # 走 state 的信号。以前发的是设置页自己的 theme_changed，
        # 而主窗口连的是 state.theme_changed——两个信号从没接上，
        # 所以点了主题要重启才生效。
        self.state.theme_changed.emit(key)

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
        self.btn_test_cf.setEnabled(False)
        self.btn_test_cf.setText("验证中…")

        def work() -> str:
            # 网络请求放后台线程。以前这里是同步调的，
            # 赶上 CF 慢或者网络抽风，窗口就整个「未响应」。
            return CodeforcesSource(handle).check_handle() or ""

        def done(err: str) -> None:
            self.btn_test_cf.setEnabled(True)
            self.btn_test_cf.setText("验证")
            if err:
                QMessageBox.warning(self, "验证没通过", err)
            else:
                QMessageBox.information(
                    self, "验证通过", f"{handle} 这个用户在 CF 上存在。"
                )

        def fail(msg: str) -> None:
            self.btn_test_cf.setEnabled(True)
            self.btn_test_cf.setText("验证")
            QMessageBox.warning(self, "验证出错", msg)

        run_async(work, on_done=done, on_error=fail, parent=self)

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

        if has and st == "ok":
            uid = self.state.luogu_uid or "未知"
            self.luogu_status.setText(
                f'<span style="color:{P.ok}; font-weight:600;">'
                f'● 已连上洛谷</span>　UID {uid}'
            )
        elif has and self.state.luogu_is_guest:
            self.luogu_status.setText(
                f'<span style="color:{P.warn}; font-weight:600;">'
                f'⚠ 存的是游客凭据</span>　'
                f'洛谷给没登录的人也发一份，但它拿不到数据'
            )
        elif has and st == "unknown":
            self.luogu_status.setText(
                f'<span style="color:{P.accent}; font-weight:600;">'
                f'● 有凭据，还没验过</span>　点「验证一下」'
            )
        elif has:
            self.luogu_status.setText(
                f'<span style="color:{P.warn}; font-weight:600;">'
                f'⚠ 凭据失效了</span>　重新粘一次 cookie 就行'
            )
        else:
            self.luogu_status.setText(
                f'<span style="color:{P.dim2};">○ 还没连洛谷</span>　'
                f'不连也能看题单和比赛，但拿不到提交记录'
            )

        self.btn_luogu_verify.setEnabled(has)
        self.btn_luogu_logout.setEnabled(has)
        # 内嵌浏览器永远可以点（那是后路）
        self.btn_luogu_login.setVisible(not has)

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
            #
            # 验证要打一次洛谷。以前是 processEvents() + 同步等，
            # 内嵌浏览器刚登录完本来就忙，这一下常把界面顶死几秒。
            # 现在扔后台，回来再决定存不存。
            self.luogu_status.setText("正在验证登录态…")
            run_async(
                lambda: self.state.verify_luogu_with(cookies, uid),
                on_done=lambda r: self._finish_login(r, cookies, uid, dlg),
                on_error=lambda m: self._finish_login(
                    (False, f"验证时出错：{m}", None), cookies, uid, dlg),
                parent=self,
            )

        dlg.logged_in.connect(on_login)
        dlg.exec()

    def _finish_login(self, result, cookies: dict[str, str], uid: str,
                      dlg) -> None:
        """登录验证回来了：过了才写进设置。"""
        ok, msg, src = result

        if ok:
            self.state.commit_luogu(cookies, src)
            self.state.set_luogu_verified(True)
            self.client_id.setText(self.state.luogu_client_id)
            self.c3vk.setText(self.state.luogu_c3vk)
            if not self.state.luogu_uid:
                self.state.luogu_uid = getattr(src, "last_uid", "") or uid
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

    def _logout_luogu(self) -> None:
        self.state.luogu_client_id = ""
        self.state.luogu_c3vk = ""
        self.state.luogu_stored_uid = ""
        self.state.clear_luogu_verified()
        self.client_id.clear()
        self.c3vk.clear()
        self.uid_cookie.clear()
        self.cookie_hint.setText("")
        self._refresh_luogu_status()

    def _verify_luogu(self) -> None:
        """真的去洛谷试一次。走后台，别把界面顶住。"""
        self.cookie_hint.setText("正在验证…")
        self.cookie_hint.setStyleSheet(
            f"color:{P.accent}; font-size:{SIZE.MICRO}px;")
        self.btn_luogu_verify.setEnabled(False)
        self.btn_luogu_verify.setText("验证中…")

        def done(result) -> None:
            self.btn_luogu_verify.setText("验证一下")
            ok, msg = result
            self.luogu_uid.setText(self.state.luogu_uid)
            self._refresh_luogu_status()

            if ok:
                self.cookie_hint.setText(f"能用（{msg}）。")
                self.cookie_hint.setStyleSheet(
                    f"color:{P.ok}; font-size:{SIZE.MICRO}px;")
            else:
                self.cookie_hint.setText(
                    f"没过：{msg}。重新粘一次 cookie 试试。")
                self.cookie_hint.setStyleSheet(
                    f"color:{P.bad}; font-size:{SIZE.MICRO}px;")

        def fail(msg: str) -> None:
            self.btn_luogu_verify.setText("验证一下")
            self._refresh_luogu_status()
            self.cookie_hint.setText(f"验证时出错了：{msg}")
            self.cookie_hint.setStyleSheet(
                f"color:{P.bad}; font-size:{SIZE.MICRO}px;")

        run_async(self.state.verify_luogu, on_done=done,
                  on_error=fail, parent=self)

    # -- 同步回调 --------------------------------------------------------

    def _on_auto_sync(self, index: int) -> None:
        val = self.auto_combo.itemData(index) or "30"
        self.state.store.set_setting("auto_sync_minutes", val)
        self.state.auto_sync_changed.emit()

    def _on_fast_poll(self, on: bool) -> None:
        """开关「自动盯着新提交」。"""
        self.state.store.set_setting("fast_poll", "1" if on else "0")
        poller = getattr(self.state, "poller", None)
        if poller is None:
            return
        poller.set_enabled(on)
        if on:
            self.state.notify_toast(
                f"开始盯着新提交，每 {poller.interval()} 秒一次", "ok")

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
        self.btn_check.setText("检查中…")
        self.update_status.setText("正在检查…")
        self.update_status.setStyleSheet(
            f"color:{P.dim}; font-size:11.5px; background:transparent;"
        )

        self._updater = Updater(cfg.VERSION)
        self._update_worker = UpdateCheckWorker(self._updater)
        self._update_worker.result.connect(self._on_update_checked)
        # 线程对象必须有人一直拿着。以前只存 self._update_worker，
        # 下次再点「检查更新」就把它覆盖掉；正在跑的那个被 Python
        # 回收后信号断在半路，按钮就永远停在「检查中…」——看着像卡死。
        self._update_worker.finished.connect(self._update_check_cleanup)
        self._update_worker.start()

    def _update_check_cleanup(self) -> None:
        worker = getattr(self, "_update_worker", None)
        if worker is not None:
            worker.deleteLater()
        # 兜底：万一 result 没到（线程里异常退出），按钮不能一直废着
        if not self.btn_check.isEnabled():
            self.btn_check.setEnabled(True)
            self.btn_check.setText("检查更新")
            if self.update_status.text() == "正在检查…":
                self.update_status.setText("检查没有结果，再点一次试试")

    def _on_update_checked(self, info) -> None:
        self.btn_check.setEnabled(True)
        self.btn_check.setText("检查更新")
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
        info = getattr(self, "_release_info", None)
        if not info:
            return

        from PySide6.QtWidgets import QApplication, QProgressDialog

        from app.ui.pages.sync_worker import UpdateDownloadWorker
        from app.update.updater import Updater

        updater = Updater(cfg.VERSION)
        dlg = QProgressDialog("正在下载更新…", "取消", 0, 100, self)
        dlg.setWindowTitle("更新")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setValue(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        # 下载结束要立刻 decide 下一步，不能让对话框自己 close()：
        # QProgressDialog 取消时会发 canceled，我们在 close 之后
        # 再判断「是不是用户点的取消」就分不清了。

        worker = UpdateDownloadWorker(updater, info)
        self._dl_worker = worker

        def on_progress(done: int, total: int) -> None:
            if total > 0:
                dlg.setValue(int(done / total * 100))
                dlg.setLabelText(
                    f"正在下载更新… {done / 1048576:.1f} / {total / 1048576:.1f} MB"
                )
            else:
                dlg.setLabelText(f"正在下载更新… {done / 1048576:.1f} MB")

        def on_cancel() -> None:
            dlg.setLabelText("正在取消…")
            dlg.setEnabled(False)
            worker.stop()

        def close_dlg() -> None:
            dlg.blockSignals(True)
            dlg.close()
            dlg.blockSignals(False)

        def on_done(path) -> None:
            close_dlg()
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

        def on_failed(msg: str) -> None:
            close_dlg()
            QMessageBox.warning(self, "下载失败", msg)

        def on_cancelled() -> None:
            close_dlg()

        dlg.canceled.connect(on_cancel)
        worker.progress.connect(on_progress)
        worker.done.connect(on_done)
        worker.failed.connect(on_failed)
        worker.cancelled.connect(on_cancelled)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    # -- 杀软 ------------------------------------------------------------

    def _build_antivirus(self) -> SettingCard:
        card = SettingCard(
            "安全软件",
            "内置浏览器会拉起一个 QtWebEngineProcess.exe 子进程，它没有代码签名，"
            "火绒这类国产杀软会拦它、弹窗要「通行密钥」。加进信任区就不拦了。",
        )

        row = SettingRow("检查与加白", "能自动加的会直接加，加不了的给你步骤")
        btn = QPushButton("检测并处理")
        self.btn_av = btn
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
        from app.core.antivirus import build_report

        self.av_result.setText("正在检测…")
        self.av_result.setVisible(True)
        self.av_result.setStyleSheet(
            f"color:{P.dim}; font-size:11px; line-height:170%;"
        )
        self.btn_av.setEnabled(False)
        self.btn_av.setText("检测中…")

        def done(report: str) -> None:
            self.btn_av.setEnabled(True)
            self.btn_av.setText("检测并处理")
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

        def fail(msg: str) -> None:
            self.btn_av.setEnabled(True)
            self.btn_av.setText("检测并处理")
            self.av_result.setText(f"检测失败：{msg}")

        # build_report 会跑 tasklist、逐个扫杀软安装目录，
        # 慢的时候能到几秒。放后台，别让界面跟着等。
        run_async(build_report, on_done=done, on_error=fail, parent=self)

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


    # -- 题包 ------------------------------------------------------------

    def _build_pack(self) -> SettingCard:
        card = SettingCard(
            "题目包",
            "把进度打包带走，或者接别人的包。纯 JSON，人能看能改，也能进 Git。",
        )

        self.pack_status = QLabel("")
        self.pack_status.setWordWrap(True)
        self.pack_status.setStyleSheet(
            f"font-size:{SIZE.CAPTION}px; background:transparent;")
        self._refresh_pack()
        card.body.addWidget(self.pack_status)

        ops = QWidget()
        ops.setStyleSheet("background: transparent;")
        oh = QHBoxLayout(ops)
        oh.setContentsMargins(0, SPACE.MD, 0, 0)
        oh.setSpacing(SPACE.MD)

        btn_export = QPushButton("导出全部进度")
        btn_export.setToolTip(
            "把题目、进度、复习排期打成一个 .cplpack.json")
        btn_export.clicked.connect(self._export_pack)
        oh.addWidget(btn_export)

        btn_import = QPushButton("导入题包")
        btn_import.setObjectName("primary")
        btn_import.setToolTip(
            "接别人的包，或者恢复自己导出的。不会覆盖你已有的进度")
        btn_import.setStyleSheet(
            f"QPushButton {{ background:{P.accent_solid};"
            f" color:#ffffff; border:1px solid {P.accent_solid};"
            f" border-radius:{RADIUS.SM}px; padding:0 14px;"
            f" min-height:{CONTROL.MD}px; }}"
            f"QPushButton:hover {{ background:{P.accent_solid_hover};"
            f" border-color:{P.accent_solid_hover}; }}")
        btn_import.clicked.connect(self._import_pack)
        oh.addWidget(btn_import)

        btn_manual = QPushButton("记一题")
        btn_manual.setToolTip("同步拿不到的题从这里记")
        btn_manual.clicked.connect(self._open_manual_log)
        oh.addWidget(btn_manual)

        oh.addStretch(1)
        card.body.addWidget(ops)

        return card

    def _refresh_pack(self) -> None:
        store = self.state.store
        n_manual = len(store.list_manual_logs(limit=100000))
        if n_manual:
            self.pack_status.setText(
                f'<span style="color:{P.ok}; font-weight:600;">'
                f'● 有 {n_manual} 条手动记录</span><br>'
                f'<span style="color:{P.dim2}; font-size:10.5px;">'
                f'这些是同步拿不到的题，导出时会一起带走</span>'
            )
        else:
            self.pack_status.setText(
                f'<span style="color:{P.dim2};">○ 还没有手动记录</span><br>'
                f'<span style="color:{P.dim2}; font-size:10.5px;">'
                f'在别处做的题可以点下面的「记一题」补进来</span>'
            )

    def _export_pack(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        from app.core.pack import build_pack, write_pack

        default = str(cfg.data_dir() / f"cpl-progress-{cfg.VERSION}")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出题目包", default, "Better CPP Learner题包 (*.cplpack.json)")
        if not path:
            return
        try:
            pack = build_pack(self.state.store, name="我的进度",
                              author=self.state.cf_handle or "")
            out = write_pack(pack, Path(path))
            QMessageBox.information(
                self, "导出好了",
                f"存到：\n{out}\n\n"
                f"题目 {len(pack['problems'])} 道、"
                f"进度 {len(pack.get('progress', []))} 条、"
                f"复习 {len(pack.get('reviews', []))} 条。\n\n"
                f"这是纯文本 JSON，可以直接发给别人，也能进 Git。"
            )
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", str(e))

    def _import_pack(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        from app.core.pack import PackError, import_pack, read_pack

        path, _ = QFileDialog.getOpenFileName(
            self, "选择题包", str(cfg.data_dir()),
            "Better CPP Learner题包 (*.cplpack.json *.json)")
        if not path:
            return
        try:
            pack = read_pack(Path(path))
        except PackError as e:
            QMessageBox.warning(self, "这个包读不了", str(e))
            return

        ans = QMessageBox.question(
            self, "导入题包",
            f"包名：{pack.get('name') or '未命名'}\n"
            f"题目 {len(pack.get('problems') or [])} 道\n\n"
            f"导入只补缺的，不会覆盖你已有的进度。继续？"
        )
        if ans != QMessageBox.Yes:
            return

        try:
            summary = import_pack(self.state.store, pack)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "导入出错", str(e))
            return

        self.state.data_changed.emit()
        self._refresh_pack()
        body = summary.text()
        if summary.errors:
            body += "\n\n有这几条没导进来：\n" + "\n".join(summary.errors[:5])
        QMessageBox.information(self, "导入完成", body)

    def _open_manual_log(self) -> None:
        from app.ui.pages.manual_log import ManualLogDialog

        dlg = ManualLogDialog(self.state, self)
        if dlg.exec():
            self._refresh_pack()

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        self.cf_handle.setText(self.state.cf_handle)
        self.luogu_uid.setText(self.state.luogu_uid)
        self.client_id.setText(self.state.luogu_client_id)
        self.uid_cookie.setText(self.state.luogu_stored_uid)
        self.c3vk.setText(self.state.luogu_c3vk)
        self._refresh_cf_status()
        self._refresh_luogu_status()
        self._refresh_pack()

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
            self.lay.addWidget(self._build_pack())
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
