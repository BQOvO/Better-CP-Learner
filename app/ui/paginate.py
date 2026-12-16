# -*- coding: utf-8 -*-
"""按**真实渲染高度**分页。

以前 `mdparser.split_pages` 按行数估页（`PAGE_LINES=40`），只是估：
同样 40 行，大标题 / 长表格 / 高行距代码排出来能差 30% 以上。后来
按块量高度、只在块边界断页，页数是对上了，但一个长代码块 / 长表格
/ 长段落装不下时还是会把一页撑爆（量出来 2000px 的代码块整块落在
一张 949px 的纸上，导出 PDF 时再被硬切）。

现在分页只有这一份真源：用跟预览、PDF 完全相同的字号/宽度/HTML 去量
高度，排到 `BODY_H` 就换纸；**一个块太长就在块内部断**——
  - 表格按整行往下顺延，新页续上原表头；
  - 代码块按行断，续页重画语言标签；
  - 段落 / 列表按字符二分，断在能塞下的最长前缀；
  - HTML 块按行断；
  - `[TOC]` 目录条目按条断，页码切完页后再按条目所在行回填。
所以任何一页量出来都不超 `LIMIT`，预览和 PDF 拿同一组 `Page`，
屏幕上第几页、哪一行断，打出来就是哪。

几个约束：
  - 手写分页符 `<!-- pagebreak -->` 仍然生效，且是命令：自动排版不
    越过它。
  - 标题别孤零零落在页尾：跟着后面正文走。
"""

from __future__ import annotations

import copy
from collections import deque
from typing import Optional

from PySide6.QtGui import QFont, QTextDocument

from app.core import mdparser as M
from app.core.mdparser import Block, Page, Span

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


def _toc_placeholders(blocks: list[Block], headings) -> None:
    """量高度之前先把 `[TOC]` 撑成真实条目数（页码先用占位）。"""
    for b in blocks:
        if b.kind == "toc":
            b.toc = [(lv, tx, ln, 1) for (ln, lv, tx) in headings
                     if ln > b.line]


def _fill_toc_pages(pages: list[Page], headings) -> None:
    """切完页之后把真实页码填回 `[TOC]`。

    目录可能自己就被拆成了几页：按条目所在行找页；续段条目记的是
    原始标题行号，不依赖 b.line。
    """
    del headings  # 条目里自带行号
    for pg in pages:
        for b in pg.blocks:
            if b.kind != "toc":
                continue
            entries = []
            for (lv, tx, ln, _old) in b.toc:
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


# ---------------------------------------------------------------------------
# 块内部切分：一个块装不下时，切成「这页装得下的前半」+「接到下一页的后半」
# ---------------------------------------------------------------------------


def _clone_with(b: Block, **kw) -> Block:
    nb = copy.copy(b)
    nb.spans = list(b.spans)
    nb.lines = list(b.lines)
    nb.rows = [list(r) for r in b.rows]
    nb.toc = list(b.toc)
    for k, v in kw.items():
        setattr(nb, k, v)
    return nb


def _trim_spans(spans: list[Span], budget: int) -> tuple[list[Span], list[Span]]:
    """按字符预算把 spans 切成前/后两半（不切开单个 Span 的文本）。"""
    head: list[Span] = []
    left = max(0, budget)
    for idx, sp in enumerate(spans):
        n = len(sp.text)
        if left >= n:
            head.append(sp)
            left -= n
            continue
        if left > 0:
            head.append(Span(sp.text[:left], sp.flags, sp.href,
                             sp.image, sp.html))
            tail_first = Span(sp.text[left:], sp.flags, sp.href,
                              sp.image, sp.html)
            return head, [tail_first] + list(spans[idx + 1:])
        return head, list(spans[idx:])
    return head, []


def _spans_len(spans: list[Span]) -> int:
    return sum(len(s.text) for s in spans)


