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
"""设置页：账号、登录、更新、数据管理。"""

from __future__ import annotations

import webbrowser
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.common import HLine, Panel, SectionTitle, make_label


class SettingsPage(QWidget):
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
        self.lay.setSpacing(11)

        self.lay.addWidget(self._build_account())
        self.lay.addWidget(self._build_luogu())
        self.lay.addWidget(self._build_update())
        self.lay.addWidget(self._build_data())
        self.lay.addStretch(1)

    # -- 账号 ------------------------------------------------------------

    def _build_account(self) -> Panel:
        p = Panel()
        p.body.addWidget(SectionTitle("Codeforces"))

        row = QHBoxLayout()
        row.setSpacing(9)
        self.cf_handle = QLineEdit()
        self.cf_handle.setPlaceholderText("你的 CF 用户名，比如 tourist")
        self.cf_handle.setText(self.state.cf_handle)
        row.addWidget(self.cf_handle, 1)

        btn = QPushButton("保存")
        btn.clicked.connect(self._save_cf)
        row.addWidget(btn)

        btn_test = QPushButton("验证")
        btn_test.clicked.connect(self._test_cf)
        row.addWidget(btn_test)
        p.body.addLayout(row)

        p.body.addWidget(make_label(
            "Codeforces 的数据是公开的，不用登录，填用户名就行。",
            P.dim2, 10.5,
        ))
        return p

    def _build_luogu(self) -> Panel:
        p = Panel()
        p.body.addWidget(SectionTitle("洛谷"))

        self.luogu_status = QLabel("")
        self.luogu_status.setWordWrap(True)
        p.body.addWidget(self.luogu_status)

        row = QHBoxLayout()
        row.setSpacing(9)

        self.luogu_uid = QLineEdit()
        self.luogu_uid.setPlaceholderText("洛谷 UID（数字，登录后自动填）")
        self.luogu_uid.setText(self.state.luogu_uid)
        self.luogu_uid.setFixedWidth(220)
        row.addWidget(self.luogu_uid)

        btn_login = QPushButton("登录洛谷")
        btn_login.setObjectName("primary")
        btn_login.clicked.connect(self._login_luogu)
        row.addWidget(btn_login)

        btn_logout = QPushButton("退出登录")
        btn_logout.clicked.connect(self._logout_luogu)
        row.addWidget(btn_logout)

        row.addStretch(1)
        p.body.addLayout(row)

        p.body.addWidget(make_label(
            "洛谷没有公开接口，提交记录必须带登录凭证。点「登录洛谷」会在软件里"
            "开一个浏览器窗口，你正常登录，凭据留在软件自己的目录里，"
            "不会动你系统浏览器的数据。",
            P.dim2, 10.5,
        ))

        # 手动粘贴兜底
        p.body.addWidget(HLine())
        p.body.addWidget(make_label("手动粘贴（内嵌浏览器用不了时的后路）", P.dim, 11))

        row2 = QHBoxLayout()
        row2.setSpacing(9)
        self.client_id = QLineEdit()
        self.client_id.setPlaceholderText("__client_id")
        self.client_id.setText(self.state.luogu_client_id)
        row2.addWidget(self.client_id, 1)

        self.c3vk = QLineEdit()
        self.c3vk.setPlaceholderText("C3VK")
        self.c3vk.setText(self.state.luogu_c3vk)
        row2.addWidget(self.c3vk, 1)

        btn_save = QPushButton("保存")
        btn_save.clicked.connect(self._save_luogu_manual)
        row2.addWidget(btn_save)
        p.body.addLayout(row2)

        self._refresh_luogu_status()
        return p

    def _build_update(self) -> Panel:
        p = Panel()
        p.body.addWidget(SectionTitle("更新", f"当前 {cfg.VERSION}"))

        row = QHBoxLayout()
        row.setSpacing(9)

        self.update_status = QLabel("还没检查过")
        self.update_status.setStyleSheet(f"color:{P.dim2}; font-size:11.5px;")
        row.addWidget(self.update_status, 1)

        self.btn_check = QPushButton("检查更新")
        self.btn_check.clicked.connect(self._check_update)
        row.addWidget(self.btn_check)

        self.btn_install = QPushButton("下载并安装")
        self.btn_install.setObjectName("primary")
        self.btn_install.setEnabled(False)
        self.btn_install.clicked.connect(self._install_update)
        row.addWidget(self.btn_install)

        p.body.addLayout(row)

        self.update_notes = QLabel("")
        self.update_notes.setWordWrap(True)
        self.update_notes.setStyleSheet(f"color:{P.dim}; font-size:11px;")
        p.body.addWidget(self.update_notes)

        p.body.addWidget(make_label(
            f"从 GitHub 的 {cfg.GITHUB_OWNER}/{cfg.GITHUB_REPO} 取最新版本。",
            P.dim2, 10,
        ))
        return p

    def _build_data(self) -> Panel:
        p = Panel()
        p.body.addWidget(SectionTitle("数据"))

        p.body.addWidget(make_label(
            f"数据库：{cfg.db_path()}", P.dim2, 10,
        ))

        row = QHBoxLayout()
        row.setSpacing(9)
        btn_open = QPushButton("打开数据文件夹")
        btn_open.clicked.connect(
            lambda: self.state.open_url(str(cfg.data_dir()))
        )
        row.addWidget(btn_open)

        btn_about = QPushButton("关于")
        btn_about.clicked.connect(self._about)
        row.addWidget(btn_about)

        row.addStretch(1)
        p.body.addLayout(row)
        return p

    # -- 操作 ------------------------------------------------------------

    def refresh(self) -> None:
        self.cf_handle.setText(self.state.cf_handle)
        self.luogu_uid.setText(self.state.luogu_uid)
        self.client_id.setText(self.state.luogu_client_id)
        self.c3vk.setText(self.state.luogu_c3vk)
        self._refresh_luogu_status()

    def _refresh_luogu_status(self) -> None:
        if self.state.has_luogu_auth:
            uid = self.state.luogu_uid or "（uid 未填）"
            self.luogu_status.setText(
                f'<span style="color:{P.ok}">● 已登录</span>　UID {uid}'
            )
        else:
            self.luogu_status.setText(
                f'<span style="color:{P.dim2}">○ 未登录</span>　'
                f'登录后才能同步洛谷的提交记录'
            )

    def _save_cf(self) -> None:
        self.state.cf_handle = self.cf_handle.text()
        QMessageBox.information(self, "存好了",
                                f"CF 用户名存成 {self.state.cf_handle or '（空）'}")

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
            QMessageBox.information(self, "验证通过", f"{handle} 这个用户在 CF 上存在。")

    def _login_luogu(self) -> None:
        from app.ui.pages.login_dialog import LuoguLoginDialog
        from app.sources.luogu import LuoguSource

        dlg = LuoguLoginDialog(self)

        def on_login(cookies: dict[str, str]) -> None:
            cid = cookies.get("__client_id", "")
            c3 = cookies.get("C3VK", "")
            if cid:
                self.state.luogu_client_id = cid
                self.state.luogu_c3vk = c3
                self.client_id.setText(cid)
                self.c3vk.setText(c3)

                # 顺手把 uid 取出来
                try:
                    src = LuoguSource("", {"__client_id": cid, "C3VK": c3})
                    uid = src.whoami()
                    if uid:
                        self.state.luogu_uid = uid
                        self.luogu_uid.setText(uid)
                except Exception:  # noqa: BLE001
                    pass

                self._refresh_luogu_status()
                QMessageBox.information(self, "登录好了",
                                        "洛谷登录态已经拿到了，可以点「同步数据」。")
                dlg.accept()

        dlg.logged_in.connect(on_login)
        dlg.exec()

    def _logout_luogu(self) -> None:
        self.state.luogu_client_id = ""
        self.state.luogu_c3vk = ""
        self.client_id.clear()
        self.c3vk.clear()
        self._refresh_luogu_status()

    def _save_luogu_manual(self) -> None:
        self.state.luogu_client_id = self.client_id.text().strip()
        self.state.luogu_c3vk = self.c3vk.text().strip()
        self.state.luogu_uid = self.luogu_uid.text().strip()
        self._refresh_luogu_status()
        QMessageBox.information(self, "存好了", "洛谷凭据已保存。")

    # -- 更新 ------------------------------------------------------------

    def _check_update(self) -> None:
        from app.update.updater import Updater
        from app.ui.pages.sync_worker import UpdateCheckWorker

        self.btn_check.setEnabled(False)
        self.update_status.setText("正在检查…")
        self.update_status.setStyleSheet(f"color:{P.dim}; font-size:11.5px;")

        self._updater = Updater(cfg.VERSION)
        self._update_worker = UpdateCheckWorker(self._updater)
        self._update_worker.result.connect(self._on_update_checked)
        self._update_worker.start()

    def _on_update_checked(self, info) -> None:
        self.btn_check.setEnabled(True)
        if info is None:
            self.update_status.setText("检查失败：连不上 GitHub，或者仓库还没有发布版本")
            self.update_status.setStyleSheet(f"color:{P.warn}; font-size:11.5px;")
            return

        from app.update.updater import is_newer

        if is_newer(info.version, cfg.VERSION):
            self._release_info = info
            self.update_status.setText(
                f'发现新版本 {info.version}（当前 {cfg.VERSION}）'
            )
            self.update_status.setStyleSheet(f"color:{P.ok}; font-size:11.5px;")
            self.btn_install.setEnabled(bool(info.asset_url))
            body = (info.body or "").strip()
            if len(body) > 400:
                body = body[:400] + "…"
            self.update_notes.setText(body)
        else:
            self.update_status.setText(f"已经是最新版（{cfg.VERSION}）")
            self.update_status.setStyleSheet(f"color:{P.dim2}; font-size:11.5px;")
            self.btn_install.setEnabled(False)

    def _install_update(self) -> None:
        info = self._release_info
        if not info:
            return

        from app.update.updater import Updater
        from PySide6.QtWidgets import QProgressDialog
        from PySide6.QtCore import Qt as _Qt

        updater = Updater(cfg.VERSION)
        dlg = QProgressDialog("正在下载更新…", "取消", 0, 100, self)
        dlg.setWindowTitle("更新")
        dlg.setWindowModality(_Qt.WindowModal)
        dlg.setMinimumDuration(0)

        def on_progress(done: int, total: int, _text: str) -> None:
            if total > 0:
                dlg.setValue(int(done / total * 100))
            else:
                dlg.setValue(0)
            dlg.setLabelText(
                f"正在下载更新… {done / 1048576:.1f} / {total / 1048576:.1f} MB"
                if total else f"正在下载更新… {done / 1048576:.1f} MB"
            )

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
            "更新已经准备好。点「是」关掉程序，它会自动替换并重新打开。",
        )
        if r == QMessageBox.Yes:
            from PySide6.QtWidgets import QApplication

            QApplication.quit()

    def _about(self) -> None:
        QMessageBox.about(
            self, "关于",
            f"<b>{cfg.APP_NAME}</b> {cfg.VERSION}<br><br>"
            f"记录算法刷题过程的工作台。<br>"
            f"支持洛谷与 Codeforces。<br><br>"
            f'<a href="https://github.com/{cfg.GITHUB_OWNER}/{cfg.GITHUB_REPO}">'
            f"GitHub 仓库</a>",
        )
