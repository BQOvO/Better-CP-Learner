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
"""把解析出来的 Markdown 画成预览。

为什么不用 QTextBrowser.setMarkdown()：它生成的字符格式颜色写死成黑色，
`document().setDefaultStyleSheet()` 对它**完全不生效**——实测字符格式里
前景色永远是 #000000，深色主题下就是黑字黑底，什么都看不见。

改成自己生成 HTML 再 setHtml()：QTextDocument 的 HTML 解析器认内联
`style="color:..."`，这样每段颜色都能跟着配色走。

整条链路：

    mdparser.parse()  ->  Block 列表  ->  render_html()  ->  QTextBrowser

排版和配色按 Plume / vitesse 那套来（见 app/ui/preview_theme.py），
低饱和的自然色系，不是高饱和蓝紫。

Qt 富文本有几个必须绕开的坑，写在对应代码旁边：
  - div 上的 border-left 被完全忽略（引用块改用表格画竖线）
  - border-radius 对表格单元格不生效（代码块靠两层底色差做卡片感）
  - <pre> 默认 nowrap，长行会被裁掉（必须 white-space:pre-wrap）
"""

from __future__ import annotations

import contextlib
import html as _html
from typing import Optional

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import QTextBrowser, QWidget

from app.core import mdparser as M
from app.core.mdparser import (
    BOLD, CODE, HIGHLIGHT, ITALIC, STRIKE, UNDERLINE, Block, Page, Span,
)
from app.ui import preview_theme as PT
from app.ui import scaling

# 版心
BODY_PX = 13.4
MONO_PX = 12.2

# 标题字号，按级别。Plume 的标题层级拉得比较开，一级明显大。
HEAD_PX = {1: 26, 2: 20.5, 3: 16.5, 4: 14.6, 5: 13.4, 6: 13.0}

# 「强制浅色」的嵌套深度。
#
# 为什么不用参数一路传下去：`_tone()` 被 `_render_block`、`_inline`、
# `_render_table`、`_code_html` 全都要调，加个参数就是改四五个签名、
# 每个调用点都得传——漏一处就是那段还是深色，画在纸上像块疤。
# 用一个模块级的计数器 + 上下文管理器，调用点一处都不用动。
_FORCE_LIGHT = 0

# 纸的缩放。预览那一栏窄的时候把整张纸等比缩下来，而不是出横向滚动条。
#
# 为什么不缩放控件、非要改字号：Qt 的 QWidget 没有变换矩阵，真要「画小一点」
# 只有截成图或者塞进 QGraphicsScene 缩放——前者字一放大就糊，后者选不中
# 文字、滚轮也不好管。改字号是同一份 HTML、同一串 px 全乘一个系数，
# 排版相对关系一个都不变（行宽、段距、代码块的边距都是按比例缩的），
# 所以看起来就是「整张纸缩小了」，还是能选、能滚。
_ZOOM = 1.0

# 「纸面绝对缩放」：纸张预览和 PDF 都按 96dpi 的 A4 实物尺寸排版，
# 不能被界面缩放（scaling.current）改字号——不然同一个文件在缩小过的
# 界面里排出来跟打印出来的不是同一套行。这个开关打开时 `_q()` 只认
# paper_zoom，不乘界面缩放。
_ABSOLUTE = 0


@contextlib.contextmanager
def paper_zoom(zoom: float):
    """在这个 with 里面渲染的东西，所有尺寸再乘一个缩放系数。"""
    global _ZOOM
    prev = _ZOOM
    _ZOOM = max(0.05, float(zoom))
    try:
        yield
    finally:
        _ZOOM = prev


@contextlib.contextmanager
def absolute_paper():
    """纸面按 96dpi 实物尺寸排版，忽略界面缩放（预览/PDF 共用）。"""
    global _ABSOLUTE
    _ABSOLUTE += 1
    try:
        yield
    finally:
        _ABSOLUTE -= 1


def _q() -> float:
    """当前该用的尺寸系数：程序缩放 × 纸的缩放（纸面绝对模式只认纸缩放）。"""
    if _ABSOLUTE:
        return _ZOOM
    return scaling.current() * _ZOOM


@contextlib.contextmanager
def forced_light():
    """在这个 with 里面渲染的东西一律按浅色配色走。

    两个用处：导出 PDF（黑底文件根本没法打印）、预览里的白纸卡片
    （纸就是白的，深色主题下也是白的）。
    """
    global _FORCE_LIGHT
    _FORCE_LIGHT += 1
    try:
        yield
    finally:
        _FORCE_LIGHT -= 1


