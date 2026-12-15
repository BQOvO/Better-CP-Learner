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

所以这里是一摞白纸：**一页一个白纸卡片**，卡片下面是
居中的页码。页从哪来：`app.ui.paginate.measured_pages` 按真实排版高度切，
不是人指定的。

几个必须记住的地方：

1. **纸的大小以 A4 为基准，跟 PDF 同一套边距**。所见即所得就是这个意思：
   屏幕上这张纸的版心宽度、上下留白、页脚位置，跟 `pdfexport.py` 打出来
   的那张完全一致。窗口窄了**不出横向滚动条**，而是整张纸等比缩小
   （`set_zoom`）——横着拖来拖去看一页纸，用起来比缩小难受得多。
   缩放是「字号、间距、纸的像素尺寸一起乘」：同一份 HTML、同一串 px
   全部按系数缩，排版相对关系一个都不变，还是能选中、能滚。默认跟着
   窗口自动适应，也可以 Ctrl+滚轮手动放大看细节。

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
    QFrame, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel,
    QScrollArea, QVBoxLayout, QWidget,
)

from app.core.mdparser import Page
from app.ui import paginate, scaling
from app.ui.mdrender import MdView
from app.ui.theme import SIZE, SPACE, P
from app.ui.widgets.layoututil import clear_layout, flush_deletes

# A4 在 96dpi 下的像素尺寸：210mm × 297mm。这是**一比一**的基准，
# 屏幕上实际画的尺寸 = 这个数 × 当前缩放（见 PaperView.set_zoom）。
PAPER_W = 794
PAPER_H = 1123

# 纸的内边距，一点一点对着 pdfexport.py 的页边距算出来的：
# 左右 18mm → 68px，上 16mm → 60px，下 20mm → 76px。
PAD_X = 68
PAD_TOP = 60
PAD_BOTTOM = 76

# 页脚带。PDF 把正文区底边往上让出 10mm 画页码（38px），正文排到那儿
# 就停。屏幕上也留出同样高度的一条带子，页码落在带子中间——这样屏幕
# 上正文在哪里断，打印出来就在哪里断。
FOOT_H = 38

# 纸里页码的灰。跟 pdfexport.FOOTER_GRAY 是同一个值，别改一边不改另一
# 边——屏幕上看到的那行灰就是画到纸上的那行灰。
PDF_FOOTER_GRAY = "#9a9a9a"

# 纸左右留出多少桌面。**必须有**：纸撑满整个视口宽度的话，左右看不到
# 一丝底色，一摞纸就读成一整片长条，页跟页的分界只剩上下那道缝。
DESK_PAD = 18

# 版心（96dpi 逻辑像素）：跟 pdfexport / paginate 是同一组数。
BODY_W = PAPER_W - 2 * PAD_X
BODY_H = PAPER_H - PAD_TOP - PAD_BOTTOM - FOOT_H

# 缩放的上下限。再小字就糊成一团，再大一张纸要拖很久才看完。
MIN_ZOOM = 0.3
MAX_ZOOM = 2.0