def _split_textlike(b: Block, limit: float, keep_marker: bool) -> tuple[Optional[Block], Optional[Block]]:
    """para / list 共用：按能塞下的最长字符前缀切。"""
    total = _spans_len(b.spans)
    lo, hi = 1, total
    best = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        head_sp, _ = _trim_spans(b.spans, mid)
        if measure_blocks([_clone_with(b, spans=head_sp)]) <= limit:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best <= 0:
        return None, b
    head_sp, tail_sp = _trim_spans(b.spans, best)
    head = _clone_with(b, spans=head_sp)
    # 同一段源文本（一行）在页内再被切成两半：续段的锚点仍是这一行，
    # 页范围在调用方用 cur_start+1 保证不重叠。
    tail = _clone_with(b, spans=tail_sp, cont=True, line=b.line)
    if not tail_sp:
        tail = None
    del keep_marker
    return head, tail


def _split_code(b: Block, limit: float) -> tuple[Optional[Block], Optional[Block]]:
    """代码块按行二分：最长能塞进 limit 的前若干行 + 剩下的行。"""
    lines = b.lines
    n = len(lines)
    lo, hi = 1, n
    best = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        if measure_blocks([_clone_with(b, lines=lines[:mid])]) <= limit:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best <= 0:
        return None, b
    head = _clone_with(b, lines=lines[:best])
    # 续段的 line 指向它第一行正文的源行（渲染层按 cont 决定锚点从
    # b.line + 0 还是 b.line + 1 起算）。
    first_body = b.line + (0 if b.cont else 1)
    tail = _clone_with(b, lines=lines[best:], cont=True,
                       line=(first_body + best if b.line >= 0 else -1))
    if not tail.lines:
        tail = None
    return head, tail


def _split_table(b: Block, limit: float) -> tuple[Optional[Block], Optional[Block]]:
    """表格按整行二分；续段带着原表头（rows[0]）。"""
    rows = b.rows
    n = len(rows)
    if n <= 1:
        return (b if measure_blocks([b]) <= limit else None), None
    header = rows[0]
    lo, hi = 1, n - 1   # 至少留一行数据给前半
    best = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        piece = _clone_with(b, rows=[header] + rows[1:1 + mid])
        if measure_blocks([piece]) <= limit:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best <= 0:
        return None, b
    head = _clone_with(b, rows=[header] + rows[1:1 + best])
    rest = rows[1 + best:]
    # 续段的 line 是第一数据行的源行（原始表头在 b.line，数据从下一行起）。
    data0 = b.line + (0 if b.cont else 1)
    tail = _clone_with(b, rows=[header] + rest, cont=True,
                       line=(data0 + best if b.line >= 0 else -1))
    if not rest:
        tail = None
    return head, tail


def _split_html(b: Block, limit: float) -> tuple[Optional[Block], Optional[Block]]:
    """HTML 块按行二分。"""
    lines = b.raw.split("\n")
    n = len(lines)
    lo, hi = 1, n
    best = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        if measure_blocks([_clone_with(b, raw="\n".join(lines[:mid]))]) <= limit:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best <= 0:
        return None, b
    head = _clone_with(b, raw="\n".join(lines[:best]))
    rest = lines[best:]
    tail = _clone_with(b, raw="\n".join(rest), cont=True,
                       line=(b.line + best if b.line >= 0 else -1))
    if not rest:
        tail = None
    return head, tail


def _split_toc(b: Block, limit: float) -> tuple[Optional[Block], Optional[Block]]:
    """目录按条目二分。"""
    entries = b.toc
    n = len(entries)
    if n <= 1:
        return (b if measure_blocks([b]) <= limit else None), None
    lo, hi = 1, n - 1
    best = 0
    while lo <= hi:
        mid = (lo + hi) // 2
        if measure_blocks([_clone_with(b, toc=entries[:mid])]) <= limit:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best <= 0:
        return None, b
    head = _clone_with(b, toc=entries[:best])
    rest = entries[best:]
    tail = _clone_with(b, toc=rest, cont=True)
    if not rest:
        tail = None
    return head, tail


_SPLITTERS = {
    "para": _split_textlike,
    "list": _split_textlike,
    "code": _split_code,
    "table": _split_table,
    "html": _split_html,
    "toc": _split_toc,
}

# 空壳续段判断用
_CONTENT_FIELDS = ("spans", "lines", "rows", "toc", "raw", "kind")


