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

深色主题，跟 DSH 保持一致。所有颜色集中在这里，改主题只改这一处。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    bg: str = "#0f1319"
    panel: str = "#161c24"
    panel2: str = "#1c2430"
    panel3: str = "#212b38"
    line: str = "#26303d"
    line2: str = "#1e2732"
    txt: str = "#e6edf5"
    dim: str = "#7d8b9c"
    dim2: str = "#556273"
    accent: str = "#4fc3f7"
    accent2: str = "#7c5cff"
    ok: str = "#3ddc97"
    warn: str = "#ffb454"
    bad: str = "#ff6b6b"
    re: str = "#c78cf0"
    luogu: str = "#2f9bdc"
    cf: str = "#e0674b"

    # 热力图五档
    heat0: str = "#1a222c"
    heat1: str = "#1e4d5c"
    heat2: str = "#2a8a9e"
    heat3: str = "#3fb8ce"
    heat4: str = "#6ee0f0"


P = Palette()

FONT_UI = '"Microsoft YaHei UI", "Segoe UI", sans-serif'
FONT_MONO = "Consolas, monospace"

STYLESHEET = f"""
QWidget {{
    background: {P.bg};
    color: {P.txt};
    font-family: {FONT_UI};
    font-size: 13px;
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
    background: {P.panel3};
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: {P.dim2}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
}}
QScrollBar::handle:horizontal {{
    background: {P.panel3};
    border-radius: 4px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QPushButton {{
    background: {P.panel2};
    border: 1px solid {P.line};
    border-radius: 7px;
    padding: 6px 14px;
    color: {P.txt};
    font-size: 12px;
}}
QPushButton:hover {{
    border-color: {P.accent};
    color: {P.accent};
}}
QPushButton:pressed {{ background: {P.panel3}; }}
QPushButton:disabled {{
    color: {P.dim2};
    border-color: {P.line2};
}}
QPushButton#primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #2a6b8a, stop:1 #3a4d9e);
    border-color: #3a7b9e;
}}
QPushButton#primary:hover {{ color: #fff; border-color: {P.accent}; }}

QLineEdit, QTextEdit, QPlainTextEdit {{
    background: {P.panel};
    border: 1px solid {P.line};
    border-radius: 7px;
    padding: 7px 11px;
    color: {P.txt};
    selection-background-color: {P.accent};
    selection-color: #0b0f14;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border-color: {P.accent};
}}

QComboBox {{
    background: {P.panel};
    border: 1px solid {P.line};
    border-radius: 7px;
    padding: 6px 11px;
    color: {P.txt};
}}
QComboBox:hover {{ border-color: {P.accent}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    background: {P.panel2};
    border: 1px solid {P.line};
    selection-background-color: {P.panel3};
    color: {P.txt};
    outline: none;
}}

QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{
    width: 15px; height: 15px;
    border: 1px solid {P.line};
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
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {P.ok}, stop:1 #7ad9a0);
    border-radius: 3px;
}}

QToolTip {{
    background: {P.panel2};
    color: {P.txt};
    border: 1px solid {P.line};
    padding: 5px 8px;
    border-radius: 5px;
}}

QMenu {{
    background: {P.panel2};
    border: 1px solid {P.line};
    border-radius: 7px;
    padding: 5px;
}}
QMenu::item {{
    padding: 7px 24px 7px 14px;
    border-radius: 5px;
}}
QMenu::item:selected {{ background: {P.panel3}; }}
QMenu::separator {{
    height: 1px; background: {P.line2}; margin: 5px 8px;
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
    border-radius: 6px;
    margin-bottom: 1px;
}}
QListWidget::item:hover {{ background: {P.panel2}; }}
QListWidget::item:selected {{
    background: rgba(79,195,247,.13);
    color: {P.accent};
}}
"""
