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
"""工具栏图标：用 QPainter 现画，不用字符也不用 emoji。

为什么不用 `↶` `☑` `🔗` 这些字符：
  - 字体里不一定有那个字形（实测 🔗 就没有，直接是豆腐块）；
  - 字符的视觉重量差太多——`↶` 比 `B` 细一大截，排一行像从各处捡来的。

自己画的好处是线宽、留白、圆角、对齐全都统一，换主题只换一个颜色参数。

约定：所有图形都在 18×18 的设计格子里画，最后按目标尺寸等比缩放。
线条一律 1.5 宽、圆头圆角——这是描边图标看起来"不脏"的关键，
方头细线在深色底上会显得毛糙。
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap,
)

# 设计格子边长。所有 _draw_* 都按这个坐标系画。
DESIGN = 18.0

# 超采样倍数。2 倍在 125% 缩放下已经够，3 倍更稳（图标小，成本可忽略）。
SUPERSAMPLE = 3

# 线宽（设计格子里）
STROKE = 1.5


def _pen(color: QColor, width: float = STROKE,
         cap=Qt.RoundCap, join=Qt.RoundJoin) -> QPen:
    p = QPen(color, width, Qt.SolidLine, cap, join)
    p.setCosmetic(False)
    return p


def make_icon(kind: str, size: int = 18, color: str = "#ffffff") -> QIcon:
    """按名字造一个图标。认不出来的名字返回空图标（按钮就只显示文字）。"""
    fn = _DRAW.get(kind)
    if fn is None:
        return QIcon()

    pm = QPixmap(int(size * SUPERSAMPLE), int(size * SUPERSAMPLE))
    pm.fill(Qt.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.TextAntialiasing, True)
    # 把设计格子映射到整张位图
    k = (size * SUPERSAMPLE) / DESIGN
    p.scale(k, k)
    try:
        fn(p, QColor(color))
    finally:
        p.end()

    pm.setDevicePixelRatio(float(SUPERSAMPLE))
    return QIcon(pm)


# ---------------------------------------------------------------------------
# 文字类图标：B / I / S / U / H1 H2 H3
# ---------------------------------------------------------------------------

def _text(p: QPainter, s: str, size: float, bold: bool, italic: bool,
          color: QColor, dy: float = 0.0) -> None:
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(int(round(size)))
    f.setBold(bold)
    f.setItalic(italic)
    p.setFont(f)
    p.setPen(color)
    r = QRectF(0, dy, DESIGN, DESIGN)
    p.drawText(r, Qt.AlignCenter, s)


def _draw_bold(p: QPainter, c: QColor) -> None:
    _text(p, "B", 13, True, False, c, -0.5)


def _draw_italic(p: QPainter, c: QColor) -> None:
    """斜体：一条斜杠 + 上下各一短横。

    只画斜杠的话，放大看跟「除号」「分隔线」都分不清，
    加两条横就一眼是 italic 标记。
    """
    p.setPen(_pen(c, 1.7, cap=Qt.RoundCap))
    p.drawLine(QPointF(10.8, 4.0), QPointF(7.2, 14.0))
    p.setPen(_pen(c, 1.5, cap=Qt.RoundCap))
    p.drawLine(QPointF(5.4, 4.6), QPointF(10.2, 4.6))
    p.drawLine(QPointF(7.8, 13.4), QPointF(12.6, 13.4))


def _draw_strike(p: QPainter, c: QColor) -> None:
    _text(p, "S", 13, False, False, c, -0.5)
    # 一道斜穿的横线，比在字上加删除线更清楚（字符级删除线太细）
    p.setPen(_pen(c, 1.4))
    p.drawLine(QPointF(3.6, 9.0), QPointF(14.4, 9.0))


def _draw_underline(p: QPainter, c: QColor) -> None:
    _text(p, "U", 13, False, False, c, -2.2)
    p.setPen(_pen(c, 1.5))
    p.drawLine(QPointF(5.2, 13.6), QPointF(12.8, 13.6))


def _draw_h(p: QPainter, c: QColor, n: int) -> None:
    """H1 / H2 / H3：一个 H 加右下角的小数字。

    数字要压在 H 的右下、并且明显小一号——两个一样高的话，
    18px 下就糊成一坨（第一版就是这么翻车的）。
    """
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(13)
    f.setBold(True)
    p.setFont(f)
    p.setPen(c)
    # H 稍微左移，给数字腾位置
    p.drawText(QRectF(0.6, 0, 11, DESIGN), Qt.AlignCenter, "H")

    f2 = QFont("Consolas")
    f2.setPixelSize(7)
    f2.setBold(True)
    p.setFont(f2)
    p.drawText(QRectF(9.6, 4.2, 7, 11), Qt.AlignCenter, str(n))


def _draw_h1(p, c): _draw_h(p, c, 1)
def _draw_h2(p, c): _draw_h(p, c, 2)
def _draw_h3(p, c): _draw_h(p, c, 3)
def _draw_h4(p, c): _draw_h(p, c, 4)
def _draw_h5(p, c): _draw_h(p, c, 5)
def _draw_h6(p, c): _draw_h(p, c, 6)


def _draw_indent(p: QPainter, c: QColor) -> None:
    """增加缩进：向右的箭头 + 左边两道竖线，代表「往里挪一层」。"""
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 1.5, cap=Qt.RoundCap))
    p.drawLine(QPointF(3.4, 4.4), QPointF(3.4, 13.6))
    p.drawLine(QPointF(6.0, 4.4), QPointF(6.0, 13.6))
    p.drawLine(QPointF(8.6, 9.0), QPointF(14.2, 9.0))
    p.drawPolyline([QPointF(11.8, 6.4), QPointF(14.4, 9.0), QPointF(11.8, 11.6)])


def _draw_outdent(p: QPainter, c: QColor) -> None:
    """减少缩进：跟上面反过来，箭头朝左。"""
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 1.5, cap=Qt.RoundCap))
    p.drawLine(QPointF(3.4, 4.4), QPointF(3.4, 13.6))
    p.drawLine(QPointF(6.0, 4.4), QPointF(6.0, 13.6))
    p.drawLine(QPointF(8.6, 9.0), QPointF(14.2, 9.0))
    p.drawPolyline([QPointF(11.0, 6.4), QPointF(8.4, 9.0), QPointF(11.0, 11.6)])


def _draw_image(p: QPainter, c: QColor) -> None:
    """图片：一个相框，里面一座小山 + 太阳。

    跟「链接」要区分开：链接是两个环，图片是框里有山。
    """
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 1.4))
    p.drawRoundedRect(QRectF(2.8, 4.2, 12.4, 9.6), 1.6, 1.6)
    # 山
    p.setPen(_pen(c, 1.3, cap=Qt.RoundCap))
    p.drawPolyline([QPointF(4.6, 12.2), QPointF(7.6, 8.6), QPointF(10.4, 12.2)])
    p.drawPolyline([QPointF(9.2, 10.4), QPointF(11.6, 7.6), QPointF(13.6, 10.2)])
    # 太阳
    p.setBrush(c)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(12.0, 6.6), 1.0, 1.0)


def _draw_math(p: QPainter, c: QColor) -> None:
    """行内公式：一个 sigma 的样子，代表「这是个数学式子」。

    不用 `$` 字符——18px 下那个 S 形的曲线会糊成一团。
    """
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 1.6, cap=Qt.RoundCap))
    p.drawPolyline([
        QPointF(12.6, 4.4), QPointF(5.4, 4.4), QPointF(9.6, 9.0),
        QPointF(5.4, 13.6), QPointF(12.6, 13.6),
    ])


def _draw_check(p: QPainter, c: QColor) -> None:
    """对勾：一条折线。给「标记这页写完」这类动作留的位。"""
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 2.0, cap=Qt.RoundCap))
    p.drawPolyline([QPointF(4.0, 9.4), QPointF(7.6, 13.0), QPointF(14.0, 5.0)])


def _draw_eraser(p: QPainter, c: QColor) -> None:
    """橡皮：一个斜放的方块 + 一道底线。清格式用。"""
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 1.4))
    p.save()
    p.translate(9.0, 9.0)
    p.rotate(-35)
    p.drawRoundedRect(QRectF(-4.6, -3.0, 9.2, 6.0), 1.2, 1.2)
    p.restore()
    p.setPen(_pen(c, 1.5, cap=Qt.RoundCap))
    p.drawLine(QPointF(4.2, 14.2), QPointF(13.8, 14.2))


# ---------------------------------------------------------------------------
# 图形类图标
# ---------------------------------------------------------------------------

def _draw_code(p: QPainter, c: QColor) -> None:
    """行内代码：一对尖括号，中间一个点。"""
    p.setPen(_pen(c, STROKE))
    p.setBrush(Qt.NoBrush)
    # 左尖括号
    p.drawPolyline([QPointF(6.4, 5.2), QPointF(2.8, 9.0), QPointF(6.4, 12.8)])
    # 右尖括号
    p.drawPolyline([QPointF(11.6, 5.2), QPointF(15.2, 9.0), QPointF(11.6, 12.8)])


def _draw_highlight(p: QPainter, c: QColor) -> None:
    """高亮：一支斜的荧光笔，下面压着一道粗横线。"""
    # 粗横线（被标记的那一段）
    p.setPen(_pen(c, 2.8, cap=Qt.RoundCap))
    p.drawLine(QPointF(4.6, 13.6), QPointF(13.4, 13.6))
    # 笔身：一段斜的胶囊
    p.setPen(_pen(c, 1.5))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath()
    path.moveTo(6.0, 10.4)
    path.lineTo(11.0, 5.4)
    path.lineTo(13.2, 7.6)
    path.lineTo(8.2, 12.6)
    path.closeSubpath()
    p.drawPath(path)


def _draw_undo(p: QPainter, c: QColor) -> None:
    """撤销：一个向左的弧形箭头。

    画成"半圆弧 + 三角箭头"，箭头用实心三角——纯线段箭头在 18px 下
    方向看不出来（第一版画出来像个小圆圈）。
    """
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 1.6))
    # 从左中起，往右下再绕上来
    path = QPainterPath()
    path.moveTo(3.4, 7.0)
    path.lineTo(9.6, 7.0)
    path.cubicTo(13.4, 7.0, 14.6, 13.2, 9.0, 13.6)
    p.drawPath(path)

    # 实心三角，指向左
    tri = QPainterPath()
    tri.moveTo(4.6, 7.0)
    tri.lineTo(7.6, 4.2)
    tri.lineTo(7.6, 9.8)
    tri.closeSubpath()
    p.setBrush(c)
    p.setPen(Qt.NoPen)
    p.drawPath(tri)


def _draw_redo(p: QPainter, c: QColor) -> None:
    """重做：撤销的镜像。"""
    p.save()
    p.translate(DESIGN, 0)
    p.scale(-1, 1)
    _draw_undo(p, c)
    p.restore()


def _draw_ul(p: QPainter, c: QColor) -> None:
    """无序列表：三个实心圆点 + 三条线。

    点比线大一圈，这是「无序」最直观的表示；有序那版用数字，
    两者在小尺寸下必须一眼分开。
    """
    p.setBrush(c)
    p.setPen(Qt.NoPen)
    for y in (4.6, 9.0, 13.4):
        p.drawEllipse(QPointF(3.4, y), 1.5, 1.5)
    p.setPen(_pen(c, 1.5, cap=Qt.RoundCap))
    widths = (10.6, 8.8, 9.8)
    for y, w in zip((4.6, 9.0, 13.4), widths):
        p.drawLine(QPointF(7.2, y), QPointF(7.2 + w, y))


def _draw_ol(p: QPainter, c: QColor) -> None:
    """有序列表：三行，左边是 1/2/3。

    只画一个 "1" 放在最上面那行，下面两行用 2、3——三个数字挤在
    18px 里必然糊。所以这里只保留三个数字的轮廓，把字号提到 6.5
    并把左槽放宽到 0~7，让每个数字单独占一个视觉格。
    """
    f = QFont("Consolas")
    f.setPixelSize(7)
    f.setBold(True)
    p.setFont(f)
    p.setPen(c)
    for y, n in ((4.4, "1"), (8.9, "2"), (13.4, "3")):
        p.drawText(QRectF(0.0, y - 4.0, 7.2, 8.0), Qt.AlignCenter, n)

    p.setPen(_pen(c, 1.5, cap=Qt.RoundCap))
    widths = (8.6, 7.0, 8.0)
    for y, w in zip((4.4, 8.9, 13.4), widths):
        p.drawLine(QPointF(8.4, y), QPointF(8.4 + w, y))


def _draw_task(p: QPainter, c: QColor) -> None:
    """待办：一个圆角方框，里面一个勾。"""
    p.setPen(_pen(c, 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(3.0, 3.0, 12.0, 12.0), 3.0, 3.0)
    p.setPen(_pen(c, 1.8, join=Qt.RoundJoin))
    p.drawPolyline([
        QPointF(6.0, 9.2), QPointF(8.2, 11.4), QPointF(12.2, 6.6),
    ])


def _draw_quote(p: QPainter, c: QColor) -> None:
    """引用：左边一条竖线，右边两行字（第二行短）。"""
    p.setPen(_pen(c, 2.0, cap=Qt.FlatCap))
    p.drawLine(QPointF(5.0, 4.0), QPointF(5.0, 14.0))
    p.setPen(_pen(c, 1.4, cap=Qt.RoundCap))
    p.drawLine(QPointF(8.2, 6.0), QPointF(14.4, 6.0))
    p.drawLine(QPointF(8.2, 9.4), QPointF(12.4, 9.4))
    p.drawLine(QPointF(8.2, 12.8), QPointF(13.6, 12.8))


def _draw_codeblock(p: QPainter, c: QColor) -> None:
    """代码块：一个圆角框，里面两行短横（像终端）。"""
    p.setPen(_pen(c, 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(2.2, 3.6, 13.6, 10.8), 2.4, 2.4)
    p.setPen(_pen(c, 1.3, cap=Qt.RoundCap))
    p.drawLine(QPointF(5.4, 7.2), QPointF(10.6, 7.2))
    p.drawLine(QPointF(5.4, 10.2), QPointF(8.8, 10.2))


def _draw_table(p: QPainter, c: QColor) -> None:
    """表格：3×3 的格子，顶行加粗表示表头。"""
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 1.3))
    p.drawRoundedRect(QRectF(2.6, 3.6, 12.8, 10.8), 1.8, 1.8)
    # 横线
    p.setPen(_pen(c, 1.3, cap=Qt.FlatCap))
    p.drawLine(QPointF(2.6, 7.2), QPointF(15.4, 7.2))
    p.drawLine(QPointF(2.6, 10.8), QPointF(15.4, 10.8))
    # 竖线
    p.drawLine(QPointF(8.0, 3.6), QPointF(8.0, 14.4))


def _draw_hr(p: QPainter, c: QColor) -> None:
    """分隔线：一条居中的细横线，两头各一个小点。"""
    p.setPen(_pen(c, 1.6, cap=Qt.RoundCap))
    p.drawLine(QPointF(4.4, 9.0), QPointF(13.6, 9.0))
    p.setBrush(c)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(3.0, 9.0), 0.9, 0.9)
    p.drawEllipse(QPointF(15.0, 9.0), 0.9, 0.9)


def _draw_page(p: QPainter, c: QColor) -> None:
    """分页：两张纸叠着，前一页后面探出下一页的角。

    跟 `hr` 区分开：hr 是「一条线」，page 是「两页纸」——工具栏上
    两个按钮挨着，只靠一条线分不清哪个是分页。
    """
    p.setBrush(Qt.NoBrush)
    # 后一张纸：只画右上角露出来的那一截
    p.setPen(_pen(c, 1.3))
    p.drawRoundedRect(QRectF(6.0, 3.6, 8.2, 10.4), 1.5, 1.5)
    # 前一张纸：也走描边。整块填色在小尺寸下会糊成一个黑方片，
    # 跟旁边的图片按钮分不出来——两页纸得是两张，不是一坨。
    p.drawRoundedRect(QRectF(2.6, 5.6, 8.2, 10.4), 1.5, 1.5)
    # 前一张纸上只留一道横线：18px 下再画第二道就糊成黑块了
    p.setPen(_pen(c, 1.0, cap=Qt.FlatCap))
    p.drawLine(QPointF(4.3, 9.0), QPointF(9.1, 9.0))
    p.setBrush(Qt.NoBrush)


def _draw_link(p: QPainter, c: QColor) -> None:
    """链接：两个交叠的环，斜着放。

    关键是**两个环的中心距要小于直径**，它们才会叠在一起。第一版把
    两个环并排放（中心距 = 直径），看着像两个独立的圈；第二版又拉太开，
    成了断开的两个钩子。这里取中心距 ≈ 0.62 直径，中间那段自然是交叠的。
    """
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 1.6))
    p.save()
    p.translate(9.0, 9.0)
    p.rotate(-45)

    d = 6.4          # 环的直径
    gap = d * 0.74   # 中心距：0.74 直径，两环交叠一小段，看着像扣着

    # 左环
    p.drawEllipse(QRectF(-gap / 2 - d / 2, -d / 2, d, d))
    # 右环
    p.drawEllipse(QRectF(gap / 2 - d / 2, -d / 2, d, d))

    p.restore()


def _draw_book(p: QPainter, c: QColor) -> None:
    """书：一个封套 + 中间一道书脊，右边略厚。

    只用两笔——外框和书脊。画太多细节（页边、书签）在 16px 下就糊了。
    """
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(c, 1.5))
    p.drawRoundedRect(QRectF(3.0, 3.2, 12.0, 11.6), 1.8, 1.8)
    # 书脊：偏左一道竖线
    p.setPen(_pen(c, 1.4, cap=Qt.FlatCap))
    p.drawLine(QPointF(6.6, 4.6), QPointF(6.6, 13.4))


def _draw_close(p: QPainter, c: QColor) -> None:
    """叉：两条对角线。"""
    p.setPen(_pen(c, 1.6, cap=Qt.RoundCap))
    p.drawLine(QPointF(5.0, 5.0), QPointF(13.0, 13.0))
    p.drawLine(QPointF(13.0, 5.0), QPointF(5.0, 13.0))


def _draw_color(p: QPainter, c: QColor) -> None:
    """文字颜色：一个 A，下面压一条色带。"""
    _text(p, "A", 12, True, False, c, -2.0)
    p.setPen(_pen(c, 2.4, cap=Qt.RoundCap))
    p.drawLine(QPointF(4.4, 14.6), QPointF(13.6, 14.6))


def _draw_sup(p: QPainter, c: QColor) -> None:
    """上标：x 加一个抬高的 2。"""
    _text(p, "x", 11, False, False, c, 2.2)
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(8)
    f.setBold(True)
    p.setFont(f)
    p.setPen(c)
    p.drawText(QRectF(8.6, 0.4, 8, 8), Qt.AlignCenter, "2")


def _draw_sub(p: QPainter, c: QColor) -> None:
    """下标：x 加一个压低的 2。"""
    _text(p, "x", 11, False, False, c, -2.2)
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(8)
    f.setBold(True)
    p.setFont(f)
    p.setPen(c)
    p.drawText(QRectF(8.6, 9.0, 8, 8), Qt.AlignCenter, "2")


def _draw_center(p: QPainter, c: QColor) -> None:
    """居中：三条长短不一但中心对齐的横线。"""
    p.setPen(_pen(c, 1.6, cap=Qt.RoundCap))
    p.drawLine(QPointF(3.0, 5.2), QPointF(15.0, 5.2))
    p.drawLine(QPointF(5.2, 9.0), QPointF(12.8, 9.0))
    p.drawLine(QPointF(3.8, 12.8), QPointF(14.2, 12.8))


def _draw_toc(p: QPainter, c: QColor) -> None:
    """目录：左边一根竖线分三支，每支后面跟一条标题线。"""
    p.setPen(_pen(c, 1.4, cap=Qt.RoundCap))
    p.drawLine(QPointF(4.2, 3.6), QPointF(4.2, 14.4))
    for y, x2 in ((5.4, 14.2), (9.0, 12.2), (12.6, 13.4)):
        p.drawLine(QPointF(4.2, y), QPointF(6.6, y))
        p.drawLine(QPointF(8.2, y), QPointF(x2, y))
    p.setBrush(c)
    p.setPen(Qt.NoPen)
    for y in (5.4, 9.0, 12.6):
        p.drawEllipse(QPointF(7.4, y), 0.7, 0.7)


_DRAW: dict[str, Callable[[QPainter, QColor], None]] = {
    "undo": _draw_undo,
    "redo": _draw_redo,
    "bold": _draw_bold,
    "italic": _draw_italic,
    "strike": _draw_strike,
    "underline": _draw_underline,
    "code": _draw_code,
    "highlight": _draw_highlight,
    "h1": _draw_h1,
    "h2": _draw_h2,
    "h3": _draw_h3,
    "h4": _draw_h4,
    "h5": _draw_h5,
    "h6": _draw_h6,
    "indent": _draw_indent,
    "outdent": _draw_outdent,
    "image": _draw_image,
    "math": _draw_math,
    "check": _draw_check,
    "eraser": _draw_eraser,
    "ul": _draw_ul,
    "ol": _draw_ol,
    "task": _draw_task,
    "quote": _draw_quote,
    "codeblock": _draw_codeblock,
    "table": _draw_table,
    "hr": _draw_hr,
    "page": _draw_page,
    "link": _draw_link,
    "close": _draw_close,
    "book": _draw_book,
    "color": _draw_color,
    "sup": _draw_sup,
    "sub": _draw_sub,
    "center": _draw_center,
    "toc": _draw_toc,
}
