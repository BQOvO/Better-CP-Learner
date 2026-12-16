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

import re
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QSplitter,
    QVBoxLayout, QWidget,
)

from app.core import mdexport as X
from app.core import mdpages
from app.core import mdparser as M
from app.core.mdparser import PAGE_BREAK
from app.ui.paperview import PaperView
from app.ui.state import AppState
from app.ui.theme import CONTROL, RADIUS, SIZE, SPACE, P
from app.ui.widgets.layoututil import clear_layout, flush_deletes

# 预览刷新的延迟。每次按键都重排 Markdown，长文档会明显卡手；
# 停手 220ms 再刷，体感上还是「边打边出」，但不占 CPU。
PREVIEW_DELAY_MS = 220

# 自动保存的间隔。切页面、关窗口都会立刻存一次，这里只是兜底。
AUTOSAVE_MS = 3000

# 导出时的默认文件名（旧常量，保留给别处引用；真值在 mdpages）
DEFAULT_NAME = mdpages.EXPORT_NAME_DEFAULT


def _is_dark_now() -> bool:
    """当前程序主题是不是深色。

    单独抽出来是因为预览配色要跟着它走，但 QWidget 的静态方法里
    拿不到 self。别直接 import theme 的 `_current_name`——那是私有的。
    """
    from app.ui import theme as t

    return t.is_dark()


_HEAD_RE = re.compile(r"^( {0,3})(#{1,6})\s+(.*)$")


def _heading_lines(text: str) -> list[tuple[int, int, str]]:
    """整篇里所有标题：(行号, 级别, 文字)，行号从 0 数。

    围栏里的 `# 注释` 不是标题——cpp 代码里一堆 `#include`，
    那些要是也进跳转表，这张表就没法看了。所以数的时候要跳过围栏。
    """
    out: list[tuple[int, int, str]] = []
    fence = ""
    for i, raw in enumerate((text or "").split("\n")):
        s = raw.strip()
        if fence:
            if s.startswith(fence) and set(s) <= {fence[0]}:
                fence = ""
            continue
        m = re.match(r"^(`{3,}|~{3,})", s)
        if m:
            fence = m.group(1)
            continue
        hm = _HEAD_RE.match(raw)
        if hm:
            body = hm.group(3).strip()
            if body:
                out.append((i, len(hm.group(2)), body))
    return out

def _fence_exit(text: str, pos: int) -> int:
    """光标落在 ``` 围栏里的时候，返回围栏外面那一行的开头。

    分页符是给正文分段用的，塞进代码块中间只会把一段 cpp 劈成两半，
    连语法高亮都跟着断。光标不在围栏里就原样返回 `pos`。
    """
    fence = ""
    open_at = -1
    line_start = 0
    for raw in (text or "").split("\n"):
        line_end = line_start + len(raw)
        s = raw.strip()
        if fence:
            if s.startswith(fence) and set(s) <= {fence[0]}:
                # 找到收尾围栏。光标还没走过去，就挪到它后面。
                if open_at <= pos <= line_end:
                    return min(line_end + 1, len(text))
                fence = ""
        else:
            m = re.match(r"^(`{3,}|~{3,})", s)
            if m:
                fence = m.group(1)
                open_at = line_start
        line_start = line_end + 1
    # 围栏一直没关：整篇剩下来都是代码，末尾直接断页
    if fence and pos >= open_at:
        return len(text)
    return pos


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

    悬停提示自己管：Qt 默认要停 ~700ms 才弹，人早就把鼠标挪走了。
    这里停 150ms 就弹；鼠标离开立刻收。
    """

    TIP_DELAY_MS = 150

    def __init__(self, icon_kind: str, tip: str = "",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__("", parent)
        self._kind = icon_kind
        self._tip = tip
        self._tip_timer = QTimer(self)
        self._tip_timer.setSingleShot(True)
        self._tip_timer.setInterval(self.TIP_DELAY_MS)
        self._tip_timer.timeout.connect(self._show_tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(30, 28)
        self.setFocusPolicy(Qt.NoFocus)   # 点完焦点要留在编辑器里
        self.setIconSize(QSize(18, 18))
        self._apply_icon()
        self.setStyleSheet(self.qss())

    def _show_tip(self) -> None:
        if not self._tip or not self.underMouse():
            return
        from PySide6.QtWidgets import QToolTip

        QToolTip.showText(self.mapToGlobal(self.rect().bottomLeft()),
                          self._tip, self)

    def _apply_icon(self) -> None:
        from app.ui import icons

        self.setIcon(icons.make_icon(self._kind, 18, P.dim))

    def enterEvent(self, event) -> None:  # noqa: N802
        from app.ui import icons

        self.setIcon(icons.make_icon(self._kind, 18, P.txt))
        if self._tip:
            self._tip_timer.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        from PySide6.QtWidgets import QToolTip

        self._tip_timer.stop()
        QToolTip.hideText()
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

    它还会在**分页处**画一条极淡的横线：这一行开始是新的一页。
    线不参与排版、不出现在导出里，纯粹是让你写着的时候知道
    「写到这儿以后要翻纸了」。行号由 `set_page_breaks` 灌进来。
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.setTabStopDistance(28)
        self.setPlaceholderText("在这里写 Markdown……上面工具栏能插格式")
        self.setObjectName("mdEditor")
        self._page_breaks: list[int] = []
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
        self.viewport().update()

    # -- 代码块里的输入辅助 --------------------------------------------------

    CODE_INDENT = "    "

    def _in_code_fence(self) -> bool:
        """光标当前所在的行是不是在 ``` / ~~~ 围栏**内部**。

        围栏行本身（```cpp 和收尾的 ```）不算内部——在那一行按回车
        就让它走正常的换行，别往围栏上套代码缩进。
        """
        blk = self.textCursor().block()
        doc = self.document()
        fence = ""
        n = blk.blockNumber()
        for i in range(n + 1):
            s = doc.findBlockByNumber(i).text().strip()
            last = i == n
            if fence:
                if s.startswith(fence) and set(s) <= {fence[0]}:
                    if last:
                        return False
                    fence = ""
                elif last:
                    return True
            else:
                m = re.match(r"^(`{3,}|~{3,})", s)
                if m:
                    if last:
                        return False
                    fence = m.group(1)
        return False

    def _indent_selected_lines(self, dedent: bool = False) -> None:
        """给选中的几行（或光标所在行）一起加/减一级缩进。"""
        cur = self.textCursor()
        doc = self.document()
        sb = doc.findBlock(cur.selectionStart())
        eb = doc.findBlock(cur.selectionEnd())
        blocks = []
        b = sb
        while b.isValid():
            blocks.append(b)
            if b == eb:
                break
            b = b.next()
        cur.beginEditBlock()
        # 从后往前改，前面各行的位置就不会被打乱
        for blk in reversed(blocks):
            t = blk.text()
            if dedent:
                k = 0
                while (k < len(self.CODE_INDENT) and k < len(t)
                       and t[k] == " "):
                    k += 1
                if not k:
                    continue
                c = QTextCursor(blk)
                c.setPosition(blk.position())
                c.setPosition(blk.position() + k,
                              QTextCursor.MoveMode.KeepAnchor)
                c.insertText("")
            else:
                if not t.strip():
                    continue
                c = QTextCursor(blk)
                c.setPosition(blk.position())
                c.insertText(self.CODE_INDENT)
        cur.endEditBlock()
        self.setTextCursor(cur)

    def _smart_enter(self) -> None:
        """代码块里回车：跟着上一行缩进，行尾是开括号再进一级。"""
        cur = self.textCursor()
        if cur.hasSelection():
            cur.removeSelectedText()
        text = self.toPlainText()
        pos = cur.position()
        ls = text.rfind("\n", 0, pos) + 1
        before = text[ls:pos]
        indent = before[:len(before) - len(before.lstrip(" \t"))]
        body = before.lstrip(" \t").rstrip()
        if body.endswith(("{", "(", "[")):
            indent += self.CODE_INDENT
        elif (body.startswith(("}", ")", "]"))
              and indent.endswith(self.CODE_INDENT)):
            indent = indent[:-len(self.CODE_INDENT)]
        cur.beginEditBlock()
        cur.insertText("\n" + indent)
        cur.endEditBlock()
        self.setTextCursor(cur)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if self._in_code_fence() and not (e.modifiers() & Qt.ControlModifier):
            key = e.key()
            shift = bool(e.modifiers() & Qt.ShiftModifier)
            if key == Qt.Key_Tab:
                cur = self.textCursor()
                if cur.hasSelection() or shift:
                    self._indent_selected_lines(dedent=shift)
                else:
                    cur.beginEditBlock()
                    cur.insertText(self.CODE_INDENT)
                    cur.endEditBlock()
                    self.setTextCursor(cur)
                return
            if key == Qt.Key_Backtab:
                self._indent_selected_lines(dedent=True)
                return
            if key in (Qt.Key_Return, Qt.Key_Enter) and not shift:
                self._smart_enter()
                return
            if key == Qt.Key_BraceRight and e.modifiers() == Qt.NoModifier:
                cur = self.textCursor()
                if not cur.hasSelection():
                    text = self.toPlainText()
                    pos = cur.position()
                    ls = text.rfind("\n", 0, pos) + 1
                    before = text[ls:pos]
                    # 行首只有缩进且够一级：先退一级再打 `}`，
                    # 这样 `{` 回车后直接敲右括号就能对齐。
                    if (not before.strip()
                            and before.endswith(self.CODE_INDENT)):
                        cur.beginEditBlock()
                        cur.setPosition(pos - len(self.CODE_INDENT))
                        cur.setPosition(pos,
                                        QTextCursor.MoveMode.KeepAnchor)
                        cur.insertText("")
                        cur.endEditBlock()
                        self.setTextCursor(cur)
        super().keyPressEvent(e)

    # -- 分页线 ------------------------------------------------------------

    def set_page_breaks(self, lines: list[int]) -> None:
        """告诉编辑器哪几行是「新一页的第一行」。

        行号是从 0 数的块号。空列表就是不分页（整篇一页时不画）。
        """
        given = [int(x) for x in (lines or []) if int(x) > 0]
        if given == self._page_breaks:
            return
        self._page_breaks = given
        self.viewport().update()

    def _break_y(self, line_no: int) -> Optional[int]:
        """第 line_no 行那一条横线在视口里的 y。看不见就返回 None。"""
        doc = self.document()
        blk = doc.findBlockByNumber(int(line_no))
        if not blk.isValid():
            return None
        rect = self.blockBoundingGeometry(blk).translated(self.contentOffset())
        if rect.isNull():
            return None
        top = int(rect.top())
        if top < -2 or top > self.viewport().height() + 2:
            return None
        return top

    def paintEvent(self, e) -> None:  # noqa: N802
        super().paintEvent(e)
        if not self._page_breaks:
            return
        y_list = [y for y in (self._break_y(n) for n in self._page_breaks)
                  if y is not None]
        if not y_list:
            return
        from PySide6.QtGui import QColor, QPainter, QPen

        qp = QPainter(self.viewport())
        try:
            pen = QPen(QColor(P.line2 if _is_dark_now() else P.line), 1)
            pen.setStyle(Qt.DashLine)
            qp.setPen(pen)
            w = self.viewport().width()
            for y in y_list:
                qp.drawLine(0, y, w, y)
        finally:
            qp.end()


