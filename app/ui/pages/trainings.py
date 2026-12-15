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
"""题单页。

两层结构，仿洛谷：
  第一层 卡片墙 —— 分类页签 + 题单卡片（名字、题数、进度条）
  第二层 详情   —— 简介、统计条、题目列表

题目状态取自最后一次提交，未提交的显示虚线框。
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QCheckBox, QDialog, QDialogButtonBox, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QStackedWidget, QTextEdit, QVBoxLayout, QWidget,
)

from app.core.models import Problem, Training
from app.core.parser import parse_input
from app.ui.state import AppState
from app.ui.tasks import run_async
from app.ui.theme import CONTROL, RADIUS, SIZE, SPACE, P
from app.ui.widgets.layoututil import clear_layout
from app.ui.widgets.common import (
    HLine, OjChip, Panel, SectionTitle, VerdictBadge, make_label,
)

# 题单详情一次铺多少行。一屏大概能放十行出头，先给 24 行让人立刻
# 有东西看、能点；剩下的每帧补 16 行（见 _fill_rows_batch）。
# 实测一次建 40 行就要 100 ms 上下，一帧的预算只有 16 ms，
# 所以批量必须压小——宁可多排几次事件循环。
FIRST_BATCH = 24
BATCH = 8


class TrainingCard(QFrame):
    """题单卡片。"""

    clicked = Signal(int)
    move = Signal(int, int)   # (题单 id, 方向 -1 前 / +1 后)
    toggled = Signal(int, bool)   # (题单 id, 选中?)

    def __init__(self, training: Training, total: int, ac: int,
                 tried: int = 0, can_move: bool = True,
                 batch_mode: bool = False, checked: bool = False,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.training = training
        self._batch = batch_mode
        self._checked = checked
        self.setObjectName("tcard")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(124)
        self._apply_style()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(SPACE.XL, SPACE.LG, SPACE.XL, SPACE.LG)
        lay.setSpacing(0)

        # 批量模式下，标题前面挂个勾选框
        if batch_mode:
            row = QHBoxLayout()
            row.setSpacing(SPACE.MD)
            self.check = QCheckBox()
            self.check.setChecked(checked)
            self.check.setCursor(Qt.PointingHandCursor)
            self.check.toggled.connect(
                lambda on: (setattr(self, "_checked", on),
                            self._apply_style(),
                            self.toggled.emit(self.training.id, on)))
            row.addWidget(self.check)
            name = QLabel(training.name)
            name.setWordWrap(True)
            name.setStyleSheet(
                f"color:{P.txt}; font-size:{SIZE.BODY}px; font-weight:600;"
                f"border:none;")
            row.addWidget(name, 1)
            lay.addLayout(row)
            lay.addSpacing(SPACE.SM)
        else:
            name = QLabel(training.name)
            name.setWordWrap(True)
            name.setStyleSheet(
                f"color:{P.txt}; font-size:{SIZE.BODY}px; font-weight:600;"
                f"border:none;")
            name.setMinimumHeight(38)
            lay.addWidget(name)
            lay.addSpacing(SPACE.SM)

        meta = QHBoxLayout()
        meta.setSpacing(SPACE.MD)
        src = QLabel("洛谷官方" if training.source == "luogu" else "我的题单")
        src.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; border:none;")
        meta.addWidget(src)
        cnt = QLabel(f"{total} 题")
        cnt.setStyleSheet(
            f"color:{P.dim}; font-size:{SIZE.MICRO}px; border:none;")
        meta.addWidget(cnt)
        meta.addStretch(1)

        # 挪位置：两只小箭头。不做拖拽——卡片墙是网格，拖拽在 Qt 里
        # 要自己接 drag 事件、还要画落点，容易做出一堆小毛病。
        # 两个按钮虽然笨，但点一下就是确定的。
        if can_move:
            for arrow, delta, tip in (("←", -1, "往前提"), ("→", 1, "往后挪")):
                b = QPushButton(arrow)
                b.setToolTip(tip)
                b.setCursor(Qt.PointingHandCursor)
                b.setFixedSize(22, 22)
                b.setStyleSheet(f"""
                    QPushButton {{
                        border: 1px solid transparent; background: transparent;
                        color: {P.dim}; border-radius: {RADIUS.XS}px;
                        font-size: 13px; font-weight: 600; padding: 0;
                    }}
                    QPushButton:hover {{
                        border-color: {P.line}; color: {P.txt};
                        background: {P.panel3};
                    }}
                """)
                b.clicked.connect(
                    lambda _=False, d=delta, t=training.id: self.move.emit(t, d))
                meta.addWidget(b)

        lay.addLayout(meta)
        lay.addSpacing(SPACE.MD)

        # 进度条：过了的部分用主色。别用绿色——绿色留给「AC」这个语义
        bar = QFrame()
        bar.setFixedHeight(5)
        bar.setStyleSheet(
            f"background:{P.panel3}; border:none; border-radius:2px;")
        bar_lay = QHBoxLayout(bar)
        bar_lay.setContentsMargins(0, 0, 0, 0)
        ratio = (ac / total) if total else 0.0
        if ratio > 0:
            fill = QFrame()
            colour = P.ok if ac == total and total else P.accent
            fill.setStyleSheet(
                f"background:{colour}; border:none; border-radius:2px;")
            bar_lay.addWidget(fill, int(ratio * 100))
            bar_lay.addWidget(QWidget(), max(1, int((1 - ratio) * 100)))
        else:
            bar_lay.addWidget(QWidget(), 1)
        lay.addWidget(bar)
        lay.addSpacing(SPACE.SM)

        prog = QHBoxLayout()
        left = QLabel(
            f"<span style='color:{P.ok}'>{ac}</span>"
            f"<span style='color:{P.dim2}'> / {total}</span>")
        left.setStyleSheet(f"font-size:{SIZE.MICRO}px; border:none;")
        prog.addWidget(left)

        # 「在跟它较劲」单独标出来。这个数比「过了几道」更能说明卡在哪
        if tried:
            t = QLabel(f"　在跟 {tried} 道较劲")
            t.setStyleSheet(
                f"color:{P.warn}; font-size:{SIZE.MICRO}px; border:none;")
            prog.addWidget(t)

        prog.addStretch(1)
        pct = QLabel(f"{ratio * 100:.0f}%")
        pct.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; border:none;")
        prog.addWidget(pct)
        lay.addLayout(prog)

    def _apply_style(self) -> None:
        """按「是否勾选」上边框。

        勾中的卡片用主色描边，一眼能看出选了哪些——
        光靠左上角那个小方框不够显眼，选中一多就分不清。
        """
        if self._batch and self._checked:
            border = P.accent
            bg = P.accent_bg
        else:
            border = P.line
            bg = P.panel
        self.setStyleSheet(f"""
            QFrame#tcard {{
                background: {bg};
                border: 1px solid {border};
                border-radius: {RADIUS.LG}px;
            }}
            QFrame#tcard:hover {{
                border-color: {P.hover_line};
                background: {P.panel2};
            }}
        """)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        # 批量模式下点卡片 = 勾选/取消，不打开详情
        if self._batch:
            self._checked = not self._checked
            if hasattr(self, "check"):
                self.check.setChecked(self._checked)
            self._apply_style()
            self.toggled.emit(self.training.id, self._checked)
            return
        self.clicked.emit(self.training.id)


class ProblemRow(QFrame):
    """详情页里的一行题目。"""

    clicked = Signal(str, str)  # (oj, local_id)
    note_clicked = Signal(str)  # pid
    marked = Signal(str)        # pid，标成过了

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

        # 「标过了」：不想开浏览器、也不想等同步时，点一下就行。
        # 它写的是手动记录，不碰同步数据——两边都在。
        self._mark_btn = QPushButton("标过了")
        self._mark_btn.setToolTip("直接标成做过了（不用等同步）")
        self._mark_btn.setCursor(Qt.PointingHandCursor)
        self._mark_btn.setFixedHeight(CONTROL.SM)
        already = (item.last_verdict or "").upper() == "AC"
        self._mark_btn.setText("已过" if already else "标过了")
        self._mark_btn.setEnabled(not already)
        self._mark_btn.setStyleSheet(f"""
            QPushButton {{
                border: 1px solid {P.line}; background: transparent;
                color: {P.dim2}; border-radius: {RADIUS.XS}px;
                font-size: {SIZE.MICRO}px; padding: 0 8px;
            }}
            QPushButton:hover {{
                border-color: {P.ok}; color: {P.ok};
                background: {P.ok_bg};
            }}
            QPushButton:disabled {{
                border-color: {P.line2}; color: {P.ok};
                background: transparent;
            }}
        """)
        self._mark_btn.clicked.connect(
            lambda: self.marked.emit(self._pid))
        lay.addWidget(self._mark_btn)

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
        # 抓题名要等对话框关掉之后才跑，那时候 parent 已经没了，
        # 所以这里单独记一份页面引用。
        self._page = parent if isinstance(parent, TrainingsPage) else None
        self.setWindowTitle("批量添加题目")
        self.setMinimumWidth(460)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)

        lay.addWidget(make_label("批量添加题目", P.txt, 14, True))
        lay.addWidget(make_label(
            "空格、逗号、换行分开都行。格式：", P.dim2, 11,
        ))

        # 把支持的写法列清楚。之前只写「粘题号或链接」，人还是不知道
        # CF 的题目该怎么写——它没有 P 开头那种编号。
        fmt = QLabel(
            '<table cellspacing="2" style="font-size:11px;">'
            '<tr><td style="color:%s;">洛谷</td>'
            '<td style="color:%s; font-family:Consolas;">'
            'P1328　B2001　P1055</td></tr>'
            '<tr><td style="color:%s;">洛谷链接</td>'
            '<td style="color:%s; font-family:Consolas;">'
            'luogu.com.cn/problem/P1035</td></tr>'
            '<tr><td style="color:%s;">CF</td>'
            '<td style="color:%s; font-family:Consolas;">'
            '1921C　1850F2　1921/C</td></tr>'
            '<tr><td style="color:%s;">CF 链接</td>'
            '<td style="color:%s; font-family:Consolas;">'
            'codeforces.com/.../problem/1921/C</td></tr>'
            '</table>' % (P.dim2, P.txt, P.dim2, P.txt,
                          P.dim2, P.txt, P.dim2, P.txt)
        )
        fmt.setTextFormat(Qt.RichText)
        lay.addWidget(fmt)

        lay.addWidget(make_label(
            "CF 的题号就是「比赛号 + 题目字母」，比如 1921C 是 "
            "第 1921 场的 C 题。1921/C 这种写法也认。",
            P.dim2, 10,
        ))

        self.edit = QTextEdit()
        self.edit.setFixedHeight(100)
        self.edit.setPlaceholderText(
            "P1328 P1055\n"
            "https://www.luogu.com.cn/problem/P1035\n"
            "1921C 1850F2"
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

        # 顺手把这些题的名、难度、标签抓下来。
        # 不抓的话题单里全是光秃秃的题号，得等同步才补——而同步可能
        # 几小时后才跑，那这几小时里这个题单看着就是一堆 P1234。
        #
        # 抓取要联网：洛谷并发 4 路、CF 拉整个题集，几十秒很正常。
        # 以前是在对话框里同步等，点完「加进去」窗口就死了——现在是
        # 先关对话框，抓取扔后台，抓够了再通知题单刷新。
        missing = [p for p in problems
                   if not (cached.get(p.pid) and cached[p.pid].title)]
        self.accept()

        if missing:
            page = self._page_ref()
            if page is not None:
                page.fetch_meta_async(missing)

        # 只说「加完了」。以前会报「新增 N 道、其中 M 道是新的、
        # 补上了 K 道题名」——那是开发者视角的调试信息，刷题的人
        # 点完就想开始做题，不想看账。
        QMessageBox.information(
            self, "加好了", f"现在题单里有 {len(problems)} 道。")

    def _page_ref(self):
        """对话框关掉后还要用页面对象，所以按构造时存的引用取。"""
        return getattr(self, "_page", None)

    def _fetch_meta(self, problems: list[Problem]) -> int:
        """（兼容保留）抓题名。真正的入口是页面上的 fetch_meta_async。"""
        page = self._page
        if page is None:
            return 0
        return page._fetch_meta(problems)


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

        # 批量管理：点一下进入多选模式，卡片上出现勾选框
        self.btn_batch = QPushButton("批量管理")
        self.btn_batch.setCheckable(True)
        self.btn_batch.setCursor(Qt.PointingHandCursor)
        self.btn_batch.clicked.connect(self._toggle_batch)
        bar.addWidget(self.btn_batch)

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

        # 批量模式下才出现的一排操作
        self.batch_bar_w = QWidget()
        self.batch_bar_w.setStyleSheet("background: transparent;")
        bb = QHBoxLayout(self.batch_bar_w)
        bb.setContentsMargins(0, 0, 0, 0)
        bb.setSpacing(8)

        self.batch_info = QLabel("已选 0 个")
        self.batch_info.setStyleSheet(
            f"color:{P.dim}; font-size:{SIZE.CAPTION}px;")
        bb.addWidget(self.batch_info)

        self.btn_sel_all = QPushButton("全选")
        self.btn_sel_all.clicked.connect(lambda: self._select_all(True))
        bb.addWidget(self.btn_sel_all)

        self.btn_sel_none = QPushButton("全不选")
        self.btn_sel_none.clicked.connect(lambda: self._select_all(False))
        bb.addWidget(self.btn_sel_none)

        self.btn_batch_del = QPushButton("删除选中")
        self.btn_batch_del.clicked.connect(self._batch_delete)
        bb.addWidget(self.btn_batch_del)

        self.btn_batch_group = QPushButton("改分类…")
        self.btn_batch_group.setToolTip("把这些题单归到同一个分类下")
        self.btn_batch_group.clicked.connect(self._batch_change_group)
        bb.addWidget(self.btn_batch_group)

        bb.addStretch(1)
        self.batch_bar_w.setVisible(False)
        bar.addWidget(self.batch_bar_w)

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
        # 状态筛选：all / doing / done。跟来源分组是两套，互不影响。
        self._filter_status = "all"
        # 批量管理
        self._batch = False
        self._selected: set[int] = set()
        # 卡片墙排序
        self._sort_by = self.state.store.get_setting("tsort_wall", "default")
        self._build_categories()

    # -- 分类页签 --------------------------------------------------------

    def _build_categories(self) -> None:
        clear_layout(self.cat_bar)

        # 第一组：状态。题单一多就找不到「还剩哪些没刷完」，
        # 这个筛选比按来源分重要得多，所以放前面。
        for key, label in (("all", "全部"), ("doing", "进行中"),
                           ("done", "已完成")):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            active = key == self._filter_status
            btn.setChecked(active)
            btn.setStyleSheet(self._cat_style(active))
            btn.clicked.connect(
                lambda _=False, k=key: self._set_status(k))
            self.cat_bar.addWidget(btn)

        # 一条细竖线把两组分开
        sep = QFrame()
        sep.setFixedWidth(1)
        sep.setFixedHeight(18)
        sep.setStyleSheet(f"background:{P.line}; border:none;")
        self.cat_bar.addWidget(sep)

        # 第二组：来源分组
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

        # 排序。放最右边，因为它是「怎么摆」而不是「显示哪些」。
        sort_label = QLabel("排序")
        sort_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px;")
        self.cat_bar.addWidget(sort_label)

        self.sort_combo = QComboBox()
        for label, key in (("手动", "default"), ("名称", "name"),
                           ("题数", "count"), ("进度", "progress"),
                           ("新建的在前", "created")):
            self.sort_combo.addItem(label, key)
        self.sort_combo.setCurrentIndex(
            max(0, self.sort_combo.findData(self._sort_by)))
        self.sort_combo.setFixedWidth(110)
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        self.cat_bar.addWidget(self.sort_combo)

    @staticmethod
    def _cat_style(active: bool) -> str:
        if active:
            return (f"background:{P.accent_bg}; color:{P.accent};"
                    f"border:1px solid #c7d9fb; border-radius:6px;"
                    f"padding:6px 13px; font-size:12px;")
        return (f"background:transparent; color:{P.dim}; border:1px solid transparent;"
                f"border-radius:6px; padding:6px 13px; font-size:12px;")

    def _move_training(self, tid: int, delta: int) -> None:
        """挪题单位置。"""
        self.state.store.move_training(tid, delta)
        self._fill_wall()

    def _set_filter(self, name: str) -> None:
        self._filter_group = name
        self._build_categories()
        self._fill_wall()

    def _set_status(self, key: str) -> None:
        """切「进行中 / 已完成」。"""
        self._filter_status = key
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

        # 按状态筛。题单一多，最需要的是「还剩哪些没刷完」，
        # 而不是按来源分。已完成的定义：题单非空且全部 AC。
        if self._filter_status != "all":
            kept = []
            for t in trainings:
                st = self.state.store.training_stats(t.id)
                total = st.get("total", 0)
                finished = total > 0 and st.get("ac", 0) >= total
                if self._filter_status == "done" and finished:
                    kept.append(t)
                elif self._filter_status == "doing" and not finished:
                    kept.append(t)
            trainings = kept

        # 排序
        trainings = self._sort_trainings(trainings)

        if not trainings:
            hint = QWidget()
            v = QVBoxLayout(hint)
            v.setContentsMargins(0, 40, 0, 0)
            if self._filter_status == "done":
                text = "还没有刷完的题单。\n\n把一个题单里的题全过掉，它就会出现在这儿。"
            elif self._filter_status == "doing":
                text = "没有进行中的题单。\n\n点左上角「+ 新建题单」，或者「导入洛谷题单」。"
            else:
                text = ("还没有题单。\n\n点左上角「+ 新建题单」，"
                        "或者「导入洛谷题单」把官方题单搬进来。")
            msg = QLabel(text)
            msg.setAlignment(Qt.AlignCenter)
            msg.setStyleSheet(f"color:{P.dim2}; font-size:12px; line-height:180%;")
            v.addWidget(msg)
            self.card_grid.addWidget(hint, 0, 0, 1, 3)
            return

        for i, t in enumerate(trainings):
            stats = self.state.store.training_stats(t.id)
            # 「在跟它较劲」= 提交过但没过。training_stats 里的 failed
            # 只算「最后一次是错的」，跟这个差不多，直接用。
            # 只在「全部」分类下才给移动按钮——筛到某个分类里挪位置，
            # 分不清挪的是全局顺序还是分类内顺序，容易出乱子。
            card = TrainingCard(
                t, stats["total"], stats["ac"],
                tried=stats.get("failed", 0),
                can_move=(self._filter_group == "全部" and not self._batch),
                batch_mode=self._batch,
                checked=t.id in self._selected)
            card.clicked.connect(self._show_detail)
            card.move.connect(self._move_training)
            card.toggled.connect(self._on_card_toggled)
            self.card_grid.addWidget(card, i // 3, i % 3)

        # 把最后一行撑开
        self.card_grid.setRowStretch(self.card_grid.rowCount(), 1)

    # -- 排序 ------------------------------------------------------------

    def _sort_trainings(self, trainings: list) -> list:
        """按当前排序方式排。

        手动排序（default）直接用库里的顺序，其余几种临时算——
        临时算的不写库，免得「按进度排」把用户精心排的顺序冲掉。
        """
        by = self._sort_by
        if by == "default":
            return trainings
        if by == "name":
            return sorted(trainings, key=lambda t: t.name)
        if by == "count":
            return sorted(trainings,
                          key=lambda t: -self.state.store.training_stats(
                              t.id).get("total", 0))
        if by == "progress":
            def prog(t) -> float:
                st = self.state.store.training_stats(t.id)
                total = st.get("total", 0)
                return (st.get("ac", 0) / total) if total else 0.0
            return sorted(trainings, key=lambda t: -prog(t))
        if by == "created":
            return sorted(trainings, key=lambda t: -t.created_at)
        return trainings

    def _on_sort_changed(self, index: int) -> None:
        self._sort_by = self.sort_combo.itemData(index) or "default"
        self.state.store.set_setting("tsort_wall", self._sort_by)
        self._fill_wall()

    # -- 批量管理 --------------------------------------------------------

    def _toggle_batch(self, on: bool) -> None:
        self._batch = on
        self._selected.clear()
        self.batch_bar_w.setVisible(on)
        self.btn_batch.setText("退出批量" if on else "批量管理")
        self._fill_wall()
        self._refresh_batch_info()

    def _on_card_toggled(self, tid: int, on: bool) -> None:
        if on:
            self._selected.add(tid)
        else:
            self._selected.discard(tid)
        self._refresh_batch_info()

    def _refresh_batch_info(self) -> None:
        n = len(self._selected)
        if n:
            self.batch_info.setText(f"已选 {n} 个")
        else:
            self.batch_info.setText("点卡片选中，或点全选")

    def _select_all(self, on: bool) -> None:
        """全选 / 全不选。只作用于当前筛选出来的那些。"""
        if on:
            self._selected = {t.id for t in self._visible_trainings()}
        else:
            self._selected.clear()
        self._fill_wall()
        self._refresh_batch_info()

    def _visible_trainings(self) -> list:
        """当前筛选 + 排序下的题单列表。全选要用。"""
        trainings = self.state.trainings()
        if self._filter_group != "全部":
            trainings = [t for t in trainings
                         if t.group_name == self._filter_group]
        if self._filter_status != "all":
            kept = []
            for t in trainings:
                st = self.state.store.training_stats(t.id)
                total = st.get("total", 0)
                finished = total > 0 and st.get("ac", 0) >= total
                if self._filter_status == "done" and finished:
                    kept.append(t)
                elif self._filter_status == "doing" and not finished:
                    kept.append(t)
            trainings = kept
        return self._sort_trainings(trainings)

    def _batch_delete(self) -> None:
        if not self._selected:
            QMessageBox.information(self, "还没选", "先点几下卡片选中要删的。")
            return
        n = len(self._selected)
        r = QMessageBox.question(
            self, "删除题单",
            f"确定删掉选中的 {n} 个题单吗？\n\n"
            f"里面的题不会消失（它们是提交记录带来的），只是这些题单没了。"
        )
        if r != QMessageBox.Yes:
            return
        for tid in list(self._selected):
            self.state.store.delete_training(tid)
        self._selected.clear()
        self._fill_wall()
        self._refresh_batch_info()
        self.state.notify_toast(f"删掉了 {n} 个题单", "ok")

    def _batch_change_group(self) -> None:
        """把选中的题单改成同一个分类。"""
        if not self._selected:
            QMessageBox.information(self, "还没选", "先点几下卡片选中要改的。")
            return

        from PySide6.QtWidgets import QInputDialog

        groups = sorted({t.group_name for t in self.state.trainings()
                         if t.group_name})
        cur = groups[0] if groups else "按书"
        name, ok = QInputDialog.getItem(
            self, "改分类",
            f"把选中的 {len(self._selected)} 个题单归到：",
            groups or ["按书", "按专题", "临时", "洛谷题单"],
            editable=True,
        )
        if not ok or not name.strip():
            return
        name = name.strip()
        for tid in list(self._selected):
            self.state.store.update_training(tid, group_name=name)
        self._build_categories()
        self._fill_wall()
        self._refresh_batch_info()
        self.state.notify_toast(
            f"{len(self._selected)} 个题单归到「{name}」", "ok")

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
            # 筛选条：一个题单几百道题时，「只看没做的」是最需要的功能。
            # 洛谷自己没这个，它只给一个进度条。
            bar = QWidget()
            bar.setStyleSheet("background: transparent;")
            bh = QHBoxLayout(bar)
            bh.setContentsMargins(0, 0, 0, SPACE.SM)
            bh.setSpacing(SPACE.SM)

            self.filter_combo = QComboBox()
            self.filter_combo.addItem("全部", "all")
            self.filter_combo.addItem("还没做", "blank")
            self.filter_combo.addItem("在跟它较劲", "tried")
            self.filter_combo.addItem("过了", "ac")
            self.filter_combo.setFixedWidth(130)
            self.filter_combo.setCurrentIndex(
                max(0, self.filter_combo.findData(
                    self.state.store.get_setting("tfilter", "all"))))
            self.filter_combo.currentIndexChanged.connect(
                lambda: self._apply_filter(tid))
            bh.addWidget(self.filter_combo)

            # 排序：几百道题的题单，按难度从低到高刷是最常见的用法
            self.sort_combo = QComboBox()
            self.sort_combo.addItem("原顺序", "default")
            self.sort_combo.addItem("没做的在前", "blank")
            self.sort_combo.addItem("难度↑", "easy")
            self.sort_combo.addItem("难度↓", "hard")
            self.sort_combo.addItem("题号", "id")
            self.sort_combo.setFixedWidth(110)
            self.sort_combo.currentIndexChanged.connect(
                lambda: self._apply_sort(tid))
            bh.addWidget(self.sort_combo)

            # 打开题单时要显示上次选的排序，不能每次都复位成「原顺序」。
            # 先静默设好再连信号，免得建的时候就触发一次重排。
            remember = self.state.store.get_setting(f"tsort_{tid}", "default")
            idx = self.sort_combo.findData(remember)
            if idx > 0:
                self.sort_combo.blockSignals(True)
                self.sort_combo.setCurrentIndex(idx)
                self.sort_combo.blockSignals(False)

            # 下一题：刷题时最想知道「接下来做哪道」
            btn_next = QPushButton("下一题 →")
            btn_next.setToolTip("按题单顺序，打开第一道还没过的")
            btn_next.clicked.connect(lambda: self._open_next(tid))
            bh.addWidget(btn_next)

            bh.addStretch(1)

            # 顺手显示这一屏有几个
            self.filter_count = QLabel("")
            self.filter_count.setStyleSheet(
                f"color:{P.dim2}; font-size:{SIZE.MICRO}px;")
            bh.addWidget(self.filter_count)

            self.detail_lay.addWidget(bar)

            list_panel = Panel(padding=0)
            list_panel.setStyleSheet(f"""
                QFrame#panel {{
                    background: {P.panel};
                    border: 1px solid {P.line};
                    border-radius: {RADIUS.LG}px;
                }}
            """)
            self._row_holder = list_panel.body
            self._row_panel = list_panel
            self._fill_rows(tid, items_list)
            self.detail_lay.addWidget(list_panel)

            tip = QLabel(
                "状态取自最后一次提交，跟着同步和浏览器推送自动更新。"
                "点任意一行在浏览器打开题目，点右边的 ✎ 记思路。"
            )
            tip.setStyleSheet(f"color:{P.dim2}; font-size:10px;")
            self.detail_lay.addWidget(tip)

        self.detail_lay.addStretch(1)

    def _fill_rows(self, tid: int, items: list) -> None:
        """按当前筛选条件铺行。"""
        from app.ui.widgets.layoututil import clear_layout

        filt = "all"
        if hasattr(self, "filter_combo"):
            filt = self.filter_combo.currentData() or "all"

        rows = []
        for it in items:
            v = (it.last_verdict or "").upper()
            if filt == "ac" and v != "AC":
                continue
            if filt == "blank" and (v or it.last_submit_at):
                continue
            if filt == "tried" and (v == "AC" or not (v or it.last_submit_at)):
                continue
            rows.append(it)

        clear_layout(self._row_holder)
        self._row_holder.setSpacing(0)
        self._row_total = len(items)

        if hasattr(self, "filter_count"):
            self.filter_count.setText(f"{len(rows)} / {len(items)} 道")

        if not rows:
            empty = QLabel("这个筛选条件下没有题。")
            empty.setAlignment(Qt.AlignCenter)
            empty.setFixedHeight(72)
            empty.setStyleSheet(
                f"color:{P.dim2}; font-size:{SIZE.CAPTION}px;")
            self._row_holder.addWidget(empty)
            self._row_queue = []
            return

        # 分批铺，别一口气建完。
        #
        # 每行 ProblemRow 里有五六个控件（状态块、OJ 块、标题、标签、
        # 两个按钮）。实测 300 道题一次性建完要 856 ms，切个筛选再重铺
        # 要 1456 ms——点下去就是接近一秒的「没反应」，切筛选还会连着
        # 再来一遍。题单里四五百道题时更糟。
        #
        # 现在先建前 FIRST_BATCH 行立刻返回（人先看到东西、点击立刻有
        # 反应），剩下的用 0 延时的定时器一批批补上。总时间差不多，
        # 但 UI 线程每次只被占用十几毫秒，不会卡成「未响应」。
        #
        # 第一批也排到事件循环里再建：这样 _fill_rows 本身立刻返回，
        # 页面骨架（标题、统计条、筛选条）先画出来，人马上看得见东西。
        self._row_queue = rows
        self._row_tid = tid
        # 每次重铺换一个 token：旧批次的定时器回来时会发现 token 变了
        # 就自己停手，不会把上一个题单的行塞进新面板。
        self._row_token_value = object()
        token = self._row_token_value
        self._row_token = token
        QTimer.singleShot(0, lambda: self._fill_rows_batch(FIRST_BATCH))

    def _fill_rows_batch(self, count: int) -> None:
        """从待铺队列里取一批建控件，建完再排下一批。"""
        queue = getattr(self, "_row_queue", None)
        if not queue:
            return
        # 分批是异步的，中途人可能已经退回列表、或者点开了别的题单。
        # 那时候 _row_holder 已经指向新面板，旧队列继续铺就会把上一个
        # 题单的行塞进这个题单里。用 token 确认「这一批还是给它的」。
        if getattr(self, "_row_token", None) is not self._row_token_cur():
            return

        tid = self._row_tid
        batch = queue[:count]
        del queue[:count]

        for it in batch:
            row = ProblemRow(it)
            row.clicked.connect(self.state.open_problem)
            row.note_clicked.connect(
                lambda pid, t=tid: self._edit_note(t, pid))
            row.marked.connect(lambda pid, t=tid: self._mark_ac(t, pid))
            self._row_holder.addWidget(row)

        if not queue:
            self._row_queue = []
            return

        # 剩下的交给下一帧。用 8ms 的间隔而不是 0：0 会让 Qt 把补行
        # 和重绘挤在同一帧里，一次还是几十毫秒；留一点空隙，重绘和
        # 鼠标事件就能插进来。
        QTimer.singleShot(8, lambda: self._fill_rows_batch(BATCH))

    def _row_token_cur(self):
        """当前这一批还该不该继续铺。"""
        return getattr(self, "_row_token_value", None)

    def _apply_filter(self, tid: int) -> None:
        """筛选变了：记住选择，重新铺行。"""
        self.state.store.set_setting(
            "tfilter", self.filter_combo.currentData() or "all")
        items = self.state.store.list_training_items(tid)
        self._fill_rows(tid, items)

    def _apply_sort(self, tid: int) -> None:
        """排序变了：把新顺序写进库，再重铺。

        写进库而不是只在显示时排，是因为这个选择是有意的
        （「我就要按没做的在前刷」），下次打开该还是这样。
        """
        by = self.sort_combo.currentData() or "default"
        # 每个题单各记各的：一个题单按难度、另一个按没做的，很正常
        self.state.store.set_setting(f"tsort_{tid}", by)
        if by == "default":
            # 原顺序不用重排，直接重画
            self._fill_rows(tid, self.state.store.list_training_items(tid))
            return
        self.state.store.sort_training_items(tid, by)
        self._fill_rows(tid, self.state.store.list_training_items(tid))

    # -- 后台抓题名 ------------------------------------------------------

    def _fetch_meta(self, problems: list[Problem]) -> int:
        """抓这些题的题名/难度/标签。**阻塞**，只能在工作线程里调。

        洛谷并发 4 路、CF 拉整个题集，慢的时候几十秒。题目多的话
        光写库都要两秒（每题一个事务，实测 2000 道 2040 ms）。
        """
        from app.sources.codeforces import CodeforcesSource
        from app.sources.luogu import LuoguSource

        lg_ids = [p.local_id for p in problems if p.oj == "luogu"]
        cf_ids = [p.local_id for p in problems if p.oj == "codeforces"]
        done = 0

        if lg_ids:
            src = LuoguSource()
            try:
                src.get_html("/")
            except Exception:  # noqa: BLE001
                pass
            # 最多抓 60 道，再多就等同步——别让人等太久
            found = src.fetch_problems_parallel(
                lg_ids[:60], workers=4, interval=0.12)
            for p in found:
                self.state.store.upsert_problem(p)
                done += 1

        if cf_ids:
            try:
                src_cf = CodeforcesSource()
                allp = src_cf.fetch_problemset()
                want = set(cf_ids)
                for p in allp:
                    if p.local_id in want:
                        self.state.store.upsert_problem(p)
                        done += 1
            except Exception:  # noqa: BLE001
                pass

        return done

    def fetch_meta_async(self, problems: list[Problem]) -> None:
        """后台补题名。抓够了把当前题单刷一遍。"""
        if not problems:
            return
        tid = self._current_tid
        if tid is None:
            return

        def done(filled: int) -> None:
            if not filled:
                return
            try:
                self.state.store.refresh_training_verdicts(tid)
            except Exception:  # noqa: BLE001
                pass
            # 只有人还停在这个题单里才重画，别把别的页面顶掉
            if (self._current_tid == tid
                    and self.stack.currentIndex() == 1):
                self._show_detail(tid)
            self.state.notify_toast(f"补上了 {filled} 道题的题名", "ok")

        def fail(_msg: str) -> None:
            # 抓不到就算了，题号照样在，不打扰人
            pass

        run_async(lambda: self._fetch_meta(problems),
                  on_done=done, on_error=fail, parent=self)

    def _mark_ac(self, tid: int, pid: str) -> None:
        """手动标成过了。

        走的是 manual_log + override，不写 submissions——那是同步的
        事实。这样下次同步回来该是什么还是什么，你的标记也不会被冲掉。
        """
        items = {it.pid: it for it in
                 self.state.store.list_training_items(tid)}
        it = items.get(pid)
        if it is None:
            return

        import datetime as _dt

        self.state.store.add_manual_log(
            pid, it.oj, it.local_id,
            title=it.title or "",
            status="ac",
            day=_dt.date.today().strftime("%Y-%m-%d"),
            note="题单里手动标的",
        )
        self.state.store.set_override(pid, "upsolved", "题单里手动标的")
        self.state.store.refresh_training_verdicts(tid)
        self._fill_rows(
            tid, self.state.store.list_training_items(tid))
        self.state.data_changed.emit()

    def _open_next(self, tid: int) -> None:
        """打开题单里第一道还没过的题。

        顺序就按题单里排的，不强求难度递进——题单本来就是人排好的。
        全过了就告诉一声，别默默什么都不做。
        """
        items = self.state.store.list_training_items(tid)
        for it in items:
            if (it.last_verdict or "").upper() != "AC":
                self.state.open_problem(it.oj, it.local_id)
                return
        QMessageBox.information(
            self, "全过了",
            "这个题单里的题都过了。加新题吧。")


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

    def restyle(self) -> None:
        """换主题后重涂。

        题单页的行是动态铺出来的，颜色都是建的时候写死的，所以整块重画
        一遍。正停在详情页的话要回到同一个题单，不能把人踢回卡片墙。
        """
        try:
            tid = getattr(self, "_current_tid", None)
            if tid is not None and self.stack.currentIndex() == 1:
                self._show_detail(tid)
            else:
                self._fill_wall()
        except Exception as e:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).warning("restyle failed: %s", e)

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
            "可以直接贴题单链接，也可以从下面列表里挑。"
            "链接长这样：https://www.luogu.com.cn/training/102",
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

        self.listw.clear()
        self.listw.addItem("正在读取洛谷题单列表…")
        self.listw.setEnabled(False)

        # 拉列表要联网。以前是在 __init__ 里同步调，对话框还没画出来
        # 就先卡住几秒——表现就是「点了导入洛谷题单，没反应」。
        def work():
            src = LuoguSource("", self.state.luogu_cookies)
            return src.fetch_training_list()

        def done(trainings) -> None:
            self._trainings = trainings or []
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

        def fail(_msg: str) -> None:
            self._trainings = []
            self.listw.clear()
            self.listw.setEnabled(True)
            self.listw.addItem("读取失败，可以直接贴链接导入")

        run_async(work, on_done=done, on_error=fail, parent=self)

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
        btn = self.findChild(QPushButton)
        if btn is not None:
            btn.setEnabled(False)
        self.url.setEnabled(False)

        def work():
            return syncer.import_luogu_training(
                remote_id, self.state.luogu_cookies,
                group_name=self.group.currentText().strip(),
            )

        def done(result) -> None:
            tid, msg = result
            if btn is not None:
                btn.setEnabled(True)
            self.url.setEnabled(True)
            if tid is None:
                QMessageBox.warning(self, "导入失败", msg)
                return
            self.state.data_changed.emit()
            QMessageBox.information(self, "导入完成", msg)
            self._imported_tid = tid
            self.accept()

        def fail(err: str) -> None:
            if btn is not None:
                btn.setEnabled(True)
            self.url.setEnabled(True)
            QMessageBox.warning(self, "导入失败", err)

        # 导入要翻洛谷题单、逐题拿题名，几十秒很正常。
        # 放后台，别让对话框卡成「未响应」。
        run_async(work, on_done=done, on_error=fail, parent=self)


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
