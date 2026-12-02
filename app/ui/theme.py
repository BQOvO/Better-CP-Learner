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
"""配色与样式。

两套主题：浅色（默认）和深色。用 set_theme() 切换，样式表会重新生成。

字体只写一种，不写回退链。写成 "Microsoft YaHei UI", "Segoe UI", sans-serif
这种形式时，Qt 的字体匹配会去枚举系统字体族（实测 357 个）做逐个比对，
首次渲染中文时内存从 61MB 涨到 121MB。只指定一种，命中就停。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    """浅色主题。"""

    # 底与面
    bg: str = "#f7f8fa"
    panel: str = "#ffffff"
    panel2: str = "#f2f4f7"
    panel3: str = "#e9edf2"
    line: str = "#e3e7ee"
    line2: str = "#eef1f5"

    # 字
    txt: str = "#1f2937"
    dim: str = "#6b7280"
    dim2: str = "#9aa3b0"

    # 强调
    accent: str = "#2563eb"
    accent2: str = "#7c3aed"
    accent_bg: str = "#eef4ff"

    # 语义
    ok: str = "#16a34a"
    ok_bg: str = "#e9f8ef"
    warn: str = "#d97706"
    warn_bg: str = "#fef5e7"
    bad: str = "#dc2626"
    bad_bg: str = "#fdecec"
    re: str = "#7c3aed"
    re_bg: str = "#f3edfe"

    # 两个 OJ
    luogu: str = "#0d9488"
    cf: str = "#ea580c"

    # 热力图五档
    heat0: str = "#e8ecf1"
    heat1: str = "#b9d4f7"
    heat2: str = "#7faeee"
    heat3: str = "#4a86df"
    heat4: str = "#2563eb"

    # 滚动条滑块
    scroll: str = "#d3d9e2"
    scroll_hover: str = "#b9c2cf"

    # 提示气泡
    tip_bg: str = "#2b3444"
    tip_fg: str = "#ffffff"

    # 下拉/输入框的浅底
    field: str = "#ffffff"
    # 悬停的浅色强调
    hover_line: str = "#c7d4e6"


@dataclass(frozen=True)
class DarkPalette:
    """深色主题。同一个字段名，换一套值。"""

    bg: str = "#0f1319"
    panel: str = "#161c24"
    panel2: str = "#1c2430"
    panel3: str = "#222c3a"
    line: str = "#26303d"
    line2: str = "#1e2732"

    txt: str = "#e6edf5"
    dim: str = "#8b98a8"
    dim2: str = "#5f6b7a"

    accent: str = "#4fa3ff"
    accent2: str = "#8b7cff"
    accent_bg: str = "#1a2740"

    ok: str = "#3ddc97"
    ok_bg: str = "#15301f"
    warn: str = "#f0b429"
    warn_bg: str = "#33280f"
    bad: str = "#ff6b6b"
    bad_bg: str = "#3a1c1c"
    re: str = "#c78cf0"
    re_bg: str = "#2a1f3a"

    luogu: str = "#14b8a6"
    cf: str = "#f97316"

    heat0: str = "#1a222c"
    heat1: str = "#1e4d5c"
    heat2: str = "#2a8a9e"
    heat3: str = "#3fb8ce"
    heat4: str = "#6ee0f0"

    scroll: str = "#2c3746"
    scroll_hover: str = "#3a4757"

    tip_bg: str = "#0b0f14"
    tip_fg: str = "#e6edf5"

    field: str = "#1c2430"
    hover_line: str = "#3a4d63"


LIGHT = Palette()
DARK = DarkPalette()

THEMES = {
    "light": ("浅色", LIGHT),
    "dark": ("深色", DARK),
}

_current_name = "light"


class _PaletteProxy:
    """当前配色的代理。

    各页面写的是 `from app.ui.theme import P`，这会在导入时把 P 绑死成
    当时那个配色对象。之后切主题只改模块里的变量，页面拿到的还是旧的。

    用一个代理对象顶替：页面上的 `P.txt` 每次读都会转去当前配色，
    这样 import 时绑的是代理，读属性时才解析，切主题立刻生效。
    """

    __slots__ = ()

    def _target(self) -> Palette:
        return DARK if _current_name == "dark" else LIGHT

    def __getattr__(self, name: str):
        return getattr(self._target(), name)

    def __repr__(self) -> str:
        return f"<PaletteProxy {_current_name}>"


P = _PaletteProxy()

FONT_UI = "Microsoft YaHei UI"
FONT_MONO = "Consolas"


def build_stylesheet(p) -> str:
    """按配色生成整张样式表。p 可以是 Palette 或代理。"""
    return f"""
