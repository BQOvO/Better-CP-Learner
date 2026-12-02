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
"""主窗口：顶部栏 + 页签 + 页面容器。"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.state import AppState
from app.ui.theme import P, STYLESHEET
from app.ui.widgets.common import Card, HLine


def make_logo_pixmap(size: int = 32) -> QPixmap:
    """画一个渐变方块 + 「练」字当图标。"""
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QBrush, QFont, QLinearGradient

    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor(P.accent))
    grad.setColorAt(1, QColor(P.accent2))
    painter.setBrush(QBrush(grad))
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(QRectF(0, 0, size, size), size * 0.24, size * 0.24)

    painter.setPen(QColor("#ffffff"))
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(int(size * 0.56))
    f.setBold(True)
    painter.setFont(f)
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "练")
    painter.end()
    return pm


class TabButton(QPushButton):
    """页签按钮。

    注意：千万别重写 nextCheckState()。QButtonGroup 的互斥是靠 Qt 在点击时
    调 nextCheckState() 来「先取消同组其他按钮、再选中自己」的，
    一旦把它改成空实现，互斥就失效，点过的页签会全部保持选中状态。
    页签本来也不能取消选中，所以这里只需要保证「点已选中的那个不取消」——
    用 setAutoExclusive 交给 QButtonGroup 处理就行。
    """

    def __init__(self, text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self._refresh_style()
        self.toggled.connect(lambda _: self._refresh_style())

    def _refresh_style(self) -> None:
        checked = self.isChecked()
        color = P.accent if checked else P.dim
        border = f"2px solid {P.accent}" if checked else "2px solid transparent"
        weight = "600" if checked else "400"
        self.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: none;
                border-bottom: {border};
                color: {color};
                padding: 8px 19px;
                font-size: 13px;
                font-weight: {weight};
            }}
            QPushButton:hover {{ color: {P.txt}; }}
        """)


