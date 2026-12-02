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

浅色主题，走简约路线：白底、灰线、一点蓝色做强调。
所有颜色集中在这里，改主题只改这一处。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    # 底与面
    bg: str = "#f7f8fa"          # 页面底色，比纯白低一档，不刺眼
    panel: str = "#ffffff"       # 卡片
    panel2: str = "#f2f4f7"      # 次级面板、输入框
    panel3: str = "#e9edf2"      # hover、轨道
    line: str = "#e3e7ee"        # 边框
    line2: str = "#eef1f5"       # 更淡的分隔线

    # 字
    txt: str = "#1f2937"         # 主文字
    dim: str = "#6b7280"         # 次要
    dim2: str = "#9aa3b0"        # 最淡

    # 强调色
    accent: str = "#2563eb"
    accent2: str = "#7c3aed"
    accent_bg: str = "#eef4ff"

    # 语义色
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

    # 热力图五档（浅色：从底板灰到深蓝，前两档要能看出区别）
    heat0: str = "#e8ecf1"
    heat1: str = "#b9d4f7"
    heat2: str = "#7faeee"
    heat3: str = "#4a86df"
    heat4: str = "#2563eb"


P = Palette()

# 字体只写一种，别写回退链。
# 写成 '"Microsoft YaHei UI", "Segoe UI", sans-serif' 这种形式时，
# Qt 的字体匹配会去枚举系统字体族（实测 357 个）做逐个比对，
# 首次渲染中文时内存从 61MB 涨到 121MB，其中大部分是字体元数据。
# 只指定一种，命中就停，省下这 60MB。
FONT_UI = "Microsoft YaHei UI"
FONT_MONO = "Consolas"

