"""对打包产物做图标检查：运行时 make_logo_pixmap 拿到的是不是真图。

这个检查必须跑在打包版里，因为 bug 就出在「源码能找到、打包后找不到」。
"""

import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication

app = QApplication([])

from app import config as cfg

print("frozen:", cfg.is_frozen())
print("_MEIPASS:", getattr(sys, "_MEIPASS", "(无)"))

# 1. resource_path 能不能找到
for rel in ("resources/logo-26.png", "resources/app.ico"):
    p = cfg.resource_path(rel)
    print(f"  {rel:28} -> exists={p.is_file()}  {p}")

# 2. make_logo_pixmap 出来的是真图还是兜底
from app.ui.mainwindow import make_logo_pixmap

for s in (26, 64):
    pm = make_logo_pixmap(s)
    img = pm.toImage()
    colors = set()
    step = max(1, img.width() // 16)
    for x in range(0, img.width(), step):
        for y in range(0, img.height(), step):
            colors.add(img.pixelColor(x, y).name())
    ok = len(colors) > 20
    print(f"  {s}px 颜色数 {len(colors)}  {'真图 OK' if ok else '兜底 失败'}")

print("DONE")