def _esc(s: str) -> str:
    return _html.escape(s, quote=False)


def _attr(s: str) -> str:
    return _html.escape(s, quote=True)


def _tone():
    """当前该用哪套配色。只分明暗，不跟程序主题走四套。

    预览是「渲染出来的文档长什么样」，这个跟侧栏是蓝是灰无关。
    但深色主题下用白底预览会瞎眼，所以明暗必须跟随。

    例外是 `forced_light()`：白纸卡片和 PDF 永远走浅色。
    """
    from app.ui import theme as t

    return PT.tone(False if _FORCE_LIGHT else t.is_dark())


def _syn_colors() -> dict[str, str]:
    """代码着色用的颜色，取自 vitesse 的 tokenColors。

    类别名跟 app/core/cpphl.py 的产出对应。
    """
    tn = _tone()
    return {
        "comment": tn.syn_comment,
        "string": tn.syn_string,
        "preproc": tn.syn_preproc,
        "number": tn.syn_number,
        "keyword": tn.syn_keyword,
        "type": tn.syn_type,
        "func": tn.syn_func,
        "plain": tn.syn_plain,
    }


class MdView(QTextBrowser):
    """Markdown 预览。只负责显示，解析和生成 HTML 都在外面。

    关于分页：**这个控件不分页**。分页的真相在 `mdparser.split_pages`
    ——按行数把一整篇切成若干段，预览那边一段一块纸（见 paperview.py）。
    早一版这里是「拿到整篇、自己按 --- 切」，结果编辑区和预览各自
    维护一份分页结果，两边一不一致就露馅。现在只有一个地方分页。

    `set_paper(True)` 之后它是一张**纸**：底色永远是白的（不走深色
    配色）、不出滚动条（高度由外面按内容撑）、边距按纸来。
    """

    # 点了正文里的页内锚点（第几个标题）
    heading_clicked = Signal(int)
    # 点了 `[TOC]` 目录里某一条的页码：带出来的是**全局行号**（从 0 数）。
    # 预览这边自己滚不到别的页，交给 paperview / 模板页去翻页并定位。
    line_link_clicked = Signal(int)
    # 点了手写目录里的 `[文字](#自定义锚点)`：带出来的是锚点名（不带 #）。
    # 锚点可能在任何一页，翻页同样得交给外面。
    anchor_link_clicked = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QTextBrowser.NoFrame)
        self.setOpenExternalLinks(True)
        # 明确关掉横向滚动条。以前写的是
        # `setHorizontalScrollBarPolicy(self.horizontalScrollBarPolicy())`
        # ——把自己当前的值设回自己，等于什么也没做（写的时候想「保持原状」，
        # 结果原状是 Qt 默认的 AsNeeded，表格一宽就冒出一条横向条，
        # 内容还被顶得左右不齐）。预览该按宽度折行，不该让人左右拖。
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self._text = ""
        self._blocks: list[Block] = []
        self._paper = False
        self._zoom = 1.0
        self._line_blocks: Optional[dict] = None
        # 页内锚点链接（href="#h0"）我们自己接管：Qt 也会跳，但我们
        # 还要知道「点了第几个标题」——这样能把编辑器的光标一起带过去。
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._on_anchor)

    # -- 对外 ------------------------------------------------------------

    def set_paper(self, paper: bool = True) -> None:
        """把自己切成「一张纸」。

        纸不该有滚动条：外面是 QScrollArea，纸自己滚会让滚轮在半路
        被吃掉。纸也不该按深色配色画——纸是白的，深色主题下也是白的。
        """
        self._paper = bool(paper)
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarAlwaysOff if self._paper else Qt.ScrollBarAsNeeded)
        self.setStyleSheet(
            "QTextBrowser { background: transparent; border: none; }")
        if self._paper:
            # QTextEdit 的文档默认带 4px 边距，PDF 那边 `_make_doc` 是
            # 0：不抹掉的话纸上每一行都比 PDF 偏右下 4px，「完全一样」
            # 就成了差几像素的像。
            self.document().setDocumentMargin(0)
        self._repaint()

    def content_height(self) -> int:
        """这份内容在这个宽度下要多少高（像素）。

        纸卡片的高度靠它算。加一点余量：Qt 的文档高度是**排版后的**，
        边距和段落间距有时算不进取整误差里，差 1px 就多出一条滚动条。
        """
        doc = self.document()
        w = max(1, self.viewport().width())
        doc.setTextWidth(w)
        return int(doc.size().height()) + 2

    def set_markdown(self, text: str) -> None:
        if text == self._text:
            return
        self._text = text
        self._blocks = M.parse(text)
        self._repaint()

    def set_blocks(self, blocks: list[Block], text: Optional[str] = None) -> None:
        """直接给已经切好/带目录条目的块（paperview 分页时用）。

        `text` 只用来判「内容是不是没变」：没变就不重排，避免每次刷新
        都把预览滚回顶上。目录里的页码是切页之后才知道的，所以同一份
        源文本也会反复 set_blocks——不能只看文本。
        """
        self._text = "" if text is None else text
        self._blocks = list(blocks)
        self._repaint()

    def line_offset(self, line_no: int) -> int:
        """第 line_no 行（页内源行号，从 0 数）离文档顶端多少像素。

        编辑区按源行号走，下面几个东西却都不占文档块：空行、`<a id>`、
        围栏行、被吃掉的注释……直接拿行号当 Qt 文档块号查，越往后偏得
        越多，查不到就落回 0 → 预览滚到页顶，看着就是「没跟上」。
        所以渲染时给每个块打了 `L行号` 锚点，这里顺着锚点找回文档块。
        """
        try:
            ln = int(line_no)
            doc = self.document()
            blk = self._line_block(ln)
            if blk is None:
                # 锚点没找到：可能落在被跳过的行上（空行/锚点行/围栏行）。
                # 找它前面最近一个有锚点的块。
                blk = self._nearest_line_block(ln)
            if blk is None:
                return 0
            rect = doc.documentLayout().blockBoundingRect(blk)
            return int(rect.top())
        except Exception:  # noqa: BLE001
            return 0

    def _line_block(self, ln: int):
        """带 `L{ln}` 锚点的那个文档块；没有就 None。"""
        cache = getattr(self, "_line_blocks", None)
        if cache is None or cache.get("_sig") != id(self.document()):
            cache = self._build_line_index()
            self._line_blocks = cache
        b = cache.get(ln)
        if b is not None and not b.isValid():
            cache = self._build_line_index()
            self._line_blocks = cache
            b = cache.get(ln)
        return b

    def _nearest_line_block(self, ln: int):
        """往前找最近的锚点。找不到再往后退一步——一般只有 `L0` 了。"""
        for k in range(ln - 1, -1, -1):
            b = self._line_block(k)
            if b is not None:
                return b
        return None

    def _build_line_index(self) -> dict:
        """扫一遍文档，把 `L<行号>` 锚点映射到文档块。"""
        out: dict = {"_sig": id(self.document())}
        try:
            doc = self.document()
            b = doc.begin()
            while b.isValid():
                it = b.begin()
                while not it.atEnd():
                    frag = it.fragment()
                    for name in frag.charFormat().anchorNames():
                        if name.startswith("L") and name[1:].isdigit():
                            k = int(name[1:])
                            if k not in out:
                                out[k] = b
                    it += 1
                b = b.next()
        except Exception:  # noqa: BLE001
            pass
        return out

    def heading_offset(self, text: str) -> Optional[int]:
        """按标题文字找它在版面上的 y 坐标（页面内像素）。

        源文本的行号跟 Qt 文档里的块号对不上：空行、`<a id>` 这种
        被吃掉的块都不占文档块。要跳到某个标题，只能拿标题文字去
        已排好的文档里找，不能按行号硬算，不然会落到标题下面几行。
        """
        want = (text or "").strip()
        if not want:
            return None
        try:
            doc = self.document()
            b = doc.begin()
            while b.isValid():
                if b.text().strip() == want:
                    rect = doc.documentLayout().blockBoundingRect(b)
                    return int(rect.top())
                b = b.next()
        except Exception:  # noqa: BLE001
            return None
        return None

    def outline(self) -> list[tuple[int, str]]:
        return M.outline(self._blocks)

    def headings(self) -> list[tuple[int, str]]:
        """这一页的标题：(锚点下标, 文字)。目录用它。

        锚点下标必须跟 render_html 里的计数**完全一致**——那边是
        「每遇到一个 heading 就 +1，不管有没有文字」，所以这里也全部
        计数，只是没文字的不进目录。
        """
        out: list[tuple[int, str]] = []
        idx = 0
        for b in self._blocks:
            if b.kind != "heading":
                continue
            text = "".join(s.text for s in b.spans).strip()
            if text:
                out.append((idx, text))
            idx += 1
        return out

    def scroll_to_heading(self, anchor: int) -> None:
        """滚到第 anchor 个标题。"""
        self.scrollToAnchor(heading_anchor(anchor))

    def restyle(self) -> None:
        """换主题后重新上色。内容没变，只是颜色全换一套。"""
        self._repaint()

    # -- 内部 ------------------------------------------------------------

    def _on_anchor(self, url: QUrl) -> None:
        """点了预览里的链接。

        两种：
          - `#h3` 页内锚点：滚过去，并告诉外面是第几个标题
          - 其他 http(s)：交给系统浏览器

        以前 setOpenExternalLinks(True) 让 Qt 自己处理，页内锚点它
        也会跳——但外面收不到通知，编辑器的光标就不会跟着走。
        """
        s = url.toString()
        if s.startswith("#h"):
            try:
                idx = int(s[2:])
            except ValueError:
                return
            self.scroll_to_heading(idx)
            self.heading_clicked.emit(idx)
            return
        if s.startswith("#ln"):
            try:
                ln = int(s[3:])
            except ValueError:
                return
            self.line_link_clicked.emit(ln)
            return
        if s.startswith("#") and len(s) > 1:
            # 手写目录 `[快读](#item-1-1)` 这种自定义锚点：一律交给外面。
            # 页面是一张张纸拆开画的，本页里 Qt 自己滚也滚不出纸外——外面
            # 按锚点找到它在哪一行，再翻页、把编辑器的光标一起带过去。
            self.anchor_link_clicked.emit(s[1:])
            return
        if s.startswith(("http://", "https://")):
            QDesktopServices.openUrl(url)

    def _repaint(self) -> None:
        bar = self.verticalScrollBar()
        keep = bar.value()
        # 内容重排后锚点位置全变了，源行→块的索引必须作废
        self._line_blocks = None
        if self._paper:
            # 纸上的字永远按 96dpi 实物尺寸（1:1）排，跟 PDF 的
            # `_make_doc` 同一套：字号取整到 13、正文 13.4px、宽 658。
            # 以前这里跟着显示缩放走 paper_zoom(zoom)，字号 13.4→11 取整后
            # 代码行重新折行，一页 934px 能长到 1088px——预览就跟 PDF
            # 对不上了。缩放现在在 paperview 的 QGraphicsView 显示层做，
            # 文档这里一个 px 都不改。
            with paper_zoom(1.0):
                self.document().setDefaultFont(self._base_font())
                with forced_light(), absolute_paper():
                    html = render_html(self._blocks)
                # 纸是白的。里面的文字按浅色配色，所以底色也得是白的，
                # 否则深色主题下就是白字白纸。
                html = html.replace(
                    'background:transparent;', 'background:#ffffff;', 1)
                self.setHtml(html)
        else:
            with paper_zoom(self._zoom):
                self.document().setDefaultFont(self._base_font())
                self.setHtml(render_html(self._blocks))
        # setHtml 会把滚动位置弹回顶上。写东西的时候预览自己往上跳，
        # 体验非常糟——尤其是边写边看、光标在文档中段的时候。
        bar.setValue(keep)

    def set_zoom(self, zoom: float) -> None:
        """改变这份预览的字号系数（1.0 = 一比一）。

        只重画内容，不动控件大小——纸的像素尺寸由外面算（paperview
        按 zoom 缩纸），这里只管把字和间距一起缩。
        """
        z = max(0.2, min(3.0, float(zoom)))
        if abs(z - self._zoom) < 1e-4:
            return
        self._zoom = z
        self._repaint()

    def zoom(self) -> float:
        return self._zoom

    def _base_font(self) -> QFont:
        f = QFont("Microsoft YaHei UI")
        # 纸面按实物尺寸排版（跟 PDF 同一套、永远是 1:1），不乘界面缩放，
        # 也不乘显示缩放（纸的缩放由 paperview 在 QGraphicsView 显示层做）。
        k = 1.0 if self._paper else scaling.current() * self._zoom
        f.setPixelSize(max(1, int(round(BODY_PX * k))))
        return f


