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
"""把模板导出成真·分页的 PDF。

和预览是同一套页：`mdparser.split_pages` 切出来的那几段，一段一张
A4，页脚居中一个页码。屏幕上数到第 5 页，打出来就是第 5 页。

为什么不直接用 `QTextDocument.print_()` 让它自己分页：它会分，但分的
是「排到哪儿断哪儿」——一张代码表能被劈成上下两页各半截，页码也和
预览对不上。这里的做法是**一页一个文档**，自己量高度、自己画页脚。

三件必须记住的事：

1. **PDF 永远走浅色配色**（`forced_light`）。深色稿打印出来是黑纸。
2. **内容比纸高的时候按切片画，不缩字号**。缩过一次你就得到一份
   字号忽大忽小的文件；切片最多让那一页多出一张纸，字还是原样。
3. **分辨率给 300**。96 的时候细笔画的汉字打出来发虚，尤其代码块。
"""

from __future__ import annotations

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import (
    QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument,
)

from app.core.mdparser import parse, split_pages
from app.ui.mdrender import forced_light, render_html

# 打印分辨率。300 是文字清晰和文件大小之间正常的位置。
DPI = 300

# 页边距（毫米）。下边大一点，给页脚留位置。
MARGIN_TOP_MM = 16.0
MARGIN_BOTTOM_MM = 20.0
MARGIN_X_MM = 18.0

# 页脚离可绘区底边多远（毫米）
FOOTER_MM = 10.0

# 页脚字号（点）
FOOTER_PT = 8.5

# 页脚颜色：不用纯黑。打印出来比正文轻一档，才像页码不像正文。
FOOTER_GRAY = "#9a9a9a"

# 正文基准字号（像素，按 96dpi 的版心算），跟 mdrender 的 BODY_PX 对齐。
BODY_PX_96 = 13.4


def _mm_to_px(mm: float) -> int:
    """毫米 → **设备**像素（按 DPI）。页脚、边距这类物理量用它。"""
    return int(round(mm / 25.4 * DPI))


def _mm_to_logic(mm: float) -> float:
    """毫米 → **逻辑**像素（96dpi）。排版宽度用它，见 `_make_doc`。"""
    return mm / 25.4 * 96.0


def _page_texts(text: str) -> list[str]:
    """按预览的规则切页，返回每页的原文。"""
    pages = split_pages(text or "")
    return [p.text for p in pages] or [""]


def _page_blocks(text: str):
    """切页后的 `Page` 列表——PDF 走跟屏幕同一份 blocks。

    不能用 `p.text` 再 `parse()` 一遍：`[TOC]` 页在 `split_pages` 里
    才被填进全篇的标题和页码，再解析一次就只剩它自己，纸上的目录
    会变回「还没有标题」。
    """
    pages = split_pages(text or "")
    return pages or []


def _blocks_html(blocks) -> str:
    """一组已经解析好的块 → 浅色 HTML。"""
    with forced_light():
        html = render_html(blocks)
    return html.replace('background:transparent;', 'background:#ffffff;', 1)


def _paper_html(md: str) -> str:
    """一段 Markdown → 浅色 HTML。

    「必须浅色」锁在这个模块里：导 PDF 的地方只要调它，就不会漏掉
    forced_light。纸也不能是透明底——QTextDocument 里透明会画成黑。
    """
    with forced_light():
        html = render_html(parse(md))
    return html.replace('background:transparent;', 'background:#ffffff;', 1)


