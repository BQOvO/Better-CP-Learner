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
"""连续纸卡的预览：一整篇稿子，画成一张张白纸往下排。

为什么不是一个 QTextBrowser 装完整篇：那样它是「一大段富文本」，没有
页。要页码、要页与页之间的灰缝、要每页都从纸顶开始排——这都得有一个
真的「一张纸一个控件」的东西才画得出来。

所以这里是 QScrollArea 里竖着堆：**一页一个白纸卡片**，卡片下面是
居中的页码。页从哪来：`mdparser.split_pages` 按行数算，不是人指定的。

几个必须记住的地方：

1. **纸高不写死 A4 比例**。写死就是裁字——代码块一大，一行都塞不下。
   取 `max(A4 比例高, 内容高 + 上下边距)`：内容短就是一张完整的 A4，
   内容长就是一张长一点的纸。宁可纸长，不能丢东西。

2. **纸里的 QTextBrowser 必须关滚动条**。不关的话滚轮滚到纸上会被
   它先吃掉，外面那层再也滚不动——手感像卡住。

3. **纸永远按浅色配色画**。纸是白的，深色主题下也是白的；白纸配
   浅色文字才对，不然是白字白纸。

4. **页数变了才重建卡片**，只是文字变了就原地换内容。一打字就把十几张
   纸全删了重造，滚动位置会跳、还会闪。
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from app.core.mdparser import Page, split_pages
from app.ui import scaling
from app.ui.mdrender import MdView
from app.ui.theme import SIZE, SPACE, P
from app.ui.widgets.layoututil import clear_layout, flush_deletes

# A4 竖着的高宽比。纸**至少**这么高，短内容也有一整张纸的样子。
A4_H_OVER_W = 297.0 / 210.0

# 纸的内边距。宽的那边大一点：正文离纸边太近会显得挤。
PAD_X = 30
PAD_Y = 26

# 纸下面那行页码占多高。
LABEL_H = 18

# 纸左右留出多少桌面。**必须有**：纸撑满整个视口宽度的话，左右看不到
# 一丝底色，一摞纸就读成一整片长条，页跟页的分界只剩上下那道缝。
DESK_PAD = 18


class _PageBlock(QWidget):
    """一张纸 + 下面居中的页码。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("mdPageBlock")
        self.setStyleSheet("QWidget#mdPageBlock { background: transparent; }")

        lay = QVBoxLayout(self)
        # 左右留出桌面：纸不撑满，页的边界四面都看得见。
        lay.setContentsMargins(DESK_PAD, 0, DESK_PAD, 0)
        lay.setSpacing(SPACE.XS)

        self.card = QWidget(self)
        self.card.setObjectName("mdPaper")
        inner = QVBoxLayout(self.card)
        inner.setContentsMargins(PAD_X, PAD_Y, PAD_X, PAD_Y)
        inner.setSpacing(0)

        self.view = MdView(self.card)
        self.view.set_paper(True)
        inner.addWidget(self.view, 1)

        lay.addWidget(self.card)

        self.label = QLabel("")
        self.label.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        self.label.setFixedHeight(LABEL_H)
        lay.addWidget(self.label)

        self.restyle()

    # -- 内容 --------------------------------------------------------------

    def set_text(self, text: str) -> None:
        self.view.set_markdown(text)

    def set_page_number(self, index: int, total: int) -> None:
        self.label.setText(f"{index + 1} / {total}")

    def line_offset(self, local_line: int) -> int:
        """这一页里第 local_line 行离纸顶多远（页面内的像素）。"""
        return self.view.line_offset(local_line)

    def scroll_to_heading(self, anchor: int) -> None:
        self.view.scroll_to_heading(anchor)

    # -- 排版 --------------------------------------------------------------

    def fit(self, width: int) -> int:
        """按宽度把纸撑到该有的高。返回整块（纸 + 页码）的高度。"""
        w = max(160, int(width))
        inner_w = max(1, w - 2 * PAD_X - 2)
        self.view.setFixedWidth(inner_w)
        doc = self.view.document()
        doc.setTextWidth(inner_w)
        content_h = int(doc.size().height()) + 4
        card_h = max(content_h + 2 * PAD_Y + 2, int(w * A4_H_OVER_W))
        self.card.setFixedHeight(card_h)
        total = card_h + SPACE.XS + LABEL_H
        if self.height() != total:
            self.setFixedHeight(total)
        return total

    def restyle(self) -> None:
        # 纸是白的，边框得自己定一个深浅：浅色主题下 `P.line` 本身就很淡，
        # 白纸上再描一条淡线等于没描，纸的轮廓就散了（桌面上看不出边）。
        # 深色主题反着来——那边底是深的，纸自己会跳出来，用主题线色正好。
        from app.ui import theme as t

        border = P.line if t.is_dark() else "#dcdcd6"
        self.card.setStyleSheet(
            f"QWidget#mdPaper {{ background: #ffffff; "
            f"border: 1px solid {border}; border-radius: 2px; }}")
        self.label.setStyleSheet(
            f"color: {P.dim2}; font-size: {SIZE.MICRO}px; "
            f"background: transparent;")
        self.view.restyle()


