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

# 页面类必须在模块级静态导入。
# 之前是懒加载 + importlib.import_module("app.ui.pages.xxx") 字符串导入，
# PyInstaller 静态扫描看不见字符串，打出来的包里根本没这些模块，
# 结果每个页面都报 "No module named ..."，整个程序等于空壳。
# 静态 import 之后依赖关系是显式的，打包才能收进去；
# 而「什么时候真正 new 出页面」还是懒的（见 _build_pages）。
from app.ui.pages.contests import ContestsPage
from app.ui.pages.overview import OverviewPage
from app.ui.pages.records import RecordsPage
from app.ui.pages.settings import SettingsPage
from app.ui.pages.board import BoardPage
from app.ui.pages.templates import TemplatesPage
from app.ui.pages.trainings import TrainingsPage
from app.ui.pages.weakness import TopicsPage

# 拖边框缩放时，离边多近算「抓住边了」
RESIZE_MARGIN = 6


def make_logo_pixmap(size: int = 32, rounded: bool = True) -> QPixmap:
    """应用图标：饭盆大肥鱼。

    三路兜底，优先级从高到低：
      1. 打包进 exe 的 logo-*.png（spec 里 datas 的落点）
      2. exe 自带的 Windows 图标资源（app.ico 通过 spec 的 icon= 内嵌）
      3. 最后才画那个渐变方块 +「练」字

    为什么要有第 2 路：改资源路径这种事很容易出错（1.0.1 之前就因为
    路径少了一层 app/，打包后永远找不到图，全退回画「练」字，
    表现成「图标没换」）。exe 自己的图标是编译期就嵌进去的，
    不依赖任何运行时路径，最稳。
    """
    from app import config as cfg

    # 1. 打包进来的 PNG
    for cand in (16, 24, 26, 32, 64, 128, 256):
        if cand < size:
            continue
        path = cfg.resource_path(f"resources/logo-{cand}.png")
        if path.is_file():
            pm = QPixmap(str(path))
            if not pm.isNull():
                if pm.width() != size:
                    pm = pm.scaled(size, size, Qt.KeepAspectRatio,
                                   Qt.SmoothTransformation)
                return pm

    # 2. exe 里嵌的图标（只有打包后有效）
    if cfg.is_frozen():
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            icon = app.windowIcon()
            if not icon.isNull():
                pm = icon.pixmap(size, size)
                if not pm.isNull():
                    return pm

    # 3. 兜底：渐变方块 +「练」字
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
        # 副标题不显示。以前拿来放当前页名，但侧栏已经高亮当前项了，
        # 标题栏再来一遍是多余的。控件留着，别的地方还在 setText。
        self.sub.setVisible(False)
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

        # 品牌区：图标 + BCL。
        # 标题栏那边已经写了全称「Better CPP Learner」，这里放缩写，
        # 176px 宽的侧栏塞不下一整行英文。
        brand = QWidget()
        brand.setStyleSheet("background: transparent;")
        bh = QHBoxLayout(brand)
        bh.setContentsMargins(4, 2, 4, 10)
        bh.setSpacing(8)

        logo = QLabel()
        logo.setPixmap(make_logo_pixmap(24))
        logo.setFixedSize(24, 24)
        logo.setStyleSheet("background: transparent;")
        bh.addWidget(logo)

        self.brand_label = QLabel(cfg.APP_SHORT)
        self.brand_label.setStyleSheet(
            f"color:{P.txt}; font-size:13px; font-weight:600;"
            f"letter-spacing:.4px; background: transparent;")
        bh.addWidget(self.brand_label)
        bh.addStretch(1)

        lay.addWidget(brand)
        lay.addSpacing(4)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, NavButton] = {}

        names = ["概览", "题单", "比赛", "知识点", "记录", "板子", "模板"]
        for name in names:
            b = NavButton(name)
            b.clicked.connect(lambda _=False, n=name: on_nav(n))
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[name] = b

        lay.addStretch(1)

        # 立绘：只在「蓝色大肥鱼」主题下出现。
        # 放在状态文字上面，压着侧栏底部——这样一眼就看出是这个主题，
        # 又不挡导航。别的主题把它藏起来，不留空白。
        self.mascot = QLabel()
        self.mascot.setAlignment(Qt.AlignCenter)
        self.mascot.setStyleSheet("background: transparent;")
        self.mascot.setVisible(False)
        lay.addWidget(self.mascot)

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

    def _apply_mascot(self) -> None:
        """按当前主题决定要不要显示立绘。

        「蓝色大肥鱼」这个主题的名字不是白叫的——光把主色调成蓝不算，
        得让那只鲸在。所以侧栏底部放一张她的立绘，只在鲸鱼主题下出现。
        """
        from app.ui import theme as theme_mod

        if not theme_mod.current_theme().startswith("whale"):
            self.mascot.setVisible(False)
            return

        from PySide6.QtGui import QPixmap

        path = cfg.resource_path("resources/mascot/whale-160.png")
        if not path.is_file():
            self.mascot.setVisible(False)
            return

        pm = QPixmap(str(path))
        if pm.isNull():
            self.mascot.setVisible(False)
            return

        # 侧栏 176 宽，留点边距
        side = max(72, self.width() - 40)
        self.mascot.setPixmap(
            pm.scaledToWidth(min(140, side), Qt.SmoothTransformation))
        self.mascot.setVisible(True)

    def restyle(self) -> None:
        """换主题后重新涂一遍。侧栏里有些颜色是建的时候写死的。"""
        self._apply_mascot()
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

        self.setWindowTitle(cfg.APP_NAME)
        self.setWindowIcon(QIcon(make_logo_pixmap(64)))
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.resize(1280, 830)
        self._apply_min_size()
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

        # 内容区顶部：只留同步按钮。
        # 页面名不在这里再写一遍——标题栏已经有大标题了，
        # 两行标题叠着看着很傻。当前页名放到标题栏的副标题位置。
        head = QHBoxLayout()
        head.setSpacing(10)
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
        self._tab_names = ["概览", "题单", "比赛", "知识点", "记录", "板子", "模板", "设置"]

        self.apply_theme()
        self._build_pages()

        # 主题一变就重设样式并通知各页面重涂；缩放变了要重建页面
        self.state.theme_changed.connect(self._on_theme_changed)
        self.state.scale_changed.connect(self._on_scale_changed)
        self.state.auto_sync_changed.connect(self._reschedule_auto_sync)

        self._init_tray()
        self._init_reminder()
        self._init_toast()
        self._init_poller()

        self._sync_timer = QTimer(self)
        self._reschedule_auto_sync()
        self._sync_timer.timeout.connect(self._auto_sync)

    # -- 主题与缩放 ------------------------------------------------------

    def apply_theme(self) -> None:
        """把当前配色和缩放应用到整棵树。"""
        from app.ui import theme as theme_mod

        # 先装 palette，再上样式表。
        # 只上样式表的话，下拉框那种「Qt 自己填底」的控件会读到
        # palette 里的黑色，变成纯黑一块，什么都看不见。
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            theme_mod.apply_palette(app)

        # 下拉框那种会自己解析 palette 的控件不靠 palette，靠样式表
        # （QComboBox QAbstractItemView 那段）。这里只保证 App 级的默认值。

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
        # 页面标题已经搬到标题栏副标题，这里不再有 page_title 控件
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
        # 存下来。不存的话，设置页重建时从库里读到的还是旧主题，
        # 下拉框会显示成「浅色」而界面是鲸鱼主题——对不上。
        self.state.store.set_setting("theme", name)
        self.apply_theme()

        for page in self._pages.values():
            if hasattr(page, "restyle"):
                try:
                    page.restyle()
                except Exception:  # noqa: BLE001
                    pass
        self.refresh_header()

    def _apply_min_size(self) -> None:
        """按当前缩放算窗口最小尺寸。

        以前写死 1000x660，问题是**缩放放大后内容也跟着变大**：
        实测 150% 时内容真正需要 1101px 宽，窗口却卡在 1000 ——
        右边就被「咬掉」一截，看着像控件只显示一半。

        这里按缩放放大基准值。1280x830 的设计尺寸乘上比例，
        再留一点余量，保证内容放得下。
        """
        from app.ui import scaling

        s = scaling.current()
        # 1150x720 是 100% 下能舒服排开的尺寸，按比例放大
        w = max(1000, int(1150 * s))
        h = max(660, int(720 * s))

        # 别超过屏幕：最小尺寸比屏幕还大的话，窗口会卡在屏幕外，
        # 连标题栏都拖不到。宁可让它能缩，也不要把人锁死。
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(w, max(900, avail.width() - 20))
            h = min(h, max(600, avail.height() - 40))
        self.setMinimumSize(w, h)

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
        self._apply_min_size()

        # 重建页面前先记住停在哪个页面。以前是从 page_title 读，
        # 现在标题挪走了，改成从 stack 里的当前控件反查。
        current = ""
        cur_widget = self.stack.currentWidget()
        for name, page in self._pages.items():
            if page is cur_widget:
                current = name
                break

        # 重建页面，让写死的尺寸跟着新比例走
        while self.stack.count():
            pg = self.stack.widget(0)
            self.stack.removeWidget(pg)
            pg.setParent(None)
            pg.deleteLater()
        self._pages.clear()

        self.apply_theme()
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
        """只建「概览」，其他页第一次点开时才建。

        为什么这么改：实测建窗口那一下就吃掉 20MB，总共 392 个控件里
        设置页(141) + 概览(118) 占了七成。而设置页你可能一整天都不开一次
        ——启动就把它连同那些下拉框、输入框全建出来，纯属白占内存。

        懒加载之后，启动只有概览那一页的成本；点开别的页临时多占一点，
        切走也不回收（回收要重建，来回切会卡），但整体峰值低不少。

        **页面类必须在模块顶部静态 import**（见文件开头）。这里只能用
        类对象引用，不能写 importlib.import_module("app.ui.pages.xxx")
        这种字符串动态导入——PyInstaller 靠静态扫描收集依赖，看不见字符串，
        结果就是打出来的包里根本没有这些模块，每个页面都报
        「No module named 'app.ui.pages.overview'」。
        """
        self._builders = {
            "概览": OverviewPage,
            "题单": TrainingsPage,
            "比赛": ContestsPage,
            "知识点": TopicsPage,
            "记录": RecordsPage,
            "板子": BoardPage,
            "模板": TemplatesPage,
            "设置": SettingsPage,
        }

        # 概览是首页，必须马上有
        self._ensure_page("概览")
        self.switch_to("概览")
        self.refresh_header()

    def _ensure_page(self, name: str) -> Optional[QWidget]:
        """按需建页面。已经在就返回现有的。"""
        page = self._pages.get(name)
        if page is not None:
            return page

        cls = self._builders.get(name)
        if cls is None:
            return None
        try:
            page = cls(self.state)
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("页面 %s 建不起来: %s", name, e)
            return None

        self._pages[name] = page
        self.stack.addWidget(page)
        return page

    def switch_to(self, name: str) -> None:
        page = self._ensure_page(name)
        if page is None:
            return
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        self.sidebar.set_current(name)
        # 当前页名放标题栏副标题，不再在内容区单独占一行标题
        self.titlebar.sub.setText(f"· {name}")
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
        # sub 现在放当前页名，别在这里清空它
        if not self.titlebar.sub.text():
            self.titlebar.sub.setText(f"· {self._tab_names[0]}")

    # -- 右下角提示 ------------------------------------------------------

    def _init_toast(self) -> None:
        """接上「右下角弹一句」的通道。

        设比赛提醒、记完一题这类操作，结果要当场看得见。
        以前只写库不吭声，点完没反应，人以为按钮坏了。
        """
        from app.ui.widgets.toast import ToastHost

        self._toast_host = ToastHost(self)
        self.state.toast.connect(self._on_toast)

    def _on_toast(self, text: str, kind: str) -> None:
        host = getattr(self, "_toast_host", None)
        if host is not None:
            host.show(text, kind)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        host = getattr(self, "_toast_host", None)
        if host is not None:
            host._reposition()

    # -- 高频轮询 --------------------------------------------------------

    def _init_poller(self) -> None:
        """短间隔增量轮询：刚 AC 完，界面上马上就能看到。

        只拉最近的几十条，没有新数据就什么都不做；空闲时自动拉长间隔，
        不烧网络。
        """
        from app.core.poller import FastPoller

        self.poller = FastPoller(self.state, self)
        self.poller.got_new.connect(self._on_poll_new)
        self.state.poller = self.poller

        if self.state.store.get_setting("fast_poll", "1") == "1":
            self.poller.start()

    def _on_poll_new(self, added: int) -> None:
        """轮询拿到新提交了。

        现在轮询跑在工作线程里，这个槽一定在 UI 线程执行（信号调度的
        结果），所以这里可以放心刷界面。
        """
        self.refresh_header()
        page = self.stack.currentWidget()
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception:  # noqa: BLE001
                pass
        # 只弹一句，别打断操作
        self.state.notify_toast(f"收到 {added} 条新提交", "ok")

    # -- 浏览器推送 ------------------------------------------------------


    # -- 托盘与提醒 ------------------------------------------------------

    def _init_tray(self) -> None:
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon

        self.tray = QSystemTrayIcon(QIcon(make_logo_pixmap(64)), self)
        self.tray.setToolTip(cfg.APP_NAME)

        menu = QMenu()
        act_show = menu.addAction("打开Better CPP Learner")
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

        # 轮询现在有自己的工作线程。不先把它停掉，窗口一销毁就会报
        # 「QThread: Destroyed while thread is still running」然后崩溃。
        poller = getattr(self, "poller", None)
        if poller is not None:
            try:
                poller.shutdown()
            except Exception:  # noqa: BLE001
                pass

        if getattr(self, "tray", None):
            self.tray.hide()
        QApplication.quit()

    def _init_reminder(self) -> None:
        from app.ui.reminder import ContestReminder

        self.reminder = ContestReminder(self.state.store, self)
        self.reminder.due.connect(self._on_contest_due)
        self.reminder.start()

    def _on_contest_due(self, contest, remaining: int, started: bool) -> None:
        """比赛到点了。

        分两种情况：
          - 窗口开着：右下角浮层，同时闪一下任务栏。托盘气泡在窗口
            前台时经常不显示（Windows 会吞掉），人根本注意不到。
          - 窗口缩在托盘/最小化：走托盘气泡，这是唯一看得见的途径。
        """
        from PySide6.QtWidgets import QApplication, QSystemTrayIcon

        from app.ui.reminder import reminder_text

        title, body = reminder_text(contest, remaining, started)

        if self.isVisible() and not self.isMinimized():
            # 一句话说清：比赛名 + 什么时候开始
            text = f"{title}　{contest.name[:24]}"
            self.state.notify_toast(text, "warn")
            # 任务栏图标闪一下，切到别的窗口也能注意到
            QApplication.alert(self, 3000)
        elif getattr(self, "tray", None) and self.tray.isVisible():
            self.tray.showMessage(
                title, body, QSystemTrayIcon.Information, 12000)
        else:
            QMessageBox.information(self, title, body)

        page = self._pages.get("比赛")
        if page and hasattr(page, "refresh"):
            page.refresh()

    def closeEvent(self, event) -> None:  # noqa: N802
        """关窗口 = 缩到托盘，不弹提示。

        以前每次关都弹一句「还在后台跑着…」，第一次说是必要的，第二次
        就是烦人了。而且这句是给「以为程序没退」的人看的——可你都关了
        好几次了，显然知道。

        只有第一次关的时候提示一句，之后安静。
        """
        from PySide6.QtWidgets import QSystemTrayIcon

        if getattr(self, "tray", None) and self.tray.isVisible():
            event.ignore()
            self.hide()
            # 只在第一次关的时候说一遍
            if not self.state.store.get_setting("tray_hint_shown"):
                self.state.store.set_setting("tray_hint_shown", "1")
                self.tray.showMessage(
                    cfg.APP_NAME,
                    "缩到托盘继续跑，有比赛会提醒。彻底退出右键托盘图标。",
                    QSystemTrayIcon.Information, 4000,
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
            page = self._ensure_page("设置")
            if page is not None and hasattr(page, "_login_luogu"):
                page._login_luogu()

    def _auto_sync(self) -> None:
        if getattr(self, "_syncing", False):
            return
        if not (self.state.cf_handle or self.state.has_luogu_auth):
            return
        self.start_sync()