STYLESHEET = f"""
QWidget {{
    background: {P.bg};
    color: {P.txt};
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

/* 裸 QWidget 当容器时也会继承页面底色，贴在白卡片上就是一块灰。
   统一给透明，需要底色的地方（卡片、面板）各自用 #objectName 明确指定。 */
QWidget#plainPane {{
    background: transparent;
}}
QWidget#plainPane > QWidget {{
    background: transparent;
}}

/* 滚动区：视口和内部容器都保持页面底色，别叠出一层灰 */
QScrollArea {{
    background: {P.bg};
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: {P.bg};
}}
QAbstractScrollArea::viewport {{
    background: {P.bg};
}}
/* 内容区一律不要横向滚动条——宽度不够时该换行，不是让人左右拖 */
QScrollArea QScrollBar:horizontal {{
    height: 0px;
    background: transparent;
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: #d3d9e2;
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: #b9c2cf; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
}}
QScrollBar::handle:horizontal {{
    background: #d3d9e2;
    border-radius: 4px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QPushButton {{
    background: {P.panel};
    border: 1px solid {P.line};
    border-radius: 6px;
    padding: 6px 14px;
    color: {P.txt};
    font-size: 12px;
}}
QPushButton:hover {{
    border-color: {P.accent};
    color: {P.accent};
}}
QPushButton:pressed {{ background: {P.panel2}; }}
QPushButton:disabled {{
    color: {P.dim2};
    border-color: {P.line2};
    background: {P.panel};
}}
QPushButton#primary {{
    background: {P.accent};
    border-color: {P.accent};
    color: #ffffff;
}}
QPushButton#primary:hover {{
    background: #1d4ed8;
    border-color: #1d4ed8;
    color: #ffffff;
}}
QPushButton#primary:disabled {{
    background: #c7d6f5;
    border-color: #c7d6f5;
    color: #ffffff;
}}

QLineEdit, QTextEdit, QPlainTextEdit {{
    background: {P.panel};
    border: 1px solid {P.line};
    border-radius: 6px;
    padding: 7px 11px;
    color: {P.txt};
    selection-background-color: #cfe0ff;
    selection-color: {P.txt};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border-color: {P.accent};
}}

QComboBox {{
    background: {P.panel};
    border: 1px solid {P.line};
    border-radius: 6px;
    padding: 6px 11px;
    color: {P.txt};
}}
QComboBox:hover {{ border-color: {P.accent}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    background: {P.panel};
    border: 1px solid {P.line};
    selection-background-color: {P.accent_bg};
    selection-color: {P.accent};
    color: {P.txt};
    outline: none;
}}

QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{
    width: 15px; height: 15px;
    border: 1px solid #cdd5e0;
    border-radius: 4px;
    background: {P.panel};
}}
QCheckBox::indicator:checked {{
    background: {P.accent};
    border-color: {P.accent};
}}

QProgressBar {{
    background: {P.panel3};
    border: none;
    border-radius: 3px;
    height: 6px;
    text-align: center;
}}
QProgressBar::chunk {{
    background: {P.ok};
    border-radius: 3px;
}}

QToolTip {{
    background: #2b3444;
    color: #ffffff;
    border: none;
    padding: 5px 8px;
    border-radius: 5px;
}}

QMenu {{
    background: {P.panel};
    border: 1px solid {P.line};
    border-radius: 6px;
    padding: 5px;
}}
QMenu::item {{
    padding: 7px 24px 7px 14px;
    border-radius: 4px;
}}
QMenu::item:selected {{ background: {P.accent_bg}; color: {P.accent}; }}
QMenu::separator {{
    height: 1px; background: {P.line}; margin: 5px 8px;
}}

QSplitter::handle {{ background: transparent; }}

QDialog {{ background: {P.bg}; }}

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
QListWidget::item:hover {{ background: {P.panel2}; }}
QListWidget::item:selected {{
    background: {P.accent_bg};
    color: {P.accent};
}}

QMessageBox {{ background: {P.panel}; }}

/* ---------------------------------------------------------------------
 * 局部样式类
 *
 * 实测：200 个控件逐个调 setStyleSheet 要 873ms、多吃 26MB；
 * 同样的外观改用全局样式表 + 按类名匹配，只要 315ms、1MB。
 * setStyleSheet 会让 Qt 把整张样式表重新解析一遍，控件一多就很贵。
 * 所以能走全局表的都走全局表，只有需要动态值（颜色随数据变）的地方
 * 才用 setStyleSheet。
 * ------------------------------------------------------------------- */

QLabel[cls="title"] {{
    color: {P.txt}; font-size: 15px; font-weight: 600;
}}
QLabel[cls="muted"] {{
    color: {P.dim2}; font-size: 10px;
}}
QLabel[cls="dimtext"] {{
    color: {P.dim}; font-size: 11px;
}}
QLabel[cls="strong"] {{
    color: {P.txt}; font-size: 13px; font-weight: 600;
}}
QLabel[cls="pname"] {{
    color: {P.txt}; font-size: 12px;
}}
QLabel[cls="mono"] {{
    color: {P.dim}; font-family: "Consolas"; font-size: 11px;
}}

/* 小圆角标签（OJ / 赛制 / Rated 那种） */
QLabel[chip="oj"] {{
    color: #ffffff; font-size: 9px; font-weight: 700;
    padding: 1px 6px; border-radius: 3px;
}}
QLabel[chip="oj"][oj="luogu"] {{ background: {P.luogu}; }}
QLabel[chip="oj"][oj="cf"] {{ background: {P.cf}; }}

QLabel[chip="plain"] {{
    background: {P.panel2}; color: {P.dim}; font-size: 9.5px;
    padding: 1.5px 7px; border-radius: 3px;
}}
QLabel[chip="rated"] {{
    background: {P.warn_bg}; color: {P.warn}; font-size: 9.5px;
    padding: 1.5px 7px; border-radius: 3px;
}}
QLabel[chip="live"] {{
    background: {P.ok_bg}; color: {P.ok}; font-size: 9.5px;
    padding: 1.5px 7px; border-radius: 3px;
}}

/* 比赛行的外框：两种状态用属性区分，别再逐行拼样式 */
QFrame#contestRow {{
    background: {P.panel};
    border: 1px solid {P.line};
    border-radius: 9px;
}}
QFrame#contestRow:hover {{
    background: {P.panel2};
    border-color: #c7d4e6;
}}
QFrame#contestRow[soon="true"] {{
    border-left: 3px solid {P.warn};
}}
QFrame#contestRow[live="true"] {{
    border-left: 3px solid {P.ok};
}}

/* 题单里的题目行 */
QFrame#problemRow {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {P.line2};
}}
QFrame#problemRow:hover {{ background: {P.panel2}; }}

/* 透明容器，用来包一层布局 */
QWidget[pane="plain"] {{
    background: transparent;
}}
"""
