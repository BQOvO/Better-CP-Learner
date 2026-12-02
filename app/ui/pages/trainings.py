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
"""题单页。

两层结构，仿洛谷：
  第一层 卡片墙 —— 分类页签 + 题单卡片（名字、题数、进度条）
  第二层 详情   —— 简介、统计条、题目列表

题目状态取自最后一次提交，未提交的显示虚线框。
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSizePolicy,
    QStackedWidget, QTextEdit, QVBoxLayout, QWidget,
)

from app.core.models import Problem, Training
from app.core.parser import parse_input
from app.ui.state import AppState
from app.ui.theme import P
from app.ui.widgets.layoututil import clear_layout
from app.ui.widgets.common import (
    HLine, OjChip, Panel, SectionTitle, VerdictBadge, make_label,
)


class TrainingCard(QFrame):
    """题单卡片。"""

    clicked = Signal(int)

    def __init__(self, training: Training, total: int, ac: int,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.training = training
        self.setObjectName("tcard")
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(f"""
            QFrame#tcard {{
                background: {P.panel};
                border: 1px solid {P.line};
                border-radius: 10px;
            }}
            QFrame#tcard:hover {{
                border-color: #c7d4e6;
                background: {P.panel3};
            }}
        """)
        self.setMinimumHeight(118)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(17, 15, 17, 14)
        lay.setSpacing(0)

        name = QLabel(training.name)
        name.setWordWrap(True)
        name.setStyleSheet(f"color:{P.txt}; font-size:13.5px; border:none;")
        name.setMinimumHeight(38)
        lay.addWidget(name)
        lay.addSpacing(6)

        meta = QHBoxLayout()
        meta.setSpacing(9)
        src = QLabel("洛谷官方" if training.source == "luogu" else "我的题单")
        src.setStyleSheet(f"color:{P.dim2}; font-size:10.5px; border:none;")
        meta.addWidget(src)
        cnt = QLabel(f"{total} 题")
        cnt.setStyleSheet(f"color:{P.dim}; font-size:10.5px; border:none;")
        meta.addWidget(cnt)
        meta.addStretch(1)
        lay.addLayout(meta)
        lay.addSpacing(9)

        # 进度条
        bar = QFrame()
        bar.setFixedHeight(4)
        bar.setStyleSheet(f"background:{P.panel3}; border:none; border-radius:2px;")
        bar_lay = QHBoxLayout(bar)
        bar_lay.setContentsMargins(0, 0, 0, 0)
        ratio = (ac / total) if total else 0.0
        if ratio > 0:
            fill = QFrame()
            fill.setStyleSheet(
                f"background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                f"stop:0 {P.ok}, stop:1 #4ade80); border:none; border-radius:2px;"
            )
            bar_lay.addWidget(fill, int(ratio * 100))
            bar_lay.addWidget(QWidget(), max(1, int((1 - ratio) * 100)))
        else:
            bar_lay.addWidget(QWidget(), 1)
        lay.addWidget(bar)
        lay.addSpacing(6)

        prog = QHBoxLayout()
        left = QLabel(f"<b style='color:{P.ok}'>{ac}</b> / {total} 通过")
        left.setStyleSheet(f"color:{P.dim2}; font-size:10px; border:none;")
        prog.addWidget(left)
        prog.addStretch(1)
        pct = QLabel(f"{ratio * 100:.0f}%")
        pct.setStyleSheet(f"color:{P.dim2}; font-size:10px; border:none;")
        prog.addWidget(pct)
        lay.addLayout(prog)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.training.id)


class ProblemRow(QFrame):
    """详情页里的一行题目。"""

    clicked = Signal(str, str)  # (oj, local_id)
    note_clicked = Signal(str)  # pid

    def __init__(self, item, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._oj = item.oj
        self._lid = item.local_id
        self._pid = item.pid
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName("problemRow")
        self.setStyleSheet(f"""
            QFrame#problemRow {{
                background: transparent;
                border: none;
                border-bottom: 1px solid {P.line2};
            }}
            QFrame#problemRow:hover {{ background: {P.panel2}; }}
        """)
        self.setMinimumHeight(56)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 18, 8)
        lay.setSpacing(14)

        lay.addWidget(VerdictBadge(item.last_verdict))

        info = QVBoxLayout()
        info.setSpacing(3)

        name = QLabel(f"{item.local_id}　{item.title or '（题名未获取）'}")
        name.setStyleSheet(f"color:{P.txt}; font-size:12.5px; border:none;")
        info.addWidget(name)

        # 有思路就显示一行摘要——不然记了跟没记一样，看不见
        note = (item.note or "").strip()
        if note:
            one_line = " ".join(note.split())
            if len(one_line) > 60:
                one_line = one_line[:60] + "…"
            nt = QLabel(f"✎ {one_line}")
            nt.setStyleSheet(
                f"color:{P.accent}; font-size:10.5px; border:none;")
            nt.setWordWrap(False)
            info.addWidget(nt)

        sub = QHBoxLayout()
        sub.setSpacing(7)
        sub.addWidget(OjChip(item.oj))
        for tag in (item.tags or [])[:3]:
            tg = QLabel(tag)
            tg.setStyleSheet(
                f"color:{P.dim2}; font-size:10px; border:none;"
            )
            sub.addWidget(tg)
        sub.addStretch(1)
        info.addLayout(sub)

        lay.addLayout(info, 1)

        diff = QLabel(item.difficulty or "")
        diff.setStyleSheet(f"color:{P.dim}; font-size:10.5px; border:none;")
        diff.setFixedWidth(74)
        diff.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(diff)

        # 记思路按钮：不抢「点行打开题目」的主交互
        self._note_btn = QPushButton("✎")
        self._note_btn.setToolTip("记/改这道题的思路")
        self._note_btn.setCursor(Qt.PointingHandCursor)
        self._note_btn.setFixedSize(24, 24)
        self._note_btn.setStyleSheet(f"""
            QPushButton {{
                border: none; background: transparent;
                color: {P.dim2}; font-size: 13px; border-radius: 5px;
            }}
            QPushButton:hover {{ background: {P.accent_bg}; color: {P.accent}; }}
        """)
        self._note_btn.clicked.connect(
            lambda: self.note_clicked.emit(self._pid))
        lay.addWidget(self._note_btn)

        self._hover_arrow = QLabel("")
        self._hover_arrow.setStyleSheet(f"color:{P.accent}; font-size:13px; border:none;")
        self._hover_arrow.setFixedWidth(18)
        lay.addWidget(self._hover_arrow)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover_arrow.setText("→")

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_arrow.setText("")

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self._oj, self._lid)


class AddProblemsDialog(QDialog):
    """批量添加题目：粘题号或链接。"""

    def __init__(self, state: AppState, training_id: int,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.training_id = training_id
        self.setWindowTitle("批量添加题目")
        self.setMinimumWidth(460)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)

        lay.addWidget(make_label("批量添加题目", P.txt, 14, True))
        lay.addWidget(make_label(
            "粘题号或链接都行，空格、逗号、换行分开。洛谷题单链接也能直接粘。",
            P.dim2, 11,
        ))

        self.edit = QTextEdit()
        self.edit.setFixedHeight(110)
        self.edit.setPlaceholderText(
            "P1328 P1055\nhttps://www.luogu.com.cn/problem/P1035\n1921C 1850F"
        )
        self.edit.setStyleSheet(
            f"font-family:Consolas; font-size:12px; background:{P.panel2};"
        )
        self.edit.textChanged.connect(self._on_text)
        lay.addWidget(self.edit)

        self.preview = QLabel("")
        self.preview.setWordWrap(True)
        self.preview.setStyleSheet(f"color:{P.dim2}; font-size:11px;")
        lay.addWidget(self.preview)

        btns = QDialogButtonBox()
        self.btn_ok = QPushButton("加进去")
        self.btn_ok.setObjectName("primary")
        self.btn_ok.setEnabled(False)
        self.btn_ok.clicked.connect(self._do_add)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        btns.addButton(self.btn_ok, QDialogButtonBox.AcceptRole)
        btns.addButton(cancel, QDialogButtonBox.RejectRole)
        lay.addWidget(btns)

        self._parsed = None

    def _on_text(self) -> None:
        self._parsed = parse_input(self.edit.toPlainText())
        if self._parsed.empty:
            self.preview.setText("")
            self.btn_ok.setEnabled(False)
            return
        bits = []
        if self._parsed.luogu_ids:
            bits.append(f"洛谷 {len(self._parsed.luogu_ids)} 道")
        if self._parsed.cf_ids:
            bits.append(f"CF {len(self._parsed.cf_ids)} 道")
        if self._parsed.training_ids:
            bits.append(f"题单 {len(self._parsed.training_ids)} 个")
        self.preview.setText("识别到：" + "，".join(bits))
        self.btn_ok.setEnabled(self._parsed.total > 0)

    def _do_add(self) -> None:
        if not self._parsed:
            return
        problems: list[Problem] = []
        for lid in self._parsed.luogu_ids:
            problems.append(Problem(pid=f"luogu-{lid}", oj="luogu", local_id=lid))
        for lid in self._parsed.cf_ids:
            problems.append(Problem(pid=f"codeforces-{lid}", oj="codeforces",
                                    local_id=lid))

        # 库里已有的补上题名难度
        cached = self.state.store.get_problems(p.pid for p in problems)
        for p in problems:
            old = cached.get(p.pid)
            if old:
                p.title = old.title
                p.difficulty = old.difficulty
                p.difficulty_raw = old.difficulty_raw
                p.tags = old.tags

        added = self.state.store.add_training_items(self.training_id, problems)
        self.state.store.refresh_training_verdicts(self.training_id)
        self.state.data_changed.emit()
        QMessageBox.information(self, "加好了", f"新增 {added} 道题。")
        self.accept()


class NewTrainingDialog(QDialog):
    """新建题单。"""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("新建题单")
        self.setMinimumWidth(420)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)

        lay.addWidget(make_label("新建题单", P.txt, 14, True))

        self.name = QLineEdit()
        self.name.setPlaceholderText("题单名，比如「深基·第三章」")
        lay.addWidget(self.name)

        self.group = QComboBox()
        self.group.setEditable(True)
        self.group.addItems(["按书", "按专题", "临时", "洛谷题单"])
        lay.addWidget(self.group)

        self.desc = QTextEdit()
        self.desc.setFixedHeight(80)
        self.desc.setPlaceholderText("简介：这章重点是什么、你上次栽在哪（可以留空）")
        lay.addWidget(self.desc)

        btns = QDialogButtonBox()
        ok = QPushButton("建")
        ok.setObjectName("primary")
        ok.clicked.connect(self._create)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        btns.addButton(ok, QDialogButtonBox.AcceptRole)
        btns.addButton(cancel, QDialogButtonBox.RejectRole)
        lay.addWidget(btns)

    def _create(self) -> None:
        name = self.name.text().strip()
        if not name:
            QMessageBox.information(self, "缺个名字", "题单得有名字。")
            return
        self.state.store.create_training(
            name=name,
            description=self.desc.toPlainText().strip(),
            group_name=self.group.currentText().strip(),
        )
        self.state.data_changed.emit()
        self.accept()


class TrainingsPage(QWidget):
    """题单页主体。"""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._current_tid: Optional[int] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 工具栏
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.btn_new = QPushButton("+ 新建题单")
        self.btn_new.clicked.connect(self._new_training)
        bar.addWidget(self.btn_new)

        self.btn_import = QPushButton("导入洛谷题单")
        self.btn_import.clicked.connect(self._import_luogu)
        bar.addWidget(self.btn_import)

        bar.addStretch(1)

        self.btn_add = QPushButton("批量添加")
        self.btn_add.clicked.connect(self._add_problems)
        self.btn_add.setVisible(False)
        bar.addWidget(self.btn_add)

        self.btn_edit = QPushButton("编辑题单")
        self.btn_edit.clicked.connect(self._edit_training)
        self.btn_edit.setVisible(False)
        bar.addWidget(self.btn_edit)

        self.btn_del = QPushButton("删除题单")
        self.btn_del.clicked.connect(self._delete_training)
        self.btn_del.setVisible(False)
        bar.addWidget(self.btn_del)

        outer.addLayout(bar)
        outer.addSpacing(12)

        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)

        # -- 卡片墙 --
        self.wall_scroll = QScrollArea()
        self.wall_scroll.setWidgetResizable(True)
        self.wall_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.wall_scroll.setFrameShape(QScrollArea.NoFrame)
        self.wall_body = QWidget()
        self.wall_scroll.setWidget(self.wall_body)
        self.wall_lay = QVBoxLayout(self.wall_body)
        self.wall_lay.setContentsMargins(0, 0, 8, 0)
        self.wall_lay.setSpacing(11)

        self.cat_bar = QHBoxLayout()
        self.cat_bar.setSpacing(6)
        self.wall_lay.addLayout(self.cat_bar)

        self.card_grid = QGridLayout()
        self.card_grid.setSpacing(11)
        self.wall_lay.addLayout(self.card_grid)
        self.wall_lay.addStretch(1)
        self.stack.addWidget(self.wall_scroll)

        # -- 详情 --
        self.detail_scroll = QScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.detail_scroll.setFrameShape(QScrollArea.NoFrame)
        self.detail_body = QWidget()
        self.detail_scroll.setWidget(self.detail_body)
        self.detail_lay = QVBoxLayout(self.detail_body)
        self.detail_lay.setContentsMargins(0, 0, 8, 0)
        self.detail_lay.setSpacing(12)
        self.stack.addWidget(self.detail_scroll)

        self._filter_group = "全部"
        self._build_categories()

    # -- 分类页签 --------------------------------------------------------

    def _build_categories(self) -> None:
        clear_layout(self.cat_bar)

        for name in ["全部", "按书", "按专题", "临时", "洛谷题单"]:
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            active = name == self._filter_group
            btn.setChecked(active)
            btn.setStyleSheet(self._cat_style(active))
            btn.clicked.connect(lambda _=False, n=name: self._set_filter(n))
            self.cat_bar.addWidget(btn)
        self.cat_bar.addStretch(1)

    @staticmethod
    def _cat_style(active: bool) -> str:
        if active:
            return (f"background:{P.accent_bg}; color:{P.accent};"
                    f"border:1px solid #c7d9fb; border-radius:6px;"
                    f"padding:6px 13px; font-size:12px;")
        return (f"background:transparent; color:{P.dim}; border:1px solid transparent;"
                f"border-radius:6px; padding:6px 13px; font-size:12px;")

    def _set_filter(self, name: str) -> None:
        self._filter_group = name
        self._build_categories()
        self._fill_wall()

    # -- 刷新 ------------------------------------------------------------

    def refresh(self) -> None:
        if self._current_tid is not None and self.stack.currentIndex() == 1:
            self._show_detail(self._current_tid)
        else:
            self._fill_wall()

    def _fill_wall(self) -> None:
        self.stack.setCurrentIndex(0)
        self.btn_add.setVisible(False)
        self.btn_edit.setVisible(False)
        self.btn_del.setVisible(False)
        self._current_tid = None

        clear_layout(self.card_grid)

        trainings = self.state.trainings()
        if self._filter_group != "全部":
            trainings = [t for t in trainings if t.group_name == self._filter_group]

        if not trainings:
            hint = QWidget()
            v = QVBoxLayout(hint)
            v.setContentsMargins(0, 40, 0, 0)
            msg = QLabel(
                "还没有题单。\n\n点左上角「+ 新建题单」，或者「导入洛谷题单」把官方题单搬进来。"
            )
            msg.setAlignment(Qt.AlignCenter)
            msg.setStyleSheet(f"color:{P.dim2}; font-size:12px; line-height:180%;")
            v.addWidget(msg)
            self.card_grid.addWidget(hint, 0, 0, 1, 3)
            return

        for i, t in enumerate(trainings):
            stats = self.state.store.training_stats(t.id)
            card = TrainingCard(t, stats["total"], stats["ac"])
            card.clicked.connect(self._show_detail)
            self.card_grid.addWidget(card, i // 3, i % 3)

        # 把最后一行撑开
        self.card_grid.setRowStretch(self.card_grid.rowCount(), 1)

    # -- 详情 ------------------------------------------------------------

    def _show_detail(self, tid: int) -> None:
        training = self.state.store.get_training(tid)
        if not training:
            return
        self._current_tid = tid
        self.stack.setCurrentIndex(1)
        self.btn_add.setVisible(True)
        self.btn_edit.setVisible(True)
        self.btn_del.setVisible(True)

        clear_layout(self.detail_lay)

        # 面包屑
        crumb = QHBoxLayout()
        back = QPushButton("← 题单")
        back.setFlat(True)
        back.setCursor(Qt.PointingHandCursor)
        back.setStyleSheet(
            f"background:transparent; border:none; color:{P.accent};"
            f"font-size:11.5px; padding:0; text-align:left;"
        )
        back.clicked.connect(self._fill_wall)
        crumb.addWidget(back)
        crumb.addWidget(make_label(f"/ {training.group_name}", P.dim2, 11))
        crumb.addStretch(1)
        self.detail_lay.addLayout(crumb)

        # 标题
        title = QLabel(training.name)
        title.setWordWrap(True)
        title.setStyleSheet(f"color:{P.txt}; font-size:19px; font-weight:600;")
        self.detail_lay.addWidget(title)

        # 简介
        if training.description:
            desc_panel = Panel(padding=14)
            desc_panel.setStyleSheet(f"""
                QFrame#panel {{
                    background: {P.panel};
                    border: 1px solid {P.line};
                    border-left: 3px solid {P.accent};
                    border-radius: 8px;
                }}
            """)
            d = QLabel(training.description)
            d.setWordWrap(True)
            d.setStyleSheet(
                f"color:{P.dim}; font-size:12.5px; line-height:180%; border:none;"
            )
            desc_panel.body.addWidget(d)
            self.detail_lay.addWidget(desc_panel)

        # 统计条
        stats = self.state.store.training_stats(tid)
        stat_panel = Panel(padding=0)
        stat_lay = QHBoxLayout()
        stat_lay.setContentsMargins(0, 0, 0, 0)
        stat_lay.setSpacing(0)

        items = [
            ("题目", f"{stats['total']}", P.txt, "题"),
            ("已通过", f"{stats['ac']}", P.ok, ""),
            ("没过", f"{stats['failed']}", P.bad, ""),
            ("还没交", f"{stats['blank']}", P.warn, ""),
            ("完成度",
             f"{(stats['ac'] / stats['total'] * 100) if stats['total'] else 0:.0f}",
             P.txt, "%"),
        ]
        for idx, (k, v, color, unit) in enumerate(items):
            cell = QWidget()
            cv = QVBoxLayout(cell)
            cv.setContentsMargins(17, 12, 17, 12)
            cv.setSpacing(5)
            kl = QLabel(k)
            kl.setStyleSheet(f"color:{P.dim2}; font-size:10.5px; border:none;")
            cv.addWidget(kl)
            vl = QLabel(f"{v}<small style='color:{P.dim};font-size:11px;'> {unit}</small>")
            vl.setStyleSheet(
                f"color:{color}; font-size:17px; font-weight:600; border:none;"
            )
            cv.addWidget(vl)
            stat_lay.addWidget(cell, 1)
            if idx < len(items) - 1:
                sep = QFrame()
                sep.setFixedWidth(1)
                sep.setStyleSheet(f"background:{P.line2}; border:none;")
                stat_lay.addWidget(sep)

        stat_panel.body.addLayout(stat_lay)
        self.detail_lay.addWidget(stat_panel)

        # 题目列表
        items_list = self.state.store.list_training_items(tid)
        if not items_list:
            empty = QLabel("这个题单还是空的。点右上角「批量添加」塞题进来。")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(f"color:{P.dim2}; font-size:12px; padding:40px;")
            self.detail_lay.addWidget(empty)
        else:
            list_panel = Panel(padding=0)
            list_panel.setStyleSheet(f"""
                QFrame#panel {{
                    background: {P.panel};
                    border: 1px solid {P.line};
                    border-radius: 10px;
                }}
            """)
            for it in items_list:
                row = ProblemRow(it)
                row.clicked.connect(self.state.open_problem)
                row.note_clicked.connect(
                    lambda pid, t=training_id: self._edit_note(t, pid))
                list_panel.body.addWidget(row)
            list_panel.body.setSpacing(0)
            self.detail_lay.addWidget(list_panel)

            tip = QLabel(
                "状态取自最后一次提交，跟着同步和浏览器推送自动更新。"
                "点任意一行在浏览器打开题目，点右边的 ✎ 记思路。"
            )
            tip.setStyleSheet(f"color:{P.dim2}; font-size:10px;")
            self.detail_lay.addWidget(tip)

        self.detail_lay.addStretch(1)

    def _edit_note(self, training_id: int, pid: str) -> None:
        """记/改一道题的思路。"""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextEdit

        cur = self.state.store.get_problem_note(pid)
        p = self.state.store.get_problem(pid)
        name = p.title if p else pid

        dlg = QDialog(self)
        dlg.setWindowTitle(f"思路 · {name}")
        dlg.resize(560, 340)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)

        hint = QLabel("记下这题的关键点：为什么这么想、卡在哪、下次怎么想起来。")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{P.dim2}; font-size:11px;")
        v.addWidget(hint)

        box = QTextEdit()
        box.setPlainText(cur)
        box.setPlaceholderText("例：这题关键是先把下标按二进制拆开…")
        box.setStyleSheet(
            f"background:{P.panel2}; border:1px solid {P.line};"
            f"border-radius:7px; padding:8px; font-size:12.5px;"
        )
        v.addWidget(box, 1)

        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setText("保存")
        btns.button(QDialogButtonBox.Cancel).setText("取消")
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        v.addWidget(btns)

        if dlg.exec() == QDialog.Accepted:
            self.state.store.set_training_item_note(
                training_id, pid, box.toPlainText().strip())
            # 重新画一遍，摘要立刻能看到
            if getattr(self, "_current_tid", None) is not None:
                self._show_detail(self._current_tid)



    # -- 操作 ------------------------------------------------------------

    def _new_training(self) -> None:
        dlg = NewTrainingDialog(self.state, self)
        if dlg.exec():
            self._fill_wall()

    def _add_problems(self) -> None:
        if self._current_tid is None:
            return
        dlg = AddProblemsDialog(self.state, self._current_tid, self)
        if dlg.exec():
            self._show_detail(self._current_tid)

    def _edit_training(self) -> None:
        if self._current_tid is None:
            return
        training = self.state.store.get_training(self._current_tid)
        if not training:
            return
        dlg = NewTrainingDialog(self.state, self)
        dlg.setWindowTitle("编辑题单")
        dlg.name.setText(training.name)
        dlg.group.setCurrentText(training.group_name)
        dlg.desc.setPlainText(training.description)

        def save() -> None:
            name = dlg.name.text().strip()
            if not name:
                return
            self.state.store.update_training(
                training.id, name=name,
                description=dlg.desc.toPlainText().strip(),
                group_name=dlg.group.currentText().strip(),
            )
            dlg.accept()

        # 换掉原来的「建」按钮行为
        for btn in dlg.findChildren(QPushButton):
            if btn.text() == "建":
                try:
                    btn.clicked.disconnect()
                except RuntimeError:
                    pass
                btn.clicked.connect(save)
                btn.setText("保存")
        if dlg.exec():
            self._show_detail(self._current_tid)

    def _delete_training(self) -> None:
        if self._current_tid is None:
            return
        training = self.state.store.get_training(self._current_tid)
        if not training:
            return
        r = QMessageBox.question(
            self, "删题单",
            f"确定删掉「{training.name}」吗？里面的题不会消失，只是这个题单没了。",
        )
        if r == QMessageBox.Yes:
            self.state.store.delete_training(self._current_tid)
            self._current_tid = None
            self._fill_wall()

    def _import_luogu(self) -> None:
        dlg = ImportLuoguDialog(self.state, self)
        if dlg.exec():
            self._fill_wall()


class ImportLuoguDialog(QDialog):
    """导入洛谷题单。"""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.setWindowTitle("导入洛谷题单")
        self.setMinimumWidth(480)
        self._trainings: list[dict] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)

        lay.addWidget(make_label("导入洛谷题单", P.txt, 14, True))
        lay.addWidget(make_label(
            "可以直接贴题单链接，也可以从下面列表里挑。",
            P.dim2, 11,
        ))

        self.url = QLineEdit()
        self.url.setPlaceholderText("https://www.luogu.com.cn/training/102")
        lay.addWidget(self.url)

        lay.addWidget(make_label("或者从公开题单里挑：", P.dim2, 11))

        from PySide6.QtWidgets import QListWidget, QListWidgetItem

        self.listw = QListWidget()
        self.listw.setFixedHeight(190)
        self.listw.setStyleSheet(
            f"background:{P.panel}; border:1px solid {P.line}; border-radius:7px;"
        )
        lay.addWidget(self.listw)

        self.group = QComboBox()
        self.group.setEditable(True)
        self.group.addItems(["洛谷题单", "按书", "按专题"])
        lay.addWidget(self.group)

        btns = QDialogButtonBox()
        ok = QPushButton("导入")
        ok.setObjectName("primary")
        ok.clicked.connect(self._do_import)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        btns.addButton(ok, QDialogButtonBox.AcceptRole)
        btns.addButton(cancel, QDialogButtonBox.RejectRole)
        lay.addWidget(btns)

        self._load_list()

    def _load_list(self) -> None:
        from app.sources.luogu import LuoguSource
        from PySide6.QtWidgets import QListWidgetItem

        self.listw.addItem("正在读取洛谷题单列表…")
        self.listw.setEnabled(False)

        try:
            src = LuoguSource("", self.state.luogu_cookies)
            self._trainings = src.fetch_training_list()
        except Exception:  # noqa: BLE001
            self._trainings = []

        self.listw.clear()
        self.listw.setEnabled(True)
        if not self._trainings:
            self.listw.addItem("读取失败，可以直接贴链接导入")
            return
        for t in self._trainings:
            name = t.get("name", "")
            cnt = t.get("problemCount", 0)
            item = QListWidgetItem(f"{name}　（{cnt} 题）")
            item.setData(Qt.UserRole, str(t.get("id", "")))
            self.listw.addItem(item)

    def _do_import(self) -> None:
        from app.core.parser import parse_input
        from app.core.syncer import Syncer

        remote_id = ""
        text = self.url.text().strip()
        if text:
            parsed = parse_input(text)
            if parsed.training_ids:
                remote_id = parsed.training_ids[0]
            elif text.isdigit():
                remote_id = text
        else:
            cur = self.listw.currentItem()
            if cur:
                remote_id = cur.data(Qt.UserRole) or ""

        if not remote_id:
            QMessageBox.information(self, "没认出题单", "贴一个题单链接，或者从列表里选一个。")
            return

        syncer = Syncer(self.state.store)
        tid, msg = syncer.import_luogu_training(
            remote_id, self.state.luogu_cookies,
            group_name=self.group.currentText().strip(),
        )
        if tid is None:
            QMessageBox.warning(self, "导入失败", msg)
            return
        self.state.data_changed.emit()
        QMessageBox.information(self, "导入完成", msg)
        self._imported_tid = tid
        self.accept()


    def restyle(self) -> None:
        """换主题后重涂。"""
        try:
            if self._current_tid is not None and self.stack.currentIndex() == 1:
                self._show_detail(self._current_tid)
            else:
                self._build_categories()
                self._fill_wall()
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("restyle failed: %s", e)