QWidget {{
    background: {p.bg};
    color: {p.txt};
    font-family: {FONT_UI};
    font-size: 13px;
}}

/* 文字类控件一律透明，否则白卡片里会透出页面底色，看着像块补丁 */
QLabel {{
    background: transparent;
}}
QCheckBox {{
    background: transparent;
}}

/* 滚动区：视口和内部容器都保持页面底色，别叠出一层灰 */
QScrollArea {{
    background: {p.bg};
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: {p.bg};
}}
QAbstractScrollArea::viewport {{
    background: {p.bg};
}}
/* 内容区一律不要横向滚动条——宽度不够时该换行，不是让人左右拖 */
QScrollArea QScrollBar:horizontal {{
    height: 0px;
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {p.scroll};
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: {p.scroll_hover}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
}}
QScrollBar::handle:horizontal {{
    background: {p.scroll};
    border-radius: 4px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QPushButton {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: 6px;
    padding: 6px 14px;
    color: {p.txt};
    font-size: 12px;
}}
QPushButton:hover {{
    border-color: {p.accent};
    color: {p.accent};
}}
QPushButton:pressed {{ background: {p.panel2}; }}
QPushButton:disabled {{
    color: {p.dim2};
    border-color: {p.line2};
    background: {p.panel};
}}
QPushButton#primary {{
    background: {p.accent};
    border-color: {p.accent};
    color: #ffffff;
}}
QPushButton#primary:hover {{
    background: {p.accent};
    border-color: {p.accent};
    color: #ffffff;
}}
QPushButton#primary:disabled {{
    background: {p.panel3};
    border: 1px solid {p.panel3};
    color: {p.dim2};
}}

QLineEdit, QTextEdit, QPlainTextEdit {{
    background: {p.field};
    border: 1px solid {p.line};
    border-radius: 6px;
    padding: 7px 11px;
    color: {p.txt};
    selection-background-color: {p.accent};
    selection-color: #ffffff;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border-color: {p.accent};
}}

QComboBox {{
    background: {p.field};
    border: 1px solid {p.line};
    border-radius: 6px;
    padding: 6px 11px;
    color: {p.txt};
}}
QComboBox:hover {{ border-color: {p.accent}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    background: {p.panel};
    border: 1px solid {p.line};
    selection-background-color: {p.accent_bg};
    selection-color: {p.accent};
    color: {p.txt};
    outline: none;
}}

QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{
    width: 15px; height: 15px;
    border: 1px solid {p.line};
    border-radius: 4px;
    background: {p.field};
}}
QCheckBox::indicator:checked {{
    background: {p.accent};
    border-color: {p.accent};
}}

QProgressBar {{
    background: {p.panel3};
    border: none;
    border-radius: 3px;
    height: 6px;
    text-align: center;
}}
QProgressBar::chunk {{
    background: {p.ok};
    border-radius: 3px;
}}

QToolTip {{
    background: {p.tip_bg};
    color: {p.tip_fg};
    border: none;
    padding: 5px 8px;
    border-radius: 5px;
}}

QMenu {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: 6px;
    padding: 5px;
}}
QMenu::item {{
    padding: 7px 24px 7px 14px;
    border-radius: 4px;
}}
QMenu::item:selected {{ background: {p.accent_bg}; color: {p.accent}; }}
QMenu::separator {{
    height: 1px; background: {p.line}; margin: 5px 8px;
}}

QSplitter::handle {{ background: transparent; }}

QDialog {{ background: {p.bg}; }}

