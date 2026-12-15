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
"""从浏览器粘贴过来的东西里认 cookie。

为什么要有这个
--------------
之前登洛谷的做法是：程序里内嵌一个 QtWebEngine，你在里面登录，程序
从浏览器内核里捞 cookie。这个方案能跑，但代价很大——170MB 运行时、
白屏、杀软拦子进程、cookie 过期、登录态判定。而且你已经有浏览器了。

更省事的做法：你在自己平常用的 Edge 里登录洛谷（本来就是登着的），
把 cookie 复制出来粘过来。粘什么都行：

    __client_id=abc123; C3VK=de456          （标准 Cookie 头）
    Cookie: __client_id=abc123; _uid=789    （带前缀的整行）
    {"__client_id": "abc123"}               （JSON）
    __client_id    abc123                   （DevTools 表格复制）

程序自己解析，你不需要知道该复制哪一段。

洛谷的关键 cookie 有两个：
    __client_id   登录凭据，httponly（所以 document.cookie 拿不到）
    _uid          0 是游客，数字才是真登录
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional


# 各平台认哪些 cookie
LUOGU_KEYS = ("__client_id", "_uid", "C3VK")
CF_KEYS = ("JSESSIONID", "cf_clearance")


def parse_cookie_text(raw: str) -> dict[str, str]:
    """从任意粘贴形态里解析出 cookie 键值。

    吃不下就返回空字典，不抛异常——调用方负责提示用户。
    """
    s = (raw or "").strip()
    if not s:
        return {}

    # JSON
    if s.startswith("{"):
        try:
            data = json.loads(s)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            out: dict[str, str] = {}
            for k, v in data.items():
                if isinstance(v, (str, int, float)):
                    sv = str(v).strip()
                    if sv:
                        out[str(k).strip()] = sv
            if out:
                return out
        # JSON 解析失败就往下走，可能是畸形粘贴

    # 去掉 "Cookie:" 前缀
    s = re.sub(r"^\s*cookie\s*:\s*", "", s, flags=re.I)

    # DevTools 表格复制：制表符分隔，每行「名字  值」
    if "\t" in s:
        out = {}
        for line in s.splitlines():
            parts = [p.strip() for p in line.split("\t") if p.strip()]
            if len(parts) >= 2:
                out[parts[0]] = parts[1]
        if out:
            return out

    # 标准 Cookie 头：name=value; name2=value2
    out = {}
    for piece in re.split(r"[;\n]", s):
        piece = piece.strip()
        if not piece or "=" not in piece:
            continue
        k, _, v = piece.partition("=")
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and v and k not in out:
            out[k] = v
    return out


def extract_luogu(raw: str) -> tuple[dict[str, str], str]:
    """从粘贴内容里挑出洛谷要的 cookie。

    返回 (cookie 字典, 说明)。说明是给人看的，讲清楚缺什么。
    """
    all_cookies = parse_cookie_text(raw)
    if not all_cookies:
        return {}, "没认出任何 cookie。复制的时候从「__client_id=」开始试试。"

    if "__client_id" not in all_cookies:
        # 只粘了值（一长串字母数字），猜一下
        for v in all_cookies.values():
            if len(v) >= 20 and re.fullmatch(r"[A-Za-z0-9]+", v):
                return ({"__client_id": v},
                        "只认出一个像是 __client_id 的值，先按它试。")
        return {}, ("没找到 __client_id。洛谷要的是这个名字的那一条，"
                    "不是别的。")

    cid = all_cookies["__client_id"]
    if len(cid) < 20:
        return {}, f"__client_id 太短了（{len(cid)} 个字符），可能复制不全。"

    out = {"__client_id": cid}
    uid = (all_cookies.get("_uid") or "").strip()
    if uid:
        out["_uid"] = uid
    c3 = (all_cookies.get("C3VK") or "").strip()
    if c3:
        out["C3VK"] = c3

    if uid == "0":
        return out, ("这份 cookie 的 _uid 是 0，说明是没登录时洛谷发的游客票。"
                     "拿不到提交记录——先在浏览器里登录，再复制一次。")

    if not uid:
        return out, "有 __client_id 但没有 _uid。验证一下就知道能不能用。"

    return out, ""


def describe(cookies: dict[str, str]) -> str:
    """把认出来的东西说成人话。"""
    if not cookies:
        return "什么都没认出来"
    bits = []
    cid = cookies.get("__client_id", "")
    if cid:
        bits.append(f"__client_id（{len(cid)} 位）")
    uid = cookies.get("_uid", "")
    if uid:
        bits.append(f"_uid={uid}")
    if cookies.get("C3VK"):
        bits.append("C3VK")
    if cookies.get("JSESSIONID"):
        bits.append("JSESSIONID")
    if cookies.get("cf_clearance"):
        bits.append("cf_clearance")
    return "、".join(bits) if bits else f"{len(cookies)} 个 cookie"
