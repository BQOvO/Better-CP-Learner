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
"""主窗口。

无边框窗口，自己画标题栏和左上角 logo，导航放在左边一列。
这是大多数现代桌面工具的样子：没有系统标题条，自己控制整块区域。

无边框带来的代价：拖动、缩放、最大化都得自己实现，所以下面有一整套
WindowMover 处理这些。按住标题栏拖、拖边角缩放、双击最大化。
"""

from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QCursor, QFont, QIcon, QLinearGradient, QPainter,
    QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from app import config as cfg
from app.ui.state import AppState
from app.ui.theme import P, STYLESHEET

# 拖边框缩放时，离边多近算「抓住边了」
RESIZE_MARGIN = 6


def make_logo_pixmap(size: int = 32, rounded: bool = True) -> QPixmap:
    """渐变方块 + 「练」字。"""
    pm = QPixmap(int(size * 2), int(size * 2))
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)

    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor(P.accent))
    grad.setColorAt(1, QColor(P.accent2))
    painter.setBrush(QBrush(grad))
    painter.setPen(Qt.NoPen)
    if rounded:
        painter.drawRoundedRect(
            QRect(0, 0, size, size), size * 0.26, size * 0.26
        )
    else:
        painter.drawRect(QRect(0, 0, size, size))

    painter.setPen(QColor("#ffffff"))
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(int(size * 0.54))
    f.setBold(True)
    painter.setFont(f)
    painter.drawText(QRect(0, 0, size, size), Qt.AlignCenter, "练")
    painter.end()
    return pm


