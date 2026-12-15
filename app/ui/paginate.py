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
"""按**真实渲染高度**分页。

以前 `mdparser.split_pages` 按行数估页（`PAGE_LINES=40`），只是估：
同样 40 行，大标题 / 长表格 / 高行距代码排出来能差 30% 以上。预览里
那一页会被卡片撑高，导出 PDF 时又按 949 像素切片——一个说 96 页、
一个打出 126 张纸，页脚数字还错位。

现在分页只有这一份真源：用跟预览、PDF 完全相同的字号/宽度/HTML 去量
每一页的 `QTextDocument` 高度，排到 `BODY_H` 就换纸。预览和 PDF 都拿
这里返回的同一组 `Page`，所以屏幕上第几页、哪一行断，打出来就是哪。

几个约束：
  - 只在块边界断页（空行、标题前）；一个块（代码块、表格、HTML）
    不拦腰劈开。超高的代码块按行拆成几段，每段自己成页——
    否则它会单独把一页撑爆。
  - 手写分页符 `<!-- pagebreak -->` 仍然生效，且是命令：自动排版不
    越过它。
  - `[TOC]` 的页码要等页切完才知道。先按占位页码排，切完再填真页码。
"""

from __future__ import annotations

import re
from typing import Callable, Optional

from PySide6.QtGui import QFont, QTextDocument

from app.core import mdparser as M
from app.core.mdparser import Block, Page

# 跟 paperview.py / pdfexport.py 的版心保持同一组数字。
# 宽 658 = A4 794 - 2×68；正文高 949 = A4 1123 - 上 60 - 下 76 - 页脚 38。
BODY_W = 658
BODY_H = 949

# 量高度时留一点余量：Qt 排版取整偶尔差 0.5~1px，卡着 949 会刚好溢出
# 变成 PDF 多切一张纸。945 以下都是安全区。
LIMIT = 945.0

# 正文基准字号取整后跟 MdView._base_font / pdfexport._make_doc 一致。
_FONT_PX = 13

_CACHE: Optional[tuple[str, list[Page]]] = None


def _render_blocks(blocks: list[Block]) -> str:
    from app.ui import mdrender as R

    with R.forced_light(), R.absolute_paper(), R.paper_zoom(1.0):
        html = R.render_html(blocks)
    return html.replace("background:transparent;", "background:#ffffff;", 1)


def measure_blocks(blocks: list[Block]) -> float:
    """这组块按纸面 1:1 排出来有多高（像素）。"""
    if not blocks:
        return 0.0
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(_FONT_PX)
    doc.setDefaultFont(f)
    doc.setHtml(_render_blocks(blocks))
    doc.setTextWidth(BODY_W)
    return float(doc.size().height())


def _line_span(block: Block, next_line: int) -> int:
    """这个块占的源行范围 [line, end)。块起始行就是 line。"""
    if block.kind == "code":
        # 围栏行 + 内容行 + 闭合围栏（围栏多一行，这里只用来算 end_line，
        # 真正切分按行数精确算）。
        return max(block.line + 1, next_line)
    return max(block.line + 1, next_line)


def _split_code_block(b: Block, limit: float) -> list[Block]:
    """把超过一页的代码块按行拆成几段，每段单独渲染不超页。"""
    if b.kind != "code" or len(b.lines) <= 1:
        return [b]
    if measure_blocks([b]) <= limit:
        return [b]

    lines = b.lines
    n = len(lines)
    parts: list[Block] = []
    i = 0
    while i < n:
        # 二分找这一段最多能塞多少行
        lo, hi = 1, n - i
        best = 1
        while lo <= hi:
            mid = (lo + hi) // 2
            piece = Block(
                "code", lang=b.lang, lines=lines[i:i + mid],
                line=(b.line + i if b.line >= 0 else -1),
                quote_level=b.quote_level,
            )
            if measure_blocks([piece]) <= limit:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        piece = Block(
            "code", lang=b.lang, lines=lines[i:i + best],
            line=(b.line + i if b.line >= 0 else -1),
            quote_level=b.quote_level,
        )
        parts.append(piece)
        i += best
    return parts or [b]


def _toc_placeholders(blocks: list[Block], headings) -> None:
    """量高度之前先把 `[TOC]` 撑成真实条目数（页码先用占位）。"""
    for b in blocks:
        if b.kind == "toc":
            b.toc = [(lv, tx, ln, 1) for (ln, lv, tx) in headings
                     if ln > b.line]


def _fill_toc_pages(pages: list[Page], headings) -> None:
    """切完页之后把真实页码填回 `[TOC]`。"""
    for pg in pages:
        for b in pg.blocks:
            if b.kind != "toc":
                continue
            entries = []
            for ln, lv, tx in headings:
                if ln <= b.line:
                    continue
                pno = len(pages)
                for k, p in enumerate(pages):
                    if p.start_line <= ln < p.end_line:
                        pno = k + 1
                        break
                entries.append((lv, tx, ln, pno))
            b.toc = entries