def heading_anchor(index: int) -> str:
    """第 index 个标题的锚点名。

    只在这一页内部有效——翻页之后重新算，不需要全局唯一。
    Qt 的富文本支持 `<a name="x">` + `<a href="#x">` 自己跳自己，
    不用我们算滚动位置，也就不会因为行高估错而跳偏。
    """
    return f"h{index}"


def source_anchor(line_no: int) -> str:
    """页内第 line_no 行那个块的锚点名。"""
    return f"L{int(line_no)}"


def render_html(blocks: list[Block]) -> str:
    """Block 列表 -> 一段带内联样式的 HTML。"""
    q = _q()
    body_px = BODY_PX * q
    mono_px = MONO_PX * q
    tn = _tone()

    parts: list[str] = [
        f'<body style="color:{tn.text}; background:transparent; '
        f'font-family:Microsoft YaHei UI; font-size:{body_px:.1f}px; '
        f'line-height:1.72;">'
    ]

    # 锚点必须放进块**里面**：Qt 的富文本会把紧挨在块外面的
    # `<a name="Lx"></a>` 并进前一个块或直接吞掉（整篇里 264 个源块
    # 锚点就是这么丢的，光标联动落到前一块顶上）。所以每个块渲染时
    # 把它的锚点当参数传进去，由 `_render_block` 插到块内容最前面。
    i = 0
    n = len(blocks)
    h_index = 0
    while i < n:
        b = blocks[i]

        # 把连续的同层引用块聚成一段，一次画完——每行一张表会出缝
        if b.quote_level and b.kind != "hr":
            run: list[tuple[Block, str]] = []
            level = b.quote_level
            while (i < n and blocks[i].quote_level == level
                   and blocks[i].kind != "hr"):
                lead = block_lead(blocks[i], h_index if blocks[i].kind == "heading" else None)
                if blocks[i].kind == "heading":
                    h_index += 1
                run.append((blocks[i], lead))
                i += 1
            inner = "".join(_render_block(x, lead) for x, lead in run)
            pad = 13 * q
            parts.append(
                f'<table width="100%" cellspacing="0" cellpadding="0" '
                f'style="margin:{6 * q:.0f}px 0 {10 * q:.0f}px 0;">'
                f'<tr>'
                # 竖线用 3px：Qt 会对窄单元格做亚像素取整，1~2px 会糊掉
                f'<td width="3" style="background:{tn.quote_bar};">&nbsp;</td>'
                f'<td style="padding-left:{pad:.0f}px; color:{tn.quote_text};">'
                f'{inner}</td></tr></table>'
            )
            continue

        lead = block_lead(b, h_index if b.kind == "heading" else None)
        if b.kind == "heading":
            h_index += 1

        parts.append(_render_block(b, lead))
        i += 1
    parts.append("</body>")
    return "".join(parts)


