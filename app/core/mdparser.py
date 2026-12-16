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
"""一个够用的 Markdown 解析器。

为什么不用 QTextDocument.setMarkdown()：它把文字颜色写死成黑色，
实测 `setDefaultStyleSheet()` 对它**完全不生效**（字符格式里 fg 永远是
#000000）。本项目有四套主题，其中两套是深色底——黑字黑底，等于看不见。
所以预览这条路只能自己走：解析成中间结构，再用当前配色画出来。

只做写题解、写模板真正会用到的那些语法，不追求 CommonMark 全通过：

    # 标题        ###### 六级
    **粗**  __粗__   *斜*  _斜_  ~~删除~~  `行内代码`
    ***粗斜***   ==高亮==
    - 无序 / * 无序 / + 无序（支持嵌套）
    1. 有序（支持嵌套）
    - [ ] 待办 / - [x] 做完
    > 引用（可以多行）
    ``` 围栏代码块（带语言名）
    | 表格 | 支持对齐 |
    --- 分隔线
    [文字](链接)  <http://自动链接>
    段落里**行尾两个空格**才算换行，这是 Markdown 的规矩
    `==高亮==` 是个非标准扩展，但写题解时标重点很顺手，就留下了
    `<u>下划线</u>` / `<span style="color:...">` 这类内联 HTML 支持透传；
    块级 HTML（`<div>`、`<table>` 等）整块原样保留，分页时不会拆开。
    危险标签（script/style/iframe）和事件属性会被清掉，`<img>` 不接；
    手写锚点 `<a id="item-1-1"></a>` 只认作跳转目标，不参与排版。

中间结构是一棵扁平的列表：Block(kind, ...) + Span(text, style)。
渲染层拿到它就能按主题上色，也方便后面做「导出成 HTML」。
"""

from __future__ import annotations

import html as _html
import re
from dataclasses import dataclass, field
from typing import Optional

_html_escape = _html.escape

# ---------------------------------------------------------------------------
# 行内样式
# ---------------------------------------------------------------------------

# 每个 span 带一组布尔标记 + 可选链接。用位掩码而不是嵌套对象，
# 因为渲染的时候是一段一段画的，嵌套关系它用不上。
BOLD = 1 << 0
ITALIC = 1 << 1
STRIKE = 1 << 2
CODE = 1 << 3
HIGHLIGHT = 1 << 4
UNDERLINE = 1 << 5
# 图片标记。日常用不上位运算，但渲染层要知道「这段是图片的 alt」，
# 用来决定要不要补个图标、走不一样的样式。
IMAGE_FLAG = 1 << 6


@dataclass
class Span:
    """一段同样式的小文字。"""

    text: str
    flags: int = 0
    href: str = ""
    # 内嵌图片 `![说明](url)`。按 Markdown 的语义它跟链接是两回事，
    # 但 Qt 的富文本里显示不了本地图片，所以渲染层按链接画——
    # 至少点得开，不会像之前那样把 `!` 剩在正文里。
    image: bool = False
    # 行内 HTML 标签（`<span style=...>`、`<br>` 等）。text 里存的是标签
    # 本身，渲染时原样输出、不转义；中间的正文仍然照常解析 Markdown。
    html: bool = False


@dataclass
class Block:
    """一个块级元素。

    kind 取值：heading / para / code / quote / list / hr / table / html / toc
    """

    kind: str
    spans: list[Span] = field(default_factory=list)
    level: int = 0                 # heading 的级别（1~6）
    # list
    ordered: bool = False
    marker: str = ""               # "•" / "1." / "☐" / "☑"
    depth: int = 0                 # 列表嵌套层数
    checked: Optional[bool] = None  # 任务列表：True 做了 / False 没做 / None 不是任务
    # code
    lang: str = ""
    lines: list[str] = field(default_factory=list)
    # table
    rows: list[list[list[Span]]] = field(default_factory=list)
    aligns: list[str] = field(default_factory=list)   # left / center / right
    header: bool = False
    # 被几层引用包着。0 = 不在引用里。渲染时按它缩进、画左边竖线，
    # 而不是用一个空的 quote 块把里面撑起来——那样会多画一个空框。
    quote_level: int = 0
    # kind == "html" 时整块原样保留的 HTML 源码（已清洗）。
    raw: str = ""
    # kind == "toc" 时的条目：(级别, 标题文字, 全局行号, 所在页码从 1 数)。
    toc: list[tuple[int, str, int, int]] = field(default_factory=list)
    # 这个块在**本页源文本**里的起始行号（从 0 数）。分页时每页单独 parse，
    # 所以它是页内行号。编辑器光标按源行号走，预览这边要靠它把源行号
    # 换成版面位置——空行、`<a id>` 和围栏行都不占文档块，两边对不上号。
    # 0 行也算有效，所以「没记」用 -1。
    line: int = -1
    # 跨页续段标记。一个块太长被切到下一页时，后半段是同一个块结构、
    # 但内容接着上一页——列表不重画序号标记、代码不重复第一页的顶部
    # 缩进、段落不断行。真正要「每页重复」的东西（表头、代码语言标签）
    # 在切块时直接放进续段自己的数据里，渲染层不用猜。
    cont: bool = False


# ---------------------------------------------------------------------------
# 行内解析
# ---------------------------------------------------------------------------

