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
"""参赛模板页：一份速查文件。

就一份。不是「模板库」——上赛场时你翻的是一张纸，不是一堆文件夹。

    ┌──────────────────────────────────────────────┐
    │ 工具栏（B I S ` == H1 …）                     │
    ├────────────────────┬─────────────────────────┤
    │  编辑              │  预览                   │
    │                    │                         │
    └────────────────────┴─────────────────────────┘

左边写 Markdown，右边就是最终长什么样。导出时再问你要叫什么叫哪。
文件本身没有名字——名字是导出那一刻的事，平时不用管它。

为什么分屏而不是「编辑/预览」两页签来回切：写的时候要一边写一边
确认「这段代码在深色主题下还看得清吗」，切来切去根本写不下去。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from app.core import mdexport as X
from app.ui.mdrender import MdView
from app.ui.state import AppState
from app.ui.theme import CONTROL, RADIUS, SIZE, SPACE, P
from app.ui.widgets.layoututil import clear_layout

# 预览刷新的延迟。每次按键都重排 Markdown，长文档会明显卡手；
# 停手 220ms 再刷，体感上还是「边打边出」，但不占 CPU。
PREVIEW_DELAY_MS = 220

# 自动保存的间隔。切页面、关窗口都会立刻存一次，这里只是兜底。
AUTOSAVE_MS = 3000

# 导出时的默认文件名
DEFAULT_NAME = "赛场速查"


def _is_dark_now() -> bool:
    """当前程序主题是不是深色。

    单独抽出来是因为预览配色要跟着它走，但 QWidget 的静态方法里
    拿不到 self。别直接 import theme 的 `_current_name`——那是私有的。
    """
    from app.ui import theme as t

    return t.is_dark()

STARTER = """# 赛场速查

> 上场前扫一遍。**别慌**，先把样例跑通。

## 一、必背板子

### 并查集

```cpp
// 路径压缩 + 按秩合并
int fa[N], rk[N];
int find(int x) { return fa[x] == x ? x : fa[x] = find(fa[x]); }
void unite(int a, int b) {
    a = find(a), b = find(b);
    if (a == b) return;
    if (rk[a] < rk[b]) swap(a, b);
    fa[b] = a;
    if (rk[a] == rk[b]) ++rk[a];
}
```

### 树状数组

```cpp
int t[N];
void add(int i, int v) { for (; i <= n; i += i & -i) t[i] += v; }
int sum(int i) { int s = 0; for (; i; i -= i & -i) s += t[i]; return s; }
```

## 二、上场检查单

- [x] 编译参数 `-O2 -Wall`
- [x] `long long` 开了没有
- [ ] `freopen` 注释掉了没有
- [ ] 数组开够了吗（N 是不是小了 10 倍）

## 三、复杂度对照

| 结构 | 建 | 查询 | 修改 |
|:--|:--:|:--:|--:|
| 前缀和 | O(n) | O(1) | O(n) |
| 树状数组 | O(n) | O(log n) | O(log n) |
| 线段树 | O(n) | O(log n) | O(log n) |

---

**关键词**：`multiset` 的 `erase(x)` 会删掉所有等于 x 的元素，
要删一个得用 `find`。