def block_lead(b: Block, heading_index: Optional[int] = None) -> str:
    """一个块开头的锚点 HTML（页内标题锚点 + 源行锚点）。"""
    out: list[str] = []
    if b.kind == "heading" and heading_index is not None:
        out.append(f'<a name="{heading_anchor(heading_index)}"></a>')
    # 源行锚点：编辑器光标按源行号走，预览里得知道这一行在版面的哪儿。
    # 空行、`<a id>`、围栏行都不占文档块，源行号跟文档块号根本不是一回事，
    # 以前拿行号当块号查，查不到就返回 0，预览只能滚到页顶。
    if b.line >= 0:
        out.append(f'<a name="{source_anchor(b.line)}"></a>')
    return "".join(out)


def _render_block(b: Block, lead: str = "") -> str:
    q = _q()
    tn = _tone()
    body_px = BODY_PX * q
    mono_px = MONO_PX * q

    # -- 标题 --
    if b.kind == "heading":
        px = HEAD_PX.get(b.level, 13.4) * q
        if b.level == 1:
            color = tn.h1
        elif b.level == 2:
            color = tn.h2
        else:
            color = tn.h3
        top = {1: 6, 2: 26, 3: 20, 4: 15}.get(b.level, 12) * q
        bottom = {1: 14, 2: 11, 3: 7, 4: 5}.get(b.level, 4) * q

        title = (
            f'<span style="color:{color}; font-size:{px:.1f}px; '
            f'font-weight:600;">{_inline(b.spans)}</span>'
        )

        # 一级二级标题下面那条线，**不能用 div 的 border-bottom**——
        # Qt 富文本对 div 的 border-* 全部忽略（border-left 也是这个原因
        # 失效的）。表格能画：上面一格放标题，下面一格当线。
        # 那条线的单元格要 font-size:1px，否则被 &nbsp; 撑成粗块。
        if b.level <= 2:
            return (
                f'<table width="100%" cellspacing="0" cellpadding="0" '
                f'style="margin:{top:.0f}px 0 {bottom:.0f}px 0;">'
                f'<tr><td style="padding-bottom:{8 * q:.0f}px;">{lead}{title}</td></tr>'
                f'<tr><td style="background:{tn.rule}; '
                f'font-size:1px; line-height:1px;">&nbsp;</td></tr>'
                f'</table>'
            )

        return (
            f'<div style="margin:{top:.0f}px 0 {bottom:.0f}px 0; '
            f'line-height:1.35;">{lead}{title}</div>'
        )

    # -- 正文 --
    if b.kind == "para":
        return (
            f'<div style="margin:0 0 {11 * q:.0f}px 0; '
            f'line-height:1.78; color:{tn.text};">{lead}{_inline(b.spans)}</div>'
        )

    # -- 列表 --
    if b.kind == "list":
        # 缩进只靠 margin-left。以前用 text-indent 负值做悬垂缩进，
        # Qt 会把标记整个推出可视区裁掉——预览里列表一条都没了。
        # 宁可对齐差一点，也不能把内容弄丢。
        indent = (20 * b.depth + 18) * q
        if b.checked is not None:
            mark_color = tn.link if b.checked else tn.faint
        elif b.ordered:
            mark_color = tn.muted
        else:
            mark_color = tn.muted
        if b.cont:
            # 跨页续段：不重画序号/圆点，文字对齐到上一页的正文位置
            lead_html = f'<span style="font-size:1px;">&nbsp;&nbsp;&nbsp;&nbsp;</span>'
        else:
            lead_html = (
                f'<span style="color:{mark_color}; font-weight:600;">'
                f'{_esc(b.marker)}</span>&nbsp;&nbsp;'
            )
        return (
            f'<div style="margin:0 0 {4 * q:.0f}px {indent:.0f}px; '
            f'line-height:1.7; color:{tn.text};">'
            f'{lead}{lead_html}{_inline(b.spans)}</div>'
        )

    # -- 代码块 --
    if b.kind == "code":
        # 三个都踩过的坑，改之前先看完：
        #
        # 1. 用 table 而不是 div 包 <pre>：Qt 会把 HTML 源码里的换行拆成
        #    多个段落，div 的背景只铺满第一段。多行代码就变成「首行有底、
        #    其余裸奔」，远看像一道细黑杠。表格单元格的背景是整格铺的。
        #
        # 2. <pre> 必须写 white-space:pre-wrap：Qt 默认 nowrap，长行直接
        #    横向溢出被裁掉——预览那栏本来就窄，一行树状数组就没了。
        #
        # 3. 不用圆角、不画外边框：Qt 富文本的 border-radius 对表格单元格
        #    完全不生效，画出来还是直角。真圆角只有一条路——把整块画成图片
        #    塞进去，但那样代码**选中复制不出来**（实测全选只得一个 ￼）。
        #    为了圆角丢掉「能复制去跑」不值。改用两层底色差做卡片感。
        label = b.lang.strip() or "code"
        head = (
            f'<tr><td style="background:{tn.block_head_bg}; '
            f'padding:{7 * q:.0f}px {15 * q:.0f}px;">'
            f'{lead}'
            f'<span style="color:{tn.block_head_fg}; '
            f'font-family:Consolas; font-size:{mono_px * 0.82:.1f}px; '
            f'letter-spacing:1px;">{_esc(label)}</span>'
            f'</td></tr>'
        )
        return (
            f'<table width="100%" cellspacing="0" cellpadding="0" '
            f'style="margin:{8 * q:.0f}px 0 {16 * q:.0f}px 0;">'
            f'{head}'
            f'<tr><td style="background:{tn.block_bg}; '
            f'padding:{13 * q:.0f}px {15 * q:.0f}px;">'
            f'<pre style="font-family:Consolas; font-size:{mono_px:.1f}px; '
            f'color:{tn.text}; margin:0; white-space:pre-wrap;">'
            f'{_code_html_anchored(b)}</pre>'
            f'</td></tr></table>'
        )

    # -- 自动目录（`[TOC]`）--
    if b.kind == "toc":
        return _render_toc(b, lead)

    # -- 分隔线 --
    if b.kind == "hr":
        # 空 div 里的 `<a name>` 会被 Qt 吞掉（实测），得给它一个 &nbsp;
        # 才留得住这个块。高度不变（空 div 本来就占一行）。
        return (
            f'<div style="border-top:1px solid {tn.rule}; '
            f'margin:{14 * q:.0f}px 0 {14 * q:.0f}px 0;">'
            f'{lead}&nbsp;</div>'
        )

    # -- 表格 --
    if b.kind == "table":
        return _render_table(b, body_px, lead)

    # -- 原样 HTML 块 --
    #
    # 写模板时从别处贴进来的 `<div style="...">`、`<table>` 之类。
    # 清洗在解析阶段（mdparser.sanitize_html）就做完了，这里直接输出，
    # 不再转义——否则用户看到的又是标签字面量。
    if b.kind == "html":
        return (
            f'<div style="margin:{6 * q:.0f}px 0 {10 * q:.0f}px 0; '
            f'color:{tn.text};">{lead}{b.raw}</div>'
        )

    return ""