class PaperView(QScrollArea):
    """一整篇 → 一摞纸。滚轮滚的是这一摞，不是某一张纸。"""

    # 当前落在第几页（从 0 数）
    page_changed = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self._host = QWidget()
        self._host.setObjectName("mdPapers")
        self._host.setStyleSheet(
            "QWidget#mdPapers { background: transparent; }")
        self._lay = QVBoxLayout(self._host)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(SPACE.LG)
        # 底下留一段空，内容比视野短时纸才不会被拉开。
        self._lay.addStretch(1)
        self.setWidget(self._host)

        self._blocks: list[_PageBlock] = []
        self._pages: list[Page] = []
        self._text: Optional[str] = None
        self._laying = False

        # 改宽度要重算每一张纸的高度。resizeEvent 里直接算是可以的，
        # 但算完会改动滚动条，滚动条一变宽度又变——绕一小圈。
        # 用 0ms 的定时器推到事件循环末尾，一圈就收敛了。
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(0)
        self._fit_timer.timeout.connect(self._relayout)

        self.verticalScrollBar().valueChanged.connect(self._on_scrolled)

    # -- 内容 --------------------------------------------------------------

    def set_markdown(self, text: str) -> None:
        if text == self._text:
            return
        self._text = text
        pages = split_pages(text)
        self._pages = pages
        if len(pages) != len(self._blocks):
            self._rebuild(pages)
        else:
            for blk, pg in zip(self._blocks, pages):
                blk.set_text(pg.text)
        total = len(self._blocks)
        for i, blk in enumerate(self._blocks):
            blk.set_page_number(i, total)
        self._relayout()
        self.page_changed.emit(self.current_page())

    def restyle(self) -> None:
        for blk in self._blocks:
            blk.restyle()

    def clear(self) -> None:
        self._text = None
        self._pages = []
        self._rebuild([])

    # -- 对外查询 ----------------------------------------------------------

    def page_count(self) -> int:
        return len(self._blocks)

    def pages(self) -> list[Page]:
        return list(self._pages)

    def current_page(self) -> int:
        """眼下滚到第几页。

        「第几页」按纸顶算：某张纸的顶已经滚过去（或在视野最上面），
        就算翻到它了。找最后一个符合条件的，这样滚到两页之间时
        报的是已经看了一半的那页。
        """
        if not self._blocks:
            return 0
        y = self.verticalScrollBar().value() + 8
        cur = 0
        for i, blk in enumerate(self._blocks):
            if blk.y() <= y:
                cur = i
            else:
                break
        return cur

    def scroll_ratio(self) -> float:
        bar = self.verticalScrollBar()
        mx = bar.maximum()
        return (bar.value() / mx) if mx > 0 else 0.0

    def set_scroll_ratio(self, ratio: float) -> None:
        bar = self.verticalScrollBar()
        mx = bar.maximum()
        if mx <= 0:
            return
        r = max(0.0, min(1.0, float(ratio)))
        bar.setValue(int(round(r * mx)))

    # -- 跳到某处 ----------------------------------------------------------

    def scroll_to_page(self, index: int) -> None:
        if not self._blocks:
            return
        i = max(0, min(int(index), len(self._blocks) - 1))
        self.verticalScrollBar().setValue(self._blocks[i].y())

    def page_of_line(self, line_no: int) -> int:
        """第 line_no 行落在哪一页。"""
        for i, pg in enumerate(self._pages):
            if pg.start_line <= line_no <= pg.end_line:
                return i
        return max(0, len(self._pages) - 1)

    def scroll_to_line(self, line_no: int) -> None:
        """滚到第 line_no 行（不管它在第几页）。"""
        if not self._blocks:
            return
        i = self.page_of_line(line_no)
        blk = self._blocks[i]
        try:
            pg = self._pages[i]
            local = max(0, line_no - pg.start_line)
            off = blk.line_offset(local)
        except (IndexError, AttributeError):  # noqa: BLE001
            off = 0
        self.verticalScrollBar().setValue(
            max(0, blk.y() + PAD_Y + off - SPACE.MD))

    # -- 内部 --------------------------------------------------------------

    def _rebuild(self, pages: list[Page]) -> None:
        clear_layout(self._lay)
        self._blocks = []
        # clear_layout 连底下那个 stretch 一起收走了，这里先补回去再插纸。
        # 少了它，`insertWidget(count - 1, ...)` 就等于往倒数第一张纸
        # **前面**插——第二张纸会跑到第一张上面去，整摞纸的顺序是乱的。
        self._lay.addStretch(1)
        for pg in pages:
            blk = _PageBlock(self._host)
            blk.set_text(pg.text)
            # 插在最后那个 stretch 之前
            self._lay.insertWidget(self._lay.count() - 1, blk)
            self._blocks.append(blk)
        flush_deletes()
        total = len(self._blocks)
        for i, blk in enumerate(self._blocks):
            blk.set_page_number(i, total)
        self._relayout()

    def _relayout(self) -> None:
        if self._laying:
            return
        self._laying = True
        try:
            w = self.viewport().width()
            if w <= 0:
                return
            # 纸自己能用的宽度 = 视口减掉两侧的桌面。直接拿视口宽度去
            # fit，纸会被排得比放它的槽宽一截，右边就被切掉了。
            w = max(160, w - 2 * DESK_PAD)
            bar = self.verticalScrollBar()
            keep = bar.value()
            for blk in self._blocks:
                blk.fit(w)
            # 重排会让总高变，尽量停在原来看的地方
            bar.setValue(keep)
        finally:
            self._laying = False

    def _on_scrolled(self, _value: int) -> None:
        self.page_changed.emit(self.current_page())

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._fit_timer.start(0)

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self._fit_timer.start(0)
