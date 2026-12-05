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
"""配色与样式。

两套主题：浅色（默认）和深色。用 set_theme() 切换，样式表会重新生成。

字体只写一种，不写回退链。写成 "Microsoft YaHei UI", "Segoe UI", sans-serif
这种形式时，Qt 的字体匹配会去枚举系统字体族（实测 357 个）做逐个比对，
首次渲染中文时内存从 61MB 涨到 121MB。只指定一种，命中就停。

配色口径
--------
之前的主色是 `#2563eb`——一个饱和度很高的蓝，配在中性灰上很「跳」，
整片界面看着像网页而不是工具。现在换成**降过饱和的鸭青蓝**
（`hsl(195 85% 29%)` 一类），中性面走 Zinc 灰阶。

三条约束，都是为了让界面往后退、内容往前走：

1. **主色只用于实色**：主按钮、选中指示条、聚焦环。不做浅色衬底。
   以前到处是 `accent_bg` 铺底，一屏看下来全是蓝，很吵。
2. **语义色只做小面积标记**：状态徽章、圆点、细条。不用大字、
   不铺大块底。大数字一律用主文本色。
3. **只有两种字重**：400 和 600。层级靠字号、颜色、字重三者之一，
   绝不三个一起叠。以前到处 700 加粗再加彩色，看着发糊。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    """浅色主题。中性面走 Zinc 灰阶，主色是降饱和的鸭青蓝。"""

    # 底与面
    bg: str = "#fafafa"          # 应用画布（Zinc 50）
    panel: str = "#ffffff"       # 一级表面：卡片、面板
    panel2: str = "#f4f4f5"      # 二级表面：输入框、hover（Zinc 100）
    panel3: str = "#e4e4e7"      # 凹陷区（Zinc 200）
    line: str = "#e4e4e7"        # 主边框（Zinc 200）
    line2: str = "#f0f0f1"       # 更淡的分隔线

    # 字
    txt: str = "#09090b"         # 主文本（Zinc 950）
    dim: str = "#52525b"         # 次级文本（Zinc 600）
    dim2: str = "#94949f"        # 弱化文本（比 Zinc 400 深一档，保证 >=3:1）

    # 强调：鸭青蓝。实色用，不做浅底
    accent: str = "#0b6989"
    accent2: str = "#0e7fa6"
    accent_solid: str = "#0b6989"   # 主按钮实底：白字 6.18，够
    accent_solid_hover: str = "#0e7fa6"   # 白字 4.9，仍达标
    accent_bg: str = "#f0f7fa"   # 极浅，只在必须铺底的地方用

    # 选中态：比 hover 深一级的中性灰，不用品牌色
    selected: str = "#ebebed"

    # 语义（低饱和 + 高对比文字，浅底 12%）
    ok: str = "#15803d"
    ok_bg: str = "#f0fdf4"
    warn: str = "#b45309"
    warn_bg: str = "#fffbeb"
    bad: str = "#b91c1c"
    bad_bg: str = "#fef2f2"
    re: str = "#7e22ce"
    re_bg: str = "#faf5ff"

    # 两个 OJ：也降饱和，别抢戏
    luogu: str = "#0e7490"
    cf: str = "#c2410c"

    # 热力图五档：跟随主色相（195°）在亮度上铺开
    heat0: str = "#dde2e3"
    heat1: str = "#a8cfdc"
    heat2: str = "#59b1cf"
    heat3: str = "#2280a0"
    heat4: str = "#085068"

    # 滚动条滑块
    scroll: str = "#d4d4d8"
    scroll_hover: str = "#a1a1aa"

    # 提示气泡
    tip_bg: str = "#27272a"
    tip_fg: str = "#fafafa"

    # 下拉/输入框的浅底
    field: str = "#ffffff"
    # 悬停的浅色强调
    hover_line: str = "#d4d4d8"

    # 蓝色大肥鱼主题专用的两个字段。别的主题也留着，
    # 免得页面读到 P.pink 时崩——只是值为空、界面上就画成中性灰。
    pink: str = "#c2410c"
    pink_bg: str = "#fff7ed"
    mascot: str = ""


@dataclass(frozen=True)
class DarkPalette:
    """深色主题。同一个字段名，换一套值。"""

    bg: str = "#09090b"          # Zinc 950
    panel: str = "#111113"
    panel2: str = "#18181b"      # Zinc 900
    panel3: str = "#27272a"      # Zinc 800
    line: str = "#27272a"
    line2: str = "#1c1c1f"

    txt: str = "#fafafa"
    dim: str = "#a1a1aa"
    dim2: str = "#71717a"

    accent: str = "#0f86ae"      # 文字/链接/聚焦环用这个
    accent2: str = "#249ac2"
    # 主按钮实底：比 accent 暗一档。白字在 accent 上只有 4.17，不够；
    # 这个值白字 4.76、在面板上也还看得见（3.96）。
    accent_solid: str = "#0d7ca0"
    # hover 底色：比 solid 亮一点点，白字仍 >= 4.5（4.57）
    accent_solid_hover: str = "#0d7fa5"
    accent_bg: str = "#0d2833"

    selected: str = "#232327"

    ok: str = "#4ade80"
    ok_bg: str = "#0f2a1a"
    warn: str = "#fbbf24"
    warn_bg: str = "#332508"
    bad: str = "#f87171"
    bad_bg: str = "#3a1a1a"
    re: str = "#c084fc"
    re_bg: str = "#2a1a3a"

    luogu: str = "#22d3ee"
    cf: str = "#fb923c"

    heat0: str = "#0e1011"
    heat1: str = "#193843"
    heat2: str = "#216a83"
    heat3: str = "#239ec7"
    heat4: str = "#51c5ec"

    scroll: str = "#3f3f46"
    scroll_hover: str = "#52525b"

    tip_bg: str = "#fafafa"
    tip_fg: str = "#09090b"

    field: str = "#18181b"
    hover_line: str = "#3f3f46"

    pink: str = "#fb923c"
    pink_bg: str = "#33200f"
    mascot: str = ""


@dataclass(frozen=True)
class WhalePalette:
    """蓝色大肥鱼主题。

    配色不是拍脑袋定的，是从「喔鲸鲸」表情包里量出来的：
    主色调 #3459b9（深蓝紫）、亮部 #5284e1/#8abbef（亮蓝）、
    点缀 #f3bdd1（粉）。原图那种「深蓝海水 + 粉泡泡」的感觉。

    为了能在界面上用，做了两件事：
      - 主色压到白字 6.41:1（原图那个 #5284e1 只有 3.6，白字看不清）
      - 底色不是纯白，取了一点极淡的蓝 #f7f9fd，像浸在水里
    """

    # 底与面
    bg: str = "#f7f9fd"
    panel: str = "#ffffff"
    panel2: str = "#eef2fb"
    panel3: str = "#e2e9f7"
    line: str = "#dbe3f5"
    line2: str = "#e9eefb"

    # 字
    txt: str = "#1a2340"
    dim: str = "#5a6685"
    dim2: str = "#8894b3"

    # 强调：深蓝
    accent: str = "#3459b9"
    accent2: str = "#3051a9"
    accent_solid: str = "#3459b9"
    accent_solid_hover: str = "#3051a9"
    accent_bg: str = "#eaf0ff"

    selected: str = "#e2e9f7"

    # 语义
    ok: str = "#15803d"
    ok_bg: str = "#f0fdf4"
    warn: str = "#b45309"
    warn_bg: str = "#fffbeb"
    bad: str = "#b91c1c"
    bad_bg: str = "#fef2f2"
    re: str = "#7e22ce"
    re_bg: str = "#faf5ff"

    # 两个 OJ
    luogu: str = "#2b6cb0"
    cf: str = "#c2410c"

    # 热力图：从素材的蓝里取五档
    heat0: str = "#e8eefa"
    heat1: str = "#b8cdf0"
    heat2: str = "#7ba0e0"
    heat3: str = "#4a72c8"
    heat4: str = "#2c4a94"

    scroll: str = "#c8d4ee"
    scroll_hover: str = "#a3b4db"

    tip_bg: str = "#1a2340"
    tip_fg: str = "#f7f9fd"

    field: str = "#ffffff"
    hover_line: str = "#b8c9ec"

    # 主题特有的点缀：粉色。只用在少数几处（选中态高光、强调角标），
    # 铺多了就不是「蓝色大肥鱼」了，是「粉蓝撞色」。
    pink: str = "#e8799f"
    pink_bg: str = "#fdf2f6"
    # 立绘：侧边栏底部那一小块。没图片时就不显示。
    mascot: str = ""


@dataclass(frozen=True)
class WhaleDarkPalette:
    """蓝色大肥鱼·深色。

    原图那种「深夜海水」的感觉：近黑的蓝底 + 亮蓝的描边和文字。
    """

    bg: str = "#0e1220"
    panel: str = "#161c2e"
    panel2: str = "#1d2438"
    panel3: str = "#273047"
    line: str = "#2a3350"
    line2: str = "#1f2740"

    txt: str = "#eef2fb"
    dim: str = "#a3b0cc"
    dim2: str = "#7684a6"

    accent: str = "#6d96e8"
    accent2: str = "#8ab2f0"
    accent_solid: str = "#3a5fb8"
    accent_solid_hover: str = "#446bc6"
    accent_bg: str = "#1a2340"

    selected: str = "#273047"

    ok: str = "#4ade80"
    ok_bg: str = "#0f2a1a"
    warn: str = "#fbbf24"
    warn_bg: str = "#332508"
    bad: str = "#f87171"
    bad_bg: str = "#3a1a1a"
    re: str = "#c084fc"
    re_bg: str = "#2a1a3a"

    luogu: str = "#63b3ed"
    cf: str = "#fb923c"

    # heat0 是「没练」的格子，必须跟面板底色分得开。
    # 原来写成和 panel 一模一样的 #161c2e，对比度 1.00，
    # 整张热力图看上去就是一片空白。
    heat0: str = "#1f2740"
    heat1: str = "#2b3f6b"
    heat2: str = "#3d5da6"
    heat3: str = "#5f8de0"
    heat4: str = "#9cc0f5"

    scroll: str = "#33405e"
    scroll_hover: str = "#4a5980"

    tip_bg: str = "#eef2fb"
    tip_fg: str = "#0e1220"

    field: str = "#1d2438"
    hover_line: str = "#3d4a6e"

    pink: str = "#f0a8c4"
    pink_bg: str = "#2a1a24"
    mascot: str = ""


LIGHT = Palette()
DARK = DarkPalette()
WHALE = WhalePalette()
WHALE_DARK = WhaleDarkPalette()

THEMES = {
    "light": ("浅色", LIGHT),
    "dark": ("深色", DARK),
    "whale": ("蓝色大肥鱼", WHALE),
    "whale_dark": ("蓝色大肥鱼·深", WHALE_DARK),
}

_current_name = "light"


class _PaletteProxy:
    """当前配色的代理。

    各页面写的是 `from app.ui.theme import P`，这会在导入时把 P 绑死成
    当时那个配色对象。之后切主题只改模块里的变量，页面拿到的还是旧的。

    用一个代理对象顶替：页面上的 `P.txt` 每次读都会转去当前配色，
    这样 import 时绑的是代理，读属性时才解析，切主题立刻生效。
    """

    __slots__ = ()

    def _target(self):
        # 从 THEMES 里查，而不是写死 if/else。
        # 加新主题时只要在 THEMES 里注册，这里不用改。
        pair = THEMES.get(_current_name)
        if pair is None:
            return LIGHT
        return pair[1]

    def __getattr__(self, name: str):
        target = self._target()
        try:
            return getattr(target, name)
        except AttributeError:
            # 老主题没有新加的字段（比如 pink / mascot），
            # 回退到浅色主题的同名字段，别让页面因为少个属性就崩。
            return getattr(LIGHT, name)

    def __repr__(self) -> str:
        return f"<PaletteProxy {_current_name}>"


P = _PaletteProxy()

FONT_UI = "Microsoft YaHei UI"
FONT_MONO = "Consolas"


# ---------------------------------------------------------------------------
# 设计 token
# ---------------------------------------------------------------------------
# 以前字号、间距、圆角散在各页面里，同一个层级在 A 页是 12px、B 页是 12.5px，
# 看下来就是「有点乱但说不上哪乱」。收到一处，改一次全局跟着变。

class SIZE:
    """字号。层级靠字号/颜色/字重三者之一，不叠。"""

    MICRO = 11      # 角标、图表轴、徽章
    CAPTION = 12    # 元数据、副标题、表头
    BODY = 13       # 正文、列表行、按钮、输入框
    STRONG = 14     # 小节标题、卡片标题
    TITLE = 18      # 页面标题
    DISPLAY = 26    # 总览大数字


class SPACE:
    """间距。只用这几档，别再写 7、9、11、13 这种。"""

    XS = 4
    SM = 6
    MD = 8
    LG = 12
    XL = 16
    XXL = 20
    HUGE = 24
    GAP = 32          # 区块之间


class RADIUS:
    XS = 4     # 徽章、角标
    SM = 6     # 按钮、输入框、列表行
    MD = 8     # 分段控件、菜单
    LG = 12    # 卡片、对话框

    @staticmethod
    def inner(outer: int, padding: int) -> int:
        """同心圆角：内层 = 外层 - 内边距。"""
        return max(0, outer - padding)


class CONTROL:
    """控件高度。同一类控件全应用一致。"""

    SM = 24     # 紧凑图标按钮
    MD = 28     # 工具栏按钮、输入框
    LG = 32     # 对话框底部按钮

    ROW = 36    # 列表行



def apply_palette(app) -> None:
    """给 QApplication 装一套 palette。

    只管「App 级别」的默认值（滚动条、对话框这些）。下拉框那种会
    自己解析 palette 的控件**不靠它**——实测硬设会打回黑色，
    它们统一由样式表处理（QComboBox QAbstractItemView 那段）。
    """
    app.setPalette(palette())


def palette():
    """按当前主题造一个 QPalette。"""
    from PySide6.QtGui import QColor, QPalette

    p = P
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(p.panel))
    pal.setColor(QPalette.WindowText, QColor(p.txt))
    pal.setColor(QPalette.Base, QColor(p.field))
    pal.setColor(QPalette.AlternateBase, QColor(p.panel2))
    pal.setColor(QPalette.Button, QColor(p.field))
    pal.setColor(QPalette.ButtonText, QColor(p.txt))
    pal.setColor(QPalette.Text, QColor(p.txt))
    pal.setColor(QPalette.BrightText, QColor(p.bad))
    pal.setColor(QPalette.ToolTipBase, QColor(p.tip_bg))
    pal.setColor(QPalette.ToolTipText, QColor(p.tip_fg))
    pal.setColor(QPalette.PlaceholderText, QColor(p.dim2))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(p.dim2))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(p.dim2))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor(p.dim2))
    pal.setColor(QPalette.Disabled, QPalette.Base, QColor(p.panel2))
    pal.setColor(QPalette.Highlight, QColor(p.accent))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    return pal



def build_stylesheet(p) -> str:
    """按配色生成整张样式表。p 可以是 Palette 或代理。"""
    return f"""