class NavButton(QPushButton):
    """左侧导航项。

    左边一条 3px 高亮，选中时底色变浅、文字变蓝。比顶部页签更像工具软件。
    """

    def __init__(self, text: str, icon_char: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._text = text
        self._icon = icon_char
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(38)
        self.setStyleSheet("border: none; background: transparent;")
        self.toggled.connect(lambda _: self.update())

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect()
        on = self.isChecked()
        hover = self.underMouse()

        if on:
            painter.setBrush(QBrush(QColor(P.accent_bg)))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(rect.adjusted(0, 1, 0, -1), 7, 7)
            # 左侧竖条
            painter.setBrush(QBrush(QColor(P.accent)))
            painter.drawRoundedRect(rect.left(), rect.top() + 9, 3, rect.height() - 18, 1.5, 1.5)
        elif hover:
            painter.setBrush(QBrush(QColor(P.panel2)))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(rect.adjusted(0, 1, 0, -1), 7, 7)

        painter.setPen(QColor(P.accent if on else P.txt if hover else P.dim))
        f = QFont(painter.font())
        f.setPointSize(10)
        f.setBold(on)
        painter.setFont(f)
        painter.drawText(rect.adjusted(20, 0, -10, 0), Qt.AlignLeft | Qt.AlignVCenter,
                         self._text)
        painter.end()


class TitleBar(QWidget):
    """自绘标题栏。按住能拖窗口，双击最大化。"""

    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self.win = window
        self.setFixedHeight(46)
        self.setObjectName("titleBar")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 8, 0)
        lay.setSpacing(10)

        logo = QLabel()
        logo.setPixmap(make_logo_pixmap(26))
        logo.setFixedSize(26, 26)
        lay.addWidget(logo)

        name = QLabel(cfg.APP_NAME)
        name.setStyleSheet(
            f"color:{P.txt}; font-size:13px; font-weight:600; letter-spacing:.3px;"
        )
        self.name_label = name
        lay.addWidget(name)

        self.sub = QLabel("")
        self.sub.setStyleSheet(f"color:{P.dim2}; font-size:11px;")
        lay.addWidget(self.sub)

        lay.addStretch(1)

        # 窗口按钮自己画，跟整体风格统一
        self.btn_min = self._win_button("–")
        self.btn_min.clicked.connect(window.showMinimized)
        lay.addWidget(self.btn_min)

        self.btn_max = self._win_button("□")
        self.btn_max.clicked.connect(window.toggle_max)
        lay.addWidget(self.btn_max)

        self.btn_close = self._win_button("✕", close=True)
        self.btn_close.clicked.connect(window.close)
        lay.addWidget(self.btn_close)

    def _win_button(self, text: str, close: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setFixedSize(38, 28)
        b.setCursor(Qt.PointingHandCursor)
        hover_bg = "#fee2e2" if close else P.panel2
        hover_fg = P.bad if close else P.txt
        b.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none;"
            f"color:{P.dim}; font-size:13px; border-radius:6px; }}"
            f"QPushButton:hover {{ background:{hover_bg}; color:{hover_fg}; }}"
        )
        return b

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.win.begin_drag(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.win.continue_drag(event.globalPosition().toPoint())

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self.win.end_drag()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.win.toggle_max()

    def restyle(self) -> None:
        """换主题后重涂标题栏。"""
        self.name_label.setStyleSheet(
            f"color:{P.txt}; font-size:13px; font-weight:600; letter-spacing:.3px;"
        )
        self.sub.setStyleSheet(f"color:{P.dim2}; font-size:11px;")


class Sidebar(QWidget):
    """左侧导航栏。"""

    def __init__(self, on_nav, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(176)
        self.setStyleSheet(f"""
            QWidget#sidebar {{
                background: {P.panel};
                border-right: 1px solid {P.line};
            }}
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 12)
        lay.setSpacing(3)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, NavButton] = {}

        names = ["概览", "题单", "比赛", "知识点", "记录"]
        for name in names:
            b = NavButton(name)
            b.clicked.connect(lambda _=False, n=name: on_nav(n))
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[name] = b

        lay.addStretch(1)

        # 底部：同步状态 + 设置
        self.sync_label = QLabel("还没同步过")
        self.sync_label.setStyleSheet(
            f"color:{P.dim2}; font-size:10px; padding:0 6px;"
        )
        self.sync_label.setWordWrap(True)
        lay.addWidget(self.sync_label)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background:{P.line}; border:none;")
        lay.addWidget(sep)
        lay.addSpacing(3)

        b = NavButton("设置")
        # 必须跟上面那几个同组并参与互斥，否则切到设置页时
        # 上面的「概览」还亮着，看着像没切过去
        b.clicked.connect(lambda: on_nav("设置"))
        self.group.addButton(b)
        lay.addWidget(b)
        self.btn_settings = b
        self.buttons["设置"] = b

    def set_current(self, name: str) -> None:
        for n, b in self.buttons.items():
            b.setChecked(n == name)

    def restyle(self) -> None:
        """换主题后重新涂一遍。侧栏里有些颜色是建的时候写死的。"""
        self.setStyleSheet(f"""
            QWidget#sidebar {{
                background: {P.panel};
                border-right: 1px solid {P.line};
            }}
        """)
        self.sync_label.setStyleSheet(
            f"color:{P.dim2}; font-size:10px; padding:0 6px;"
        )
        for b in self.buttons.values():
            b.update()


class MainWindow(QMainWindow):
    """主窗口。无边框自绘。"""

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state

        # 先按保存的主题把配色装上，再建界面，
        # 否则会先闪一下浅色再变成深色
        from app.ui import theme as theme_mod

        theme_mod.set_theme(state.theme)

        self.setWindowTitle(f"{cfg.APP_NAME} · {cfg.APP_NAME_EN}")
        self.setWindowIcon(QIcon(make_logo_pixmap(64)))
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.resize(1280, 830)
        self.setMinimumSize(1000, 660)
        self.setMouseTracking(True)

        self._drag_pos: Optional[QPoint] = None
        self._resizing = False
        self._resize_edge = 0
        self._normal_geo: Optional[QRect] = None
        self._maximized = False

        # 外层留一圈边距，配合无边框做描边
        shell = QWidget()
        shell.setObjectName("shell")
        self.setCentralWidget(shell)
        self._shell = shell

        root = QVBoxLayout(shell)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)

        self.titlebar = TitleBar(self)
        root.addWidget(self.titlebar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.sidebar = Sidebar(self.switch_to)
        body.addWidget(self.sidebar)

        content = QWidget()
        content.setObjectName("content")
        self._content = content
        cv = QVBoxLayout(content)
        cv.setContentsMargins(20, 16, 22, 18)
        cv.setSpacing(12)

        # 内容区顶部：标题 + 同步按钮
        head = QHBoxLayout()
        head.setSpacing(10)
        self.page_title = QLabel("概览")
        self.page_title.setStyleSheet(
            f"color:{P.txt}; font-size:17px; font-weight:600;"
        )
        head.addWidget(self.page_title)
        head.addStretch(1)

        self.btn_sync = QPushButton("同步数据")
        self.btn_sync.setObjectName("primary")
        self.btn_sync.clicked.connect(self.start_sync)
        head.addWidget(self.btn_sync)
        cv.addLayout(head)

        self.stack = QStackedWidget()
        cv.addWidget(self.stack, 1)

        body.addWidget(content, 1)
        root.addLayout(body, 1)

        self._pages: dict[str, QWidget] = {}
        self._tab_names = ["概览", "题单", "比赛", "知识点", "记录", "设置"]

        self.apply_theme()
        self._build_pages()

        # 主题一变就重设样式并通知各页面重涂；缩放变了要重建页面
        self.state.theme_changed.connect(self._on_theme_changed)
        self.state.scale_changed.connect(self._on_scale_changed)
        self.state.auto_sync_changed.connect(self._reschedule_auto_sync)

        self._init_tray()
        self._init_reminder()
        self._init_bridge()

        self._sync_timer = QTimer(self)
        self._reschedule_auto_sync()
        self._sync_timer.timeout.connect(self._auto_sync)

    # -- 主题与缩放 ------------------------------------------------------

    def apply_theme(self) -> None:
        """把当前配色和缩放应用到整棵树。"""
        from app.ui import theme as theme_mod

        sheet = theme_mod.current_stylesheet()
        self.setStyleSheet(sheet)
        self._shell.setStyleSheet(f"""
            QWidget#shell {{
                background: {theme_mod.P.bg};
                border: 1px solid {theme_mod.P.line};
            }}
        """)
        self._content.setStyleSheet(
            f"QWidget#content {{ background: {theme_mod.P.bg}; }}"
        )
        self.page_title.setStyleSheet(
            f"color:{theme_mod.P.txt}; font-size:17px; font-weight:600;"
        )
        # 侧栏和标题栏里有直接写死颜色的控件，得重新涂一遍
        self.sidebar.restyle()
        self.titlebar.restyle()

    def _on_theme_changed(self, name: str) -> None:
        """换主题：只重设样式，不重建页面。

        页面里的样式是用 f-string 拼的，运行期不会跟着变，所以换主题后
        要通知每个页面自己重涂一遍（页面的 restyle 方法）。
        比整个重建快点，也不会闪白屏。
        """
        from app.ui import theme as theme_mod

        theme_mod.set_theme(name)
        self.apply_theme()

        for page in self._pages.values():
            if hasattr(page, "restyle"):
                try:
                    page.restyle()
                except Exception:  # noqa: BLE001
                    pass
        self.refresh_header()

    def _on_scale_changed(self) -> None:
        """换缩放：字体和样式表都按新比例重算。

        控件位置没法平滑过渡（Qt 里尺寸是写死的），所以要重建页面。
        这个操作不频繁，重建一次可以接受。
        """
        from app.ui import scaling

        app = QApplication.instance()
        if app is not None:
            scaling.apply_to(app, self.state.ui_scale)

        # 窗口尺寸按比例调整，但别超出屏幕
        screen = self.screen().availableGeometry()
        base_w, base_h = 1280, 830
        s = scaling.current()
        w = min(int(base_w * s), screen.width() - 40)
        h = min(int(base_h * s), screen.height() - 60)
        if not self._maximized:
            self.resize(w, h)
        self.setMinimumSize(int(1000 * s * 0.85), int(660 * s * 0.85))

        # 重建页面，让写死的尺寸跟着新比例走
        while self.stack.count():
            pg = self.stack.widget(0)
            self.stack.removeWidget(pg)
            pg.setParent(None)
            pg.deleteLater()
        self._pages.clear()

        self.apply_theme()
        current = self.page_title.text()
        self._build_pages()
        self.switch_to(current if current in self._pages else "概览")
        self.refresh_header()

    # -- 窗口拖动与缩放 --------------------------------------------------

    def begin_drag(self, global_pos: QPoint) -> None:
        if self._maximized:
            return
        self._drag_pos = global_pos - self.frameGeometry().topLeft()

    def continue_drag(self, global_pos: QPoint) -> None:
        if self._drag_pos is not None and not self._maximized:
            self.move(global_pos - self._drag_pos)

    def end_drag(self) -> None:
        self._drag_pos = None

    def toggle_max(self) -> None:
        if self._maximized:
            if self._normal_geo:
                self.setGeometry(self._normal_geo)
            self._maximized = False
            self.titlebar.btn_max.setText("□")
        else:
            self._normal_geo = self.geometry()
            screen = self.screen().availableGeometry()
            self.setGeometry(screen)
            self._maximized = True
            self.titlebar.btn_max.setText("❐")

    def _edge_at(self, pos: QPoint) -> int:
        """判断鼠标在哪个边角上。返回位掩码。"""
        m = RESIZE_MARGIN
        w, h = self.width(), self.height()
        edge = 0
        if pos.x() <= m:
            edge |= 1
        elif pos.x() >= w - m:
            edge |= 2
        if pos.y() <= m:
            edge |= 4
        elif pos.y() >= h - m:
            edge |= 8
        return edge

    @staticmethod
    def _cursor_for_edge(edge: int) -> Qt.CursorShape:
        if edge in (5, 10):
            return Qt.SizeFDiagCursor
        if edge in (6, 9):
            return Qt.SizeBDiagCursor
        if edge & 3:
            return Qt.SizeHorCursor
        if edge & 12:
            return Qt.SizeVerCursor
        return Qt.ArrowCursor

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and not self._maximized:
            edge = self._edge_at(event.position().toPoint())
            if edge:
                self._resizing = True
                self._resize_edge = edge
                self._resize_start = event.globalPosition().toPoint()
                self._resize_geo = self.geometry()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position().toPoint()
        if self._resizing:
            self._do_resize(event.globalPosition().toPoint())
            return

        if not self._maximized:
            edge = self._edge_at(pos)
            self.setCursor(QCursor(self._cursor_for_edge(edge)))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._resizing = False
        self.setCursor(Qt.ArrowCursor)
        super().mouseReleaseEvent(event)

    def _do_resize(self, global_pos: QPoint) -> None:
        delta = global_pos - self._resize_start
        geo = QRect(self._resize_geo)
        min_w, min_h = self.minimumWidth(), self.minimumHeight()

        if self._resize_edge & 1:
            geo.setLeft(min(geo.left() + delta.x(), geo.right() - min_w))
        elif self._resize_edge & 2:
            geo.setRight(max(geo.right() + delta.x(), geo.left() + min_w))
        if self._resize_edge & 4:
            geo.setTop(min(geo.top() + delta.y(), geo.bottom() - min_h))
        elif self._resize_edge & 8:
            geo.setBottom(max(geo.bottom() + delta.y(), geo.top() + min_h))

        self.setGeometry(geo)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if not self._resizing:
            self.setCursor(Qt.ArrowCursor)
        super().leaveEvent(event)

    # -- 页面 ------------------------------------------------------------

    def _build_pages(self) -> None:
        from app.ui.pages.contests import ContestsPage
        from app.ui.pages.overview import OverviewPage
        from app.ui.pages.records import RecordsPage
        from app.ui.pages.settings import SettingsPage
        from app.ui.pages.trainings import TrainingsPage
        from app.ui.pages.weakness import TopicsPage

        builders = {
            "概览": OverviewPage,
            "题单": TrainingsPage,
            "比赛": ContestsPage,
            "知识点": TopicsPage,
            "记录": RecordsPage,
            "设置": SettingsPage,
        }
        for name in self._tab_names:
            page = builders[name](self.state)
            self._pages[name] = page
            self.stack.addWidget(page)

        self.switch_to("概览")
        self.refresh_header()

    def switch_to(self, name: str) -> None:
        page = self._pages.get(name)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        self.sidebar.set_current(name)
        self.page_title.setText(name)
        if hasattr(page, "refresh"):
            page.refresh()

    def _reschedule_auto_sync(self) -> None:
        """按设置里的间隔重设定时器。0 表示不自动同步。"""
        minutes = self.state.auto_sync_minutes
        if minutes <= 0:
            self._sync_timer.stop()
            return
        self._sync_timer.setInterval(minutes * 60 * 1000)
        self._sync_timer.start()

    def refresh_header(self) -> None:
        t = self.state.last_sync_time
        self.sidebar.sync_label.setText(f"上次同步\n{t}" if t else "还没同步过")
        self.titlebar.sub.setText("")

    # -- 浏览器推送 ------------------------------------------------------

    def _init_bridge(self) -> None:
        """起本地推送服务。

        这是「不要在 Python 里养浏览器」那条决定的落地：你在自己的 Edge
        里做题，脚本把结果 POST 过来，这里收下写库。
        """
        from app.core.bridge import BridgeServer
        from app.core.push import PushReceiver

        token = self.state.store.get_setting("bridge_token", "")
        if not token:
            token = BridgeServer.new_token()
            self.state.store.set_setting("bridge_token", token)

        try:
            port = int(self.state.store.get_setting("bridge_port", "23334"))
        except ValueError:
            port = 23334

        self.receiver = PushReceiver(self.state)
        self.bridge = BridgeServer(
            handler=self.receiver,
            version=cfg.VERSION,
            token=token,
            port=port,
        )
        self.state.bridge = self.bridge

        want = self.state.store.get_setting("bridge_enabled", "1") == "1"
        if want:
            ok, info = self.bridge.start()
            if not ok:
                logging.getLogger(__name__).warning("桥接服务没起来: %s", info)

        # 端口被占时可能会换一个，把实际用的存下来
        if self.bridge.running:
            self.state.store.set_setting("bridge_port", str(self.bridge.port))

        self.state.push_received.connect(self._on_push)

    def _on_push(self, focus: str) -> None:
        """收到推送：刷新当前页，顺手在状态栏说一声。"""
        page = self.stack.currentWidget()
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception:  # noqa: BLE001
                pass
        if focus:
            # 脚本告诉我们打开了哪道题，切到记录页让它出现在最上面
            pass

    # -- 托盘与提醒 ------------------------------------------------------

    def _init_tray(self) -> None:
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon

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
        from app.ui.reminder import ContestReminder

        self.reminder = ContestReminder(self.state.store, self)
        self.reminder.due.connect(self._on_contest_due)
        self.reminder.start()

    def _on_contest_due(self, contest, remaining: int, started: bool) -> None:
        from PySide6.QtWidgets import QSystemTrayIcon

        from app.ui.reminder import reminder_text

        title, body = reminder_text(contest, remaining, started)
        if getattr(self, "tray", None) and self.tray.isVisible():
            self.tray.showMessage(title, body, QSystemTrayIcon.Information, 12000)
        else:
            QMessageBox.information(self, title, body)

        page = self._pages.get("比赛")
        if page and hasattr(page, "refresh"):
            page.refresh()

    def closeEvent(self, event) -> None:  # noqa: N802
        from PySide6.QtWidgets import QSystemTrayIcon

        if getattr(self, "tray", None) and self.tray.isVisible():
            event.ignore()
            self.hide()
            self.tray.showMessage(
                cfg.APP_NAME,
                "还在后台跑着，有比赛会提醒你。要彻底退出，右键托盘图标选「退出」。",
                QSystemTrayIcon.Information, 5000,
            )
            return
        super().closeEvent(event)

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

        self._set_syncing(True)

        self._worker = SyncWorker(self.state)
        self._worker.progress.connect(self._on_progress)
        # 连 finished_ok，别连 finished——后者是 QThread 自带的空参信号，
        # 连上去会报 "missing 2 required positional arguments"，
        # 同步其实跑完了但界面上看不出结果，还每次都弹一个报错窗。
        self._worker.finished_ok.connect(self._on_sync_done)
        # 再挂一个无参的 finished 做兜底：万一 finished_ok 因为某种原因
        # 没发出来（线程异常退出之类），按钮不能永远卡在「同步中」。
        self._worker.finished.connect(self._on_sync_fallback)
        self._worker.start()

    def _set_syncing(self, on: bool) -> None:
        self._syncing = on
        self.btn_sync.setEnabled(not on)
        self.btn_sync.setText("同步中…" if on else "同步数据")

    def _on_progress(self, text: str, pct: int) -> None:
        if getattr(self, "_syncing", False):
            self.btn_sync.setText(text)

    def _on_sync_fallback(self) -> None:
        """线程结束了但没走正常收尾时的兜底。

        QThread.finished 在线程 run() 返回后一定发。如果 _syncing 还是 True，
        说明 finished_ok 没到达（信号没连上、槽里抛异常等），这里把状态恢复，
        免得按钮永久禁用——那就是「同步只能点一次」的成因。
        """
        if getattr(self, "_syncing", False):
            self._set_syncing(False)
            QMessageBox.warning(
                self, "同步异常结束",
                "同步线程结束了，但没拿到结果。可能是网络中断或程序内部出错。\n"
                "可以再点一次「同步数据」重试。",
            )

    def _on_sync_done(self, ok: bool, msg: str) -> None:
        try:
            self._set_syncing(False)

            if ok:
                from datetime import datetime

                self.state.last_sync_time = datetime.now().strftime("%m-%d %H:%M")
                self.refresh_header()
                self.state.data_changed.emit()
                page = self.stack.currentWidget()
                if hasattr(page, "refresh"):
                    page.refresh()
            else:
                self._warn_sync_failed(msg)

        except Exception:  # noqa: BLE001
            # 收尾出错不能把按钮留在禁用状态
            self._set_syncing(False)
            raise

    def _warn_sync_failed(self, msg: str) -> None:
        """同步失败：洛谷凭据过期的话，顺手给一个能点的「去重新登录」。

        之前这里只有一个「知道了」，人去设置页还得自己找按钮——
        这就是「压根没给重新登录的按钮」那件事。
        """
        text = msg or "原因不明"
        luogu_fail = "洛谷" in text and (
            "登录态无效" in text or "还没登录" in text or "未登录" in text
        )
        if not luogu_fail:
            QMessageBox.warning(self, "同步没成功", text)
            return

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("洛谷要重新登录")
        box.setText("洛谷的登录态不认了，这次只同步到了 CF 的数据。")
        box.setDetailedText(text)
        btn_go = box.addButton("去重新登录", QMessageBox.AcceptRole)
        box.addButton("以后再说", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is btn_go:
            self.switch_to("设置")
            page = self._pages.get("设置")
            if page is not None and hasattr(page, "_login_luogu"):
                page._login_luogu()

    def _auto_sync(self) -> None:
        if getattr(self, "_syncing", False):
            return
        if not (self.state.cf_handle or self.state.has_luogu_auth):
            return
        self.start_sync()