参考：[OI Wiki](https://oi-wiki.org/)
"""


class FlowBar(QWidget):
    """会折行的工具条。

    为什么自己写：工具栏有十几个按钮，主窗口最小宽 1150（屏幕小的时候
    还会降到 900），装不下一行。QHBoxLayout 不会折行，实测 900px 下
    差一像素就把最后一个按钮切掉半边。

    这个容器按可用宽度重新摆位置，放不下就换行。
    """

    def __init__(self, hgap: int = 2, vgap: int = 2,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._items: list[QWidget] = []
        self._hg = hgap
        self._vg = vgap
        self._laying = False

    def add(self, w: QWidget) -> None:
        w.setParent(self)
        self._items.append(w)
        w.show()
        # 每加一个就重排一次。光靠 resizeEvent 不够：往一个尺寸已经
        # 稳定的容器里 addWidget 不会让它 resize，新按钮就停在 (0,0)
        # 盖住别人（实测工具栏看起来只有几个按钮，就是这么回事）。
        self._apply_height()

    def add_gap(self, px: int = SPACE.MD) -> None:
        gap = QWidget(self)
        gap.setFixedWidth(px)
        gap.setStyleSheet("background: transparent;")
        gap.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._items.append(gap)
        gap.show()
        self._apply_height()

    def _layout_items(self, width: int) -> int:
        """按宽度摆一遍，返回总高度。

        宽度必须由调用方给准。在 resizeEvent 里拿 self.width() 是错的——
        那会儿布局还没把新宽度分配下来，拿到的是旧值，结果所有按钮都
        排在 y=0 一行、右边一截被切掉（踩过）。
        """
        if width <= 0 or self._laying:
            return self.height()
        self._laying = True
        try:
            x = 0
            y = 0
            row_h = 0
            for w in self._items:
                if not w.isVisible():
                    continue
                hint = w.sizeHint()
                ww = max(hint.width(), w.minimumWidth())
                hh = max(hint.height(), w.minimumHeight())
                if x > 0 and x + ww > width:
                    x = 0
                    y += row_h + self._vg
                    row_h = 0
                w.setGeometry(x, y, ww, hh)
                x += ww + self._hg
                row_h = max(row_h, hh)
            return y + row_h
        finally:
            self._laying = False

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        """纯计算，**不许有副作用**。

        以前这里直接调 _layout_items()，那会 setGeometry。而 Qt 会在
        各种奇怪的时候来问 heightForWidth（布局试探、sizeHint 计算…），
        每次问都真的摆一遍，几何就被逐次覆盖——最后一次问用的是
        「探测宽度」，排出来的位置跟真实占位对不上，表现就是
        「工具栏明明有两行高，第二行却在窗口外面」。
        """
        return self._measure(width)

    def _measure(self, width: int) -> int:
        """只算高度，不动任何控件的位置。"""
        if width <= 0:
            return 0
        x = 0
        y = 0
        row_h = 0
        for w in self._items:
            if not w.isVisible():
                continue
            hint = w.sizeHint()
            ww = max(hint.width(), w.minimumWidth())
            hh = max(hint.height(), w.minimumHeight())
            if x > 0 and x + ww > width:
                x = 0
                y += row_h + self._vg
                row_h = 0
            x += ww + self._hg
            row_h = max(row_h, hh)
        return y + row_h

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        h = max((max(w.minimumHeight(), w.sizeHint().height())
                 for w in self._items if w.isVisible()), default=0)
        return QSize(60, h)

    def sizeHint(self) -> QSize:  # noqa: N802
        total = sum(max(w.sizeHint().width(), w.minimumWidth())
                    for w in self._items if w.isVisible())
        total += self._hg * max(0, len(self._items) - 1)
        h = max((max(w.sizeHint().height(), w.minimumHeight())
                 for w in self._items if w.isVisible()), default=0)
        return QSize(total, h)

    def _apply_height(self, width: int = -1) -> None:
        """按给定宽度排版并订正自己的高度。

        QVBoxLayout 不会去问 heightForWidth 要高度，所以不自己
        setFixedHeight 的话，这个控件在布局里高度就是 0——工具栏
        整个消失（实测）。折行容器必须自己管高度。

        不能加「重入保护」：setFixedHeight 会触发一次 resizeEvent，
        而那次 resize 带来的宽度才是最终的。挡住它的话，几何永远停在
        第一次（按未最终宽度）排出来的位置。真正防无限递归靠的是
        「高度没变就不 setFixedHeight」。
        """
        w = width if width > 0 else self.width()
        if w <= 0:
            return
        h = self._layout_items(w)
        if h > 0 and self.height() != h:
            self.setFixedHeight(h)
            cb = getattr(self, "height_changed", None)
            if cb is not None:
                cb(h)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_height(event.size().width())

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._apply_height()


class ToolBtn(QPushButton):
    """工具栏上的图标按钮。

    图标是 QPainter 现画的（见 app/ui/icons.py），不是字符。
    以前用 `↶` `☑` `🔗` 这类字符，问题有三个：字体不一定有那个字形
    （🔗 直接是豆腐块）、粗细差太多排一行像捡来的、还分不清
    `•` 和 `1.`。自己画能保证线宽留白一致，换主题只换一个颜色。
    """

    def __init__(self, icon_kind: str, tip: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__("", parent)
        self._kind = icon_kind
        if tip:
            self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(30, 28)
        self.setFocusPolicy(Qt.NoFocus)   # 点完焦点要留在编辑器里
        self.setIconSize(QSize(18, 18))
        self._apply_icon()
        self.setStyleSheet(self.qss())

    def _apply_icon(self) -> None:
        from app.ui import icons

        self.setIcon(icons.make_icon(self._kind, 18, P.dim))

    def enterEvent(self, event) -> None:  # noqa: N802
        from app.ui import icons

        self.setIcon(icons.make_icon(self._kind, 18, P.txt))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._apply_icon()
        super().leaveEvent(event)

    def restyle(self) -> None:
        self._apply_icon()
        self.setStyleSheet(self.qss())

    @staticmethod
    def qss() -> str:
        """按钮样式。做成静态方法是为了换主题时能重新取一遍——
        样式里的颜色是在调用那一刻定死的，不重取就还是旧主题的色。"""
        return f"""
            QPushButton {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: {RADIUS.SM}px;
                padding: 0;
            }}
            QPushButton:hover {{
                background: {P.panel2};
                border-color: {P.line};
            }}
            QPushButton:pressed {{
                background: {P.panel3};
            }}
        """


class Editor(QPlainTextEdit):
    """Markdown 编辑器。

    比 QTextEdit 好：QPlainTextEdit 是按段落的，长文档里光标移动、
    滚动都快得多。代价是不能混排富文本——预览由右边那栏负责。

    底色比预览面板**浅一档**（深色主题下更暗，浅色主题下更白）。
    不这么做的话两栏同色、中间只有一条拖拽缝，看着像一整块，
    一眼分不出哪边能写。
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.setTabStopDistance(28)
        self.setPlaceholderText("在这里写 Markdown……上面工具栏能插格式")
        self.setObjectName("mdEditor")
        self._apply_qss()

    def _apply_qss(self) -> None:
        from app.ui import theme as t

        bg = P.bg if t.is_dark() else P.panel
        self.setStyleSheet(f"""
            QPlainTextEdit#mdEditor {{
                background: {bg};
                border: 1px solid {P.line};
                border-radius: {RADIUS.LG}px;
                color: {P.txt};
                padding: 14px 16px;
                selection-background-color: {P.accent};
                selection-color: #ffffff;
            }}
            QPlainTextEdit#mdEditor:focus {{
                border-color: {P.hover_line};
            }}
        """)

    def restyle(self) -> None:
        self._apply_qss()