QWidget {{
    background: {p.bg};
    color: {p.txt};
    font-family: {FONT_UI};
    font-size: 13px;
}}

/* 文字类控件一律透明，否则白卡片里会透出页面底色，看着像块补丁 */
QLabel {{
    background: transparent;
}}
QCheckBox {{
    background: transparent;
}}

/* 滚动区：视口和内部容器都保持页面底色，别叠出一层灰 */
QScrollArea {{
    background: {p.bg};
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: {p.bg};
}}
QAbstractScrollArea::viewport {{
    background: {p.bg};
}}
/* 内容区一律不要横向滚动条——宽度不够时该换行，不是让人左右拖 */
QScrollArea QScrollBar:horizontal {{
    height: 0px;
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {p.scroll};
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: {p.scroll_hover}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
}}
QScrollBar::handle:horizontal {{
    background: {p.scroll};
    border-radius: 4px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QPushButton {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: {RADIUS.SM}px;
    padding: 0 12px;
    min-height: {CONTROL.MD}px;
    color: {p.txt};
    font-size: {SIZE.BODY}px;
}}
QPushButton:hover {{
    background: {p.panel2};
    border-color: {p.hover_line};
    color: {p.txt};
}}
QPushButton:pressed {{ background: {p.panel3}; }}
QPushButton:disabled {{
    color: {p.dim2};
    border-color: {p.line2};
    background: {p.panel};
}}
/* 主按钮：实色主色。这是品牌色唯一「大面积」出现的地方 */
QPushButton#primary {{
    background: {p.accent_solid};
    border-color: {p.accent_solid};
    color: #ffffff;
}}
QPushButton#primary:hover {{
    background: {p.accent_solid_hover};
    border-color: {p.accent_solid_hover};
    color: #ffffff;
}}
QPushButton#primary:disabled {{
    background: {p.panel3};
    border: 1px solid {p.panel3};
    color: {p.dim2};
}}