# 顺序有讲究：先长的后短的，先代码后强调。
# 代码里的 `**` 不该被当成粗体，所以 `...` 必须最先吃掉。
_INLINE_RULES = [
    ("code", re.compile(r"`([^`\n]+)`")),
    # <u>...</u> 是内联 HTML，标准 Markdown 不认，但工具栏有「下划线」
    # 按钮，而且这确实是最省事的写法。支持一下，省得按了没反应。
    ("underline", re.compile(r"<u>(.+?)</u>", re.I | re.S)),
    ("bolditalic", re.compile(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*")),
    ("bold", re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")),
    ("bold_u", re.compile(r"__(?=\S)(.+?)(?<=\S)__")),
    ("strike", re.compile(r"~~(?=\S)(.+?)(?<=\S)~~")),
    ("highlight", re.compile(r"==(?=\S)(.+?)(?<=\S)==")),
    ("italic", re.compile(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])")),
    ("italic_u", re.compile(r"(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])")),
]

_LINK_RE = re.compile(r"\[([^\]\n]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
# `![说明](url "标题")`。必须在 _LINK_RE 之前匹配，否则前面的 `!`
# 会被当成普通字符留在正文里（实测会出来一个孤零零的感叹号）。
_IMAGE_RE = re.compile(
    r"!\[([^\]\n]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>")
_URL_RE = re.compile(r"(?<![\w(])(https?://[^\s<>)\]]+)")

# 分页符：一行光秃秃的 `<!-- pagebreak -->`。
#
# 为什么用 HTML 注释而不是 `\newpage` 或者 `---`：
#   - `---` 已经是分隔线了，拿它当分页，一篇里所有分隔线都会变成翻页；
#   - `\newpage` 是 LaTeX 的写法，导出的 .md 给别人看就是四个怪字符；
#   - HTML 注释是标准 Markdown 的一部分，GitHub、Typora 都会当它不存在，
#     所以带着它导出**也不会**在别人那里露出来。
#
# 它只在两个地方有事：切页时强制断开，以及编辑器里画那条分页虚线。
PAGE_BREAK = "<!-- pagebreak -->"
_PAGE_BREAK_RE = re.compile(r"^\s*<!--\s*pagebreak\s*-->\s*$", re.I)
# 目录占位：单独一行 `[TOC]`（也认 `[[toc]]`，两边大小写都行）。
# 渲染时按整篇的标题列出来，每条带页码，点页码跳到对应行——
# 导出 PDF 时走同一条渲染路，所以纸上的目录也有页码。
_TOC_RE = re.compile(r"^\s*(?:\[toc\]|\[\[toc\]\])\s*$", re.I)
# 一般的整行 HTML 注释，解析时直接跳过（不显示成正文）。
_COMMENT_RE = re.compile(r"^\s*<!--.*?-->\s*$")

# ---------------------------------------------------------------------------
# 内联/块级 HTML
# ---------------------------------------------------------------------------
#
# 模板编辑器里允许直接写 HTML：工具栏的「下划线」本来就是 `<u>`，可用户
# 从别处贴一段 `<span style="color:...">`、`<table>`、`<center>` 进来时，
# 以前会被 `html.escape` 原样显示成标签。这里只放行 Qt 富文本认得、
# 写速查表用得着的那批标签；`<script>`、`<iframe>`、事件属性一律清掉，
# 不用为了一份本地模板把整个富文本引擎的口子全打开。

# 行内也认、块级也认的标签
HTML_TAGS = frozenset("""
a abbr b big blockquote br caption center cite code col colgroup dd del
details div dl dt em fieldset figcaption figure font footer h1 h2 h3 h4 h5 h6
header hr i ins kbd li main mark nav ol p pre q s section small span strike
strong sub summary sup table tbody td tfoot th thead tr u ul var
""".split())

# 一行以这些标签开头时，整块当作 HTML 块保留，不再按 Markdown 解析
_HTML_BLOCK_TAGS = frozenset("""
address article aside blockquote center details div dl dt dd fieldset
figcaption figure footer h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre
section summary table tbody td tfoot th thead tr ul
""".split())

# 这些标签连内容一起丢掉
_DROP_BLOCK_TAGS = frozenset(
    "script style iframe object embed noscript template textarea select svg math".split())

# 空标签，不需要闭合
_HTML_VOID_TAGS = frozenset(
    "area base br col embed hr img input link meta param source track wbr".split())

# 只留这些属性，其余全删（`on*` 事件处理器自然也就没了）
_HTML_ATTRS = frozenset("""
style color face size align valign width height border cellpadding cellspacing
colspan rowspan bgcolor href title start type
""".split())

_HTML_TAG_OPEN_RE = re.compile(r"^<\s*(/?)\s*([A-Za-z][A-Za-z0-9-]*)(?=[\s/>]|$)")
_HTML_ATTR_RE = re.compile(
    r"""([A-Za-z_:][-A-Za-z0-9_:.]*)\s*(?:=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?""")
_HTML_TAG_FULL_RE = re.compile(
    r"<\s*(/?)\s*([A-Za-z][A-Za-z0-9-]*)((?:\s[^<>]*?)?)\s*(/?)\s*>", re.S)
# 行内 HTML：只认「开头紧跟一个白名单标签」。中间隔了正文就不抢——
# 不然像 `a < b 并且 c > d` 这种行会被当成 HTML。
_INLINE_HTML_RE = re.compile(
    r"</?(?:" + "|".join(sorted(HTML_TAGS, key=len, reverse=True))
    + r")(?=[\s/>])(?:\s[^<>]*?)?/?>",
    re.I)


def _clean_attrs(attrs: str) -> str:
    """只留白名单属性；`onclick` 这种事件属性、`javascript:` 链接全清掉。"""
    out: list[str] = []
    for m in _HTML_ATTR_RE.finditer(attrs or ""):
        name = m.group(1).lower()
        if name not in _HTML_ATTRS:
            continue
        val = m.group(2)
        if val is None:
            val = m.group(3)
        if val is None:
            val = m.group(4)
        if val is not None:
            low = val.strip().lower()
            if name == "href" and low.startswith("javascript:"):
                continue
            v = _html_escape(val, quote=True)
            out.append(f'{name}="{v}"')
        else:
            out.append(name)
    return (" " + " ".join(out)) if out else ""


def sanitize_html(raw: str) -> str:
    """把一段块级 HTML 洗成能安全塞进 QTextDocument 的样子。

    认得的标签留（属性过滤），不认得的标签整个删掉，危险标签连内容一起删。
    文字部分原样保留。最后把带内边距/边框的块转成表格——见 `_boxify`。
    """
    src = raw or ""
    # 危险标签连内容一起删（script/style 里是代码，不是给人看的正文）
    for tag in _DROP_BLOCK_TAGS:
        src = re.sub(rf"<\s*{tag}\b[^>]*>.*?<\s*/\s*{tag}\s*>", "", src,
                     flags=re.I | re.S)
        src = re.sub(rf"<\s*{tag}\b[^>]*/?>", "", src, flags=re.I)

    # 洗之前先换盒子：这一步要看得到原本的 `style="..."`（引号还没转义），
    # 洗完再看就只剩 `&quot;` 了，没法认。
    src = _boxify(src)

    out: list[str] = []
    pos = 0
    for m in _HTML_TAG_FULL_RE.finditer(src):
        out.append(src[pos:m.start()])
        cleaned = _clean_html_tag(m.group(0), src[m.end():])
        if cleaned:
            out.append(cleaned)
        pos = m.end()
    out.append(src[pos:])
    return "".join(out)


# 这些块级标签允许带「盒子」样式（内边距、边框、底色）
_BOX_TAGS = ("div", "section", "article", "center", "blockquote",
             "fieldset", "figure", "details", "p")
_BOX_STYLE_RE = re.compile(r"padding\s*:\s*([^;\"]+)", re.I)
_BOX_BORDER_RE = re.compile(r"border\s*:\s*([^;\"]+)", re.I)


def _px_of(value: str) -> Optional[int]:
    """`8px` / `8` / `0.5em` → 像素整数；认不出来返回 None。"""
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)\s*(px|pt|em|rem|%|)?", value or "")
    if not m:
        return None
    n = float(m.group(1))
    unit = (m.group(2) or "px").lower()
    if unit in ("pt",):
        n *= 96 / 72
    elif unit in ("em", "rem"):
        n *= 13.4
    elif unit == "%":
        return None
    return int(round(n))


def _boxify(src: str) -> str:
    """把 `<div style="padding:16px; border:2px solid #888; background:...">`
    改写成一张单格表格。

    为什么非改不可：Qt 的富文本**不认** CSS 的 `padding` 和 `border`。
    它认的是表格的 `cellpadding` / `border` 属性（和 `td` 上的底色）。
    不改写的话，用户贴进来的「卡片」会变成一排贴边的字，边框整个不见，
    看起来像没生效——这也是以前一堆人以为「HTML 没用」的原因。

    只处理「内容里不再套同名标签」的最内层，一层层往外剥，最多十几轮。
    """
    for _ in range(24):
        changed = False
        for name in _BOX_TAGS:
            pat = re.compile(
                rf"<{name}\b([^>]*)>((?:(?!<\s*/?\s*{name}\b).)*?)</{name}\s*>",
                re.I | re.S)

            def repl(m: "re.Match[str]", _n: str = name) -> str:
                attrs, body = m.group(1), m.group(2)
                return _box_to_table(attrs, body)
            new, n = pat.subn(repl, src)
            if n:
                src, changed = new, True
        if not changed:
            break
    return src


def _box_to_table(attrs: str, body: str) -> str:
    """一个带样式的块 → 一张单格表格；没样式的原样返回。"""
    sm = re.search(r"""style\s*=\s*(?:"([^"]*)"|'([^']*)')""", attrs or "", re.I)
    if not sm:
        return f"<div{attrs}>{body}</div>"
    style = sm.group(1) if sm.group(1) is not None else (sm.group(2) or "")
    pad = _BOX_STYLE_RE.search(style)
    border = _BOX_BORDER_RE.search(style)
    if not pad and not border:
        # 只有底色/对齐这种，Qt 自己认得了，不用换。
        return f"<div{attrs}>{body}</div>"

    cell = 8
    if pad:
        px = _px_of(pad.group(1).split()[-1])
        if px is not None:
            cell = max(0, px)
    # td 上保留除 padding 以外的样式：底色、字色、对齐、边框都要。
    #
    # 边框为什么留 style 里、而不用表格的 `border=` 属性：`td` 的
    # `border:2px solid #888` Qt 是认的（`div` 上不认），颜色也能跟着走；
    # 表格那个 `border` 属性画的是默认灰的立体框，两个一起用就成了
    # 双层描边——所以属性给 0，只留 td 上那条。
    td_style = _BOX_STYLE_RE.sub("", style)
    td_style = re.sub(r";\s*;+", ";", td_style).strip().strip(";").strip()
    td_attr = f' style="{td_style}"' if td_style else ""
    return (f'<table width="100%" cellspacing="0" cellpadding="{cell}" '
            f'border="0"><tr><td{td_attr}>{body}</td></tr></table>')


def _clean_html_tag(tag: str, rest: str = "") -> str:
    """清洗单个 HTML 标签；不在白名单里的返回空串。

    rest 是这个标签后面的原文：`<span>` 后面没有 `</span>`，就按自闭合出，
    不然 Qt 会把后面整段都当成这个标签的内容，样式一路吞下去。
    """
    m = _HTML_TAG_FULL_RE.match(tag)
    if not m:
        return ""
    closing, name, attrs, self_close = m.group(1), m.group(2).lower(), m.group(3), m.group(4)
    if name not in HTML_TAGS or name in _DROP_BLOCK_TAGS:
        return ""
    if name == "img":
        return ""  # Qt 的富文本加载不了本地图片，留着也是坏图
    if closing:
        return f"</{name}>"
    if self_close or name in _HTML_VOID_TAGS:
        # 空标签（`<br>`、`<hr>` 这类）Qt 里写成 `<br>` 就够，别写成 `<br></br>`。
        return f"<{name}{_clean_attrs(attrs)}>"
    if not _needs_close(name, rest):
        return f"<{name}{_clean_attrs(attrs)} />"
    return f"<{name}{_clean_attrs(attrs)}>"


def _needs_close(name: str, rest: str) -> bool:
    """这个开标签在后面的文字里有没有对应的 `</name>`。没有就当它是自闭合的。"""
    if not rest:
        return False
    return bool(re.search(rf"<\s*/\s*{re.escape(name)}\s*>", rest, re.I))


def _html_block_start(line: str) -> Optional[str]:
    """这一行是不是块级 HTML 的开头；是就返回标签名（小写）。"""
    s = line.lstrip()
    m = _HTML_TAG_OPEN_RE.match(s)
    if not m:
        return None
    name = m.group(2).lower()
    return name if name in _HTML_BLOCK_TAGS else None


def _html_block_span(lines: list[str], i: int) -> int:
    """从第 i 行开始的 HTML 块到哪一行结束（返回下一行下标）。"""
    start = lines[i].lstrip()
    m = _HTML_TAG_OPEN_RE.match(start)
    if not m:
        return i + 1
    closing, name = m.group(1), m.group(2).lower()
    if closing or name in _HTML_VOID_TAGS:
        return i + 1
    open_re = re.compile(rf"<\s*{re.escape(name)}\b", re.I)
    close_re = re.compile(rf"<\s*/\s*{re.escape(name)}\s*>", re.I)
    depth = 0
    seen_open = False
    j = i
    n = len(lines)
    while j < n:
        line = lines[j]
        if j > i and not line.strip():
            # 块里夹空行、又还没闭合：当成写漏了闭合标签，别把后文全吞掉
            return j
        opens = len(open_re.findall(line))
        closes = len(close_re.findall(line))
        if opens:
            seen_open = True
        depth += opens - closes
        if seen_open and depth <= 0:
            return j + 1
        j += 1
    return n


def _html_block_spans(lines: list[str]) -> list[tuple[int, int]]:
    """文里所有块级 HTML 的 [起始行, 结束行)。"""
    spans: list[tuple[int, int]] = []
    i = 0
    n = len(lines)
    while i < n:
        if _html_block_start(lines[i]):
            j = _html_block_span(lines, i)
            spans.append((i, j))
            i = j
            continue
        i += 1
    return spans


def _html_flags(lines: list[str]) -> list[bool]:
    """每一行是否属于块级 HTML（含首尾行）。"""
    flags = [False] * len(lines)
    for a, z in _html_block_spans(lines):
        for k in range(a, min(z, len(lines))):
            flags[k] = True
    return flags

# 手写锚点：`<a id="item-1-1"></a>`、`<a name="foo"></a>`。
# 从别的板子（参考板子那种）整段贴进来时常见，写目录 `[快读](#item-1-1)`
# 就是靠它配对。锚点名只认不惹事的字符，别让引号、尖括号混进来。
_ANCHOR_RE = re.compile(
    r"""<a\s+[^<>]*?\b(?:id|name)\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s"'<>`]+))""",
    re.I)
# 整行只有锚点标签（可能多个、可能带空格）。`<a id=...></a>` 这种。
_ANCHOR_LINE_RE = re.compile(
    r'''^\s*(?:<a\s+[^<>]*?\b(?:id|name)\s*=\s*(?:"[^"]+"|'[^']+'|[^\s"'<>`]+)'''
    r'''\s*></a>\s*)+$''', re.I)


def collect_anchors(lines: list[str]) -> dict[str, int]:
    """整篇里的手写锚点：锚点名 -> 所在行号（从 0 数）。

    围栏代码块里的 `<a id=...>` 是字面量，不算锚点。
    """
    inside = _fence_flags(lines)
    out: dict[str, int] = {}
    for i, line in enumerate(lines):
        if inside[i] or "<" not in line:
            continue
        for m in _ANCHOR_RE.finditer(line):
            name = (m.group(1) or m.group(2) or m.group(3) or "").strip()
            if name and name not in out:
                out[name] = i
    return out


def anchor_line(text: str, name: str) -> int:
    """锚点 `name` 在整篇第几行；找不到返回 -1。"""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return collect_anchors(lines).get((name or "").strip(), -1)



def _split_inline(text: str, flags: int = 0,
                  href: str = "") -> list[Span]:
    """把一行文字切成带样式的 span 列表。

    做法是「找到最靠前的一个标记，切开，递归处理两边」。
    递归深度受文本长度限制，正常题解不会嵌套十几层。

    HTML 标签也在这条链里：行内标签原样留成一个 html=True 的 span
    （渲染时不再转义），标签之间的文字照常走 Markdown。
    """
    if not text:
        return []

    best_pos = len(text)
    best_rule = ""
    best_m = None

    # 链接优先：链接文字里可能还有粗体，那个交给内层递归处理
    for name, rx in (
        ("image", _IMAGE_RE),
        ("link", _LINK_RE),
        ("autolink", _AUTOLINK_RE),
    ):
        m = rx.search(text)
        if m and m.start() < best_pos:
            best_pos, best_rule, best_m = m.start(), name, m

    for name, rx in _INLINE_RULES:
        m = rx.search(text)
        if m and m.start() < best_pos:
            best_pos, best_rule, best_m = m.start(), name, m

    # 行内 HTML。只收白名单里、以 `<tag` 或 `</tag` 开头的那一小段，
    # 而且不能落在行内代码里——代码里的 `<` 是字面量。
    #
    # 自闭合的判断：`<span>` 后面得有 `</span>`，才按开标签留；
    # 孤零零一个 `<span>` 没有收尾，就当它是个自闭合的装饰标签。
    hm = _INLINE_HTML_RE.search(text)
    while hm and hm.start() < best_pos:
        # 前面如果有个还没闭合的反引号代码段，说明这个 `<` 在代码里。
        if text.count("`", 0, hm.start()) % 2 != 0:
            hm = _INLINE_HTML_RE.search(text, hm.end())
            continue
        tag = hm.group(0)
        if not tag.startswith("</") and not tag.rstrip(">").endswith("/"):
            name = re.match(r"<\s*([A-Za-z][A-Za-z0-9-]*)", tag)
            if (name and tag.rstrip().endswith(">") and "=" in tag) and \
                    not _needs_close(name.group(1), text[hm.end():]):
                # 没有配对的闭合标签：不是想包一段文字，是个孤标签。
                # 不动它，让它在 `_esc` 里按源码显示，免得吞掉后文样式。
                hm = _INLINE_HTML_RE.search(text, hm.end())
                continue
        best_pos, best_rule, best_m = hm.start(), "html", hm
        break

    if best_m is None:
        return [Span(text, flags, href)]

    out: list[Span] = []
    if best_pos > 0:
        out.extend(_split_inline(text[:best_pos], flags, href))

    if best_rule == "image":
        # 图片按普通链接处理：文字用 alt，链接指向原图。
        # 没写 alt 的话补一句「图片」，不然预览里空着，看着像丢了东西。
        alt, url = best_m.group(1), best_m.group(2)
        out.append(Span(alt or "图片", flags | IMAGE_FLAG, url, image=True))
    elif best_rule == "link":
        label, url = best_m.group(1), best_m.group(2)
        out.extend(_split_inline(label, flags, url))
    elif best_rule == "autolink":
        url = best_m.group(1)
        out.append(Span(url, flags | UNDERLINE, url))
    elif best_rule == "html":
        cleaned = _clean_html_tag(best_m.group(0), text[best_m.end():])
        if cleaned:
            out.append(Span(cleaned, flags, href, html=True))
    else:
        inner = best_m.group(1)
        add = {
            "code": CODE,
            "underline": UNDERLINE,
            "bold": BOLD,
            "bold_u": BOLD,
            "bolditalic": BOLD | ITALIC,
            "strike": STRIKE,
            "highlight": HIGHLIGHT,
            "italic": ITALIC,
            "italic_u": ITALIC,
        }[best_rule]
        # 代码里不再解析别的标记，直接成段
        if best_rule == "code":
            out.append(Span(inner, flags | add, href))
        else:
            out.extend(_split_inline(inner, flags | add, href))

    rest = text[best_m.end():]
    if rest:
        out.extend(_split_inline(rest, flags, href))
    return out


def _plain(spans: list[Span]) -> str:
    return "".join(s.text for s in spans)


# ---------------------------------------------------------------------------
# 块级解析
# ---------------------------------------------------------------------------

_FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^\s`]*)")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_HR_RE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_QUOTE_RE = re.compile(r"^\s{0,3}>\s?(.*)$")
_UL_RE = re.compile(r"^(\s*)([-*+])\s+(.*)$")
_OL_RE = re.compile(r"^(\s*)(\d{1,9})[.)]\s+(.*)$")
_TASK_RE = re.compile(r"^\[([ xX])\]\s+(.*)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
# 缩进代码块：行首 4 空格或一个 tab
_INDENT_CODE_RE = re.compile(r"^(?: {4}|\t)")


def _table_cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    # 转义过的竖线先占个位，别被当成分隔
    s = s.replace(r"\|", "\x00")
    return [c.strip().replace("\x00", "|") for c in s.split("|")]


def _align_of(cell: str) -> str:
    c = cell.strip()
    if c.startswith(":") and c.endswith(":"):
        return "center"
    if c.endswith(":"):
        return "right"
    return "left"


def parse(text: str, quote_level: int = 0) -> list[Block]:
    """把整篇 Markdown 解析成块列表。

    quote_level 只是往下传：引用里再解析出来的块，会被标成「在几层引用里」。
    """
    # 从 Windows 记事本、以及带 BOM 的 UTF-8 文件读进来，开头会有一个
    # U+FEFF。不去掉的话第一个 `#` 前面多了个看不见的字符，标题就认不出来。
    src = (text or "").lstrip("\ufeff")
    lines = src.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[Block] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]

        # 整行 HTML 注释：解析器本来不认 HTML，但分页符（以及以后可能加的
        # 别的东西）就是靠这种写法藏的。不当它不存在，预览里就会平白多
        # 一行 `<!-- pagebreak -->`。
        if _COMMENT_RE.match(line):
            i += 1
            continue

        # 整行手写锚点（`<a id="item-1-1"></a>`）：只当跳转目标，不进正文。
        # 参考板子里每个小节前面都贴着这么一行，不跳过就会在预览里多出
        # 一行字面量，还占地方。
        if _ANCHOR_LINE_RE.match(line):
            i += 1
            continue

        # 空行
        if not line.strip():
            i += 1
            continue

        # 目录占位：一行 `[TOC]`。先占个空块，等整篇切完页，
        # split_pages 会把全篇标题和页码填进它的 `toc` 里。
        if _TOC_RE.match(line):
            blocks.append(Block("toc", line=i))
            i += 1
            continue

        # 块级 HTML：整块原样保留，里面的 Markdown 不再解析。
        #
        # 只有「一行以白名单块级标签开头」才算，而且要求它自己闭合
        # （或者到下一个空行）——手写的 `<span>` 那种行内标签不会被
        # 当成整块 HTML 吞掉。这样 `<div style="...">...</div>`、
        # 多行的 `<table>` 都能原样进预览。
        if _html_block_start(line):
            j = _html_block_span(lines, i)
            raw = "\n".join(lines[i:j])
            cleaned = sanitize_html(raw).strip()
            if cleaned:
                blocks.append(Block("html", raw=cleaned, line=i))
            i = j
            continue

        # 缩进代码块：行首 4 个空格。
        #
        # 这是 Markdown 的老写法，但从别处（博客、题库题解、PDF 复制）
        # 抄题解进来时最常见的形态——网上很多题解的代码没有围栏，
        # 只有缩进。不认它的话，整段代码会被当成普通段落，空格全被
        # 合并、行挤成一坨，看着像乱码。
        #
        # 必须在列表之后判断？不——必须在**列表之前**排除掉列表项里的
        # 缩进，所以这里要求「4 空格缩进 + 不是列表项」。
        if _INDENT_CODE_RE.match(line) and not _UL_RE.match(line.lstrip()):
            code_start = i
            body2: list[str] = []
            while i < n:
                cur = lines[i]
                if _INDENT_CODE_RE.match(cur):
                    # 去掉 4 个空格（或一个 tab），其余缩进保留
                    body2.append(re.sub(r"^(?: {4}|\t)", "", cur, count=1))
                    i += 1
                elif not cur.strip():
                    # 空行接空行：只有后面还有缩进代码才算这一段的一部分
                    j = i + 1
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and _INDENT_CODE_RE.match(lines[j]):
                        body2.extend([""] * (j - i))
                        i = j
                    else:
                        break
                else:
                    break
            while body2 and not body2[-1].strip():
                body2.pop()
            blocks.append(Block("code", lang="", lines=body2, line=code_start))
            continue

        # 围栏代码块：里面的东西一个字都不解析
        m = _FENCE_RE.match(line)
        if m:
            fence_line = i
            fence = m.group(2)
            lang = m.group(3)
            body: list[str] = []
            i += 1
            while i < n:
                close = lines[i].strip()
                if close.startswith(fence[0] * len(fence)) and \
                        set(close) <= {fence[0]}:
                    i += 1
                    break
                body.append(lines[i])
                i += 1
            blocks.append(Block("code", lang=lang, lines=body, line=fence_line))
            continue

        # 分隔线（必须在列表之前判断：`- - -` 会被当成列表）
        if _HR_RE.match(line):
            blocks.append(Block("hr", line=i))
            i += 1
            continue

        # 标题
        m = _HEADING_RE.match(line)
        if m:
            blocks.append(Block(
                "heading", _split_inline(m.group(2)), level=len(m.group(1)),
                line=i))
            i += 1
            continue

        # 表格：当前行带竖线，下一行是分隔行
        if "|" in line and i + 1 < n and _TABLE_SEP_RE.match(lines[i + 1]):
            table_start = i
            head = _table_cells(line)
            aligns = [_align_of(c) for c in _table_cells(lines[i + 1])]
            rows: list[list[list[Span]]] = []
            rows.append([_split_inline(c) for c in head])
            i += 2
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append([_split_inline(c) for c in _table_cells(lines[i])])
                i += 1
            # 对齐数组补齐到列数
            while len(aligns) < len(head):
                aligns.append("left")
            blocks.append(Block("table", rows=rows, aligns=aligns[:len(head)],
                                line=table_start))
            continue

        # 引用：连着几行 > 合成一块
        if _QUOTE_RE.match(line):
            quota: list[str] = []
            quota_lines: list[int] = []
            while i < n:
                mq = _QUOTE_RE.match(lines[i])
                if not mq:
                    break
                quota.append(mq.group(1))
                quota_lines.append(i)
                i += 1
            # 引用内部再按块解析一遍（题解里常见「引用一段代码」）。
            # 不用一个空的 quote 块包起来——直接把这些块的 quote_level 加一，
            # 渲染时按层缩进、画竖线，不会多出一个空框。
            inner = parse("\n".join(quota), quote_level + 1)
            # 内部块的行号是相对引用首行的，换回本页行号。
            for b in inner:
                if b.line >= 0:
                    b.line = quota_lines[min(b.line, len(quota_lines) - 1)]
            blocks.extend(inner)
            continue

        # 列表
        m = _UL_RE.match(line) or _OL_RE.match(line)
        if m:
            ordered = bool(_OL_RE.match(line))
            while i < n:
                m = (_OL_RE.match(lines[i]) if ordered
                     else _UL_RE.match(lines[i]))
                if not m:
                    # 列表项之间的空行不算结束，后面还有列表项就继续
                    if not lines[i].strip():
                        j = i + 1
                        while j < n and not lines[j].strip():
                            j += 1
                        if j < n:
                            nxt = (_OL_RE.match(lines[j]) if ordered
                                   else _UL_RE.match(lines[j]))
                            if nxt:
                                i = j
                                continue
                    break
                indent = len(m.group(1).expandtabs(4))
                content = m.group(3)
                checked: Optional[bool] = None
                mt = _TASK_RE.match(content)
                if mt and not ordered:
                    checked = mt.group(1).lower() == "x"
                    content = mt.group(2)
                marker = (f"{m.group(2)}." if ordered else "•")
                if checked is not None:
                    # 用 □ / ✓ 而不是 ☐ / ☑：后两个在微软雅黑里没有字形，
                    # 预览里会显示成一个空豆腐块（实测）。这两个是中文
                    # 标点区里的常用符号，字体一定带。
                    marker = "✓" if checked else "□"
                blocks.append(Block(
                    "list", _split_inline(content),
                    ordered=ordered, marker=marker,
                    depth=min(indent // 2, 4),
                    checked=checked,
                    line=i,
                ))
                i += 1
            continue

        # 普通段落：一直吃到空行或者下一个块的开头
        para_start = i
        para: list[str] = []
        while i < n and lines[i].strip():
            l2 = lines[i]
            if para and (
                _FENCE_RE.match(l2) or _HEADING_RE.match(l2)
                or _TOC_RE.match(l2)
                or _HR_RE.match(l2) or _html_block_start(l2)
                or _QUOTE_RE.match(l2)
                or _UL_RE.match(l2) or _OL_RE.match(l2)
                or _COMMENT_RE.match(l2)
                or ("|" in l2 and i + 1 < n and _TABLE_SEP_RE.match(lines[i + 1]))
            ):
                break
            para.append(l2)
            i += 1

        # 段落里的软换行：行尾两个空格（或反斜杠）才是硬换行。
        # 这一点照 CommonMark 来——不然中文段落每敲一次回车就断一行，
        # 预览里全是碎句。
        merged: list[Span] = []
        for k, p in enumerate(para):
            hard = p.endswith("  ") or p.endswith("\\")
            piece = p.rstrip("\\") if p.endswith("\\") else p
            merged.extend(_split_inline(piece))
            if k < len(para) - 1:
                merged.append(Span("\n" if hard else " "))
        blocks.append(Block("para", merged, line=para_start))

    # 本层新建的块还没标引用层数（默认 0）；从嵌套 parse 回来的块已经标好了，
    # 它们是非 0 的，别覆盖。
    if quote_level:
        for b in blocks:
            if not b.quote_level:
                b.quote_level = quote_level

    return blocks


# ---------------------------------------------------------------------------
# 分页
# ---------------------------------------------------------------------------

# 一页最多放多少行。按「可见行」算：代码块里的每一行算一行，
# 表格的每一行算一行，普通段落按折行估算。
#
# 为什么按行数而不是按渲染后的像素高度：算像素得先排版，而封面
# （mdrender）是在另一个模块里、还要等控件有宽度。行数是纯文本就能
# 算出来的，切页时不用碰任何控件，改一个字也不用重新量一遍。
# 代价是行高不一样（标题比正文高、代码块更矮），所以这里给一个
# 偏保守的值，让「一页」在视觉上不超出 A4。
#
# 40 是怎么来的：A4 去掉页边距后版心高约 949 个 96dpi 逻辑像素，
# 而按 `_unit_cost` 累加到 46 行时实测排出 1068 像素——超了 12%，
# 导 PDF 时那一页就会被切成两张纸。拿 40 行去试，各页最高 900，
# 留得住余量；再往下调只会让纸空一截。宽度变了也不用重算：560 到
# 700 逻辑宽之间都验过，没有一页溢出。
PAGE_LINES = 40


@dataclass
class Page:
    """一页：属于这一页的 Markdown 原文 + 它覆盖的行号范围。

    `text` 是**可以直接喂给编辑器的原文片段**（翻页时编辑区就换成它），
    `blocks` 是同一段解析出来的结构（预览用）。
    行号左闭右开 [start_line, end_line)，按全文 split("\\n") 的下标算。
    """

    text: str
    blocks: list[Block]
    start_line: int
    end_line: int
    title: str = ""

    @property
    def empty(self) -> bool:
        return not any(b.kind != "blank" for b in self.blocks)

    @property
    def line_count(self) -> int:
        return max(0, self.end_line - self.start_line)


def _unit_cost(line: str) -> float:
    """这一行在页面上大约占几行的高度。

    标题、空行、代码行、表格行的高度差挺大，全当 1 行算的话，
    一页里塞三个标题和塞三行正文会完全不一样。这里给个粗估：
    标题占 1.8 行（上下留白多），空行 0.5，其余按长度折算。
    """
    s = line.strip()
    if not s:
        return 0.5
    if s.startswith("#"):
        return 1.8
    if s.startswith("|"):
        return 1.1
    # 长行会折行。中文按字符数估，一屏大概 60 多个字宽。
    return max(1.0, len(line) / 62.0)


def _fence_flags(lines: list[str]) -> list[bool]:
    """每一行是否处在围栏代码块内部（含围栏行本身）。

    代码块不能被劈开：劈开之后预览里会出现两个残缺的块、
    编辑区里那个 ``` 也配对不上。
    """
    inside = [False] * len(lines)
    fence = ""
    for i, line in enumerate(lines):
        s = line.strip()
        if fence:
            inside[i] = True
            if s.startswith(fence) and set(s) <= {fence[0]}:
                fence = ""
            continue
        m = _FENCE_RE.match(line)
        if m:
            fence = m.group(2)
            inside[i] = True
    return inside


def _break_candidates(lines: list[str]) -> list[int]:
    """可以在它**前面**断页的行号。

    只在「块边界」断：空行之后、或者标题之前。段中间、代码块中间、
    表格中间、HTML 块中间断页，翻过去会看到一个从半句开始的页面，
    比页长了还难受。
    """
    inside = _fence_flags(lines)
    html = _html_flags(lines)
    out: list[int] = []
    for i in range(1, len(lines)):
        if inside[i] or inside[i - 1]:
            # 代码块整体不拆：只有围栏块的前一行（块外）可以断
            continue
        if html[i] or html[i - 1]:
            # HTML 块也不拆：整块是一张表格 / 一个卡片时，劈开就烂了
            continue
        prev = lines[i - 1]
        cur = lines[i]

        def _anchor_before(idx: int) -> int:
            """标题上面（可能隔着空行）贴着的 `<a id=...>` 行号；没有返回 -1。"""
            k = idx - 1
            while k > 0 and not lines[k].strip():
                k -= 1
            if k > 0 and _ANCHOR_RE.search(lines[k]) and \
                    not lines[k].lstrip().startswith("#"):
                return k
            return -1

        is_heading = cur.lstrip().startswith("#") or _TOC_RE.match(cur)
        # 标题前面：紧贴着标题起新页，正好是「换一页」。
        # 标题上面贴着锚点行的话，断在锚点行前面，让锚点跟标题同页——
        # 不然锚点留在上一页末尾，点目录跳过来只看到一张只有锚点的空纸。
        if is_heading:
            k = _anchor_before(i)
            out.append(k if k > 0 else i)
            continue
        # 上一个块结束（空行）之后。
        # 空行后面紧跟标题时这里先命中，所以标题带锚点的情况要在上面拦掉。
        if not prev.strip():
            out.append(i)
            continue
    return out


def collect_headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """整篇标题：(行号, 级别, 文字)。围栏代码里的 `#` 不算。

    目录和编辑器那个「跳到标题」都靠它；两边共用同一份扫描规则，
    不然会出现「目录里看得到、下拉框里找不到」这种对不上的事。
    """
    inside = _fence_flags(lines)
    out: list[tuple[int, int, str]] = []
    for i, line in enumerate(lines):
        if inside[i]:
            continue
        m = _HEADING_RE.match(line)
        if not m:
            continue
        text = _plain(_split_inline(m.group(2))).strip()
        if text:
            out.append((i, len(m.group(1)), text))
    return out


def _fence_block_spans(lines: list[str]) -> list[tuple[int, int]]:
    """每个围栏代码块的 [起始行, 结束行)，含围栏本身。"""
    inside = _fence_flags(lines)
    spans: list[tuple[int, int]] = []
    i = 0
    n = len(lines)
    while i < n:
        if not inside[i]:
            i += 1
            continue
        a = i
        while i < n and inside[i]:
            i += 1
        spans.append((a, i))
    return spans


def _pull_heading_back(lines: list[str], inside: list[bool],
                       candidates: set[int], start: int, end: int) -> int:
    """页尾只剩一个光秃秃的标题时，把这个断点提到标题前面。

    标题落在页底、它的正文翻到下一页，读起来像两个八竿子打不着的东西。
    `#include` 那种在围栏代码块里的行也以 `#` 开头，所以要拿 inside
    排掉——不然会把一个代码块从中间提上来。

    标题上面那行如果是 `<a id="item-1-1"></a>` 这种锚点，得跟标题留在
    同一页——不然锚点落在上一页末尾，手写目录点过来就翻到一张只有
    锚点的纸上了。
    """
    j = end - 1
    while j > start and not lines[j].strip():
        j -= 1
    if j <= start or j >= len(lines):
        return end
    if inside[j] or j not in candidates:
        return end
    if not (lines[j].lstrip().startswith("#") or _TOC_RE.match(lines[j])):
        return end
    # 往标题上面找：越过空行和锚点行，落在第一个能断的地方。
    # 找不到就返回 end（不动），宁可标题留在页底。
    k = j - 1
    while k > start:
        t = lines[k].strip()
        if not t or _ANCHOR_RE.search(t):
            k -= 1
            continue
        break
    if k >= start and k in candidates and not inside[k]:
        return k
    return end


def split_pages(text: str, page_lines: int = PAGE_LINES) -> list[Page]:
    """把整篇 Markdown 自动切成若干页，不需要任何分隔符。

    规则：从上往下累加「行高」，到一页的量就在最近的合法块边界
    断页。断点优先选标题前（这样每页大体从一个标题开始），
    找不到就用空行后，都没有就按行硬断（实在是一大段）。

    没有分页符，也不用记住任何记号——写多少，自动分多少。
    """
    src = (text or "").lstrip("\ufeff")
    lines = src.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines:
        lines = [""]

    n = len(lines)
    inside_flags = _fence_flags(lines)
    # 全篇标题先扫出来：目录条目和页码要用，`[TOC]` 占的高度也要按它估。
    headings = collect_headings(lines)
    candidates = set(_break_candidates(lines))
    # 手写分页符。代码块里的那一行不算——围栏里的一切都是字面量。
    forced = {i for i in range(n)
              if not inside_flags[i] and _PAGE_BREAK_RE.match(lines[i])}
    # 每个围栏代码块 / HTML 块的 [起, 止)。断页点绝不允许落进块内部。
    fences = _fence_block_spans(lines) + list(_html_block_spans(lines))

    def _inside_fence(idx: int) -> tuple[int, int] | None:
        """idx 落在哪个代码块里（含围栏行）；不在任何一个里就返回 None。"""
        for a, z in fences:
            if a <= idx < z:
                return a, z
        return None

    pages: list[Page] = []
    start = 0

    while start < n:
        # 文末剩的只是几个空行时，不要再开一张纸。开着就是一张纯白页：
        # 预览里多出一张空白纸，打印出来更是白纸一张。
        if pages and not any(line.strip() for line in lines[start:]):
            prev = pages[-1]
            tail = "\n".join(lines[start:])
            prev.text = f"{prev.text}\n{tail}" if prev.text else tail
            prev.end_line = n
            break

        # 连着两个分页符 = 中间那一页是**故意留白**的（以后补写）。
        # 断页时已经把注释行留在上一页末尾，所以走到这儿还看见分页符，
        # 说明它是紧跟在上一个分页符后面的，前一张纸后面就该空一页。
        # 文首那一个不算：它前面根本没有内容可断，当成空行去掉。
        if start in forced:
            if pages:
                pages.append(Page(text="", blocks=[],
                                  start_line=start, end_line=start + 1,
                                  title=_page_title([], len(pages))))
            start += 1
            continue

        cost = 0.0
        end = n
        last_good = -1
        # 这一段里**手工分页**的位置。有就优先用：人写下的分页是命令，
        # 不是建议——自动排版不许越过它去凑页数。
        forced_end = -1
        i = start
        while i < n:
            if i > start and i in forced:
                # 断在分页符**之后**：那行注释本身留在上一页末尾，
                # 它渲染出来是空的，新的一页从它下一行干净地开始。
                forced_end = i + 1
                break
            # `[TOC]` 一行会展开成整张目录——按**它后面**的标题条数估算
            # 它占几行（跟 _fill_toc 一个口径：目录只收它后面的标题，
            # 按全篇标题算会把目录页估得偏高、白空一截），不然一页只有
            # 一行占位、实际排出来却是十几条，整页溢出。
            line_cost = _unit_cost(lines[i])
            if not inside_flags[i] and _TOC_RE.match(lines[i]):
                after = sum(1 for ln, _lv, _tx in headings if ln > i)
                line_cost = 1.0 + 0.9 * max(1, after)
            if cost + line_cost > page_lines and i > start:
                if i in candidates:
                    last_good = i
                break
            cost += line_cost
            if i in candidates:
                last_good = i
            i += 1

        if forced_end > start:
            end = forced_end
        elif i < n:
            end = last_good if last_good > start else i
        if end <= start:
            end = min(start + 1, n)

        # 兜底：断点落在代码块中间就推到块尾。宁可这一页长一点，
        # 也不能让预览里出现半截围栏。
        # 手工分页不在这条规则下：人都写到 `<!-- pagebreak -->` 了，
        # 就别再替他挪。
        if not (forced_end > start):
            span = _inside_fence(end)
            if span is not None and span[1] > end:
                end = span[1]
        if end <= start:
            end = n

        # 页尾别留一个孤零零的标题，它的小节正文全在下一页。
        if not (forced_end > start):
            end = _pull_heading_back(
                lines, inside_flags, candidates, start, end)
        if end <= start:
            end = n

        chunk = "\n".join(lines[start:end])
        blocks = parse(chunk)
        pages.append(Page(
            text=chunk, blocks=blocks,
            start_line=start, end_line=end,
            title=_page_title(blocks, len(pages)),
        ))
        start = end

    if not pages:
        pages.append(Page(text="", blocks=[], start_line=0, end_line=0,
                          title="第 1 页"))
    _fill_toc(pages, headings)
    return pages


def _fill_toc(pages: list[Page], headings: list[tuple[int, int, str]]) -> None:
    """把全篇标题和页码填进每个 `toc` 块。

    行号是**全文**的行号（编辑器那边点一下要能跳到那一行），
    页码从 1 数（给人看的是第几页）。
    """
    if not headings:
        for pg in pages:
            for b in pg.blocks:
                if b.kind == "toc":
                    b.toc = []
        return

    # 先把「标题 -> 第几页」算好。目录条目里带的页码就是这个页码。
    pages_of: list[tuple[int, int, str, int]] = []
    for line_no, level, text in headings:
        pg_no = 1
        for i, pg in enumerate(pages):
            if pg.start_line <= line_no < pg.end_line:
                pg_no = i + 1
                break
        pages_of.append((line_no, level, text, pg_no))

    # 每个 `[TOC]` 只收**它自己后面**的标题：目录不该把 `[TOC]` 之前的
    # 「前言」「目录」这些标题也收进去（那样 `## 目录` 自己还会出现在
    # 目录里）。所以得知道这个 toc 块对应原文哪一行。
    #
    # `Page.text` 是切这页时的原文片段，按行拆开找 `[TOC]` 行、按出现
    # 顺序对应该页里的 toc 块——同一个页里写两个 `[TOC]` 也不会串。
    for pg in pages:
        pg_lines = pg.text.split("\n")
        inside = _fence_flags(pg_lines)
        toc_lines = [
            pg.start_line + off
            for off, line in enumerate(pg_lines)
            if _TOC_RE.match(line) and not inside[off]
        ]
        # 手造出来的 toc 块（解析时不是从 `[TOC]` 行来的）数量可能对
        # 不上，这时退回「全给」，别让它空着。
        for idx, b in enumerate(x for x in pg.blocks if x.kind == "toc"):
            if idx < len(toc_lines):
                cut = toc_lines[idx]
                b.toc = [
                    (lv, tx, ln, pno)
                    for (ln, lv, tx, pno) in pages_of
                    if ln > cut
                ]
            else:
                b.toc = [
                    (lv, tx, ln, pno)
                    for (ln, lv, tx, pno) in pages_of
                ]


def _page_title(blocks: list[Block], index: int) -> str:
    """这一页的标题：取第一个标题块，没有就用页号。"""
    for b in blocks:
        if b.kind == "heading":
            t = _plain(b.spans).strip()
            if t:
                return t
    return f"第 {index + 1} 页"


# ---------------------------------------------------------------------------
# 大纲（给预览左边那栏用）
# ---------------------------------------------------------------------------

def outline(blocks: list[Block]) -> list[tuple[int, str]]:
    """取出所有标题，(级别, 文字)，用来生成目录。"""
    return [(b.level, _plain(b.spans).strip())
            for b in blocks if b.kind == "heading" and _plain(b.spans).strip()]


# ---------------------------------------------------------------------------
# 统计
# ---------------------------------------------------------------------------

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def stats(text: str) -> tuple[int, int]:
    """(字数, 行数)。中文按字算，英文按词算，这是写作时最常用的口径。"""
    src = text or ""
    # 分页符这类「藏起来的」注释不算字。不然每插一个分页符，底下的
    # 字数就凭空多两个，看着像写了东西。
    src = "\n".join("" if _COMMENT_RE.match(l) else l
                    for l in src.split("\n"))
    cjk = len(_CJK_RE.findall(src))
    # 去掉中文和 markdown 标记后剩下的按空格切词
    rest = _CJK_RE.sub(" ", src)
    rest = re.sub(r"[#*`>~=|_\-\[\]()]", " ", rest)
    words = [w for w in rest.split() if w]
    return cjk + len(words), src.count("\n") + 1