def _code_html(b: Block) -> str:
    """代码块正文，带语法着色。

    着色让「注释 / 字符串 / 关键字」一眼分开——赛场翻板子时，
    `if (fa[x] == x)` 和上面两行注释糊成一片是最费时间的事。
    """
    from app.core import cpphl

    colors = _syn_colors()
    src = "\n".join(b.lines)
    toks = cpphl.tokenize(src, b.lang)

    out: list[str] = []
    for text, kind in toks:
        esc = _esc(text)
        color = colors.get(kind, colors["plain"])
        if kind == "plain":
            out.append(esc)
        else:
            out.append(f'<span style="color:{color};">{esc}</span>')
    return "".join(out)


def _code_html_anchored(b: Block) -> str:
    """代码块正文，逐行打源行锚点。

    光标常常停在代码块中间，只给整块开头打锚点的话，块里每一行
    还是只能落到块顶——预览还是「跟了但没对上」。所以这里按行切：
    第 k 行正文前面塞一个 `L(块起始行 + 1 + k)` 锚点，行间用 \n
    让 Qt 把它们排成独立的文档块（<br> 会把整段并成一个块，锚点
    全挤在块顶）。
    """
    if not b.lines:
        return ""
    from app.core import cpphl

    colors = _syn_colors()
    start = b.line if b.line >= 0 else -1
    # 首段的 b.line 是围栏那一行，正文从 +1 起；续段（cont）的 b.line
    # 已经是它第一行正文的源行（paginate 切块时算好的），不用再跳。
    skip = 0 if b.cont else 1
    out: list[str] = []
    for k, line in enumerate(b.lines):
        if start >= 0:
            out.append(f'<a name="{source_anchor(start + skip + k)}"></a>')
        toks = cpphl.tokenize(line, b.lang)
        for text, kind in toks:
            esc = _esc(text)
            color = colors.get(kind, colors["plain"])
            if kind == "plain":
                out.append(esc)
            else:
                out.append(f'<span style="color:{color};">{esc}</span>')
        if k + 1 < len(b.lines):
            out.append("\n")
    return "".join(out)