QLineEdit, QTextEdit, QPlainTextEdit {{
    background: {p.field};
    border: 1px solid {p.line};
    border-radius: {RADIUS.SM}px;
    padding: 0 10px;
    min-height: {CONTROL.MD}px;
    color: {p.txt};
    selection-background-color: {p.accent};
    selection-color: #ffffff;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border-color: {p.accent};
}}
QTextEdit, QPlainTextEdit {{ padding: 8px 10px; }}

QComboBox {{
    background: {p.field};
    border: 1px solid {p.line};
    border-radius: {RADIUS.SM}px;
    padding: 0 10px;
    min-height: {CONTROL.MD}px;
    color: {p.txt};
}}
QComboBox:on {{ background: {p.field}; }}
QComboBox:hover {{ border-color: {p.hover_line}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    /* 弹出列表是独立的顶层窗口，不吃父控件的样式。
       不写全的话，它在某些主题下会是一整块黑——实测踩过。
       必须连 ::item 一起写，光写容器不够。 */
    background: {p.panel};
    color: {p.txt};
    border: 1px solid {p.line};
    border-radius: {RADIUS.MD}px;
    selection-background-color: {p.accent};
    selection-color: #ffffff;
    outline: none;
}}
QComboBox QAbstractItemView::item {{
    background: {p.panel};
    color: {p.txt};
    min-height: {CONTROL.SM}px;
    padding: 2px 8px;
}}
QComboBox QAbstractItemView::item:selected {{
    background: {p.accent};
    color: #ffffff;
}}

QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{
    width: 15px; height: 15px;
    border: 1px solid {p.line};
    border-radius: 4px;
    background: {p.field};
}}
QCheckBox::indicator:checked {{
    background: {p.accent};
    border-color: {p.accent};
}}

QProgressBar {{
    background: {p.panel3};
    border: none;
    border-radius: 3px;
    height: 6px;
    text-align: center;
}}
QProgressBar::chunk {{
    background: {p.ok};
    border-radius: 3px;
}}

QToolTip {{
    background: {p.tip_bg};
    color: {p.tip_fg};
    border: none;
    padding: 5px 8px;
    border-radius: 5px;
}}

QMenu {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: {RADIUS.MD}px;
    padding: {SPACE.XS}px;
}}
QMenu::item {{
    padding: 6px 22px 6px 12px;
    border-radius: {RADIUS.XS}px;
    color: {p.txt};
}}
QMenu::item:selected {{ background: {p.panel2}; color: {p.txt}; }}
QMenu::separator {{
    height: 1px; background: {p.line}; margin: 4px 6px;
}}

QSplitter::handle {{ background: transparent; }}

QDialog {{ background: {p.panel}; }}

QListWidget {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget::item {{
    padding: 7px 9px;
    border-radius: {RADIUS.SM}px;
    margin-bottom: 1px;
}}
QListWidget::item:hover {{ background: {p.panel2}; }}
QListWidget::item:selected {{
    background: {p.selected};
    color: {p.txt};
}}

QListView {{
    background: transparent;
    border: none;
    outline: none;
}}

QMessageBox {{ background: {p.panel}; }}

/* ---------------------------------------------------------------------
 * 局部样式类
 *
 * 实测：200 个控件逐个调 setStyleSheet 要 873ms、多吃 26MB；
 * 同样的外观改用全局样式表 + 按类名匹配，只要 315ms、1MB。
 * setStyleSheet 会让 Qt 把整张样式表重新解析一遍，控件一多就很贵。
 * ------------------------------------------------------------------- */

QLabel[cls="title"] {{
    color: {p.txt}; font-size: {SIZE.TITLE}px; font-weight: 600;
}}
QLabel[cls="muted"] {{
    color: {p.dim2}; font-size: {SIZE.MICRO}px;
}}
QLabel[cls="dimtext"] {{
    color: {p.dim}; font-size: {SIZE.CAPTION}px;
}}
QLabel[cls="strong"] {{
    color: {p.txt}; font-size: {SIZE.BODY}px; font-weight: 600;
}}
QLabel[cls="pname"] {{
    color: {p.txt}; font-size: {SIZE.BODY}px;
}}
QLabel[cls="mono"] {{
    color: {p.dim}; font-family: "{FONT_MONO}"; font-size: {SIZE.CAPTION}px;
}}

/* OJ 标记：小色块 + 白字。面积最小，别抢题名的位置 */
QLabel[chip="oj"] {{
    color: #ffffff; font-size: 9px; font-weight: 600;
    padding: 1px 5px; border-radius: {RADIUS.XS}px;
}}
QLabel[chip="oj"][oj="luogu"] {{ background: {p.luogu}; }}
QLabel[chip="oj"][oj="cf"] {{ background: {p.cf}; }}

/* 状态胶囊：低饱和浅底 + 高对比文字，只做标记不做大面积 */
QLabel[chip="plain"] {{
    background: {p.panel2}; color: {p.dim}; font-size: 10px;
    padding: 1px 6px; border-radius: {RADIUS.XS}px;
}}
QLabel[chip="rated"] {{
    background: {p.warn_bg}; color: {p.warn}; font-size: 10px;
    padding: 1px 6px; border-radius: {RADIUS.XS}px;
}}
QLabel[chip="live"] {{
    background: {p.ok_bg}; color: {p.ok}; font-size: 10px;
    padding: 1px 6px; border-radius: {RADIUS.XS}px;
}}

QFrame#contestRow {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: {RADIUS.MD}px;
}}
QFrame#contestRow:hover {{
    background: {p.panel2};
    border-color: {p.hover_line};
}}
/* 「快开始了 / 正在进行」只用左侧细条标记，不改整块底色 */
QFrame#contestRow[soon="true"] {{
    border-left: 2px solid {p.warn};
}}
QFrame#contestRow[live="true"] {{
    border-left: 2px solid {p.ok};
}}

