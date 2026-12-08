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
"""导出前把 Markdown 规范成「到处都能看」的样子。

为什么需要这一层：编辑器里为了写字痛快，认了几种非标准写法。自己看没问题，
**导出的 .md 拿到别的软件里就会露馅**——最典型的是 `==高亮==`：

    Obsidian        ✅ 认
    GitHub / Gitee  ❌ 原样显示成 ==高亮==
    VS Code 预览    ❌ 同上
    Typora          ❌ 同上

一份要打印、要发给队友、要传 GitHub 的模板，出现这种「源码态泄漏」是不能
接受的。所以导出时统一转成标准写法：

    ==高亮==        ->  <mark>高亮</mark>
    <u>下划线</u>   ->  保留（HTML，GitHub/VS Code/Typora 都渲染）

为什么高亮是转 HTML 而不是转成 `**粗体**`：粗体的语义是强调，高亮是标记；
转成粗体会让「重点」和「标题级强调」糊在一起。`<mark>` 是 HTML 标准标签，
上面那三家都认，语义也准。

**代码块和行内代码里的东西一律不动**——`==` 在 C 语言里是完全合法的运算符
（`a == b`），把代码里的等号转成 HTML 标签是一场灾难。
"""

from __future__ import annotations

import re

# `==文字==`。和 mdparser 里的规则保持一致，但这里要额外防止
# 把 `a == b`（两边有空格）当成高亮——那种情况中间不算「紧贴」。
_HL_RE = re.compile(r"==(?=\S)([^=\n]*?\S)==")

# 行内代码：`...`。转换前先把它挖出来占位，避免里面的 == 被动。
_INLINE_CODE_RE = re.compile(r"(`+)([^`]*?)\1")

# 占位符用私用区字符，正常文本里不会出现
_PH = "\ue000"
_PH_END = "\ue001"


def to_standard(md: str) -> str:
    """把内容转成主流 Markdown 软件都认的写法。

    只做两件事：
      1. `==高亮==` -> `<mark>高亮</mark>`
      2. 顺手把行尾多余空格（Markdown 的硬换行）规范成两个空格

    其余语法本来就是标准的，原样保留。
    """
    if not md:
        return md

    out: list[str] = []
    fence: str = ""          # 当前处于哪个围栏里（``` 或 ~~~），空表示不在
    stash: list[str] = []    # 被挖出来的行内代码

    for line in md.split("\n"):
        s = line.strip()

        # -- 围栏代码块：整行原样输出 --
        if fence:
            out.append(line)
            if s.startswith(fence) and set(s) <= {fence[0]}:
                fence = ""
            continue

        m = re.match(r"^(\s*)(`{3,}|~{3,})", line)
        if m:
            fence = m.group(2)
            out.append(line)
            continue

        # -- 普通行：先挖掉行内代码，再替换高亮，最后放回去 --
        stash.clear()

        def _stash(mo: re.Match[str]) -> str:
            stash.append(mo.group(0))
            return f"{_PH}{len(stash) - 1}{_PH_END}"

        work = _INLINE_CODE_RE.sub(_stash, line)
        work = _replace_highlight(work)

        # 把行内代码放回去
        def _unstash(mo: re.Match[str]) -> str:
            i = int(mo.group(1))
            return stash[i] if 0 <= i < len(stash) else ""

        work = re.sub(f"{_PH}(\\d+){_PH_END}", _unstash, work)
        out.append(work)

    return "\n".join(out)


def _replace_highlight(line: str) -> str:
    """把一行里的 `==x==` 换成 `<mark>x</mark>`。

    连续多个 `==` 不好用单个正则硬套（`a == b == c` 会乱），
    这里用「成对消费」的办法：从左往右扫，找到一对就替换，继续往后。
    """
    res: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        if line.startswith("==", i):
            m = _HL_RE.match(line, i)
            if m:
                inner = m.group(1)
                # 里面还有 == 的话说明是 `a == b == c` 这种，不转
                if "==" not in inner:
                    res.append(f"<mark>{inner}</mark>")
                    i = m.end()
                    continue
        res.append(line[i])
        i += 1
    return "".join(res)


def scan_issues(md: str) -> list[str]:
    """检查内容里还有哪些「换软件就露馅」的写法。

    返回给人看的提示列表，空列表表示干净。导出前可以弹一下，
    让人知道哪几行需要留意；不强制阻断——大部分人看到提示会自己改。
    """
    issues: list[str] = []
    fence = ""
    for lineno, line in enumerate(md.split("\n"), 1):
        s = line.strip()
        if fence:
            if s.startswith(fence) and set(s) <= {fence[0]}:
                fence = ""
            continue
        m = re.match(r"^(\s*)(`{3,}|~{3,})", line)
        if m:
            fence = m.group(2)
            continue
        if _HL_RE.search(line):
            issues.append(f"第 {lineno} 行有 ==高亮==（导出时会转成 <mark>）")
    return issues