QListWidget {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget::item {{
    padding: 8px 9px;
    border-radius: 5px;
    margin-bottom: 1px;
}}
QListWidget::item:hover {{ background: {p.panel2}; }}
QListWidget::item:selected {{
    background: {p.accent_bg};
    color: {p.accent};
}}

QListView {{
    background: transparent;
    border: none;
    outline: none;
}}

QMessageBox {{ background: {p.panel}; }}

/* ---------------------------------------------------------------------
 * 局部样式类
 *
 * 实测：200 个控件逐个调 setStyleSheet 要 873ms、多吃 26MB；
 * 同样的外观改用全局样式表 + 按类名匹配，只要 315ms、1MB。
 * setStyleSheet 会让 Qt 把整张样式表重新解析一遍，控件一多就很贵。
 * ------------------------------------------------------------------- */

QLabel[cls="title"] {{
    color: {p.txt}; font-size: 15px; font-weight: 600;
}}
QLabel[cls="muted"] {{
    color: {p.dim2}; font-size: 10px;
}}
QLabel[cls="dimtext"] {{
    color: {p.dim}; font-size: 11px;
}}
QLabel[cls="strong"] {{
    color: {p.txt}; font-size: 13px; font-weight: 600;
}}
QLabel[cls="pname"] {{
    color: {p.txt}; font-size: 12px;
}}
QLabel[cls="mono"] {{
    color: {p.dim}; font-family: "Consolas"; font-size: 11px;
}}

QLabel[chip="oj"] {{
    color: #ffffff; font-size: 9px; font-weight: 700;
    padding: 1px 6px; border-radius: 3px;
}}
QLabel[chip="oj"][oj="luogu"] {{ background: {p.luogu}; }}
QLabel[chip="oj"][oj="cf"] {{ background: {p.cf}; }}

QLabel[chip="plain"] {{
    background: {p.panel2}; color: {p.dim}; font-size: 9.5px;
    padding: 1.5px 7px; border-radius: 3px;
}}
QLabel[chip="rated"] {{
    background: {p.warn_bg}; color: {p.warn}; font-size: 9.5px;
    padding: 1.5px 7px; border-radius: 3px;
}}
QLabel[chip="live"] {{
    background: {p.ok_bg}; color: {p.ok}; font-size: 9.5px;
    padding: 1.5px 7px; border-radius: 3px;
}}

QFrame#contestRow {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: 9px;
}}
QFrame#contestRow:hover {{
    background: {p.panel2};
    border-color: {p.hover_line};
}}
QFrame#contestRow[soon="true"] {{
    border-left: 3px solid {p.warn};
}}
QFrame#contestRow[live="true"] {{
    border-left: 3px solid {p.ok};
}}

QFrame#problemRow {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {p.line2};
}}
QFrame#problemRow:hover {{ background: {p.panel2}; }}

QWidget[pane="plain"] {{
    background: transparent;
}}

/* 卡片与面板：走全局表，换主题自动跟着变 */
QFrame#panel {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: 10px;
}}
QFrame#card {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: 10px;
}}

QLabel[cls="cardvalue"] {{
    color: {p.txt}; font-size: 28px; font-weight: 600;
}}
QLabel[cls="cardhead"] {{
    color: {p.txt}; font-size: 14px; font-weight: 600;
}}
QLabel[cls="carddesc"] {{
    color: {p.dim}; font-size: 11px;
}}

/* 设置页的区块卡片 */
QFrame#settingCard {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: 10px;
}}
"""


def set_theme(name: str) -> None:
    """切换当前配色。

    P 是个代理对象，各页面 import 时绑的是它，所以这里只需要改
    _current_name，页面上所有 `P.xxx` 的读取立刻指向新配色。
    """
    global _current_name
    _current_name = "dark" if name == "dark" else "light"


def current_theme() -> str:
    return _current_name


def current_stylesheet() -> str:
    """当前配色 + 当前缩放下的样式表。"""
    from app.ui import scaling

    return scaling.scaled_stylesheet(build_stylesheet, P)


STYLESHEET = build_stylesheet(P)