def _make_doc(html: str, width: int) -> QTextDocument:
    """按 **96dpi 逻辑像素**排一份文档。

    这里的 width 是逻辑宽度（不是 PDF 的设备像素）。必须这么分：

    `render_html` 吐出来的字号是 CSS 的 `px`（正文 13.4px、代码 12px…），
    而 QTextDocument 把 `px` 当**它自己的设备像素**，不会替你做 DPI
    换算。直接把 300dpi 的纸宽丢进去，13.4px 就成了 13.4/300 英寸
    ≈ 3pt——打出来是一行几乎看不清的蚊子腿（实测过，整页只占三分之一）。

    所以排版一律按 96dpi 算，画的时候再把 painter 放大 `DPI/96` 倍，
    px 才落回它该有的物理尺寸。
    """
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(max(1, int(round(BODY_PX_96))))
    doc.setDefaultFont(f)
    doc.setHtml(html)
    doc.setTextWidth(width)
    return doc


def _draw_footer(painter: QPainter, page_w: int, page_h: int,
                 index: int) -> None:
    """在纸底画一个居中的页号。index 从 1 数。

    只画数字，不画「3 / 12」。纸是拿去打印的，读者手上那叠纸自己
    有厚度，不需要你在每张底下报总数——总数是屏幕上那条栏的事。
    """
    f = QFont("Microsoft YaHei UI")
    f.setPointSizeF(FOOTER_PT)
    painter.setFont(f)
    painter.setPen(QColor(FOOTER_GRAY))
    text = f"{index}"
    metrics = painter.fontMetrics()
    w = metrics.horizontalAdvance(text)
    y = page_h - _mm_to_px(FOOTER_MM) + metrics.ascent()
    painter.drawText((page_w - w) // 2, int(y), text)


def export_pdf(path: str, text: str, title: str = "") -> int:
    """把整篇写成 PDF，返回一共几张纸。失败抛异常，调用方接住。

    每页单独一个文档：这样才能保证「这一页的内容就在这一页上」，
    页脚页码也才对得上屏幕上看到的数字。
    """
    texts = _page_texts(text)
    page_blocks = _page_blocks(text)

    writer = QPdfWriter(path)
    writer.setResolution(DPI)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(
        QMarginsF(MARGIN_X_MM, MARGIN_TOP_MM, MARGIN_X_MM, MARGIN_BOTTOM_MM),
        QPageLayout.Millimeter)
    writer.setTitle(title or "赛场速查")
    writer.setCreator("Better CPP Learner")

    painter = QPainter()
    if not painter.begin(writer):
        raise OSError("PDF 打不开，可能是这个位置没权限写")

    sheets = 0
    try:
        rect = painter.viewport()
        page_w = max(1, rect.width())
        page_h = max(1, rect.height())

        # 排版在 96dpi 的逻辑坐标里做，画的时候整体放大到打印分辨率。
        scale = DPI / 96.0
        logic_w = max(1, int(round(page_w / scale)))
        logic_h = max(1, int(round(page_h / scale)))

        # 页脚要从正文里**让出**一条带子来。不扣这一条，正文一直画到
        # 可绘区底边，最后一个「3 / 12」就压在某行代码上面。
        footer_band = _mm_to_px(FOOTER_MM)
        body_h = max(1, page_h - footer_band)
        logic_body_h = max(1, int(round(body_h / scale)))

        for idx, body in enumerate(texts):
            blocks = page_blocks[idx].blocks if idx < len(page_blocks) else parse(body)
            doc = _make_doc(_blocks_html(blocks), logic_w)
            content_h = max(1, int(doc.size().height()))

            # 内容可能比纸高（比如一个大代码块整块留在了这一页）。
            # 这时候不缩字号，往下切片继续画——宁可多一张纸，不能丢字。
            offset = 0
            first_slice = True
            while first_slice or offset < content_h:
                if sheets:
                    writer.newPage()
                first_slice = False
                sheets += 1

                painter.save()
                painter.setClipRect(0, 0, page_w, body_h)
                painter.scale(scale, scale)
                painter.translate(0, -offset)
                doc.drawContents(painter)
                painter.restore()

                # 页码用**内容页号**，不是纸号：一页切成两张纸的时候，
                # 两张都算那一页。
                _draw_footer(painter, page_w, page_h, idx + 1)
                offset += logic_body_h
    finally:
        painter.end()

    return sheets