def _render_toc(b: Block, lead: str = "") -> str:
    """`[TOC]` 展开成的目录。

    每条：缩进（按标题级别）+ 标题文字 + 点线 + 页码。
    整条挂 `href="#ln<行号>"`，点了由 MdView 发信号、模板页翻到那一页
    并把光标带过去——预览各页是各自独立的 QTextBrowser，不能指望 Qt
    自己跨页跳。页码就是那标题所在页的页号，跟纸脚上印的是同一个数。
    """
    q = _q()
    tn = _tone()
    entries = list(b.toc)
    if not entries:
        if b.cont:
            return ""
        return (
            f'<div style="margin:{4 * q:.0f}px 0 {8 * q:.0f}px 0; '
            f'color:{tn.faint}; font-size:{BODY_PX * q * 0.92:.1f}px;">'
            f'{lead}（目录：还没有标题）</div>'
        )
    rows: list[str] = []
    first = True
    for level, text, line_no, page_no in entries:
        indent = max(0, min(level - 1, 4)) * 15 * q
        # 高亮标题的字重，跟正文里一眼能分开；H1 再大一号。
        weight = "600" if level <= 2 else "400"
        size = BODY_PX * q * (1.04 if level == 1 else 0.95)
        color = tn.text_strong if level <= 2 else tn.text
        rows.append(
            f'<div style="margin:0 0 {4 * q:.0f}px {indent:.0f}px; '
            f'font-size:{size:.1f}px; line-height:1.5;">'
            f'{(lead if first else "")}'
            f'<a href="#ln{line_no}" style="color:{color}; '
            f'text-decoration:none; font-weight:{weight};">'
            f'{_esc(text)}</a>'
            f'<span style="color:{tn.faint};"> …… </span>'
            f'<a href="#ln{line_no}" style="color:{tn.link}; '
            f'text-decoration:none;">{page_no}</a>'
            f'</div>'
        )
        first = False
    return (
        f'<div style="margin:{6 * q:.0f}px 0 {12 * q:.0f}px 0;">'
        + "".join(rows) + "</div>"
    )


