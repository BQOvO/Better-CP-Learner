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
"""「记一题」对话框。

同步拿不到的题（校内 OJ、线下模拟赛、书上的题），从这里记。

三种录入方式，跟参考项目学的那套：
  1. 填题号（能散能凑，比如 P1000 或 1921C）
  2. 粘链接（自动认出 OJ 和题号）
  3. 什么都不填，光写标题也行——线下做的题本来就可能没题号
"""

from __future__ import annotations

import re
from datetime import date
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QVBoxLayout, QWidget,
)

from app.ui.state import AppState
from app.ui.theme import CONTROL, RADIUS, SIZE, SPACE, P


STATUS_OPTIONS = [
    ("ac", "过了"),
    ("upsolved", "事后补的"),
    ("attempted", "试过没过"),
    ("todo", "打算做"),
]


def detect_from_input(text: str) -> tuple[str, str]:
    """从题号或链接里认出 (oj, local_id)。认不出返回 ("", "")。

    支持的写法：
      P1000 / B2001          洛谷
      1921C / 1921/C         CF
      https://www.luogu.com.cn/problem/P1035
      https://codeforces.com/problemset/problem/1921/C
    """
    s = (text or "").strip()
    if not s:
        return "", ""

    # 洛谷链接
    m = re.search(r"luogu\.com\.cn/problem/([A-Za-z]+\d+)", s)
    if m:
        return "luogu", m.group(1).upper()

    # CF 链接（两种形态：problemset/problem/1921/C 和 contest/1850/problem/F）
    m = re.search(r"codeforces\.com/problemset/problem/(\d+)/([A-Za-z]\d*)", s)
    if m:
        return "codeforces", f"{m.group(1)}{m.group(2).upper()}"
    m = re.search(r"codeforces\.com/contest/(\d+)/problem/([A-Za-z]\d*)", s)
    if m:
        return "codeforces", f"{m.group(1)}{m.group(2).upper()}"

    # 洛谷题号：P/B 开头
    m = re.fullmatch(r"([PB]\d{3,6})", s, re.I)
    if m:
        return "luogu", m.group(1).upper()

    # CF 题号：1921C 或 1921/C
    m = re.fullmatch(r"(\d{3,5})/([A-Za-z]\d*)", s)
    if m:
        return "codeforces", f"{m.group(1)}{m.group(2).upper()}"
    m = re.fullmatch(r"(\d{3,5})([A-Za-z]\d*)", s)
    if m:
        return "codeforces", f"{m.group(1)}{m.group(2).upper()}"

    return "", ""


class ManualLogDialog(QDialog):
    """记一题。"""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("记一题")
        self.resize(520, 460)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE.XXL, SPACE.XL, SPACE.XXL, SPACE.XL)
        lay.setSpacing(SPACE.LG)

        tip = QLabel(
            "同步拿不到的题从这里记：学校 OJ、线下模拟赛、书上的题都行。"
            "手动记的东西不会覆盖从 OJ 同步来的数据。"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color:{P.dim}; font-size:{SIZE.CAPTION}px;")
        lay.addWidget(tip)

        # 题号 / 链接
        lay.addWidget(self._label("题号或链接"))
        self.input = QLineEdit()
        self.input.setPlaceholderText("P1000　或　1921C　或　粘链接")
        self.input.textChanged.connect(self._on_input)
        lay.addWidget(self.input)

        self.detected = QLabel("")
        self.detected.setStyleSheet(
            f"color:{P.accent}; font-size:{SIZE.MICRO}px;")
        lay.addWidget(self.detected)

        # 标题
        lay.addWidget(self._label("题名（不填也行）"))
        self.title = QLineEdit()
        self.title.setPlaceholderText("比如：单源最短路模板")
        lay.addWidget(self.title)

        # 状态 + 日期
        row = QHBoxLayout()
        row.setSpacing(SPACE.LG)

        left = QVBoxLayout()
        left.setSpacing(SPACE.SM)
        left.addWidget(self._label("状态"))
        self.status = QComboBox()
        for val, text in STATUS_OPTIONS:
            self.status.addItem(text, val)
        left.addWidget(self.status)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(SPACE.SM)
        right.addWidget(self._label("哪天做的"))
        self.day = QLineEdit(date.today().strftime("%Y-%m-%d"))
        right.addWidget(self.day)
        row.addLayout(right, 1)

        lay.addLayout(row)

        # 备注
        lay.addWidget(self._label("备注"))
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("卡在哪、用的什么方法…")
        self.note.setFixedHeight(90)
        lay.addWidget(self.note)

        btns = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setText("记下")
        btns.button(QDialogButtonBox.Save).setObjectName("primary")
        btns.button(QDialogButtonBox.Cancel).setText("取消")
        btns.accepted.connect(self._save)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    @staticmethod
    def _label(text: str) -> QLabel:
        lb = QLabel(text)
        lb.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px;")
        return lb

    def _on_input(self, text: str) -> None:
        oj, lid = detect_from_input(text)
        if oj and lid:
            name = "洛谷" if oj == "luogu" else "Codeforces"
            self.detected.setText(f"认出：{name} {lid}")
        else:
            self.detected.setText("")

    def _save(self) -> None:
        raw = self.input.text().strip()
        oj, lid = detect_from_input(raw)
        title = self.title.text().strip()

        # 既没有题号也没有题名，那就没什么可记的
        if not (oj and lid) and not title:
            self.detected.setText("至少填个题号或题名")
            self.detected.setStyleSheet(
                f"color:{P.bad}; font-size:{SIZE.MICRO}px;")
            return

        if oj and lid:
            pid = f"{oj}-{lid}"
        else:
            # 没题号的，用一个稳定的占位 id，靠题名区分
            slug = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "-", title)[:40]
            pid = f"manual-{slug}"

        self.state.store.add_manual_log(
            pid, oj or "manual", lid or pid,
            title=title or lid,
            status=self.status.currentData() or "ac",
            note=self.note.toPlainText().strip(),
            day=self.day.text().strip() or date.today().strftime("%Y-%m-%d"),
        )
        self.state.data_changed.emit()
        self.accept()
