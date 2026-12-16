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
"""模板的存储。

**现在是「一整篇连续文本」**，存在 settings 表的 `template_text` 里。

为什么又回到一整篇：上一版把「页」当成了独立的东西——你写第一页就是
第一页，翻到第二页写就是第二页。可模板本来是一张连续写下来的稿子，
人写的时候脑子里没有页，页是**排版的结果**。让写的人自己管页，
等于逼他一边想内容一边猜「这行放不放得下」——上一版就是这么别扭。

现在：正文只有一份，页由 `mdparser.split_pages` 按行数算出来，
只在画预览和导 PDF 的时候才存在。中间没有任何记号，也没有任何
「这页该多长」要你决定。

兼容往下三层（见 load_doc）：
  1. `template_text`  —— 现在这个
  2. `template_pages` —— 上一版的「页数组」JSON，拼起来就是一整篇
  3. `template_content` —— 更早的一整篇纯文本
"""

from __future__ import annotations

import json
from typing import Optional

SETTING_KEY = "template_pages"
TEXT_KEY = "template_text"
OLD_KEY = "template_content"
NAME_KEY = "template_export_name"
EXPORT_NAME_DEFAULT = "赛场速查"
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


def load_doc(store) -> str:
    """读出一整篇。读不到就返回空串（调用方自己决定给不给新手稿）。

    按新到老找三层，见模块开头。返回的是**正文**，不含分页信息。

    `template_text` **存在但是空的**，要按空的返回：那是人家自己把
    编辑区清空了，不能当成「没存过」去翻旧版那层默认稿。以前就是这样
    翻回 `template_pages` 里的旧 STARTER，看起来像更新把板子重置了。
    """
    try:
        raw = store.get_setting(TEXT_KEY, None)
    except Exception:  # noqa: BLE001
        raw = None
    if raw is not None:
        return raw if isinstance(raw, str) else ""

    # 上一版：页数组拼起来
    pages = load_pages(store)
    if pages:
        return join_pages(pages)

    # 更早：一整篇纯文本
    try:
        old = store.get_setting(OLD_KEY, None)
    except Exception:  # noqa: BLE001
        old = None
    return old if isinstance(old, str) else ""


def has_saved_doc(store) -> bool:
    """库里有没有存过模板（哪怕是存了个空的）。

    用来区分「第一次用，给新手稿」和「人家自己清空了，别把默认稿塞
    回去」。
    """
    for key in (TEXT_KEY, SETTING_KEY, OLD_KEY):
        try:
            if store.get_setting(key, None) is not None:
                return True
        except Exception:  # noqa: BLE001
            continue
    return False


def save_doc(store, text: str) -> None:
    """写回一整篇。"""
    store.set_setting(TEXT_KEY, text or "")


def load_export_name(store) -> str:
    """读导出的默认文件名（不带扩展名）。没配过就给默认值。"""
    try:
        raw = store.get_setting(NAME_KEY, None)
    except Exception:  # noqa: BLE001
        raw = None
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return EXPORT_NAME_DEFAULT


def save_export_name(store, name: str) -> None:
    """存导出的默认文件名。空串当没配过，回落到默认值。"""
    store.set_setting(NAME_KEY, (name or "").strip() or EXPORT_NAME_DEFAULT)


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
