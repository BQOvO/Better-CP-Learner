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
"""打包后自检：确认内嵌浏览器真的能起来。

打好的 exe 是 GUI 程序，不方便传参数。所以主程序支持一个环境变量
BCL_SELFTEST=webengine，设了它就只跑这个自检、把结果写到
%TEMP%\\bcl-selftest.txt 然后退出。

这样打包完跑一次 exe 就能确认：
  - QtWebEngine 组件齐不齐
  - 内嵌浏览器窗口能不能构造
  - 洛谷登录页能不能加载
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SELFTEST_ENV = "BCL_SELFTEST"


def selftest_path() -> Path:
    return Path(os.environ.get("TEMP", ".")) / "bcl-selftest.txt"


def selftest_requested() -> str:
    return os.environ.get(SELFTEST_ENV, "")


def run_webengine_selftest() -> int:
    """跑内嵌浏览器自检，结果写文件。返回退出码。"""
    lines: list[str] = []
    ok = True

    def log(msg: str) -> None:
        lines.append(msg)

    try:
        log("=== 组件检查 ===")
        for mod in ("PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
                    "PySide6.QtWebChannel", "PySide6.QtNetwork",
                    "PySide6.QtQml", "PySide6.QtQuick"):
            try:
                __import__(mod)
                log(f"  OK  {mod}")
            except Exception as e:  # noqa: BLE001
                ok = False
                log(f"  FAIL {mod}: {e}")

        from PySide6.QtCore import QTimer, QUrl
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication(sys.argv)

        log("=== 构造登录窗口 ===")
        from app.ui.pages.login_dialog import LuoguLoginDialog

        dlg = LuoguLoginDialog()
        if dlg._view is None:
            ok = False
            log("  FAIL 内嵌浏览器没构造出来（降级到手动粘贴了）")
        else:
            log("  OK 内嵌浏览器构造成功")
            log(f"  URL: {dlg._view.url().toString()}")

            log("=== 加载洛谷登录页 ===")
            dlg.show()
            loaded: list[bool] = []
            dlg._view.loadFinished.connect(lambda good: loaded.append(good))

            import time

            deadline = time.time() + 25
            while time.time() < deadline and not loaded:
                app.processEvents()
                time.sleep(0.05)

            if not loaded:
                ok = False
                log("  FAIL 页面加载超时")
            elif not loaded[0]:
                ok = False
                log("  FAIL 页面加载失败")
            else:
                log("  OK 页面加载成功")
                log(f"  当前 URL: {dlg._view.url().toString()}")
                log(f"  捕获 cookie 数: {len(dlg.cookies)}")

            log(f"  WebEngine 子进程: {_count_webengine_processes()}")

        dlg.close()
        for _ in range(20):
            app.processEvents()

    except Exception as e:  # noqa: BLE001
        import traceback

        ok = False
        log(f"  异常: {e}")
        log(traceback.format_exc())

    log("")
    log("结果: " + ("通过" if ok else "失败"))
    selftest_path().write_text("\n".join(lines), encoding="utf-8")
    return 0 if ok else 1


def _count_webengine_processes() -> int:
    try:
        import subprocess

        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq QtWebEngineProcess.exe"],
            capture_output=True, text=True, timeout=10,
        ).stdout
        return out.lower().count("qtwebengineprocess")
    except Exception:  # noqa: BLE001
        return -1
