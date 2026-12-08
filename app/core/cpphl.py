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
"""C++ 代码着色。

为什么要它：模板页里放的全是板子——并查集、树状数组、线段树。一整块
纯色的代码在赛场上是真难扫，`if (fa[x] == x)` 和注释糊成一片。
加上着色之后，眼睛能直接跳到想找的那段。

只做「认得出结构」这一层，不做语义分析：

    注释 > 字符串 > 预处理 > 数字 > 关键字 / 类型 / 其他

为什么注释和字符串要最先吃掉：`// 这里用 " 引号"` 里的引号不能当成
字符串开头，`"//"` 里的斜杠也不能当注释。这两个东西互相包含，顺序错了
就会从某一行开始整篇涂错色。

着色结果返回 (文字, 类别) 的列表，颜色由渲染层按当前主题决定。
这样这个模块不依赖 Qt，能单独测。
"""

from __future__ import annotations

import re

# 类别名。渲染层把它们映射到主题色。
COMMENT = "comment"
STRING = "string"
PREPROC = "preproc"
NUMBER = "number"
KEYWORD = "keyword"     # if / for / return / struct …
TYPE = "type"           # int / long long / vector / ll …
FUNC = "func"           # 后面紧跟左括号的标识符
PLAIN = "plain"

# 控制流 + 修饰 + 常用运算词
_KEYWORDS = frozenset("""
if else for while do switch case default break continue return goto
try catch throw new delete sizeof using namespace template typename
const constexpr static inline explicit mutable volatile register
public private protected class struct enum union operator friend
virtual override final this nullptr true false auto decltype
""".split())

# 类型名。竞赛里手写的 `ll` `pii` 也算——它们在你眼里就是类型色。
_TYPES = frozenset("""
int long short char float double bool void signed unsigned
size_t string vector map set multiset multimap unordered_map
unordered_set queue priority_queue stack deque pair tuple array
bitset complex ll ull pii pll pdd vi vll vs vb
int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t
""".split())

_TOKEN_RE = re.compile(
    r"""
      (?P<comment> //[^\n]* | /\*.*?(\*/|\Z) )
    | (?P<string> "(?:\\.|[^"\\])*" | '(?:\\.|[^'\\])*' )
    | (?P<preproc> ^[ \t]*\#[^\n]* )
    | (?P<number>
          \b(?: 0[xX][0-9a-fA-F]+ | 0[bB][01]+
               | \d+\.?\d*(?:[eE][+-]?\d+)? )(?:[fFlLuU]+)?\b )
    | (?P<word> [A-Za-z_]\w* )
    """,
    re.VERBOSE | re.MULTILINE | re.DOTALL,
)

# 判断「这个词后面跟的是不是左括号」——是的话当函数名。
_CALL_RE = re.compile(r"\s*\(")


def tokenize(code: str, lang: str = "cpp") -> list[tuple[str, str]]:
    """把代码切成 (文字, 类别) 列表。空白和换行原样保留。

    不认识的语言一律原样返回——着色错乱比不着色更难看。
    """
    if not code:
        return []

    if not _is_cpp(lang):
        return [(code, PLAIN)]

    out: list[tuple[str, str]] = []
    pos = 0

    for m in _TOKEN_RE.finditer(code):
        if m.start() > pos:
            out.append((code[pos:m.start()], PLAIN))

        kind = m.lastgroup or PLAIN
        text = m.group(0)

        if kind == "word":
            if text in _KEYWORDS:
                kind = KEYWORD
            elif text in _TYPES:
                kind = TYPE
            elif _CALL_RE.match(code, m.end()):
                kind = FUNC
            else:
                kind = PLAIN
        out.append((text, kind))
        pos = m.end()

    if pos < len(code):
        out.append((code[pos:], PLAIN))

    return out


def _is_cpp(lang: str) -> bool:
    """这个语言名要不要着色。

    c / cpp / c++ / cc / cxx / stl 都是同一套。别的（python、bash、
    text）不动——没写对应规则还硬套 C++ 的颜色，出来是乱的。
    """
    n = (lang or "").strip().lower()
    return n in ("c", "cpp", "c++", "cxx", "cc", "h", "hpp", "stl")
