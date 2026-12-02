# Copyright (C) 2026 BQ
#
# 本文件是「练题台 · Better CP Learner」的一部分。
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
"""粘贴文本里的题目识别。

用户在批量添加框里可能粘：
  P1328 P1055
  https://www.luogu.com.cn/problem/P1035
  https://www.luogu.com.cn/training/102
  1921C 1850F
  洛谷 P1000 等
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# 洛谷题号：P1000 / B2001 / CF1234A / AT_abc123_a / UVA100 ...
_LUOGU_ID = re.compile(
    r"\b(P\d{3,6}|B\d{3,6}|T\d{3,6}|U\d{3,6}|"
    r"CF\d{1,5}[A-Z]\d?|AT_[a-zA-Z0-9_]+|UVA\d+|SP\d{3,6})\b",
    re.IGNORECASE,
)
# CF 题号：1921C / 1850 F2
_CF_ID = re.compile(r"\b(\d{2,5})([A-Z]\d?)\b")
# 洛谷题目链接
_LUOGU_PROBLEM_URL = re.compile(
    r"luogu\.com\.cn/problem/([A-Za-z]+\d+[A-Za-z0-9_]*)", re.IGNORECASE
)
# 洛谷题单链接
_LUOGU_TRAINING_URL = re.compile(
    r"luogu\.com\.cn/training/(\d+)", re.IGNORECASE
)
# CF 题目链接
_CF_PROBLEM_URL = re.compile(
    r"codeforces\.com/(?:problemset/problem|contest)/(\d+)(?:/problem)?/([A-Z]\d?)",
    re.IGNORECASE,
)


@dataclass
class ParsedInput:
    """识别结果。"""

    luogu_ids: list[str]
    cf_ids: list[str]
    training_ids: list[str]

    @property
    def total(self) -> int:
        return len(self.luogu_ids) + len(self.cf_ids)

    @property
    def empty(self) -> bool:
        return self.total == 0 and not self.training_ids


def parse_input(text: str) -> ParsedInput:
    """从一段文本里认出所有题号和题单号。"""
    if not text:
        return ParsedInput([], [], [])

    luogu: list[str] = []
    cf: list[str] = []
    trainings: list[str] = []

    # 先抠 URL，避免 URL 里的数字被 CF 那条规则误吃
    consumed: set[str] = set()

    for m in _LUOGU_PROBLEM_URL.finditer(text):
        pid = m.group(1).upper()
        if pid not in luogu:
            luogu.append(pid)
        consumed.add(m.group(0))

    for m in _CF_PROBLEM_URL.finditer(text):
        local = f"{m.group(1)}{m.group(2).upper()}"
        if local not in cf:
            cf.append(local)
        consumed.add(m.group(0))

    for m in _LUOGU_TRAINING_URL.finditer(text):
        tid = m.group(1)
        if tid not in trainings:
            trainings.append(tid)
        consumed.add(m.group(0))

    rest = text
    for c in consumed:
        rest = rest.replace(c, " ")

    for m in _LUOGU_ID.finditer(rest):
        pid = m.group(1).upper()
        # CF1234A 这种是洛谷上的 CF 搬运题
        if pid not in luogu:
            luogu.append(pid)

    # CF 题号：要排除掉已经被洛谷认领的
    lowered = rest.upper()
    taken = " ".join(luogu)
    for m in _CF_ID.finditer(rest):
        local = f"{m.group(1)}{m.group(2)}"
        # 形如 1850F，别把普通的 2026 年份之类当题号
        if local in taken:
            continue
        if local not in cf:
            cf.append(local)

    return ParsedInput(luogu, cf, trainings)


def normalize_local_id(oj: str, local_id: str) -> str:
    s = local_id.strip()
    if oj == "luogu":
        return s.upper()
    if oj == "codeforces":
        return s.upper()
    return s