def _render_table(b: Block, body_px: float, lead: str = "") -> str:
    q = _q()
    tn = _tone()
    ncol = max((len(r) for r in b.rows), default=1) or 1

    cell_pad = 8 * q
    rows_html: list[str] = []

    for ri, row in enumerate(b.rows):
        is_head = ri == 0
        cells: list[str] = []
        for ci in range(ncol):
            spans = row[ci] if ci < len(row) else []
            align = b.aligns[ci] if ci < len(b.aligns) else "left"
            bg = tn.table_head_bg if is_head else "transparent"
            color = tn.text_strong if is_head else tn.text
            weight = "600" if is_head else "400"
            lead_html = lead if (ri == 0 and ci == 0) else ""
            cells.append(
                f'<td style="background:{bg}; color:{color}; '
                f'font-weight:{weight}; text-align:{align}; '
                f'padding:{cell_pad:.0f}px {cell_pad * 1.5:.0f}px; '
                f'border-bottom:1px solid {tn.table_line};">'
                f'{lead_html}{_inline(spans)}</td>'
            )
        rows_html.append("<tr>" + "".join(cells) + "</tr>")

    return (
        f'<table width="100%" cellspacing="0" cellpadding="0" '
        f'style="margin:{8 * q:.0f}px 0 {16 * q:.0f}px 0; '
        f'border-collapse:collapse; font-size:{body_px * 0.95:.1f}px;">'
        + "".join(rows_html) + "</table>"
    )