class TemplatesPage(QWidget):
    """参赛模板页。只有一份文件。"""

    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._dirty = False
        self._loading = False     # 正在灌内容，别当成用户输入
        # 预览停在预览的第几页（从 1 数）。页是算出来的，不是存的。
        self._page = 1
        self._pages = []          # 当前这份文档切出来的页（Page 对象）
        # 程序正在带着两边滚，别把它当用户滚动再同步回去。
        self._syncing = False

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(PREVIEW_DELAY_MS)
        self._preview_timer.timeout.connect(self._refresh_preview)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(AUTOSAVE_MS)
        self._save_timer.timeout.connect(lambda: self._save())

        # 重排之后「当场」算出来的纸坐标是上一版的（滚动条 range 要等
        # 事件循环才更新），对齐会被夹回旧位置。推一帧到事件循环末尾
        # 再对一次，那时每张纸的 y 和滚动条总量都是真的。
        self._align_timer = QTimer(self)
        self._align_timer.setSingleShot(True)
        self._align_timer.setInterval(0)
        self._align_timer.timeout.connect(self._align_preview_to_cursor)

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
        #
        # 编排原则：按「写一张速查表时的实际顺序」摆，最常用的靠左。
        # 分四组，组间一条竖线：
        #   1. 标题          H1–H3 + 变回正文
        #   2. 行内样式      粗斜、行内代码、高亮
        #   3. 块级          列表、待办、引用、代码块
        #   4. 插入与分隔    表格、链接、目录、分页、分隔线
        #
        # 只留写算法板子常用的：撤销/重做交给 Ctrl+Z/Y、删除线、下划线、
        # 公式、缩进、图片这些很少用的收掉，工具栏才不挤。
        # HTML 已经支持回来了（见 mdparser），正文里的 HTML 标签照样认。
        groups = [
            [("h1", "一级标题  # ", "h1"),
             ("h2", "二级标题  ## ", "h2"),
             ("h3", "三级标题  ### ", "h3"),
             ("h4", "四级标题  #### ", "h4"),
             ("h5", "五级标题  ##### ", "h5"),
             ("h6", "六级标题  ###### ", "h6"),
             ("eraser", "变回正文（去掉行首的 # / - / 1. / >）", "plain")],

            [("bold", "粗体  **文字**", "bold"),
             ("italic", "斜体  *文字*", "italic"),
             ("code", "行内代码  `代码`", "code"),
             ("highlight", "高亮  ==文字==", "highlight")],

            [("ul", "无序列表", "ul"),
             ("ol", "有序列表", "ol"),
             ("task", "待办事项  - [ ]", "task"),
             ("quote", "引用  >", "quote"),
             ("codeblock", "代码块（带语言）", "codeblock")],

            [("table", "表格", "table"),
             ("link", "链接  [文字](地址)", "link"),
             ("toc", "目录：在这里插 [TOC]，自动列出全篇标题和页码", "toc"),
             ("page", "分页符：光标处强制换一页（连按两次 = 留一整张空白页）"
                      "  Ctrl+Enter", "pagebreak"),
             ("hr", "分隔线  ---", "hr")],
        ]

        handlers = {
            "bold": lambda: self._wrap("**", "**"),
            "italic": lambda: self._wrap("*", "*"),
            "code": lambda: self._wrap("`", "`"),
            "highlight": lambda: self._wrap("==", "=="),
            "h1": lambda: self._prefix("# "),
            "h2": lambda: self._prefix("## "),
            "h3": lambda: self._prefix("### "),
            "h4": lambda: self._prefix("#### "),
            "h5": lambda: self._prefix("##### "),
            "h6": lambda: self._prefix("###### "),
            "plain": self._strip_prefix,
            "ul": lambda: self._prefix("- "),
            "ol": lambda: self._prefix("1. "),
            "task": lambda: self._prefix("- [ ] "),
            "quote": lambda: self._prefix("> "),
            "codeblock": self._insert_codeblock,
            "table": self._insert_table,
            "hr": lambda: self._insert_block("\n---\n"),
            "pagebreak": self._insert_pagebreak,
            "link": self._insert_link,
            "image": self._insert_image,
            "toc": self._insert_toc,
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

        # 导出文件名：放在「编辑」标题上方。名字只影响导出时的默认文件名，
        # 扩展名由导出自动补（.md / .pdf），所以这里只收名字。
        name_row = QHBoxLayout()
        name_row.setContentsMargins(SPACE.XS, 0, SPACE.SM, 0)
        name_row.setSpacing(SPACE.XS)
        self._name_label = QLabel("导出文件名")
        self._name_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; background:transparent;")
        name_row.addWidget(self._name_label)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(mdpages.EXPORT_NAME_DEFAULT)
        self.name_edit.setToolTip(
            "导出 .md / .pdf 时默认用这个名字，扩展名自动补；保存时仍可改")
        self.name_edit.setFixedHeight(CONTROL.SM)
        self.name_edit.setStyleSheet(self._name_edit_qss())
        self.name_edit.textEdited.connect(self._on_name_changed)
        name_row.addWidget(self.name_edit, 1)
        ev.addLayout(name_row)

        self.editor = Editor()
        self.editor.textChanged.connect(self._on_text_changed)
        # 滚编辑区，预览跟着滚到同一段。接滚动条而不是光标：
        # 光标是「我在哪儿写」，滚动是「我在看哪儿」，跟着看的那件事走
        # 才不会自己乱跳。
        self.editor.verticalScrollBar().valueChanged.connect(
            self._sync_page_from_cursor)
        # 光标在编辑区里跑到视野外面（敲字敲到屏底、方向键往下走、
        # 点工具栏插东西把光标挪走），预览也得跟着走——不然只会按
        # 「视口最顶上那行」联动，光标溜下去以后右边还停在上头。
        self.editor.cursorPositionChanged.connect(self._on_cursor_moved)
        ev.addWidget(self.editor, 1)

    def _on_name_changed(self, text: str) -> None:
        """导出文件名改了：标脏并走自动保存。"""
        if self._loading:
            return
        self._dirty = True
        self._save_timer.start(AUTOSAVE_MS)
        self._update_status()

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

        # 标题跳转。放在「预览」这一行右边：它是给这一栏用的，
        # 放别处反而要找。
        self.heading_combo = QComboBox()
        self.heading_combo.setToolTip("跳到某个标题")
        self.heading_combo.setFixedWidth(168)
        self.heading_combo.setFixedHeight(22)
        self.heading_combo.setCursor(Qt.PointingHandCursor)
        self.heading_combo.setStyleSheet(f"""
            QComboBox {{
                background: transparent;
                border: 1px solid {P.line};
                border-radius: {RADIUS.XS}px;
                color: {P.dim};
                font-size: {SIZE.MICRO}px;
                padding: 0 6px;
            }}
            QComboBox:hover {{ border-color: {P.hover_line}; color: {P.txt}; }}
            QComboBox::drop-down {{ border: none; width: 14px; }}
            QComboBox QAbstractItemView {{
                background: {P.panel};
                border: 1px solid {P.line};
                color: {P.txt};
                selection-background-color: {P.accent_bg};
                selection-color: {P.txt};
                outline: none;
            }}
        """)
        self.heading_combo.activated.connect(self._on_heading_picked)
        head.addWidget(self.heading_combo)

        pv.addLayout(head)

        self.preview = PaperView()
        # 点预览正文里的标题锚点（如果有人写了 #h0 这种链接）也跟过去
        self.preview.page_changed.connect(self._on_preview_page)
        self.preview.zoom_changed.connect(self._on_preview_zoom)
        # [TOC] 里的条目、页内链接：点一下跳到对应行
        self.preview.line_link_clicked.connect(self._jump_to_line)
        # 手写目录里的 `<a id=...>` 锚点：点一下翻到锚点那一页
        self.preview.anchor_link_clicked.connect(self._jump_to_anchor)
        pv.addWidget(self.preview, 1)
        pv.addWidget(self._build_pager())

    @staticmethod
    def _preview_qss() -> str:
        """预览卡的样式。

        底色是**桌面**，不是面板色。这一栏里排的是一摞白纸，桌面必须
        比纸暗一档，纸的边才看得出来——浅色预览主题的 `bg` 本身就是
        纯白，直接拿它当底，白纸压在白底上就是一整片，页与页之间那道
        缝就没了（深色主题下反而没这个问题，深底配白纸很显眼）。

        边框留着：纸自己的描边之外，这一栏还需要一个「窗口」的外框。
        """
        from app.ui import preview_theme as PT

        tn = PT.tone(_is_dark_now())
        desk = tn.bg if tn.dark else "#e9e9e6"
        return f"""
            QWidget#mdPreview {{
                background: {desk};
                border: 1px solid {P.line};
                border-radius: {RADIUS.LG}px;
            }}
        """

    def _build_pager(self) -> QWidget:
        """预览底下那条页码栏：上一页 / 页码框 / 总页数 / 下一页。

        页是排出来的，不是管出来的——所以这里没有加页、删页，只有
        「翻」和「跳」。以前是一页一个页签按钮，十几页就折成两行，
        要翻到第 9 页得先数；换成一个能敲的框，想跳第几页就敲几，
        回车就过去。
        """
        bar = QWidget()
        bar.setObjectName("mdPager")
        bar.setStyleSheet("QWidget#mdPager { background: transparent; }")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(0, SPACE.XS, 0, 0)
        lay.setSpacing(SPACE.XS)

        self._prev_btn = QPushButton("‹")
        self._prev_btn.setToolTip("上一页")
        self._prev_btn.setCursor(Qt.PointingHandCursor)
        self._prev_btn.setFocusPolicy(Qt.NoFocus)
        self._prev_btn.setFixedSize(24, 22)
        self._prev_btn.setStyleSheet(self._pager_btn_qss())
        self._prev_btn.clicked.connect(lambda: self._goto_page(self._page - 1))
        lay.addWidget(self._prev_btn)

        # 页码框：显示当前页，也能直接敲。不设上下箭头——翻页有按钮，
        # 这个小框只负责「显示 + 跳」。
        self.page_spin = QSpinBox()
        self.page_spin.setToolTip("跳到第几页，回车确认")
        self.page_spin.setRange(1, 1)
        self.page_spin.setButtonSymbols(QSpinBox.NoButtons)
        self.page_spin.setAlignment(Qt.AlignCenter)
        self.page_spin.setFixedSize(46, 22)
        self.page_spin.setStyleSheet(self._spin_qss())
        # 只认回车和失焦，别一边敲一边跳（敲「12」的时候先跳到 1）。
        self.page_spin.editingFinished.connect(self._on_page_typed)
        lay.addWidget(self.page_spin)

        self.page_label = QLabel("/ 1")
        self.page_label.setStyleSheet(
            f"color:{P.dim2}; font-size:{SIZE.MICRO}px; "
            f"background:transparent;")
        lay.addWidget(self.page_label)

        self._next_btn = QPushButton("›")
        self._next_btn.setToolTip("下一页")
        self._next_btn.setCursor(Qt.PointingHandCursor)
        self._next_btn.setFocusPolicy(Qt.NoFocus)
        self._next_btn.setFixedSize(24, 22)
        self._next_btn.setStyleSheet(self._pager_btn_qss())
        self._next_btn.clicked.connect(lambda: self._goto_page(self._page + 1))
        lay.addWidget(self._next_btn)

        lay.addStretch(1)

        # 缩放。纸是 A4，这一栏通常比纸窄——以前是出横向滚动条，左右
        # 拖着看一页纸，用起来很难受。现在默认按窗口宽度自动适应，
        # 想凑近看就点「+」或者 Ctrl+滚轮，点「适应」回到自动。
        self._zoom_out_btn = QPushButton("−")
        self._zoom_out_btn.setToolTip("缩小（Ctrl+滚轮也可以）")
        self._zoom_out_btn.setCursor(Qt.PointingHandCursor)
        self._zoom_out_btn.setFocusPolicy(Qt.NoFocus)
        self._zoom_out_btn.setFixedSize(24, 22)
        self._zoom_out_btn.setStyleSheet(self._pager_btn_qss())
        self._zoom_out_btn.clicked.connect(self.preview.zoom_out)
        lay.addWidget(self._zoom_out_btn)

        self.zoom_label = QPushButton("100%")
        self.zoom_label.setToolTip("点一下回到「适应宽度」")
        self.zoom_label.setCursor(Qt.PointingHandCursor)
        self.zoom_label.setFocusPolicy(Qt.NoFocus)
        self.zoom_label.setFixedSize(46, 22)
        self.zoom_label.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: 1px solid transparent;
                color: {P.dim2};
                font-size: {SIZE.MICRO}px;
                padding: 0;
            }}
            QPushButton:hover {{
                color: {P.txt};
                border-color: {P.line};
                border-radius: {RADIUS.XS}px;
            }}
        """)
        self.zoom_label.clicked.connect(self._fit_preview_zoom)
        lay.addWidget(self.zoom_label)

        self._zoom_in_btn = QPushButton("+")
        self._zoom_in_btn.setToolTip("放大（Ctrl+滚轮也可以）")
        self._zoom_in_btn.setCursor(Qt.PointingHandCursor)
        self._zoom_in_btn.setFocusPolicy(Qt.NoFocus)
        self._zoom_in_btn.setFixedSize(24, 22)
        self._zoom_in_btn.setStyleSheet(self._pager_btn_qss())
        self._zoom_in_btn.clicked.connect(self.preview.zoom_in)
        lay.addWidget(self._zoom_in_btn)

        return bar

    def _fit_preview_zoom(self) -> None:
        """把预览缩放交回「自动适应宽度」，并刷新那个百分比。"""
        self.preview.set_zoom(None)
        self._refresh_zoom_label()

    def _refresh_zoom_label(self) -> None:
        lbl = getattr(self, "zoom_label", None)
        if lbl is None:
            return
        lbl.setText(f"{self.preview.zoom() * 100:.0f}%")

    def _on_preview_zoom(self, _zoom: float) -> None:
        self._refresh_zoom_label()
        # 缩放一变，整摞纸的高度和每行的位置全跟着变：刚才看到的还是
        # 「上一版」的位置，同一个滚动像素已经不是同一行了。把预览
        # 重新对齐到光标那一行，否则缩放后光标行就被甩出视野了。
        # 此刻 _relayout 里的 fit 还没跑完（几何还是旧的），推到事件
        # 循环末尾再对一次。
        if self._loading:
            return
        self._align_timer.start(0)
        # 缩放是用户主动点的：不管编辑区有没有焦点，都要把光标那页
        # 拉回来。但滚动条 range 要等事件循环才更新，再推一帧兜底。
        QTimer.singleShot(0, self._align_preview_to_cursor)
        # 事件循环第一帧里纸张的 y 还在变（缩放后各页要重新 fit 一遍，
        # 上面页的高度一变，下面所有页的 y 都跟着挪）。等它站稳再补一次，
        # 不然对齐用的是旧坐标，看着还是没跟上。
        QTimer.singleShot(50, self._align_preview_to_cursor)

    def _spin_qss(self) -> str:
        return f"""
            QSpinBox {{
                background: {P.panel};
                border: 1px solid {P.line};
                border-radius: {RADIUS.XS}px;
                color: {P.txt};
                font-size: {SIZE.MICRO}px;
                padding: 0;
            }}
            QSpinBox:hover {{ border-color: {P.hover_line}; }}
            QSpinBox:focus {{ border-color: {P.accent}; }}
        """

    def _pager_btn_qss(self) -> str:
        return f"""
            QPushButton {{
                background: transparent;
                border: 1px solid {P.line};
                border-radius: {RADIUS.XS}px;
                color: {P.dim};
                font-size: 13px;
                padding: 0;
            }}
            QPushButton:hover {{
                background: {P.panel2};
                border-color: {P.hover_line};
                color: {P.txt};
            }}
            QPushButton:disabled {{
                color: {P.line}; border-color: {P.line2};
            }}
        """

    def _rebuild_headings(self) -> None:
        """按整篇的标题重建跳转下拉框。

        以前只列当前页的标题——因为那时候一页就是一屏。现在整篇是
        一篇，跳转也该是整篇的：翻到哪儿都能直接跳到「复杂度对照」。
        """
        combo = getattr(self, "heading_combo", None)
        if combo is None:
            return
        combo.blockSignals(True)
        try:
            combo.clear()
            items = _heading_lines(self.editor.toPlainText())
            if not items:
                combo.addItem("（还没有标题）", -1)
                combo.setEnabled(False)
                return
            combo.setEnabled(True)
            combo.addItem("跳到标题…", -1)
            for line_no, level, text in items:
                shown = text if len(text) <= 18 else text[:18] + "…"
                combo.addItem(f"{'  ' * (level - 1)}{shown}", line_no)
            combo.setCurrentIndex(0)
        finally:
            combo.blockSignals(False)

    def _on_heading_picked(self, index: int) -> None:
        line_no = self.heading_combo.itemData(index)
        if line_no is None or line_no < 0:
            return
        self._jump_to_heading_line(line_no)

    def _jump_to_anchor(self, name: str) -> None:
        """手写目录 `<a id="item-1-1">` 那种：翻到锚点那页再滚过去。

        锚点一般贴着它的标题写（`<a id=...>` 后空行再接标题），所以找到
        锚点行以后，顺手把行号再往下挪到紧跟着的那个标题上——不然翻过去
        落在纸边一行空的地方，看着像没跳。
        """
        name = (name or "").strip()
        if not name:
            return
        text = self.editor.toPlainText()
        line_no = M.anchor_line(text, name)
        if line_no < 0:
            # 没有这个锚点：宁可不动，也别莫名其妙把人翻到别处。
            return
        lines = text.split("\n")
        j = line_no + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and _HEAD_RE.match(lines[j]):
            self._jump_to_heading_line(j)
            return
        self._jump_to_line(line_no)

    def _jump_to_line(self, line_no: int) -> None:
        """滚到第 line_no 行：预览滚到它所在的那一页，光标也挪过去。

        预览是按页画的，所以先问「这一行在哪一页」，再让那一页滚到
        视野里，最后在页内按行高往下偏——行号到像素的换算问 MdView。
        """
        self._syncing = True
        try:
            self.preview.scroll_to_line(int(line_no))
        finally:
            self._syncing = False

        doc = self.editor.document()
        blk = doc.findBlockByNumber(int(line_no))
        if blk.isValid():
            # 光标定位到行头。这里不能碰滚动条——编辑器滚动会触发
            # _sync_page_from_cursor，反过来把预览推回「编辑器最顶上那行」
            # 所在的页头，跳到锚点就被拉走。所以按住 _syncing，用
            # centerCursor 让 Qt 自己把光标所在行滚到视野里（离得远时
            # blockBoundingGeometry 拿不到准坐标，自己算会算偏）。
            self._syncing = True
            try:
                cur = self.editor.textCursor()
                cur.setPosition(blk.position())
                self.editor.setTextCursor(cur)
                self.editor.centerCursor()
            finally:
                self._syncing = False
        # 预览已经滚到锚点所在的那一页了；页码条也得跟着报对，
        # 不然跳到第 18 页、底下还写着 1。
        self._page = self.preview.current_page() + 1
        self._mark_current_chip()

    def _jump_to_heading_line(self, line_no: int) -> None:
        """跳到标题所在行：预览按**标题文字**在版面上找位置，别按行号。

        源文本行号跟 Qt 文档块号不是一回事（空行、`<a id>` 在渲染里
        不占块），拿行号硬算会落到标题下面几行——跳到 5.1 LCA 结果
        顶上露的是 5.1 前面的那段。标题文字是唯一的，拿它去版面上找，
        落点准得多。
        """
        text = self.editor.toPlainText()
        lines = text.split("\n")
        want = ""
        if 0 <= line_no < len(lines):
            m = _HEAD_RE.match(lines[line_no])
            if m:
                want = m.group(3).strip()
                want = re.sub(r"\s+#+\s*$", "", want).strip()
        self._syncing = True
        try:
            self.preview.scroll_to_heading_text(want, line_no)
        finally:
            self._syncing = False

        doc = self.editor.document()
        blk = doc.findBlockByNumber(int(line_no))
        if blk.isValid():
            self._syncing = True
            try:
                cur = self.editor.textCursor()
                cur.setPosition(blk.position())
                self.editor.setTextCursor(cur)
                self.editor.centerCursor()
            finally:
                self._syncing = False
        self._page = self.preview.current_page() + 1
        self._mark_current_chip()

    def _rebuild_pager(self) -> None:
        """按预览算出来的页刷新页码条。

        页码条现在是「上一页 / 框 / 下一页」，不随页数长短变形，
        所以这里只更新范围，不用删了重建。
        """
        spin = getattr(self, "page_spin", None)
        if spin is None:
            return
        total = max(1, len(self._pages))
        self._page = min(max(1, self._page), total)
        spin.blockSignals(True)
        try:
            spin.setRange(1, total)
            spin.setValue(self._page)
        finally:
            spin.blockSignals(False)
        self.page_label.setText(f"/ {total}")
        self._mark_current_chip()

    def _goto_page(self, page: int) -> None:
        """跳到第 page 页（从 1 数）。"""
        total = len(self._pages)
        if total <= 0:
            return
        page = max(1, min(int(page), total))
        # 整段都按住同步开关：先滚预览、再滚编辑区，中间别让
        # 「编辑区滚动 → 预览跟着滚」这条线插进来把位置又推回去。
        self._syncing = True
        try:
            self.preview.scroll_to_page(page - 1)
            # 滚过去之后滚动条可能被夹住（内容不到一屏），所以
            # 「当前是第几页」以我们要求的那一页为准。
            self._page = page
            self._mark_current_chip()
            # 左边也跟着滚到这一页的头，不然点完页码还得自己找位置。
            self._scroll_editor_to_line(self._pages[page - 1].start_line)
        finally:
            self._syncing = False
        self.editor.setFocus()

    def _on_page_typed(self) -> None:
        """页码框敲完回车 / 失焦：跳到那一页。"""
        spin = getattr(self, "page_spin", None)
        if spin is None:
            return
        want = int(spin.value())
        if want != self._page:
            self._goto_page(want)

    def _mark_current_chip(self) -> None:
        """刷新页码框、翻页按钮的可用状态。"""
        total = max(1, len(self._pages))
        spin = getattr(self, "page_spin", None)
        if spin is not None:
            spin.blockSignals(True)
            try:
                spin.setRange(1, total)
                spin.setValue(self._page)
            finally:
                spin.blockSignals(False)
        if hasattr(self, "page_label"):
            self.page_label.setText(f"/ {total}")
        prev = getattr(self, "_prev_btn", None)
        nxt = getattr(self, "_next_btn", None)
        if prev is not None:
            prev.setEnabled(self._page > 1)
        if nxt is not None:
            nxt.setEnabled(self._page < total)

    def _on_preview_page(self, index: int) -> None:
        """预览自己滚到了第 index 页（从 0 数）。跟着动编辑区。

        装内容、程序带着滚的时候一律不理：那会儿纸还没排好，每张纸的
        `y()` 都是 0，`current_page()` 会报最后一页——真当成「他翻到
        第 2 页」记下来，页码框一打开就指着 2，可底下的纸还停在第一页。
        这几步里 `_page` 由调用的那一方自己定。
        """
        if self._syncing or self._loading:
            return
        self._page = int(index) + 1
        self._mark_current_chip()
        # 人滚的是预览，编辑区跟着滚到同一页的头——但不抢光标，
        # 光标在哪是他自己放的地方。
        pg = self._pages[index] if 0 <= index < len(self._pages) else None
        if pg is None:
            return
        self._syncing = True
        try:
            self._scroll_editor_to_line(pg.start_line)
        finally:
            self._syncing = False

    def _scroll_editor_to_line(self, line_no: int) -> None:
        """把编辑区滚到能看见第 line_no 行，不动光标。"""
        doc = self.editor.document()
        blk = doc.findBlockByNumber(int(line_no))
        if not blk.isValid():
            return
        bar = self.editor.verticalScrollBar()
        rect = self.editor.blockBoundingGeometry(blk).translated(
            self.editor.contentOffset())
        bar.setValue(max(0, bar.value() + int(rect.top()) - SPACE.MD))

    def _sync_page_from_cursor(self) -> None:
        """编辑区在滚，预览跟着滚到同一个位置。

        光标还在编辑区视野里：那是「写」的时候 Qt 带着滚动走，预览
        跟光标所在的那一行（不是跟视口顶上的行，不然光标都快敲到
        屏底，右边还停在上面几行）。光标跑出视野了：那是他在滚着看
        别处，预览跟「视口最上面那一行」走。
        """
        if self._syncing or self._loading:
            return
        in_view = self._cursor_in_view()
        if in_view:
            blk = self.editor.textCursor().block()
        else:
            blk = self.editor.firstVisibleBlock()
        if not blk.isValid():
            return
        self._syncing = True
        try:
            if in_view:
                # 光标还在编辑区视野里：预览只负责把这一行「留在视野」，
                # 别按相对高度硬钉——那样光标贴底时会把那一页裁掉。
                self.preview.follow_line(blk.blockNumber())
            else:
                self.preview.scroll_to_line(blk.blockNumber())
        finally:
            self._syncing = False
        # 上面滚预览的时候把 _syncing 按住了，「预览滚到第几页」那条
        # 通知被挡掉了；但编辑区滚到第 20 页、页码条还停在第 1 页，
        # 看着就是坏的。这里自己把页码补上，不动编辑区（不然又滚回去）。
        self._page = self.preview.current_page() + 1
        self._mark_current_chip()

    def _cursor_in_view(self) -> bool:
        """光标当前在编辑区视野里吗（按光标矩形算，不是按行号猜）。"""
        try:
            r = self.editor.cursorRect()
            h = self.editor.viewport().height()
        except Exception:  # noqa: BLE001
            return True
        return -2 <= r.top() and r.bottom() <= h + 2

    def _cursor_ratio(self) -> float:
        """光标在编辑区视野里的相对高度（0 顶 1 底）。"""
        try:
            r = self.editor.cursorRect()
            h = max(1, self.editor.viewport().height())
            return max(0.03, min(0.95, r.top() / float(h)))
        except Exception:  # noqa: BLE001
            return 0.78

    def _sync_editor_to_cursor(self) -> None:
        """把预览滚到光标所在的那一行，按编辑区里的相对高度对齐。

        判断的是「在**预览**里看不看得见」，不是「在编辑区视野里」。
        Qt 自己会保证光标在编辑区可见，拿编辑区视口去判永远是 True，
        等于这条联动从来没跑过。

        对齐用的是光标在编辑区视口里的百分比：光标贴着编辑区底边敲字，
        右边对应的那一行也得落到预览的底边附近；光标在编辑区中下部，
        预览也在中下部。以前是「在视野里就不动」，光标到了屏底、右边
        还停在页中间——看着像跟了，其实差着半页。

        光标行在源文本里已经落到预览之外时（比如段落长到被纸裁了），
        `line_y` 会夹到能到的位置，反正先把它拽进视野。
        """
        if self._syncing or self._loading:
            return
        blk = self.editor.textCursor().block()
        if not blk.isValid():
            return
        self._syncing = True
        try:
            moved = self.preview.follow_line(blk.blockNumber())
        finally:
            self._syncing = False
        if not moved:
            return
        self._page = self.preview.current_page() + 1
        self._mark_current_chip()

    def _park_cursor_preview(self) -> None:
        """重排/重切页之后，把预览重新对齐到光标那一行。

        `_refresh_preview` 里 set_markdown 会保住滚动条像素位置，但切页
        一变整摞纸的高度就变了，同一个像素已经不在同一行上；所以这里
        无条件对齐一次（follow_line：整页放得下就摆整页，放不下放中段），
        不能写死相对高度——光标贴底时右边那一行被屏幕裁掉，等于没看到。
        """
        if self._loading:
            return
        blk = self.editor.textCursor().block()
        if not blk.isValid():
            return
        self._syncing = True
        try:
            self.preview.follow_line(blk.blockNumber(), tol=0)
        finally:
            self._syncing = False
        self._page = self.preview.current_page() + 1
        self._mark_current_chip()

    def _align_preview_to_cursor(self) -> None:
        """事件循环末尾补对齐：此时纸的 y 和滚动条 range 都已定下来。"""
        if self._loading or self._syncing:
            return
        blk = self.editor.textCursor().block()
        if not blk.isValid():
            return
        self._sync_editor_to_cursor()
        self._page = self.preview.current_page() + 1
        self._mark_current_chip()

    def _on_cursor_moved(self) -> None:
        """光标挪了：预览跟到光标那一行。

        顺手也调一下编辑区滚动：光标在编辑区视野里时 Qt 自己会滚；
        光标跑出视野（比如直接在长文里点一下、或者按了跳转）时，
        一个 `ensureCursorVisible` 也没有的话，光标就躲在屏外。
        """
        if self._syncing or self._loading:
            return
        self.editor.ensureCursorVisible()
        self._sync_editor_to_cursor()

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

        self.btn_import = QPushButton("导入…")
        self.btn_import.setCursor(Qt.PointingHandCursor)
        self.btn_import.setFocusPolicy(Qt.NoFocus)
        self.btn_import.setToolTip("拿一份 Markdown 覆盖现在的内容")
        self.btn_import.setFixedHeight(CONTROL.MD)
        self.btn_import.setStyleSheet(self._ghost_btn_qss())
        self.btn_import.clicked.connect(self._import)
        lay.addWidget(self.btn_import)

        self.btn_export = QPushButton("导出…")
        self.btn_export.setObjectName("primary")
        self.btn_export.setCursor(Qt.PointingHandCursor)
        self.btn_export.setFocusPolicy(Qt.NoFocus)
        self.btn_export.setToolTip("导出成 .md 或 .pdf，导出时再选（Ctrl+E）")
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
            # Ctrl+Enter：这里插一个分页符。挑这个键是因为它在笔记程序里
            # 本来就是「另起一页/另起一节」的通用手势。
            (QKeySequence("Ctrl+Return"), self._insert_pagebreak),
            (QKeySequence("Ctrl+Enter"), self._insert_pagebreak),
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
        """从库里读出来，灌进编辑区。

        存的是**一整篇**（`template_text`），不是页数组——页是排版
        的结果，写的时候不管它。读的时候往下兼容两层，见 mdpages 头上。

        没有内容就给一份新手稿（STARTER），并且立刻存下来：不然下次
        打开又是「什么都没有」，人分不清是自己没写还是程序丢了。
        """
        text = mdpages.load_doc(self.state.store)
        # 只有库里**从没存过任何一份模板**时才塞新手稿。
        # 「存过但当前是空的」是人家自己清掉的，再塞 STARTER 回去
        # 就成更新/切页把板子重置成默认了。
        fresh = not mdpages.has_saved_doc(self.state.store)
        if fresh:
            text = STARTER

        self._loading = True
        try:
            self.editor.setPlainText(text)
            cur = self.editor.textCursor()
            cur.setPosition(0)
            self.editor.setTextCursor(cur)
            self.name_edit.setText(
                mdpages.load_export_name(self.state.store))
        finally:
            self._loading = False

        self._dirty = fresh
        self._refresh_preview()
        if fresh:
            self._save()

    def _doc_text(self) -> str:
        """整篇原文。导出和统计都用它。"""
        return self.editor.toPlainText()

    def _export_name(self) -> str:
        """配置框里的导出文件名。空着就回落到默认名。

        框里只填名字（扩展名由导出自动补）。万一手滑把 .md/.pdf 也写进去，
        这里剥掉，免得出个「xxx.md.md」。
        """
        name = (self.name_edit.text() or "").strip()
        if name.lower().endswith((".md", ".pdf")):
            name = name[:-3].strip()
        return name or mdpages.EXPORT_NAME_DEFAULT

    def _name_edit_qss(self) -> str:
        """导出文件名输入框的样式，跟着主题走。"""
        return f"""
            QLineEdit {{
                background: transparent;
                border: 1px solid {P.line};
                border-radius: {RADIUS.XS}px;
                color: {P.dim};
                font-size: {SIZE.MICRO}px;
                padding: 0 6px;
            }}
            QLineEdit:focus {{ border-color: {P.accent}; }}
        """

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
            mdpages.save_doc(self.state.store, self.editor.toPlainText())
            mdpages.save_export_name(
                self.state.store, self.name_edit.text())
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
        """整篇重新排版：编辑区那一段字 → 预览那一摞纸。

        页是这里算出来的（`split_pages`），算完顺手把结果灌回编辑区：
        编辑器要在「新一页的第一行」上面画一条淡横线，它得知道断点。

        滚轮位置不管它——PaperView 自己会保住。
        """
        text = self.editor.toPlainText()
        # 灌内容的时候别让 page_changed 反过来滚编辑区：这时候
        # self._pages 还是上一轮的，用它去跳转就会跳到一个已经不存在
        # 的行号上。内容灌完、页表更新好再看联动。
        self._syncing = True
        try:
            self.preview.set_markdown(text)
            self._pages = self.preview.pages()
        finally:
            self._syncing = False
        self.editor.set_page_breaks([p.start_line for p in self._pages[1:]])
        # 重排之后页和行的像素位置都变了：光标这行可能被挤出了预览视野
        # （敲字敲到屏底那会儿），也可能还「在视野里」但已经不是那一行。
        # 编辑区有焦点、而且光标确实在编辑区视野里时才对齐——人正滚着
        # 预览看别处，不该被编辑区里的旧光标拽回去。
        if self.editor.hasFocus():
            cur_blk = self.editor.textCursor().block()
            if cur_blk.isValid() and self._cursor_in_view():
                self._park_cursor_preview()
                self._sync_editor_to_cursor()
                # 重建/重排刚发生，滚动条的最大值和每张纸里排好的
                # 行偏移都要等这一轮事件循环才最终定下来；此刻算出来
                # 的 y 还是上一版的，对齐完很快又被滚动条的 rangeChanged
                # 夹回旧位置。推到事件循环末尾再对一次。
                self._align_timer.start(0)
        self._page = self.preview.current_page() + 1
        self._rebuild_pager()
        self._rebuild_headings()
        self._update_status()

    def _update_status(self) -> None:
        from app.core.mdparser import stats

        words, lines = stats(self._doc_text())
        txt = f"{words} 字 · {lines} 行 · {max(1, len(self._pages))} 页"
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

    def _strip_prefix(self) -> None:
        """把选中行（或当前行）的块标记全去掉，变回正文。

        标题写错了、列表不想要了，以前只能手动把 `## ` 删掉。
        这个按钮就是「退回普通段落」。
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

        blocks = []
        blk = first
        while blk.isValid():
            if blk.blockNumber() > last.blockNumber():
                break
            if blk is not first and end == blk.position():
                break
            blocks.append(blk)
            if blk.blockNumber() >= last.blockNumber():
                break
            blk = blk.next()

        if not blocks:
            self.editor.setFocus()
            return

        strip_re = self._prefix_family_re("")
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
                # 连缩进一起清掉：缩进也是块标记的一部分，
                # 「变回正文」就该顶格。
                c.insertText(strip_re.sub("", body, count=1))
        finally:
            cur.endEditBlock()
        self.editor.setFocus()

    def _indent(self, direction: int) -> None:
        """给选中的行（或当前行）加一层 / 减一层缩进。

        每层两个空格。为什么不是 Tab：Markdown 里 Tab 是「缩进代码块」，
        四空格会直接把这几行变成代码。两空格是列表嵌套的常规写法，
        预览里也按嵌套层级显示。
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

        blocks = []
        blk = first
        while blk.isValid():
            if blk.blockNumber() > last.blockNumber():
                break
            if blk is not first and end == blk.position():
                break
            blocks.append(blk)
            if blk.blockNumber() >= last.blockNumber():
                break
            blk = blk.next()

        if not blocks:
            self.editor.setFocus()
            return

        cur.beginEditBlock()
        try:
            for b in blocks:
                c = self.editor.textCursor()
                c.setPosition(b.position())
                text = b.text()
                if direction > 0:
                    c.insertText("  ")
                else:
                    # 只去掉一层（最多两个空格），不要把原本对齐的缩进
                    # 一次全吃掉
                    head = text[:len(text) - len(text.lstrip())]
                    drop = min(2, len(head))
                    if drop:
                        c.setPosition(b.position() + drop,
                                      QTextCursor.MoveMode.KeepAnchor)
                        c.removeSelectedText()
        finally:
            cur.endEditBlock()
        self.editor.setFocus()

    def _insert_image(self) -> None:
        """插一张图片的 Markdown 语法。

        预览里显示不了本地图片（Qt 富文本的限制，见 mdparser 里
        IMAGE_FLAG 那段注释），所以这里只负责把语法写对——
        导出到 GitHub / Typora 里是真能看到图的。
        """
        cur = self.editor.textCursor()
        sel = cur.selectedText().replace("\u2029", "\n").strip()
        alt = sel or "说明"
        cur.beginEditBlock()
        try:
            cur.insertText(f"![{alt}](图片地址)")
            # 光标停在「图片地址」上，直接粘 URL
            pos = cur.position() - len("图片地址)]")
            cur.setPosition(pos + len("图片地址"))
        finally:
            cur.endEditBlock()
        self.editor.setTextCursor(cur)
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

    def _insert_toc(self) -> None:
        """在光标处插一个 `[TOC]` 目录标记。

        标记自己占一行，独立成段。生成目录是渲染时的事——它会把全篇
        标题和各自页码列出来，点一下能跳过去，所以目录永远和正文同步。
        """
        cur = self.editor.textCursor()
        doc = self.editor.document()
        pos = cur.position()
        text = doc.toPlainText()
        before = text[:pos]
        after = text[pos:]
        head = "" if (not before or before.endswith("\n")) else "\n"
        tail = "" if (not after or after.startswith("\n")) else "\n"
        cur.beginEditBlock()
        cur.setPosition(pos)
        cur.insertText(f"{head}[TOC]{tail}")
        cur.endEditBlock()
        self.editor.setTextCursor(cur)
        self.editor.setFocus()

    def _insert_block(self, text: str) -> None:
        cur = self.editor.textCursor()
        cur.beginEditBlock()
        cur.insertText(text)
        cur.endEditBlock()
        self.editor.setTextCursor(cur)
        self.editor.setFocus()

    def _insert_codeblock(self) -> None:
        """插入一个空代码块。

        没有选区时插一对 ```cpp 围栏、中间留一行空行，光标落在块里面
        那一行，直接打字就行。

        有选区就把选中的文字包进去；光标停在有字的行中间时，挪到这行
        末尾另起一段，别把一行劈两半。
        """
        cur = self.editor.textCursor()
        text = self.editor.document().toPlainText()
        had_sel = cur.hasSelection()

        if had_sel:
            start = cur.selectionStart()
            end = cur.selectionEnd()
            inner = text[start:end]
        else:
            start = end = cur.position()
            blk = self.editor.document().findBlock(start)
            if blk.isValid() and blk.text().strip():
                start = end = blk.position() + len(blk.text())
            inner = ""

        before = text[:start]
        after = text[end:]

        # 上面补空行：空文档/文首不补；已经空了一行也不重复补。
        if not before:
            head = ""
        elif before.endswith("\n\n"):
            head = ""
        elif before.endswith("\n"):
            head = "\n"
        else:
            head = "\n\n"

        # 下面同理：围栏收尾后至少有个换行，后面还有字就再空一行。
        if not after:
            tail = "\n"
        elif after.startswith("\n\n"):
            tail = ""
        elif after.startswith("\n"):
            tail = "\n"
        else:
            tail = "\n\n"

        block = f"```cpp\n{inner}\n```" if not inner.endswith("\n") \
            else f"```cpp\n{inner}```"
        cur.beginEditBlock()
        cur.setPosition(start)
        cur.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(head + block + tail)
        cur.endEditBlock()

        # 空块时把光标放进围栏里面那一行；包选区时停在块后面。
        if had_sel:
            pos = start + len(head) + len(block) + len(tail)
        else:
            pos = start + len(head) + len("```cpp\n")
        cur.setPosition(pos)
        self.editor.setTextCursor(cur)
        self.editor.setFocus()

    def _insert_pagebreak(self) -> None:
        """在光标处插一个强制分页符。

        插进去的是 `<!-- pagebreak -->` 这一行 HTML 注释——标准 Markdown
        的一部分，导出的 .md 在 GitHub、Typora 里不会露出来，而本程序的
        切页器和 PDF 导出都认它（见 mdparser.PAGE_BREAK）。

        光标在 ``` 围栏里的时候，分页符不往代码里塞（那会把一段 cpp 从
        中间劈开，代码块的语法高亮也跟着断），而是挪到这段代码块的末尾。
        """
        cur = self.editor.textCursor()
        doc = self.editor.document()
        text = doc.toPlainText()
        pos = cur.position()

        # 光标在围栏中间就跟着围栏走到它外面；在那儿插分页符没用。
        pos = _fence_exit(text, pos)

        # 分页符得**独占一行**，不然它会被当成正文里的注释、粘在段落里。
        # 前后缺换行就补上；顶到文首/文末的时候少补一个。
        before = text[:pos]
        after = text[pos:]
        head = "" if (not before or before.endswith("\n")) else "\n"
        # 后面紧跟着空行就不用再补——省得每插一次都留一片空白。
        tail = "" if (not after or after.startswith("\n")) else "\n"

        cur.setPosition(pos)
        cur.beginEditBlock()
        cur.insertText(f"{head}{PAGE_BREAK}{tail}")
        cur.endEditBlock()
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
        """导出：要么一份连续的 .md，要么一份真分页的 .pdf。

        两种东西用途不一样，所以问一句：
          - **.md 是给别处看的**（贴 GitHub、丢进 Typora、发给同学）。
            它必须是连续文本——中间插一堆分页记号，别人打开就是垃圾。
          - **.pdf 是给打印的**。打印必须真分页：一页 A4 一个页码，
            代码块不能从中间劈开，这跟预览里数是第几页要对得上。

        所以「页」只在 PDF 这条路上存在；md 那条路上它根本没出现过。
        """
        self._save()

        box = QMessageBox(self)
        box.setWindowTitle("导出")
        box.setIcon(QMessageBox.Question)
        box.setText("导出成什么？")
        box.setInformativeText(
            "Markdown：一整篇连续文本，页与页之间不插任何记号。"
            "拿去贴 GitHub、Typora、发人都正常。\n\n"
            "PDF：按预览那样真分页，一页 A4 一个页码，直接能打印。")
        b_pdf = box.addButton("导出 PDF…", QMessageBox.AcceptRole)
        b_md = box.addButton("导出 Markdown…", QMessageBox.ActionRole)
        box.addButton("取消", QMessageBox.RejectRole)
        box.setDefaultButton(b_pdf)
        box.exec()

        clicked = box.clickedButton()
        if clicked is b_md:
            self._export_md()
        elif clicked is b_pdf:
            self._export_pdf()

    def _export_md(self) -> None:
        """导出连续文本的 .md。"""
        md = self._doc_text()
        if self._ask_export_standard(md):
            md = X.to_standard(md)

        default = str(Path.home() / f"{self._export_name()}.md")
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

    def _export_pdf(self) -> None:
        """导出真分页的 .pdf。"""
        from app.ui import pdfexport

        default = str(Path.home() / f"{self._export_name()}.pdf")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 PDF", default, "PDF (*.pdf);;所有文件 (*.*)")
        if not path:
            return

        try:
            sheets = pdfexport.export_pdf(
                path, self._doc_text(), title=self._export_name())
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "导不出来", str(e))
            return

        name = Path(path).stem
        self.state.notify_toast(f"导出好了：{name}.pdf（{sheets} 张纸）", "ok")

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
            cur = self.editor.textCursor()
            cur.setPosition(0)
            self.editor.setTextCursor(cur)
        finally:
            self._loading = False

        self._page = 1
        self._dirty = True
        self._refresh_preview()
        self._save()
        self.state.notify_toast(
            f"导入了 {Path(path).name}，排成 {max(1, len(self._pages))} 页",
            "ok")

    # -- 页面生命周期 ----------------------------------------------------

    def refresh(self) -> None:
        """切到这一页时调。

        只在整份为空时重新载入——用户切出去看两眼再回来，
        光标位置和撤销记录不该丢。
        """
        if not self.editor.toPlainText().strip():
            self._load()
        else:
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

        for attr, qss in (("btn_save", self._ghost_btn_qss()),
                          ("btn_import", self._ghost_btn_qss())):
            b = getattr(self, attr, None)
            if b is not None:
                b.setStyleSheet(qss)

        for name in ("count_label", "count_label_bottom", "status_label",
                     "editor_head", "preview_head", "_name_label"):
            w = getattr(self, name, None)
            if w is not None:
                w.setStyleSheet(
                    f"color:{P.dim2}; font-size:{SIZE.MICRO}px;"
                    f"background:transparent;")

        self.name_edit.setStyleSheet(self._name_edit_qss())

        ed = getattr(self, "editor", None)
        if ed is not None:
            ed.restyle()

        self.preview.restyle()
        self._update_status()