def _is_empty_piece(b: Optional[Block]) -> bool:
    if b is None:
        return True
    return (not b.spans and not b.lines and not b.rows
            and not b.toc and not b.raw
            and b.kind not in ("heading", "hr"))


def _split_to_fit(b: Block, limit: float) -> tuple[Optional[Block], Optional[Block]]:
    """把 b 切成「能塞进 limit 的前半」和「剩下的」。切不动返回 (None, b)。"""
    fn = _SPLITTERS.get(b.kind)
    if fn is None or limit < 1:
        return None, b
    if fn is _split_textlike:
        return _split_textlike(b, limit, b.kind == "list")
    return fn(b, limit)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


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
            # 被提走的标题不能还留在上一页的行范围里，否则下一页的
            # 锚点跟这一页的 end_line 会重叠。
            pull_end = pulled.line if pulled.line >= 0 else end_line
            _make_page(pages, cur_start, min(end_line, pull_end), cur)
            cur = [pulled]
            cur_start = pulled.line if pulled.line >= 0 else end_line
            return
        _make_page(pages, cur_start, end_line, cur)
        cur = []

    def place(queue: deque) -> None:
        """排一个块；切出来的续段尾插回队首。"""
        nonlocal cur, cur_start, fi
        piece = queue.popleft()
        pline = piece.line if piece.line >= 0 else 0

        # 先处理落在这个块之前的手写分页符
        while fi < len(forced_lines) and forced_lines[fi] < pline:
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

        if cur:
            if measure_blocks(cur + [piece]) <= LIMIT:
                # 页尾标题带着正文一起走：标题还在 cur 里，直接接
                cur.append(piece)
                return

            base = measure_blocks(cur)
            remain = LIMIT - base
            # 页尾是标题且剩余空间连一小块正文都塞不下：把标题提到下一页
            if len(cur) > 1 and cur[-1].kind == "heading":
                head, tail = _split_to_fit(piece, remain)
                if head is None:
                    pulled = cur.pop()
                    pull_end = pulled.line if pulled.line >= 0 else pline
                    _make_page(pages, cur_start, min(pline, pull_end), cur)
                    cur = [pulled]
                    cur_start = pulled.line if pulled.line >= 0 else pline
                    queue.appendleft(piece)
                    return
            head, tail = _split_to_fit(piece, remain)
            if head is not None:
                cur.append(head)
                new_line = tail.line if (tail is not None and tail.line >= 0) else pline
                new_line = min(max(new_line, cur_start + 1), n)
                _make_page(pages, cur_start, new_line, cur)
                cur = []
                cur_start = new_line
                if tail is not None and not _is_empty_piece(tail):
                    if tail.line >= 0 and tail.line < cur_start:
                        tail.line = cur_start
                    queue.appendleft(tail)
                return

            # 切不动（或剩余空间放不下任何一行）：整块去下一页
            flush(pline, allow_pull=True)
            if cur:
                # flush 只吐了正文，cur 里留着被提走的标题
                if measure_blocks(cur + [piece]) <= LIMIT:
                    cur.append(piece)
                    return
                _make_page(pages, cur_start, pline, cur)
                cur = []
                cur_start = pline
            queue.appendleft(piece)
            return

        # 当前页是空的（新页）
        if pages and cur_start < pline:
            cur_start = pline
        if measure_blocks([piece]) <= LIMIT:
            cur.append(piece)
            return
        head, tail = _split_to_fit(piece, LIMIT)
        if head is None:
            # 原子块自己就超页（极大的标题/分隔线），只能单独放一页
            cur.append(piece)
            return
        cur.append(head)
        new_line = tail.line if (tail is not None and tail.line >= 0) else pline
        new_line = min(max(new_line, cur_start + 1), n)
        _make_page(pages, cur_start, new_line, cur)
        cur = []
        cur_start = new_line
        if tail is not None and not _is_empty_piece(tail):
            if tail.line >= 0 and tail.line < cur_start:
                tail.line = cur_start
            queue.appendleft(tail)

    queue: deque[Block] = deque(blocks)
    while queue:
        place(queue)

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