def _inline(spans: list[Span]) -> str:
    """把一组 span 拼成 HTML。"""
    q = _q()
    tn = _tone()
    mono_px = MONO_PX * q

    out: list[str] = []
    for sp in spans:
        if not sp.text:
            continue
        if sp.html:
            # 行内 HTML 标签（`<span style=...>`、`<br>` 等）：解析阶段
            # 已经洗过，直接原样透传，不再 `_esc`。
            out.append(sp.text)
            continue
        txt = _esc(sp.text).replace("\n", "<br>")

        style: list[str] = []
        if sp.flags & BOLD:
            style.append("font-weight:600")
            style.append(f"color:{tn.text_strong}")
        if sp.flags & ITALIC:
            style.append("font-style:italic")
        if sp.flags & STRIKE:
            style.append("text-decoration:line-through")
            style.append(f"color:{tn.muted}")
        if sp.flags & UNDERLINE:
            style.append("text-decoration:underline")
        if sp.flags & CODE:
            style.append("font-family:Consolas")
            style.append(f"font-size:{mono_px:.1f}px")
            style.append(f"background:{tn.code_bg}")
            style.append(f"color:{tn.code_fg}")
        if sp.flags & HIGHLIGHT:
            # Plume 的马克笔是半透明的荧光笔感，不是实心色块。
            # Qt 支持 rgba，这里用低透明度让底下的文字透出来一点。
            style.append(f"background:{tn.mark_bg}")
            style.append(f"color:{tn.mark_fg}")
        if sp.image:
            style.append(f"color:{tn.link}")
            style.append("text-decoration:underline")
            txt = f"[图] {txt}"
        elif sp.href:
            style.append(f"color:{tn.link}")

        if style:
            txt = f'<span style="{"; ".join(style)};">{txt}</span>'

        if sp.href:
            txt = (
                f'<a href="{_attr(sp.href)}" style="color:{tn.link}; '
                f'text-decoration:none;">{txt}</a>'
            )
        out.append(txt)
    return "".join(out)
