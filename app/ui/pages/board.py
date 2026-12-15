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
"""板子页：平时刷题时翻看板子的只读视图。

跟「模板」页共用同一份内容（`mdpages.load_doc`），但这里没有编辑区——
只是把排好版的纸摊开给人看，带页码、跳页、缩放、标题跳转和页内锚点。
编辑还是去模板页；这边不动正文，也不写库。
"""

from __future__ import annotations

import re
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout,
    QWidget,
)

from app.core import mdpages
from app.core import mdparser as M
from app.ui.paperview import PaperView
from app.ui.state import AppState
from app.ui.theme import RADIUS, SIZE, SPACE, P
from app.ui.widgets.layoututil import clear_layout


class BoardPage(QWidget):
    """只读的板子查看页。"""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._text: Optional[str] = None
        self._pages = []
        self._page = 1
        # 装内容时把「预览滚到第几页」那条通知挡掉：那会儿纸还没排好，
        # 每张纸的 y() 都是 0，current_page() 会报最后一页——页码框一
        # 打开就指着 96/96 的根在这。跟 TemplatesPage 的 _loading 一个意思。
        self._loading = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        panel = QWidget()
        panel.setObjectName("mdPreview")
        panel.setStyleSheet(self._panel_qss())
        self.panel = panel
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(SPACE.XL, SPACE.MD, SPACE.MD, SPACE.MD)
        pv.setSpacing(SPACE.XS)

        head = QHBoxLayout()
        head.setContentsMargins(SPACE.XS, 0, SPACE.SM, 0)
        self.head_label = QLabel("板子 · 只读")
        self.head_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; "
            f"letter-spacing:.6px; background:transparent;")
        head.addWidget(self.head_label)
        head.addStretch(1)

        self.heading_combo = QComboBox()
        self.heading_combo.setToolTip("跳到某个标题")
        self.heading_combo.setFixedWidth(168)
        self.heading_combo.setFixedHeight(22)
        self.heading_combo.setCursor(Qt.PointingHandCursor)
        self.heading_combo.setStyleSheet(self._combo_qss())
        self.heading_combo.activated.connect(self._on_heading_picked)
        head.addWidget(self.heading_combo)
        pv.addLayout(head)

        self.preview = PaperView()
        self.preview.page_changed.connect(self._on_page_changed)
        self.preview.zoom_changed.connect(self._on_zoom_changed)
        self.preview.line_link_clicked.connect(self._jump_to_line)
        self.preview.anchor_link_clicked.connect(self._jump_to_anchor)
        pv.addWidget(self.preview, 1)
        pv.addWidget(self._build_pager())

        outer.addWidget(panel, 1)

        self._load()

    # -- 样子 ------------------------------------------------------------

    @staticmethod
    def _panel_qss() -> str:
        from app.ui import preview_theme as PT
        from app.ui import theme as t

        tn = PT.tone(t.is_dark())
        desk = tn.bg if tn.dark else "#e9e9e6"
        return f"""
            QWidget#mdPreview {{
                background: {desk};
                border: 1px solid {P.line};
                border-radius: {RADIUS.LG}px;
            }}
        """

    @staticmethod
    def _combo_qss() -> str:
        return f"""
            QComboBox {{
                background: transparent;
                border: 1px solid {P.line};
                border-radius: {RADIUS.XS}px;
                color: {P.dim};
                font-size: {SIZE.MICRO}px;
                padding: 0 6px;
            }}
            QComboBox:hover {{ border-color: {P.hover_line}; color: {P.txt}; }}
            QComboBox::drop-down {{ border: none; width: 14px; }}
            QComboBox QAbstractItemView {{
                background: {P.panel};
                border: 1px solid {P.line};
                color: {P.txt};
                selection-background-color: {P.accent_bg};
                selection-color: {P.txt};
                outline: none;
            }}
        """

    def _build_pager(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("mdPager")
        bar.setStyleSheet("QWidget#mdPager { background: transparent; }")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(0, SPACE.XS, 0, 0)
        lay.setSpacing(SPACE.XS)

        self._prev_btn = QPushButton("‹")
        self._prev_btn.setToolTip("上一页")
        self._prev_btn.setCursor(Qt.PointingHandCursor)
        self._prev_btn.setFocusPolicy(Qt.NoFocus)
        self._prev_btn.setFixedSize(24, 22)
        self._prev_btn.setStyleSheet(self._pager_btn_qss())
        self._prev_btn.clicked.connect(lambda: self._goto_page(self._page - 1))
        lay.addWidget(self._prev_btn)

        self.page_spin = QSpinBox()
        self.page_spin.setToolTip("跳到第几页，回车确认")
        self.page_spin.setRange(1, 1)
        self.page_spin.setButtonSymbols(QSpinBox.NoButtons)
        self.page_spin.setAlignment(Qt.AlignCenter)
        self.page_spin.setFixedSize(46, 22)
        self.page_spin.setStyleSheet(self._spin_qss())
        self.page_spin.editingFinished.connect(self._on_page_typed)
        lay.addWidget(self.page_spin)

        self.page_label = QLabel("/ 1")
        self.page_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; "
            f"background:transparent;")
        lay.addWidget(self.page_label)

        self._next_btn = QPushButton("›")
        self._next_btn.setToolTip("下一页")
        self._next_btn.setCursor(Qt.PointingHandCursor)
        self._next_btn.setFocusPolicy(Qt.NoFocus)
        self._next_btn.setFixedSize(24, 22)
        self._next_btn.setStyleSheet(self._pager_btn_qss())
        self._next_btn.clicked.connect(lambda: self._goto_page(self._page + 1))
        lay.addWidget(self._next_btn)

        lay.addStretch(1)

        self._zoom_out_btn = QPushButton("−")
        self._zoom_out_btn.setToolTip("缩小（Ctrl+滚轮也可以）")
        self._zoom_out_btn.setCursor(Qt.PointingHandCursor)
        self._zoom_out_btn.setFocusPolicy(Qt.NoFocus)
        self._zoom_out_btn.setFixedSize(24, 22)
        self._zoom_out_btn.setStyleSheet(self._pager_btn_qss())
        self._zoom_out_btn.clicked.connect(self.preview.zoom_out)
        lay.addWidget(self._zoom_out_btn)

        self.zoom_label = QPushButton("100%")
        self.zoom_label.setToolTip("点一下回到「适应宽度」")
        self.zoom_label.setCursor(Qt.PointingHandCursor)
        self.zoom_label.setFocusPolicy(Qt.NoFocus)
        self.zoom_label.setFixedSize(46, 22)
        self.zoom_label.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: 1px solid transparent;
                color: {P.dim2};
                font-size: {SIZE.MICRO}px;
                padding: 0;
            }}
            QPushButton:hover {{
                color: {P.txt};
                border-color: {P.line};
                border-radius: {RADIUS.XS}px;
            }}
        """)
        self.zoom_label.clicked.connect(self._fit_zoom)
        lay.addWidget(self.zoom_label)

        self._zoom_in_btn = QPushButton("+")
        self._zoom_in_btn.setToolTip("放大（Ctrl+滚轮也可以）")
        self._zoom_in_btn.setCursor(Qt.PointingHandCursor)
        self._zoom_in_btn.setFocusPolicy(Qt.NoFocus)
        self._zoom_in_btn.setFixedSize(24, 22)
        self._zoom_in_btn.setStyleSheet(self._pager_btn_qss())
        self._zoom_in_btn.clicked.connect(self.preview.zoom_in)
        lay.addWidget(self._zoom_in_btn)

        return bar

    @staticmethod
    def _spin_qss() -> str:
        return f"""
            QSpinBox {{
                background: {P.panel};
                border: 1px solid {P.line};
                border-radius: {RADIUS.XS}px;
                color: {P.txt};
                font-size: {SIZE.MICRO}px;
                padding: 0;
            }}
            QSpinBox:hover {{ border-color: {P.hover_line}; }}
            QSpinBox:focus {{ border-color: {P.accent}; }}
        """

    @staticmethod
    def _pager_btn_qss() -> str:
        return f"""
            QPushButton {{
                background: transparent;
                border: 1px solid {P.line};
                border-radius: {RADIUS.XS}px;
                color: {P.dim};
                font-size: 13px;
                padding: 0;
            }}
            QPushButton:hover {{
                background: {P.panel2};
                border-color: {P.hover_line};
                color: {P.txt};
            }}
            QPushButton:disabled {{
                color: {P.line}; border-color: {P.line2};
            }}
        """

    # -- 内容 ------------------------------------------------------------

    def _load(self) -> None:
        text = mdpages.load_doc(self.state.store)
        if text == self._text:
            return
        self._text = text
        self._loading = True
        try:
            self.preview.set_markdown(text)
            self._pages = self.preview.pages()
            self._page = 1
            self._rebuild_pager()
            self._rebuild_headings()
        finally:
            self._loading = False

    def refresh(self) -> None:
        """切到这一页时调：重新读一遍库里的板子。"""
        self._load()
        self.preview.restyle()
        self.panel.setStyleSheet(self._panel_qss())

    def restyle(self) -> None:
        self.panel.setStyleSheet(self._panel_qss())
        self.heading_combo.setStyleSheet(self._combo_qss())
        self.page_spin.setStyleSheet(self._spin_qss())
        self._prev_btn.setStyleSheet(self._pager_btn_qss())
        self._next_btn.setStyleSheet(self._pager_btn_qss())
        self._zoom_out_btn.setStyleSheet(self._pager_btn_qss())
        self._zoom_in_btn.setStyleSheet(self._pager_btn_qss())
        self.head_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; "
            f"letter-spacing:.6px; background:transparent;")
        self.page_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; "
            f"background:transparent;")
        self.preview.restyle()

    # -- 翻页 / 跳转 -----------------------------------------------------

    def _rebuild_pager(self) -> None:
        total = max(1, len(self._pages))
        self._page = min(max(1, self._page), total)
        self.page_spin.blockSignals(True)
        try:
            self.page_spin.setRange(1, total)
            self.page_spin.setValue(self._page)
        finally:
            self.page_spin.blockSignals(False)
        self.page_label.setText(f"/ {total}")
        self._mark_current()

    def _mark_current(self) -> None:
        total = max(1, len(self._pages))
        self.page_spin.blockSignals(True)
        try:
            self.page_spin.setRange(1, total)
            self.page_spin.setValue(self._page)
        finally:
            self.page_spin.blockSignals(False)
        self.page_label.setText(f"/ {total}")
        self._prev_btn.setEnabled(self._page > 1)
        self._next_btn.setEnabled(self._page < total)

    def _goto_page(self, page: int) -> None:
        total = len(self._pages)
        if total <= 0:
            return
        page = max(1, min(int(page), total))
        self.preview.scroll_to_page(page - 1)
        self._page = page
        self._mark_current()

    def _on_page_typed(self) -> None:
        want = int(self.page_spin.value())
        if want != self._page:
            self._goto_page(want)

    def _on_page_changed(self, index: int) -> None:
        if self._loading:
            return
        self._page = int(index) + 1
        self._mark_current()

    def _scroll_to_line(self, line_no: int) -> None:
        """预览滚到第 line_no 行，并把页码条补对。"""
        self.preview.scroll_to_line(int(line_no))
        self._page = self.preview.current_page() + 1
        self._mark_current()

    def _on_zoom_changed(self, _zoom: float) -> None:
        self.zoom_label.setText(f"{self.preview.zoom() * 100:.0f}%")

    def _fit_zoom(self) -> None:
        self.preview.set_zoom(None)
        self.zoom_label.setText(f"{self.preview.zoom() * 100:.0f}%")

    def _rebuild_headings(self) -> None:
        self.heading_combo.blockSignals(True)
        try:
            self.heading_combo.clear()
            items = M.collect_headings((self._text or "").split("\n"))
            if not items:
                self.heading_combo.addItem("（还没有标题）", -1)
                self.heading_combo.setEnabled(False)
                return
            self.heading_combo.setEnabled(True)
            self.heading_combo.addItem("跳到标题…", -1)
            for line_no, level, text in items:
                shown = text if len(text) <= 18 else text[:18] + "…"
                self.heading_combo.addItem(f"{'  ' * (level - 1)}{shown}", line_no)
            self.heading_combo.setCurrentIndex(0)
        finally:
            self.heading_combo.blockSignals(False)

    def _on_heading_picked(self, index: int) -> None:
        line_no = self.heading_combo.itemData(index)
        if line_no is None or line_no < 0:
            return
        self._jump_to_heading_line(int(line_no))

    def _jump_to_line(self, line_no: int) -> None:
        self.preview.scroll_to_line(int(line_no))
        self._page = self.preview.current_page() + 1
        self._mark_current()

    def _jump_to_heading_line(self, line_no: int) -> None:
        """跳到标题：跟模板页一样按**标题文字**在版面上定位，不按行号。"""
        text = self._text or ""
        lines = text.split("\n")
        want = ""
        if 0 <= line_no < len(lines):
            m = M._HEADING_RE.match(lines[line_no])
            if m:
                want = m.group(2).strip()
                want = re.sub(r"\s+#+\s*$", "", want).strip()
        self.preview.scroll_to_heading_text(want, line_no)
        self._page = self.preview.current_page() + 1
        self._mark_current()

    def _jump_to_anchor(self, name: str) -> None:
        name = (name or "").strip()
        if not name:
            return
        text = self._text or ""
        line_no = M.anchor_line(text, name)
        if line_no < 0:
            return
        lines = text.split("\n")
        j = line_no + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and lines[j].lstrip().startswith("#"):
            self._jump_to_heading_line(j)
            return
        self._jump_to_line(line_no)