def _make_page(pages: list[Page], start: int, end: int, blocks: list[Block]) -> None:
    if not blocks:
        text = ""
    else:
        # Page.text 只在旧接口里给人看/兜底用，不在这里再 parse；块是
        # 全文解析后直接分进来的（行号是全文行号）。
        text = "\n".join(_SCRATCH_LINES[start:end]) if _SCRATCH_LINES else ""
    pages.append(Page(
        text=text, blocks=blocks, start_line=start, end_line=end,
        title=M._page_title(blocks, len(pages)),
    ))


_SCRATCH_LINES: list[str] = []


def measured_pages(text: str) -> list[Page]:
    """把整篇 Markdown 按真实排版高度切成 A4 页。"""
    global _CACHE, _SCRATCH_LINES
    src = (text or "").lstrip("\ufeff")
    if _CACHE is not None and _CACHE[0] == src:
        return _CACHE[1]

    lines = src.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines:
        lines = [""]
    n = len(lines)
    _SCRATCH_LINES = lines

    headings = M.collect_headings(lines)
    blocks = M.parse(src)
    _toc_placeholders(blocks, headings)

    # 手工分页符（围栏里不算）
    inside = M._fence_flags(lines)
    forced_lines = [i for i in range(n)
                    if not inside[i] and M._PAGE_BREAK_RE.match(lines[i])]

    # 先拆超高的代码块
    pieces: list[Block] = []
    for b in blocks:
        if b.kind == "code":
            pieces.extend(_split_code_block(b, LIMIT))
        else:
            pieces.append(b)

    pages: list[Page] = []
    cur: list[Block] = []
    cur_start = 0
    fi = 0
    if forced_lines and forced_lines[0] == 0:
        cur_start = 1
        fi = 1

    def flush(end_line: int, allow_pull: bool = True) -> None:
        nonlocal cur, cur_start
        if allow_pull and len(cur) > 1 and cur[-1].kind == "heading":
            pulled = cur.pop()
            _make_page(pages, cur_start, end_line, cur)
            cur = [pulled]
            cur_start = pulled.line if pulled.line >= 0 else end_line
            return
        _make_page(pages, cur_start, end_line, cur)
        cur = []

    for piece in pieces:
        pline = piece.line if piece.line >= 0 else 0
        # 先处理落在这个块之前的手写分页符
        while fi < len(forced_lines) and forced_lines[fi] < pline:
            f = forced_lines[fi]
            if cur or f >= cur_start:
                _make_page(pages, cur_start, f + 1, cur)
            cur = []
            cur_start = f + 1
            fi += 1
            # 紧跟着的连续分页符：中间空出一张白纸
            while fi < len(forced_lines) and forced_lines[fi] == cur_start:
                f2 = forced_lines[fi]
                _make_page(pages, f2, f2 + 1, [])
                cur_start = f2 + 1
                fi += 1
        # 加进来会不会超页
        if cur:
            h = measure_blocks(cur + [piece])
            if h > LIMIT:
                if len(cur) == 1 and cur[0].kind == "heading":
                    # 页首只有一个标题、正文在下一页：标题跟着正文走，
                    # 这里别留一张只有标题的孤页。
                    heading = cur[0]
                    if measure_blocks([heading, piece]) <= LIMIT:
                        cur = [heading, piece]
                        continue
                flush(pline, allow_pull=True)
                if not cur:
                    # flush 把页尾标题提走了：这块跟标题一起开新页
                    cur = [piece]
                    cur_start = pline
                else:
                    # flush 只吐了正文，cur 里留着被提走的标题；把这块
                    # 接在后面；若标题+这块还是超高，就标题单独一页。
                    if measure_blocks(cur + [piece]) <= LIMIT:
                        cur.append(piece)
                    else:
                        _make_page(pages, cur_start, pline, cur)
                        cur = [piece]
                        cur_start = pline
                continue
        if not cur:
            cur_start = pline if not pages and cur_start == 0 and not forced_lines else cur_start
            # 自然换页时新页从这一块所在行开始；首块保留 0（覆盖文首空行）
            if pages and cur_start < pline:
                cur_start = pline
        cur.append(piece)

    # 文末剩下的分页符
    while fi < len(forced_lines):
        f = forced_lines[fi]
        if cur or f >= cur_start:
            _make_page(pages, cur_start, f + 1, cur)
        cur = []
        cur_start = f + 1
        fi += 1
        while fi < len(forced_lines) and forced_lines[fi] == cur_start:
            f2 = forced_lines[fi]
            _make_page(pages, f2, f2 + 1, [])
            cur_start = f2 + 1
            fi += 1

    if cur or not pages:
        _make_page(pages, cur_start, n, cur)
    elif pages:
        # 文末只剩空行：并进最后一页的 end_line
        pages[-1].end_line = n

    if not pages:
        pages.append(Page(text="", blocks=[], start_line=0, end_line=0,
                          title="第 1 页"))
    _fill_toc_pages(pages, headings)
    _SCRATCH_LINES = []
    _CACHE = (src, pages)
    return pages