class _PaperGraphicsView(QGraphicsView):
    """承载 1:1 纸面的图形视图。

    只负责「把整张纸按 scale 缩放显示」。滚轮要放给外面的 QScrollArea，
    否则滚到纸上会被它自己的滚动条吃掉（跟内嵌 QTextBrowser 的坑一样）。
    鼠标要放进去：纸里的文字要能选中、链接要能点。
    """

    def __init__(self, scene, parent=None) -> None:
        super().__init__(scene, parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QGraphicsView { background: #ffffff; border: none; }")
        self.setInteractive(True)
        # 每个场景单位 = 96dpi 版面的 1px；transform 只负责整张缩放。
        self.setResizeAnchor(QGraphicsView.NoAnchor)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)

    def wheelEvent(self, e) -> None:  # noqa: N802
        # 不接滚轮，交给外面那层 QScrollArea；纸自己是 1:1 不滚动的。
        e.ignore()


class _PageBlock(QWidget):
    """一张 A4 纸，纸里印着自己的页码，跟导出的 PDF 逐像素对得上。

    纸上的内容**永远按 1:1 的 96dpi 基准排版**（跟 PDF 同一个 QTextDocument
    尺寸、同一个字号），缩放和 PDF 的 `painter.scale(DPI/96)` 一样，是
    显示层的变换（QGraphicsView.setTransform）。不这样做的时候，缩放会
    把字号 13.4→11 取整、版心宽跟着取整，代码行重新折行，一张纸能凭空
    长到 1088px——再怎么调分页也跟 PDF 对不上。现在布局只有一份，放大
    缩小只是把它整张拉大拉小。
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("mdPageBlock")
        self.setStyleSheet("QWidget#mdPageBlock { background: transparent; }")

        # 当前纸的缩放。1.0 = 794×1123 一比一。
        self._scale = 1.0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(SPACE.XS)

        # 纸卡片里面是「1:1 的 PDF 版面」，显示层按 scale 整张变换。
        # QGraphicsProxyWidget 托管 MdView：控件本身仍是 1:1 逻辑尺寸，
        # 所以能选中、能复制，QTextBrowser 的链接信号也照常能接。
        self.card = QWidget(self)
        self.card.setObjectName("mdPaper")

        self.view = MdView()
        self.view.set_paper(True)
        # 纸内容不随界面缩放变字号：跟 PDF 完全同一套。
        self.view.setFixedWidth(PAPER_W - 2 * PAD_X)

        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(0, 0, PAPER_W, PAPER_H)
        self.proxy = self.scene.addWidget(self.view)
        self.proxy.setPos(PAD_X, PAD_TOP)

        self.gv = _PaperGraphicsView(self.scene, self.card)
        self.gv.setStyleSheet("QGraphicsView { background: #ffffff; border: none; }")
        self.gv.setInteractive(True)
        # 纸内容不跟随界面缩放：跟 PDF 完全同一套 1:1 版面。
        self.view.set_zoom(1.0)
        # 滚轮：纸里的 QGraphicsView 会把 wheel 吃掉（它是 QAbstractScrollArea），
        # 外面的 QScrollArea 就再也滚不动。装个事件过滤器把它转给外面。
        self.view.installEventFilter(self)
        self.view.viewport().installEventFilter(self)

        # 纸里的页码。打印出来的 A4 上就印在这个位置，所以纸上也得有——
        # 不然「所见即所得」到此为止，纸上有、屏幕没有。
        self.foot = QLabel("", self.card)
        self.foot.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        self.foot.setStyleSheet(
            f"color: {PDF_FOOTER_GRAY}; background: transparent;")

        # 纸是定宽的，视口比它宽的时候得**居中**。
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addStretch(1)
        row.addWidget(self.card)
        row.addStretch(1)
        lay.addLayout(row)

        # 纸**下面**不再挂一行页码。查看区底下那条栏已经报了「3 / 12」，
        # 纸里也印着「3」——纸下面再来一条，同一个数字说三遍。
        # 这一摞纸之间只留 SPACE.XS 那道缝。

        self.set_scale(1.0)
        self.restyle()

    def _outer_scroll(self):
        p = self.parent()
        while p is not None:
            if hasattr(p, "verticalScrollBar") and hasattr(p, "viewport"):
                return p
            p = p.parent()
        return None

    def eventFilter(self, obj, ev):  # noqa: N802
        if ev.type() == ev.Type.Wheel and obj in (self.view, self.view.viewport()):
            sp = self._outer_scroll()
            if sp is not None:
                # 把滚轮事件原样转给外层滚动区（坐标转过去，方向不变）。
                from PySide6.QtGui import QWheelEvent
                pos = sp.viewport().mapFromGlobal(ev.globalPosition().toPoint())
                ev2 = QWheelEvent(
                    pos, sp.viewport().mapToGlobal(pos), ev.pixelDelta(),
                    ev.angleDelta(), ev.buttons(), ev.modifiers(),
                    ev.phase(), ev.inverted())
                sp.wheelEvent(ev2)
                return True
        return super().eventFilter(obj, ev)

    # -- 内容 --------------------------------------------------------------

    def set_page(self, page: Page, text: str) -> None:
        # 给的是切好页、目录条目已经填好的块——而不是原始文本再解析一遍。
        # 整篇另解析的话 `[TOC]` 那一页只看得到它自己，全篇的标题和页码
        # 就都没了（mdparser._fill_toc 填的正是这份 blocks）。
        self.view.set_blocks(page.blocks, text)

    def set_text(self, text: str) -> None:
        self.view.set_markdown(text)

    def set_page_number(self, index: int, total: int) -> None:
        # 纸里那个只写数字，跟 PDF 的页脚一致（见 pdfexport._draw_footer）。
        self.foot.setText(str(index + 1))

    def line_offset(self, local_line: int) -> int:
        """这一页里第 local_line 行离纸顶多远（显示层的像素）。"""
        return int(round(self.view.line_offset(local_line) * self._scale))

    def heading_offset(self, text: str) -> Optional[int]:
        """按标题文字找它在这一页版面里的 y 坐标（显示层的像素）。"""
        off = self.view.heading_offset(text)
        return None if off is None else int(round(off * self._scale))

    def scroll_to_heading(self, anchor: int) -> None:
        self.view.scroll_to_heading(anchor)

    # -- 缩放 --------------------------------------------------------------

    def scale(self) -> float:
        return self._scale

    def set_scale(self, scale: float) -> None:
        """换一个缩放系数。

        只动显示层：场景坐标永远是 1:1 的 A4（794×1123），控件固定为
        794·s × 1123·s 的像素尺寸，再把 QGraphicsView 的变换设成 s。
        内容一个像素都不重新排版——跟 PDF 的 `painter.scale(DPI/96)`
        是同一种缩放。
        """
        s = max(MIN_ZOOM, min(MAX_ZOOM, float(scale)))
        self._scale = s

        w = max(80, int(round(PAPER_W * s)))
        h = max(100, int(round(PAPER_H * s)))
        self.card.setFixedSize(w, h)
        # 边框 1px 的地方让出来，纸面贴进卡片内侧。
        self.gv.setFixedSize(max(1, w - 2), max(1, h - 2))
        self.gv.move(1, 1)
        self.gv.resetTransform()
        self.gv.scale(s, s)
        self.gv.horizontalScrollBar().setValue(0)
        self.gv.verticalScrollBar().setValue(0)
        # 页码的位置跟 PDF 页脚同一条带：从底边往上 FOOT_H（10mm）。
        # 它也在显示层，跟着 s 缩。
        inner_w = w - 2 * int(round(PAD_X * s))
        self.foot.setFixedWidth(max(1, inner_w))
        self.foot.setFixedHeight(max(10, int(round(FOOT_H * s))))
        self.foot.move(int(round(PAD_X * s)),
                       max(0, h - int(round(PAD_BOTTOM * s))
                           - int(round(FOOT_H * s))))
        self.foot.setStyleSheet(
            f"color: {PDF_FOOTER_GRAY}; "
            f"font-size: {max(6, round(SIZE.MICRO * s))}px; "
            f"background: transparent;")

    # -- 排版 --------------------------------------------------------------

    def fit(self, width: int) -> int:
        """摆好这张纸，返回整块的高度。"""
        s = self._scale
        paper_w = max(80, int(round(PAPER_W * s)))
        paper_h = max(100, int(round(PAPER_H * s)))
        # 1:1 版面量出来必须装得进纸（分页就是按这个切的）。装不下也不
        # 截字：卡片跟着长——但正常页不该发生，发生就是分页那边算漏了。
        doc = self.view.document()
        content_h = int(doc.size().height()) + 2
        view_h = max(BODY_H, content_h)
        if self.view.height() != view_h:
            self.view.setFixedSize(BODY_W, view_h)
        need_h = PAD_TOP + view_h + PAD_BOTTOM + FOOT_H
        card_h = paper_h if view_h <= BODY_H else int(round(need_h * s))
        card_h = max(paper_h, card_h)
        if card_h != paper_h:
            self.card.setFixedSize(paper_w, card_h)
            self.gv.setFixedSize(max(1, paper_w - 2), max(1, card_h - 2))
            self.scene.setSceneRect(0, 0, PAPER_W, max(PAPER_H, need_h))
            self.foot.move(int(round(PAD_X * s)),
                           max(0, card_h - int(round(PAD_BOTTOM * s))
                               - int(round(FOOT_H * s))))
        # 纸比视野窄的时候整块撑满，让布局把它居中；比视野宽就撑到
        # 纸宽 + 两侧桌面，横向滚动条才有东西可滚。
        need = max(int(width), paper_w + 2 * DESK_PAD)
        total = card_h
        if self.width() != need or self.height() != total:
            self.setFixedSize(need, total)
        return total

    def restyle(self) -> None:
        from app.ui import theme as t

        border = P.line if t.is_dark() else "#dcdcd6"
        self.card.setStyleSheet(
            f"QWidget#mdPaper {{ background: #ffffff; "
            f"border: 1px solid {border}; border-radius: 2px; }}")
        self.view.restyle()


class PaperView(QScrollArea):
    """一整篇 → 一摞纸。滚轮滚的是这一摞，不是某一张纸。

    横向：纸默认按窗口宽度**等比缩放**，缩到整张纸看得见，不出横向
    滚动条。谁真想凑近看细节，Ctrl+滚轮放大（那时候才会横着拖）。
    """

    # 当前落在第几页（从 0 数）
    page_changed = Signal(int)
    # 缩放变了（自动适应或手动），参数是新的系数
    zoom_changed = Signal(float)
    # 点了 `[TOC]` 里某一条：带出全局行号（从 0 数）
    line_link_clicked = Signal(int)
    # 点了手写目录里的自定义锚点（`[快读](#item-1-1)`）：带出锚点名
    anchor_link_clicked = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        # 平时纸是缩到刚刚好的，不会横着溢出去；只有手动放大到超过
        # 视口宽度才需要拖。所以是 AsNeeded 而不是永远开着。
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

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

        # 缩放。`_manual` 是用户自己定的（Ctrl+滚轮），非 None 时就不再
        # 跟着窗口自动适应了——不然他刚放大，窗口一动就弹回去。
        self._zoom = 1.0
        self._manual: Optional[float] = None

        # 改宽度要重算每一张纸的高度。resizeEvent 里直接算是可以的，
        # 但算完会改动滚动条，滚动条一变宽度又变——绕一小圈。
        # 用 0ms 的定时器推到事件循环末尾，一圈就收敛了。
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(0)
        self._fit_timer.timeout.connect(self._relayout)

        self.verticalScrollBar().valueChanged.connect(self._on_scrolled)

    # -- 缩放 --------------------------------------------------------------

    def zoom(self) -> float:
        return self._zoom

    def set_zoom(self, zoom: Optional[float]) -> None:
        """定缩放。传 None 表示「跟着窗口自动适应」。

        自动适应算的是「A4 缩到刚好塞进视口宽度」的那个系数，再留一
        点点桌面（两侧加起来约 24px），纸的边才看得出来。
        """
        self._manual = None if zoom is None else max(MIN_ZOOM, min(MAX_ZOOM,
                                                                  float(zoom)))
        self._apply_zoom()
        self._relayout()

    def zoom_in(self) -> None:
        self._step_zoom(1.1)

    def zoom_out(self) -> None:
        self._step_zoom(1 / 1.1)

    def _step_zoom(self, factor: float) -> None:
        self.set_zoom(self._zoom * factor)

    def _auto_zoom(self) -> float:
        """让整张纸刚好塞进视口宽度的缩放。

        留的是**基准**桌面宽度（2×DESK_PAD），不是缩放后的——纸算出来的
        宽乘上缩放，再把桌面也按同一系数乘一遍，两边加起来的余量刚好
        少一点点，横向滚动条就不会冒出来。以前按 12px 硬留，结果自动
        适应之后还差二十几像素，底下莫名其妙多一条横向条。
        """
        avail = self.viewport().width() - 2 * DESK_PAD - 2
        if avail <= 40:
            return 1.0
        return max(MIN_ZOOM, min(MAX_ZOOM, avail / float(PAPER_W)))

    def _apply_zoom(self) -> None:
        z = self._manual if self._manual is not None else self._auto_zoom()
        z = max(MIN_ZOOM, min(MAX_ZOOM, z))
        if abs(z - self._zoom) > 1e-4:
            self._zoom = z
            for blk in self._blocks:
                blk.set_scale(z)
            self.zoom_changed.emit(z)
        elif not self._blocks:
            self._zoom = z

    def wheelEvent(self, e) -> None:  # noqa: N802
        # Ctrl+滚轮缩放，跟浏览器、编辑器一个手势。
        if e.modifiers() & Qt.ControlModifier:
            dy = e.angleDelta().y()
            if dy:
                self._step_zoom(1.1 if dy > 0 else 1 / 1.1)
                e.accept()
                return
        super().wheelEvent(e)

    # -- 内容 --------------------------------------------------------------

    def set_markdown(self, text: str) -> None:
        if text == self._text:
            return
        self._text = text
        pages = paginate.measured_pages(text)
        self._pages = pages
        if len(pages) != len(self._blocks):
            self._rebuild(pages)
        else:
            for blk, pg in zip(self._blocks, pages):
                blk.set_page(pg, pg.text)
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
        """第 line_no 行落在哪一页。

        行号区间是左闭右开 [start_line, end_line)，分页时相邻两页在
        边界那一行上是「上一页的 end_line == 下一页的 start_line」。
        这里必须用 `<`：用 `<=` 的话边界行会先撞上上一页，锚点正好
        贴在页首时就会翻到前一页去（跳到 item-5-1 落到 50 页尾的根）。
        """
        for i, pg in enumerate(self._pages):
            if pg.start_line <= line_no < pg.end_line:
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
            off = blk.line_offset(max(int(line_no), pg.start_line))
        except (IndexError, AttributeError):  # noqa: BLE001
            off = 0
        self.verticalScrollBar().setValue(
            max(0, blk.y() + int(round(PAD_TOP * blk.scale())) + off
                - SPACE.MD))

    def line_y(self, line_no: int) -> int:
        """第 line_no 行在整摞纸里的绝对 y（像素，从第一张纸顶算起）。"""
        if not self._blocks:
            return 0
        i = self.page_of_line(line_no)
        blk = self._blocks[i]
        try:
            off = blk.line_offset(max(0, int(line_no)))
        except (IndexError, AttributeError):  # noqa: BLE001
            off = 0
        return blk.y() + int(round(PAD_TOP * blk.scale())) + off

    def line_visible(self, line_no: int, top_margin: int = 8,
                     bottom_margin: int = 24) -> bool:
        """这一行眼下在预览的视野里吗。"""
        if not self._blocks:
            return True
        y = self.line_y(line_no)
        bar = self.verticalScrollBar()
        top = bar.value()
        h = self.viewport().height()
        if h <= 0:
            return True
        return top + top_margin <= y <= top + h - bottom_margin

    def ensure_line_visible(self, line_no: int) -> bool:
        """把这一行留在预览视野里：本来就在就不动，出去了才滚。

        出去的那一行放到视野偏下（写的时候光标往下走，把新内容
        摆在眼前而不是顶到最上面）或偏上（光标往上翻回去）。
        返回有没有真的滚。
        """
        if not self._blocks:
            return False
        y = self.line_y(line_no)
        bar = self.verticalScrollBar()
        top = bar.value()
        h = self.viewport().height()
        if h <= 0:
            return False
        if top + 8 <= y <= top + h - 24:
            return False
        if y < top + 8:
            target = y - int(h * 0.2)
        else:
            target = y - int(h * 0.78)
        bar.setValue(max(0, target))
        return True

    def center_line(self, line_no: int, ratio: float = 0.78) -> None:
        """无条件把第 line_no 行放到视野偏下（默认 78% 处）。

        跟 ensure_line_visible 的区别：那个是「看见就不动」，
        重排 / 切页之后同一个像素已经不是同一行了，必须无条件对齐一次。
        """
        if not self._blocks:
            return
        h = self.viewport().height()
        if h <= 0:
            return
        y = self.line_y(line_no)
        r = max(0.1, min(0.9, float(ratio)))
        self.verticalScrollBar().setValue(max(0, y - int(h * r)))

    def sync_line(self, line_no: int, ratio: float = 0.78,
                  tol: int = 10) -> bool:
        """把第 line_no 行摆到预览视口高度 ratio 的位置。

        跟 `ensure_line_visible` 不一样：那个是「在视野里就不动」，光标
        已经挪到某页最下方了，右边还停在页中间——看着像跟了，其实没
        对上。这里按同一个相对高度对齐：编辑区光标在屏底多少，预览里
        这一行就在屏底多少；差的不到 tol 像素就懒得动，免得每敲一字
        右边都抖。返回有没有真的滚。
        """
        if not self._blocks:
            return False
        h = self.viewport().height()
        if h <= 0:
            return False
        y = self.line_y(line_no)
        r = max(0.03, min(0.95, float(ratio)))
        target = max(0, y - int(h * r))
        bar = self.verticalScrollBar()
        if abs(bar.value() - target) <= tol:
            return False
        bar.setValue(target)
        return True

    def follow_line(self, line_no: int, tol: int = 6) -> bool:
        """把预览对齐到光标所在的那张纸（而不是硬把这一行钉在屏底）。

        光标联动以前只按「光标行的相对高度」摆位置：光标贴着编辑区
        底边时，右边也把那一行放到视口最底（95% 处）——那一行本身
        是「跟上了」，可它下面的半页被屏幕裁掉，等于没看到。这里换
        成两层保底：

        1. 光标所在的那张纸整页放得进视口：优先让整页都在视野里
           （已经整页可见就不动，否则把纸摆到视口中央）。用户在写
           哪一页，右边就完整看到哪一页。
        2. 那张纸比视口还高（自动切页切出来的长段代码 / 长表）：
           保证光标行落在视口中部偏上（约 45% 处）——它下面还有
           一半多的屏幕显示后续内容；行已经在视口中段就不动，免得
           每敲一字右边都抖。

        返回有没有真的滚。
        """
        if not self._blocks:
            return False
        h = self.viewport().height()
        if h <= 0:
            return False
        bar = self.verticalScrollBar()
        top = bar.value()
        i = self.page_of_line(line_no)
        blk = self._blocks[i]
        page_top = blk.y()
        page_h = blk.height()
        # 1) 整页装得下：整页可见优先
        if page_h <= h:
            # 用实际纸张卡片（含上下边距）的几何，不要只看纸顶 y——
            # 高出来的那部分 (page_h > card 高) 是卡片下沿，屏幕裁掉的
            # 正是它。以前只比 y 到 y+page_h，把卡片的多余高度漏了。
            card_top = blk.y()
            card_bot = card_top + page_h
            if top <= card_top and card_bot <= top + h:
                return False
            target = max(0, card_top - (h - page_h) // 2)
            if abs(top - target) <= tol:
                return False
            bar.setValue(target)
            return True
        # 2) 页比视口高：光标行放在中段（下面留一半多）
        # 先看「整张卡片是否有一部分被裁」——比视口高的纸永远裁，
        # 那就只要求卡片顶部在视野里、光标行在中段偏上，保证下面
        # 至少还能看到那行往下的一大截，而不是贴着底边被切掉。
        y = self.line_y(line_no)
        lo = top + int(h * 0.15)
        hi = top + int(h * 0.72)
        if lo <= y <= hi:
            return False
        target = max(0, y - int(h * 0.45))
        if abs(top - target) <= tol:
            return False
        bar.setValue(target)
        return True

    def scroll_to_heading_text(self, text: str, line_no: int = -1) -> None:
        """滚到标题「text」——按标题文字在版面上定位，不是按行号。

        源文本行号跟 Qt 文档块号差着空行和 `<a id>` 这些不占块
        的东西，同行号去查会偏到标题下面几行去。所以就地问这一页的
        版面：「这个标题文字在哪儿」，找不到再退回按行号估。
        """
        if not self._blocks:
            return
        i = self.page_of_line(line_no) if line_no >= 0 else 0
        blk = self._blocks[i]
        off = blk.heading_offset(text) if text else None
        if off is None and line_no >= 0:
            self.scroll_to_line(line_no)
            return
        if off is None:
            off = 0
        top = blk.y() + int(round(PAD_TOP * blk.scale()))
        # 标题要是落在纸页上半截，直接滚到页顶就行——别为了把标题顶到
        # 视野最上面，把这一页的前文也截掉，看着像「跳错页」。
        if off <= 80:
            self.verticalScrollBar().setValue(max(0, blk.y()))
            return
        self.verticalScrollBar().setValue(max(0, top + int(off) - SPACE.MD * 2))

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
            # 新造的纸是 1.0，得立刻跟上当前缩放——否则重建的那一下
            # 会看到一摞「原尺寸纸」闪过去。
            blk.set_scale(self._zoom)
            blk.set_page(pg, pg.text)
            # 目录里点一条：转给外面，由模板页翻页并把光标带过去。
            blk.view.line_link_clicked.connect(self.line_link_clicked)
            blk.view.anchor_link_clicked.connect(self.anchor_link_clicked)
            # 插在最后那个 stretch 之前
            self._lay.insertWidget(self._lay.count() - 1, blk)
            # 新造的控件默认是藏着的，布局会跳过隐藏控件——不 show 出来，
            # 这张纸的 y() 就一直报 0，紧接着按行定位会把预览拽回第一页。
            blk.show()
            self._blocks.append(blk)
        flush_deletes()
        total = len(self._blocks)
        for i, blk in enumerate(self._blocks):
            blk.set_page_number(i, total)
        # 刚重建时布局要等事件循环才把每张纸摆到位，每张纸的 y() 还报 0。
        # 紧接着按行定位（打字 → 重排 → 对齐光标行）拿到的是 0，预览就
        # 被一把拽回第一页。这里当场把布局算一遍，几何立刻是真的。
        self._relayout()

    def _relayout(self) -> None:
        if self._laying:
            return
        self._laying = True
        try:
            w = self.viewport().width()
            if w <= 0:
                return
            bar = self.verticalScrollBar()
            keep = bar.value()
            # 先定缩放，再按缩放后的纸算高度——顺序反过来的话，纸是
            # 上一轮的尺寸，总共高就估错，滚动条会跳一下。
            self._apply_zoom()
            for blk in self._blocks:
                blk.fit(w)
            # 布局默认要等事件循环才把每张纸挪到位；在那之前 blk.y()
            # 全是 0，紧接着的“按行定位”就会算出一个贴着顶的坐标，
            # 把预览一把拽回第一页。这里当场激活一次，几何立刻是真的。
            self._lay.activate()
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