class TemplatesPage(QWidget):
    """参赛模板页。只有一份文件。"""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._dirty = False
        self._loading = False     # 正在灌内容，别当成用户输入

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(PREVIEW_DELAY_MS)
        self._preview_timer.timeout.connect(self._refresh_preview)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(AUTOSAVE_MS)
        self._save_timer.timeout.connect(lambda: self._save())

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)
        outer.addLayout(self.body)

        self._build()
        self._load()

    # -- 搭界面 ----------------------------------------------------------

    def _build(self) -> None:
        clear_layout(self.body)

        rv = QVBoxLayout()
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(SPACE.MD)

        rv.addWidget(self._build_toolbar())

        self.editor_split = QSplitter(Qt.Horizontal)
        self.editor_split.setChildrenCollapsible(False)
        self.editor_split.setHandleWidth(8)
        rv.addWidget(self.editor_split, 1)

        self._build_editor()
        self._build_preview()
        self.editor_split.addWidget(self.editor_panel)
        self.editor_split.addWidget(self.preview_panel)
        self.editor_split.setSizes([620, 620])

        rv.addWidget(self._build_status())

        self.body.addLayout(rv, 1)

        self._install_shortcuts()

    def _build_toolbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("mdBar")
        bar.setStyleSheet(f"""
            QWidget#mdBar {{
                background: {P.panel};
                border: 1px solid {P.line};
                border-radius: {RADIUS.MD}px;
            }}
        """)
        self._toolbar = bar
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(SPACE.MD, SPACE.SM, SPACE.MD, SPACE.SM)
        lay.setSpacing(0)

        flow = FlowBar(hgap=2, vgap=2)
        flow.setStyleSheet("background: transparent;")
        self._flow = flow
        flow.setMinimumHeight(CONTROL.MD)
        # flow 折行后要把外层那圈边框一起撑高，否则第二行按钮
        # 会被 bar 的固定高度裁掉——高度算够了，就是画不出来。
        flow.height_changed = lambda h: self._on_bar_height(h)
        lay.addWidget(flow, 1)

        # (图标名, tooltip, 处理函数名)
        groups = [
            [("undo", "撤销  Ctrl+Z", "undo"),
             ("redo", "重做  Ctrl+Y", "redo")],

            [("bold", "粗体  **文字**", "bold"),
             ("italic", "斜体  *文字*", "italic"),
             ("strike", "删除线  ~~文字~~", "strike"),
             ("underline", "下划线  <u>文字</u>", "underline"),
             ("code", "行内代码  `代码`", "code"),
             ("highlight", "高亮  ==文字==", "highlight")],

            [("h1", "一级标题", "h1"),
             ("h2", "二级标题", "h2"),
             ("h3", "三级标题", "h3"),
             ("ul", "无序列表", "ul"),
             ("ol", "有序列表", "ol"),
             ("task", "待办事项", "task"),
             ("quote", "引用", "quote")],

            [("codeblock", "代码块（带语言）", "codeblock"),
             ("table", "表格", "table"),
             ("hr", "分隔线", "hr"),
             ("link", "链接", "link")],
        ]

        handlers = {
            # 不能直接写 self.editor.undo——工具栏在编辑器之前建出来，
            # 那时候 self.editor 还不存在。用 lambda 拖到点击时再取。
            "undo": lambda: self.editor.undo(),
            "redo": lambda: self.editor.redo(),
            "bold": lambda: self._wrap("**", "**"),
            "italic": lambda: self._wrap("*", "*"),
            "strike": lambda: self._wrap("~~", "~~"),
            "underline": lambda: self._wrap("<u>", "</u>"),
            "code": lambda: self._wrap("`", "`"),
            "highlight": lambda: self._wrap("==", "=="),
            "h1": lambda: self._prefix("# "),
            "h2": lambda: self._prefix("## "),
            "h3": lambda: self._prefix("### "),
            "ul": lambda: self._prefix("- "),
            "ol": lambda: self._prefix("1. "),
            "task": lambda: self._prefix("- [ ] "),
            "quote": lambda: self._prefix("> "),
            "codeblock": self._insert_codeblock,
            "table": self._insert_table,
            "hr": lambda: self._insert_block("\n---\n"),
            "link": self._insert_link,
        }

        self._tool_buttons: list[ToolBtn] = []
        self._tool_seps: list[QFrame] = []
        for gi, group in enumerate(groups):
            if gi > 0:
                sep = QFrame()
                sep.setFixedWidth(1)
                sep.setFixedHeight(16)
                sep.setStyleSheet(f"background:{P.line}; border:none;")
                self._tool_seps.append(sep)
                flow.add_gap(SPACE.SM)
                flow.add(sep)
                flow.add_gap(SPACE.SM)
            for icon_kind, tip, key in group:
                b = ToolBtn(icon_kind, tip)
                b.clicked.connect(handlers[key])
                flow.add(b)
                self._tool_buttons.append(b)

        # 字数跟着 flow 一起折行，不会在窄窗口下悬空
        self.count_label = QLabel("")
        self.count_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; background:transparent;")
        self.count_label.setContentsMargins(SPACE.MD, 0, SPACE.XS, 0)
        self.count_label.setMinimumWidth(92)
        self.count_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        flow.add(self.count_label)

        return bar

    def _build_editor(self) -> None:
        self.editor_panel = QWidget()
        self.editor_panel.setObjectName("mdEditPane")
        self.editor_panel.setStyleSheet(
            "QWidget#mdEditPane { background: transparent; }")
        ev = QVBoxLayout(self.editor_panel)
        ev.setContentsMargins(0, 0, 0, 0)
        ev.setSpacing(SPACE.XS)

        # 「编辑」小标题，跟右边预览区对称。没有它的话左边顶格就是正文、
        # 右边上面空一行写「预览」，两栏起始线对不齐，像错位。
        head = QHBoxLayout()
        head.setContentsMargins(SPACE.XS, 0, SPACE.SM, 0)
        self.editor_head = QLabel("编辑")
        self.editor_head.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; "
            f"letter-spacing:.6px; background:transparent;")
        head.addWidget(self.editor_head)
        head.addStretch(1)
        ev.addLayout(head)

        self.editor = Editor()
        self.editor.textChanged.connect(self._on_text_changed)
        ev.addWidget(self.editor, 1)

    def _build_preview(self) -> None:
        self.preview_panel = QWidget()
        self.preview_panel.setObjectName("mdPreview")
        self.preview_panel.setStyleSheet(self._preview_qss())
        pv = QVBoxLayout(self.preview_panel)
        pv.setContentsMargins(SPACE.XL, SPACE.MD, SPACE.MD, SPACE.MD)
        pv.setSpacing(SPACE.XS)

        head = QHBoxLayout()
        head.setContentsMargins(SPACE.XS, 0, SPACE.SM, 0)
        self.preview_head = QLabel("预览")
        self.preview_head.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; "
            f"letter-spacing:.6px; background:transparent;")
        head.addWidget(self.preview_head)
        head.addStretch(1)
        pv.addLayout(head)

        self.preview = MdView()
        self.preview.setStyleSheet(
            "QTextBrowser { background: transparent; border: none; }")
        pv.addWidget(self.preview, 1)

    @staticmethod
    def _preview_qss() -> str:
        """预览卡的样式。

        底色用**预览主题自己的底色**（Plume/vitesse 的那套），不是程序的
        `P.panel`。原因：里面的文字和代码块都是按那套配色画的，
        外面套程序主题的底会打架——比如鲸鱼主题的底色偏蓝，
        配 vitesse 的暖调近黑，中间会透出一层说不清的冷色。
        """
        from app.ui import preview_theme as PT

        tn = PT.tone(_is_dark_now())
        return f"""
            QWidget#mdPreview {{
                background: {tn.bg};
                border: 1px solid {P.line};
                border-radius: {RADIUS.LG}px;
            }}
        """

    def _build_status(self) -> QWidget:
        """底部一行：状态点 + 文字，右边导出。

        状态点是个小圆，用颜色区分「有改动 / 已保存」——比纯文字
        少一次阅读，余光扫一下就知道该不该按 Ctrl+S。
        """
        bar = QWidget()
        bar.setObjectName("mdStatus")
        bar.setStyleSheet("QWidget#mdStatus { background: transparent; }")
        self._status_widget = bar
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(SPACE.MD, 0, SPACE.MD, 0)
        lay.setSpacing(SPACE.SM)

        self._dot = QLabel()
        self._dot.setFixedSize(7, 7)
        lay.addWidget(self._dot)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px;")
        lay.addWidget(self.status_label)

        lay.addSpacing(SPACE.LG)
        lay.addWidget(self._count_bottom())

        lay.addStretch(1)

        self.btn_save = QPushButton("保存")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFocusPolicy(Qt.NoFocus)
        self.btn_save.setToolTip("存下来（Ctrl+S）")
        self.btn_save.setFixedHeight(CONTROL.MD)
        self.btn_save.setStyleSheet(self._ghost_btn_qss())
        self.btn_save.clicked.connect(lambda: self._save(force=True))
        lay.addWidget(self.btn_save)

        self.btn_export = QPushButton("导出…")
        self.btn_export.setObjectName("primary")
        self.btn_export.setCursor(Qt.PointingHandCursor)
        self.btn_export.setFocusPolicy(Qt.NoFocus)
        self.btn_export.setToolTip("导出成 .md，导出时再起名字（Ctrl+E）")
        self.btn_export.setFixedHeight(CONTROL.MD)
        self.btn_export.clicked.connect(self._export)
        lay.addWidget(self.btn_export)

        return bar

    def _count_bottom(self) -> QLabel:
        self.count_label_bottom = QLabel("")
        self.count_label_bottom.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px;")
        return self.count_label_bottom

    def _install_shortcuts(self) -> None:
        """快捷键。用 WidgetWithChildrenShortcut，只在这一页里生效，
        不会跟主窗口的 Ctrl+S（同步）之类打架。"""
        for keys, fn in (
            (QKeySequence.Save, lambda: self._save(force=True)),
            (QKeySequence("Ctrl+E"), self._export),
            (QKeySequence("Ctrl+B"), lambda: self._wrap("**", "**")),
            (QKeySequence("Ctrl+I"), lambda: self._wrap("*", "*")),
            (QKeySequence("Ctrl+`"), lambda: self._wrap("`", "`")),
            (QKeySequence.Undo, lambda: self.editor.undo()),
            (QKeySequence.Redo, lambda: self.editor.redo()),
        ):
            sc = QShortcut(keys, self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)

    def _ghost_btn_qss(self) -> str:
        """次要按钮：透明底加描边。底部已经有个主色导出键，
        两个实心按钮并排会互相抢。"""
        return f"""
            QPushButton {{
                background: transparent;
                border: 1px solid {P.line};
                border-radius: {RADIUS.SM}px;
                color: {P.dim};
                font-size: {SIZE.CAPTION}px;
                padding: 0 14px;
                min-height: 0;
            }}
            QPushButton:hover {{
                background: {P.panel2};
                border-color: {P.hover_line};
                color: {P.txt};
            }}
            QPushButton:pressed {{ background: {P.panel3}; }}
        """

    def _on_bar_height(self, flow_h: int) -> None:
        """flow 折行后把工具栏外框一起撑高。"""
        bar = getattr(self, "_toolbar", None)
        if bar is None:
            return
        total = flow_h + SPACE.SM * 2 + 2
        if bar.minimumHeight() != total:
            bar.setFixedHeight(total)

    # -- 存取 ------------------------------------------------------------

    def _load(self) -> None:
        """从库里读完那一份。没有就放一份起手式进去。

        存在 settings 表里，不单独建表——只有一份东西，为此加一张表
        是浪费（这也是把「模板库」砍成「一份文件」之后省下的那层）。
        """
        raw = self.state.store.get_setting("template_content", "")
        self._loading = True
        try:
            self.editor.setPlainText(raw if raw else STARTER)
        finally:
            self._loading = False
        self._dirty = not raw
        if not raw:
            self._save()
        # 直接刷，不走计时器。
        # `_preview_timer.start(0)` 在构造期是不生效的——那时候事件循环
        # 还没转起来，0ms 定时器要等到下一次事件处理才触发。结果页面刚
        # 打开时预览是空白，要等用户打第一个字才冒出来（实测：初始化后
        # 预览 0 字，编辑器 871 字）。_load 只在建页面和切换回来时调，
        # 直接同步刷一次代价很小。
        self._refresh_preview()
        self._update_status()

    def _save(self, force: bool = False) -> None:
        """存进库。

        包 try 是必须的：这个方法被自动保存定时器反复调用，一次写失败
        （磁盘满、库被另一个实例锁住）如果不接住，异常会冒到 Qt 的事件
        循环里，轻则弹「出错了」对话框，重则这个定时器就此不再触发，
        后面写的东西全丢。
        """
        if not self._dirty and not force:
            return
        try:
            self.state.store.set_setting(
                "template_content", self.editor.toPlainText())
        except Exception as e:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).warning("模板存不进去: %s", e)
            # 不清 dirty：下次定时器还会再试一遍
            if force:
                self.state.notify_toast("没存上，等下再试", "warn")
            return
        self._dirty = False
        self._update_status()
        if force:
            self.state.notify_toast("存好了", "ok")

    def _on_text_changed(self) -> None:
        if self._loading:
            return
        self._dirty = True
        # 每次都带显式间隔。QTimer.start() 不带参数时会沿用上一次的
        # interval，只要有地方传过一次 0，从此就一直是 0，防抖彻底失效。
        self._preview_timer.start(PREVIEW_DELAY_MS)
        self._save_timer.start(AUTOSAVE_MS)
        self._update_status()

    def _refresh_preview(self) -> None:
        self.preview.set_markdown(self.editor.toPlainText())

    def _update_status(self) -> None:
        from app.core.mdparser import stats

        words, lines = stats(self.editor.toPlainText())
        txt = f"{words} 字 · {lines} 行"
        self.count_label.setText(txt)
        if hasattr(self, "count_label_bottom"):
            self.count_label_bottom.setText(txt)

        dot = getattr(self, "_dot", None)
        if self._dirty:
            self.status_label.setText("有改动")
            if dot is not None:
                dot.setStyleSheet(f"background:{P.warn}; border-radius:3px;")
        else:
            self.status_label.setText("已保存")
            if dot is not None:
                dot.setStyleSheet(f"background:{P.ok}; border-radius:3px;")

    # -- 格式操作 --------------------------------------------------------

    def _wrap(self, left: str, right: str) -> None:
        """给选中的文字包上标记。

        没选中就把光标停到中间——`**|**`，直接接着打字。
        这是所有编辑器都该有的手感，少一步挪光标。
        """
        cur = self.editor.textCursor()
        sel = cur.selectedText().replace("\u2029", "\n")
        if sel:
            cur.insertText(left + sel + right)
        else:
            cur.insertText(left + right)
            pos = cur.position() - len(right)
            cur.setPosition(pos)
        self.editor.setTextCursor(cur)
        self.editor.setFocus()

    def _prefix(self, prefix: str) -> None:
        """给当前行（或选中的几行）加行首标记。

        再点一次同样的按钮就去掉——写成开关，重复点不会越加越多。
        加之前先把**同类的旧标记**清掉：`## 标题` 上点「H3」应该变成
        `### 标题`，而不是 `### ## 标题`。
        """
        cur = self.editor.textCursor()

        if cur.hasSelection():
            start = cur.selectionStart()
            end = cur.selectionEnd()
        else:
            start = end = cur.position()

        doc = self.editor.document()
        first = doc.findBlock(start)
        last = doc.findBlock(end)

        # 收集要被处理的块。
        #
        # 这里有个反直觉的地方：拖选「乙」到「丙」时，selectionEnd 落在
        # 「丙」的**末尾**（也就是「丁」的开头），findBlock 会拿到「丁」。
        # 结果选了两行却改了三行（实测踩过）。
        # 所以：end 正好压在块首时不把那个块算进来。
        blocks = []
        blk = first
        while blk.isValid():
            if blk.blockNumber() > last.blockNumber():
                break
            if (blk is not first and end == blk.position()):
                # end 停在这个块的开头 = 用户没真正选到这行
                break
            blocks.append(blk)
            if blk.blockNumber() >= last.blockNumber():
                break
            blk = blk.next()

        if not blocks:
            self.editor.setFocus()
            return

        strip_re = self._prefix_family_re(prefix)

        # 全都是「已经是这个前缀」时，再点一次就取消。
        all_exact = True
        for b in blocks:
            t = b.text()
            head = len(t) - len(t.lstrip())
            if not t[head:].startswith(prefix):
                all_exact = False
                break

        cur.beginEditBlock()
        try:
            for b in blocks:
                c = self.editor.textCursor()
                c.setPosition(b.position())
                c.setPosition(b.position() + b.length() - 1,
                              QTextCursor.MoveMode.KeepAnchor)
                text = c.selectedText()
                indent = text[:len(text) - len(text.lstrip())]
                body = text[len(indent):]

                if all_exact:
                    body = body[len(prefix):]
                else:
                    body = strip_re.sub("", body, count=1)
                    body = prefix + body.lstrip()

                c.insertText(indent + body)
        finally:
            cur.endEditBlock()
        self.editor.setFocus()

    @staticmethod
    def _prefix_family_re(prefix: str) -> "re.Pattern[str]":
        """清理行首标记用的正则。

        **所有行首标记都清掉**，不只是「同一族」的——之前按族分开，
        `## 甲` 上点「有序列表」变成了 `1. ## 甲`（实测踩过）。
        一个行首只能有一个块标记，换格式就该把旧的全换掉：
        标题、无序、有序、待办、引用，谁在前面都清。

        顺序有讲究：待办 `- [ ] x` 必须排在普通无序 `- x` 前面，
        否则只吃掉 `- `、剩下 `[ ] x` 留在正文里。
        """
        import re as _re

        return _re.compile(
            r"^(?:"
            r"#{1,6}\s+"              # 标题
            r"|[-*+]\s+\[\s?\]\s+"    # 待办（必须排在普通列表前）
            r"|[-*+]\s+"              # 无序
            r"|\d{1,9}[.)]\s+"        # 有序
            r"|>\s?"                  # 引用
            r")+"
        )

    def _insert_block(self, text: str) -> None:
        cur = self.editor.textCursor()
        cur.beginEditBlock()
        cur.insertText(text)
        cur.endEditBlock()
        self.editor.setTextCursor(cur)
        self.editor.setFocus()

    def _insert_codeblock(self) -> None:
        cur = self.editor.textCursor()
        sel = cur.selectedText().replace("\u2029", "\n")

        if sel:
            body = f"\n```cpp\n{sel}\n```\n"
            cur.beginEditBlock()
            cur.insertText(body)
            cur.endEditBlock()
        else:
            cur.beginEditBlock()
            cur.insertText("\n```cpp\n\n```\n")
            cur.endEditBlock()
            pos = cur.position() - 5
            cur.setPosition(max(0, pos))
        self.editor.setTextCursor(cur)
        self.editor.setFocus()

    def _insert_table(self) -> None:
        cur = self.editor.textCursor()
        cur.beginEditBlock()
        cur.insertText(
            "\n| 列一 | 列二 | 列三 |\n"
            "|:--|:--:|--:|\n"
            "| 内容 | 内容 | 内容 |\n")
        cur.endEditBlock()
        self.editor.setTextCursor(cur)
        self.editor.setFocus()

    def _insert_link(self) -> None:
        cur = self.editor.textCursor()
        sel = cur.selectedText().replace("\u2029", " ")
        label = sel or "链接文字"
        cur.beginEditBlock()
        cur.insertText(f"[{label}](https://)")
        cur.endEditBlock()
        self.editor.setTextCursor(cur)
        self.editor.setFocus()

    # -- 导出 ------------------------------------------------------------

    def _ask_export_standard(self, md: str) -> bool:
        """导出前问一句要不要规范化，顺便列出入需要留意的地方。

        为什么不直接转：编辑器里 `==高亮==` 是给自己看的，转成 `<mark>`
        之后本程序预览照样渲染（它认 HTML），但回编辑器里想改那个高亮时
        看到的是标签。所以默认转，但给一个跳过的口子。
        """
        issues = X.scan_issues(md)
        if not issues:
            return True     # 本来就没有非标准写法，不用问

        preview = "\n".join(issues[:6])
        if len(issues) > 6:
            preview += f"\n… 还有 {len(issues) - 6} 处"

        box = QMessageBox(self)
        box.setWindowTitle("导出格式")
        box.setIcon(QMessageBox.Question)
        box.setText("这份里有一些只有本程序认的写法。")
        box.setInformativeText(
            f"{preview}\n\n"
            f"「按标准导出」会把 ==高亮== 转成 <mark>高亮</mark>，"
            f"GitHub、VS Code、Typora 都能正常显示。\n"
            f"「保持原样」则原封不动写出——Obsidian 这类也认 ==，"
            f"但多数软件会把等号原样显示出来。")
        b_std = box.addButton("按标准导出", QMessageBox.AcceptRole)
        box.addButton("保持原样", QMessageBox.RejectRole)
        box.setDefaultButton(b_std)
        box.exec()
        return box.clickedButton() is b_std

    def _export(self) -> None:
        """导出成 .md。名字在这里才问——平时不用管文件名。"""
        self._save()

        md = self.editor.toPlainText()
        if self._ask_export_standard(md):
            md = X.to_standard(md)

        default = str(Path.home() / f"{DEFAULT_NAME}.md")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Markdown", default, "Markdown (*.md);;所有文件 (*.*)")
        if not path:
            return

        try:
            # 带 BOM 写：Windows 记事本和一部分老编辑器没有 BOM 会把
            # UTF-8 中文认成乱码。
            Path(path).write_text(md, encoding="utf-8-sig")
        except OSError as e:
            QMessageBox.warning(self, "写不进去", str(e))
            return

        name = Path(path).stem
        self.state.notify_toast(f"导出好了：{name}.md", "ok")

    def _import(self) -> None:
        """从别的 Markdown 读进来，覆盖当前内容。

        覆盖前会问——这一份是写好的东西，误点一下全没了。
        """
        path, _ = QFileDialog.getOpenFileName(
            self, "导入 Markdown", str(Path.home()),
            "Markdown (*.md *.markdown *.txt);;所有文件 (*.*)")
        if not path:
            return

        try:
            raw = Path(path).read_bytes()
            # 记事本存的中文常常是 GBK，utf-8 读不了就退回。
            # 直接报「编码错误」会让人以为文件坏了。
            for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                QMessageBox.warning(
                    self, "读不了", "这个文件的编码认不出来，存成 UTF-8 再试。")
                return
        except OSError as e:
            QMessageBox.warning(self, "读不了", str(e))
            return

        ans = QMessageBox.question(
            self, "导入",
            f"用「{Path(path).name}」替换现在的内容？\n\n"
            f"当前内容会被覆盖。想留着就先导出。",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ans != QMessageBox.Yes:
            return

        self._loading = True
        try:
            self.editor.setPlainText(text)
        finally:
            self._loading = False
        self._dirty = True
        self._save()
        self._preview_timer.start(0)
        self.state.notify_toast(f"导入了 {Path(path).name}", "ok")

    # -- 页面生命周期 ----------------------------------------------------

    def refresh(self) -> None:
        """切到这一页时调。

        只在内容为空时重新载入——用户切出去看两眼再回来，
        光标位置和撤销记录不该丢。
        """
        if not self.editor.toPlainText().strip():
            self._load()
        self._preview_timer.start(0)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._save()
        self._save_timer.stop()
        super().hideEvent(event)

    def restyle(self) -> None:
        """换主题后重涂。

        **不重建编辑器**：`setPlainText()` 会清空撤销栈，写了一半
        按错键、切个主题想撤回来就撤不动了（实测 canUndo True → False）。
        只重上写死颜色的那几块。
        """
        self._save()

        bar = getattr(self, "_toolbar", None)
        if bar is not None:
            bar.setStyleSheet(f"""
                QWidget#mdBar {{
                    background: {P.panel};
                    border: 1px solid {P.line};
                    border-radius: {RADIUS.MD}px;
                }}
            """)
        for sep in getattr(self, "_tool_seps", []):
            sep.setStyleSheet(f"background:{P.line}; border:none;")

        panel = getattr(self, "preview_panel", None)
        if panel is not None:
            panel.setStyleSheet(self._preview_qss())

        for btn in getattr(self, "_tool_buttons", []):
            btn.restyle()

        for attr, qss in (("btn_save", self._ghost_btn_qss()),):
            b = getattr(self, attr, None)
            if b is not None:
                b.setStyleSheet(qss)

        for name in ("count_label", "count_label_bottom", "status_label",
                     "editor_head", "preview_head"):
            w = getattr(self, name, None)
            if w is not None:
                w.setStyleSheet(
                    f"color:{P.dim2}; font-size:{SIZE.MICRO}px;"
                    f"background:transparent;")

        ed = getattr(self, "editor", None)
        if ed is not None:
            ed.restyle()

        self.preview.restyle()
        self._update_status()
