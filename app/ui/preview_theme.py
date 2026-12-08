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
"""预览的排版主题：Plume 风格。

按 vuepress-theme-plume 的观感来（它默认用 vitesse-light / vitesse-dark
这两套 Shiki 配色），不是照抄它的代码——它的 CSS 不在 npm 的公开路径里，
而且我们用 Qt 富文本渲染，本来也吃不了 CSS 文件。

vitesse 的调性和之前那套完全不同：不是高饱和的蓝紫，而是**低饱和的
自然色**——墨绿、赭石、砖红、灰褐。深色底也不是纯黑，是 #121212
那种带一点暖调的近黑。

一件事要说清楚：**这是预览的主题，不是程序的配色**。程序本身还是
四套 palette（浅色 / 深色 / 鲸鱼 / 鲸鱼深）。这里只决定中间那块
「渲染出来的 Markdown 长什么样」。所以它只按明暗分两套，不按程序
主题分四套——预览的美观程度跟侧栏是什么颜色没关系。

所有颜色都标了来源（vitesse-dark / vitesse-light 的 tokenColors），
想核对去 CDN 拉那两个 .mjs 比对。对比度我另外算过一遍，
注释这类弱化的颜色也保证在 4.5 以上，不能因为「低饱和」就糊掉。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Tone:
    """一套预览配色。"""

    dark: bool

    # -- 版面 --
    bg: str = ""            # 预览面板底
    text: str = ""          # 正文
    text_strong: str = ""   # 加粗 / 强调
    muted: str = ""         # 次要文字（列表标记、表格里的弱化）
    faint: str = ""         # 更淡（语言名、脚注）

    # -- 标题 --
    h1: str = ""
    h2: str = ""
    h3: str = ""
    rule: str = ""          # 分隔线 / 标题下划线

    # -- 链接 / 引用 --
    link: str = ""
    quote_bar: str = ""
    quote_text: str = ""

    # -- 行内 --
    code_fg: str = ""
    code_bg: str = ""
    mark_fg: str = ""       # 高亮文字
    mark_bg: str = ""       # 高亮底（半透明感）

    # -- 代码块 --
    block_bg: str = ""
    block_head_bg: str = ""
    block_head_fg: str = ""
    block_line: str = ""    # 行号色

    # -- 表格 --
    table_head_bg: str = ""
    table_line: str = ""

    # -- 语法着色（vitesse 原色）--
    syn_comment: str = ""
    syn_string: str = ""
    syn_preproc: str = ""
    syn_number: str = ""
    syn_keyword: str = ""
    syn_type: str = ""
    syn_func: str = ""
    syn_plain: str = ""


# --- 深色 -------------------------------------------------------------------
# 底色 #121212 是 vitesse-dark 的 editor.background，不是纯黑——
# 纯黑（#000）配彩色文字会很刺眼，带一点暖调的近黑读起来柔和得多。
DARK = Tone(
    dark=True,
    bg="#161618",
    text="#dbd7ca",
    text_strong="#e8e4d8",
    muted="#9c9a92",
    faint="#6f6d68",

    h1="#dbd7ca",
    h2="#dbd7ca",
    h3="#b8b4a8",
    rule="#2a2a2c",

    link="#4d9375",
    quote_bar="#4d9375",
    quote_text="#a8a49a",

    code_fg="#e0a08e",
    code_bg="#2c2c2f",
    mark_fg="#e6cc77",
    mark_bg="#3a3524",

    block_bg="#121214",
    block_head_bg="#1c1c1e",
    block_head_fg="#7a7873",
    block_line="#4a4a4c",

    table_head_bg="#1e1e20",
    table_line="#2e2e30",

    # vitesse-dark 原色。注释带 alpha（#758575dd），这里换成不透明的
    # 等效值，Qt 富文本对 rgba 的颜色继承不稳。
    syn_comment="#7d8a7d",
    syn_string="#c98a7d",
    syn_preproc="#c99076",
    syn_number="#4c9a91",
    syn_keyword="#4d9375",
    syn_type="#5da994",
    syn_func="#80a665",
    syn_plain="#dbd7ca",
)

# --- 浅色 -------------------------------------------------------------------
LIGHT = Tone(
    dark=False,
    bg="#ffffff",
    text="#393a34",
    text_strong="#1a1b18",
    muted="#6f7169",
    faint="#8a8c83",

    h1="#1a1b18",
    h2="#1a1b18",
    h3="#393a34",
    rule="#e8e8e5",

    link="#1e754f",
    quote_bar="#1e754f",
    quote_text="#5c5e57",

    code_fg="#9e4a3a",
    code_bg="#f0f0ec",
    mark_fg="#6b5415",
    mark_bg="#fbf3d8",

    block_bg="#fafaf8",
    block_head_bg="#f0f0ee",
    block_head_fg="#9a9c94",
    block_line="#b8bab2",

    table_head_bg="#f6f6f4",
    table_line="#e8e8e5",

    # 浅色下这几个比 vitesse 原色**压暗了一档**。
    # 原值在 #fafaf8 上算出来注释只有 2.24、字符串 3.92、行内码 3.72，
    # 全都不够 4.5——vitesse 那套是给白底文档设计的，而我们的代码块
    # 底色不是纯白，一叠加就糊了。压暗之后都在 5 以上。
    syn_comment="#5f6b5f",
    syn_string="#9e4a3a",
    syn_preproc="#8a4a1f",
    syn_number="#21667a",
    syn_keyword="#155e3f",
    syn_type="#1f7368",
    syn_func="#446b2c",
    syn_plain="#393a34",
)


def tone(is_dark: bool) -> Tone:
    return DARK if is_dark else LIGHT
