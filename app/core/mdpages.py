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
"""模板的分页存储。

以前的模板是「一整篇 Markdown，存成一个字符串」。上一版试过用 `---`
当分页符——能用，但架不住你要记住「这条线是分隔线还是翻页」。

现在改成：**页是独立的**。每页一份文本，按顺序存在一个列表里。
写第一页就是第一页，翻到第二页写就是第二页。中间没有任何记号，
导出那一刻才拼成一整篇 .md。

存哪：settings 表的 `template_pages`，值是 JSON：
    {"version": 1, "pages": ["第一页的 markdown", "第二页的 markdown"]}

为什么不用新表：页数不会多到要索引、也不会单独查，JSON 一次读写
就够。新表还得写迁移，而这里连迁移都不需要——老格式读不到就当老数据
处理，见 load_pages 的兼容分支。
"""

from __future__ import annotations

import json
from typing import Optional

SETTING_KEY = "template_pages"
FORMAT_VERSION = 1


def load_pages(store) -> list[str]:
    """读出所有页。没有或者读不懂就返回空列表（调用方当老数据处理）。"""
    raw = ""
    try:
        raw = store.get_setting(SETTING_KEY, "")
    except Exception:  # noqa: BLE001
        return []
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return []
    if not isinstance(data, dict):
        return []
    pages = data.get("pages")
    if not isinstance(pages, list):
        return []
    # 只留字符串。以前万一混进别的东西，别让它把整页搞崩。
    out = [p for p in pages if isinstance(p, str)]
    return out or []


def save_pages(store, pages: list[str]) -> None:
    """写回所有页。"""
    payload = {
        "version": FORMAT_VERSION,
        "pages": list(pages),
    }
    store.set_setting(SETTING_KEY, json.dumps(payload, ensure_ascii=False))


def join_pages(pages: list[str]) -> str:
    """把所有页拼成一整篇 Markdown，给导出用。

    页之间用**两个**换行分开：Markdown 里那正好是段落分隔，不会把
    上下两页的最后一段和第一段粘成一段。

    这里不插任何页码、也不插 `---`：导出的东西是拿去打印或贴进别的
    编辑器的正文，页码是翻纸的事，不是正文的事。
    """
    cleaned = [p.rstrip("\n") for p in pages]
    return "\n\n".join(cleaned)


def page_label(index: int, total: int, title: str = "") -> str:
    """页签上显示什么。

    有标题就用标题的前几个字——翻页时人是靠「这一段讲什么」找的，
    不是靠数字。但数字必须留着，否则不知道自己在第几页。
    """
    num = f"{index + 1}"
    t = (title or "").strip()
    if not t:
        return num
    if len(t) > 8:
        t = t[:8] + "…"
    return f"{num}·{t}"