class MainWindow(QMainWindow):
    """主窗口。"""

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self.setWindowTitle(f"{cfg.APP_NAME} · {cfg.APP_NAME_EN}")
        self.setWindowIcon(QIcon(make_logo_pixmap(64)))
        self.resize(1320, 880)
        self.setMinimumSize(1080, 720)

        self.setStyleSheet(STYLESHEET)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 18, 22, 20)
        outer.setSpacing(0)

        outer.addLayout(self._build_topbar())
        outer.addSpacing(14)
        outer.addWidget(self._build_tabs())
        outer.addSpacing(14)

        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)

        self._pages: dict[str, QWidget] = {}
        self._build_pages()

        self._init_tray()
        self._init_reminder()

        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(30 * 60 * 1000)
        self._sync_timer.timeout.connect(self._auto_sync)
        self._sync_timer.start()

    # -- 顶部 ------------------------------------------------------------

    def _build_topbar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(12)

        logo = QLabel()
        logo.setPixmap(make_logo_pixmap(32))
        logo.setFixedSize(32, 32)
        bar.addWidget(logo)

        textbox = QVBoxLayout()
        textbox.setSpacing(1)
        t = QLabel(cfg.APP_NAME)
        t.setStyleSheet(f"color:{P.txt}; font-size:16px; font-weight:600;")
        s = QLabel("洛谷 · Codeforces")
        s.setStyleSheet(f"color:{P.dim}; font-size:11px;")
        textbox.addWidget(t)
        textbox.addWidget(s)
        bar.addLayout(textbox)

        bar.addStretch(1)

        self.sync_label = QLabel("还没同步过")
        self.sync_label.setStyleSheet(f"color:{P.dim2}; font-size:11px;")
        bar.addWidget(self.sync_label)
        bar.addSpacing(4)

        self.btn_settings = QPushButton("设置")
        self.btn_settings.clicked.connect(lambda: self.switch_to("设置"))
        bar.addWidget(self.btn_settings)

        self.btn_sync = QPushButton("同步数据")
        self.btn_sync.setObjectName("primary")
        self.btn_sync.clicked.connect(self.start_sync)
        bar.addWidget(self.btn_sync)

        return bar

    def _build_tabs(self) -> QWidget:
        wrap = QWidget()
        lay = QHBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        self._tab_group = QButtonGroup(self)
        self._tab_group.setExclusive(True)
        self._tab_names = ["概览", "题单", "比赛", "弱点", "记录", "设置"]
        self._tabs: dict[str, TabButton] = {}

        for i, name in enumerate(self._tab_names):
            btn = TabButton(name)
            btn.clicked.connect(lambda _=False, n=name: self.switch_to(n))
            self._tab_group.addButton(btn, i)
            lay.addWidget(btn)
            self._tabs[name] = btn

        lay.addStretch(1)

        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{P.line}; border:none;")

        holder = QWidget()
        v = QVBoxLayout(holder)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(wrap)
        v.addWidget(line)
        return holder

    # -- 页面 ------------------------------------------------------------

    def _build_pages(self) -> None:
        from app.ui.pages.overview import OverviewPage
        from app.ui.pages.contests import ContestsPage
        from app.ui.pages.records import RecordsPage
        from app.ui.pages.settings import SettingsPage
        from app.ui.pages.trainings import TrainingsPage
        from app.ui.pages.weakness import WeaknessPage

        builders = {
            "概览": OverviewPage,
            "题单": TrainingsPage,
            "比赛": ContestsPage,
            "弱点": WeaknessPage,
            "记录": RecordsPage,
            "设置": SettingsPage,
        }
        for name in self._tab_names:
            page = builders[name](self.state)
            self._pages[name] = page
            self.stack.addWidget(page)

        self.switch_to("概览")
        self.refresh_header()

    # -- 托盘与提醒 ------------------------------------------------------

    def _init_tray(self) -> None:
        """托盘图标。窗口最小化之后，提醒得靠它弹出来。"""
        from PySide6.QtWidgets import QSystemTrayIcon, QMenu

        self.tray = QSystemTrayIcon(QIcon(make_logo_pixmap(64)), self)
        self.tray.setToolTip(f"{cfg.APP_NAME} · {cfg.APP_NAME_EN}")

        menu = QMenu()
        act_show = menu.addAction("打开练题台")
        act_show.triggered.connect(self._show_from_tray)
        menu.addSeparator()
        act_quit = menu.addAction("退出")
        act_quit.triggered.connect(self._quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self._show_from_tray()
            if reason == QSystemTrayIcon.DoubleClick else None
        )
        self.tray.show()

    def _show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_app(self) -> None:
        from PySide6.QtWidgets import QApplication

        if getattr(self, "tray", None):
            self.tray.hide()
        QApplication.quit()

    def _init_reminder(self) -> None:
        """比赛提醒。"""
        from app.ui.reminder import ContestReminder, reminder_text

        self.reminder = ContestReminder(self.state.store, self)
        self.reminder.due.connect(self._on_contest_due)
        self.reminder.start()

    def _on_contest_due(self, contest, remaining: int, started: bool) -> None:
        from PySide6.QtWidgets import QSystemTrayIcon

        title, body = reminder_text(contest, remaining, started)

        if getattr(self, "tray", None) and self.tray.isVisible():
            self.tray.showMessage(
                title, body,
                QSystemTrayIcon.Information, 12000,
            )
        else:
            # 没有托盘就退化成窗口内提示
            QMessageBox.information(self, title, body)

        # 让比赛页的倒计时立刻反映最新状态
        page = self._pages.get("比赛")
        if page and hasattr(page, "refresh"):
            page.refresh()

    def closeEvent(self, event) -> None:  # noqa: N802
        """关窗口时缩到托盘，别直接退出——不然提醒就没了。"""
        if getattr(self, "tray", None) and self.tray.isVisible():
            event.ignore()
            self.hide()
            self.tray.showMessage(
                cfg.APP_NAME,
                "还在后台跑着，有比赛会提醒你。要彻底退出，右键托盘图标选「退出」。",
                self.tray.Information, 5000,
            )
            return
        super().closeEvent(event)

    def switch_to(self, name: str) -> None:
        page = self._pages.get(name)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        if name in self._tabs:
            self._tabs[name].setChecked(True)
        # 切页时刷新，保证看到的是最新数据
        if hasattr(page, "refresh"):
            page.refresh()

    def refresh_header(self) -> None:
        t = self.state.last_sync_time
        self.sync_label.setText(f"上次同步 {t}" if t else "还没同步过")

    # -- 同步 ------------------------------------------------------------

    def start_sync(self) -> None:
        from app.ui.pages.sync_worker import SyncWorker

        if getattr(self, "_syncing", False):
            return
        if not self.state.cf_handle and not self.state.has_luogu_auth:
            QMessageBox.information(
                self, "还没有账号",
                "先去「设置」里填 CF 用户名，或者登录洛谷，再同步。",
            )
            self.switch_to("设置")
            return

        self._syncing = True
        self.btn_sync.setEnabled(False)
        self.btn_sync.setText("同步中…")

        self._worker = SyncWorker(self.state)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_sync_done)
        self._worker.start()

    def _on_progress(self, text: str, pct: int) -> None:
        self.btn_sync.setText(f"{text}")

    def _on_sync_done(self, ok: bool, msg: str) -> None:
        self._syncing = False
        self.btn_sync.setEnabled(True)
        self.btn_sync.setText("同步数据")

        if ok:
            from datetime import datetime

            self.state.last_sync_time = datetime.now().strftime("%m-%d %H:%M")
            self.refresh_header()
            self.state.data_changed.emit()
            page = self.stack.currentWidget()
            if hasattr(page, "refresh"):
                page.refresh()
        else:
            QMessageBox.warning(self, "同步没成功", msg)

    def _auto_sync(self) -> None:
        """半小时自动同步一次，只在有账号时跑。"""
        if getattr(self, "_syncing", False):
            return
        if not (self.state.cf_handle or self.state.has_luogu_auth):
            return
        self.start_sync()