QFrame#problemRow {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {p.line2};
}}
QFrame#problemRow:hover {{ background: {p.panel2}; }}

QWidget[pane="plain"] {{
    background: transparent;
}}

/* 卡片与面板：走全局表，换主题自动跟着变 */
QFrame#panel {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: {RADIUS.LG}px;
}}
QFrame#card {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: {RADIUS.LG}px;
}}

/* 大数字：等宽对齐，纯主文本色。语义色只给旁边的小圆点 */
QLabel[cls="cardvalue"] {{
    color: {p.txt}; font-size: {SIZE.DISPLAY}px; font-weight: 600;
    font-family: "{FONT_MONO}";
}}
QLabel[cls="cardhead"] {{
    color: {p.txt}; font-size: {SIZE.STRONG}px; font-weight: 600;
}}
QLabel[cls="carddesc"] {{
    color: {p.dim}; font-size: {SIZE.CAPTION}px;
}}

/* 设置页的区块卡片 */
QFrame#settingCard {{
    background: {p.panel};
    border: 1px solid {p.line};
    border-radius: {RADIUS.LG}px;
}}
"""


def set_theme(name: str) -> None:
    """切换当前配色。

    P 是个代理对象，各页面 import 时绑的是它，所以这里只需要改
    _current_name，页面上所有 `P.xxx` 的读取立刻指向新配色。
    """
    global _current_name
    _current_name = name if name in THEMES else "light"


def is_dark(name: str = "") -> bool:
    """这个主题是深色底吗。

    有些地方要按深浅分成两套处理（图表线条、半透明叠加），
    以前是写 `== "dark"`，加了新主题就会漏。
    """
    n = name or _current_name
    return n in ("dark", "whale_dark")


def current_theme() -> str:
    return _current_name


def current_stylesheet() -> str:
    """当前配色 + 当前缩放下的样式表。"""
    from app.ui import scaling

    return scaling.scaled_stylesheet(build_stylesheet, P)


STYLESHEET = build_stylesheet(P)
