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

和预览是同一套页：`app.ui.paginate.measured_pages` 按真实排版高度切
出来的那几段，一段一张 A4，页脚居中一个页码。屏幕上数到第 5 页，
打出来就是第 5 页——预览和 PDF 走的是同一组 `Page`。

为什么不直接用 `QTextDocument.print_()` 让它自己分页：它会分，但分的
是「排到哪儿断哪儿」——一张代码表能被劈成上下两页各半截，页码也和
预览对不上。这里的做法是**一页一个文档**，自己量高度、自己画页脚。

三件必须记住的事：

1. **PDF 永远走浅色配色**（`forced_light`）。深色稿打印出来是黑纸。
2. **分页已经切好了，一页就是一张纸**。以前这里按高度切片，超页的
   内容再开一张纸，于是预览 96 页、PDF 126 张，页脚数字还错位。
3. **分辨率给 300**。96 的时候细笔画的汉字打出来发虚，尤其代码块。
"""

from __future__ import annotations

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import (
    QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument,
)

from app.ui import paginate
from app.ui.mdrender import absolute_paper, forced_light, paper_zoom, render_html

# 打印分辨率。300 是文字清晰和文件大小之间正常的位置。
DPI = 300

# 页边距（毫米）。下边大一点，给页脚留位置。
MARGIN_TOP_MM = 16.0
MARGIN_BOTTOM_MM = 20.0
MARGIN_X_MM = 18.0

# 页脚离可绘区底边多远（毫米）
FOOTER_MM = 10.0

# 页脚字号（点）：8.25pt 在 96dpi 下正好 11px，跟屏幕上纸里那个
# 页码（paperview 用 SIZE.MICRO=11px）一样大。
FOOTER_PT = 8.25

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


def _page_blocks(text: str):
    """切页后的 `Page` 列表——PDF 走跟屏幕同一份 blocks。

    不能用 `p.text` 再 `parse()` 一遍：`[TOC]` 页在切页里才被填进
    全篇的标题和页码，再解析一次就只剩它自己，纸上的目录会变回
    「还没有标题」。
    """
    pages = paginate.measured_pages(text or "")
    return pages or []


def _blocks_html(blocks) -> str:
    """一组已经解析好的块 → 浅色 HTML（96dpi 实物尺寸，跟预览/分页同一套）。"""
    with forced_light(), absolute_paper(), paper_zoom(1.0):
        html = render_html(blocks)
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
    # 画布这里已经排除了上下页边距，所以 `page_h` 是可绘区高。页脚带从
    # 可绘区底边往上让出 FOOTER_MM（10mm），屏幕上那个 QLabel 也是在这
    # 条带里**垂直居中**——这里不能按基线贴顶画，不然 PDF 的页码会比
    # 预览高半条带（10px 左右）。
    band_top = page_h - _mm_to_px(FOOTER_MM)
    band_h = _mm_to_px(FOOTER_MM)
    top = band_top + max(0, (band_h - metrics.height()) // 2)
    y = top + metrics.ascent()
    painter.drawText((page_w - w) // 2, int(y), text)


def export_pdf(path: str, text: str, title: str = "") -> int:
    """把整篇写成 PDF，返回一共几张纸。失败抛异常，调用方接住。

    每页单独一个文档：这样才能保证「这一页的内容就在这一页上」，
    页脚页码也才对得上屏幕上看到的数字。
    """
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

        # 页脚要从正文里**让出**一条带子来。不扣这一条，正文一直画到
        # 可绘区底边，最后一个「3 / 12」就压在某行代码上面。
        footer_band = _mm_to_px(FOOTER_MM)
        body_h = max(1, page_h - footer_band)

        pages = page_blocks
        for idx, pg in enumerate(pages):
            doc = _make_doc(_blocks_html(pg.blocks), logic_w)

            # 分页已经按真实渲染高度切好了，一页一张纸，不再切片。
            if sheets:
                writer.newPage()
            sheets += 1

            painter.save()
            painter.setClipRect(0, 0, page_w, body_h)
            painter.scale(scale, scale)
            doc.drawContents(painter)
            painter.restore()

            _draw_footer(painter, page_w, page_h, idx + 1)
    finally:
        painter.end()

    return sheets
