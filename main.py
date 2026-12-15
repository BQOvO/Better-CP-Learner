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
"""Better CPP Learner入口。"""

from __future__ import annotations

import logging
import sys
import traceback
from pathlib import Path

from app import config as cfg


def setup_logging() -> None:
    log_file = cfg.log_dir() / "app.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    logging.getLogger("PySide6").setLevel(logging.WARNING)


def excepthook(exc_type, exc_value, exc_tb) -> None:
    """未捕获的异常写到日志，别让程序直接消失。"""
    logging.error("未捕获的异常:\n%s",
                  "".join(traceback.format_exception(exc_type, exc_value, exc_tb)))

    from PySide6.QtWidgets import QApplication, QMessageBox

    if QApplication.instance():
        QMessageBox.critical(
            None, "出错了",
            f"{exc_type.__name__}: {exc_value}\n\n详细信息已经写进日志：\n{cfg.log_dir()}",
        )


def single_instance_guard() -> bool:
    """建一个命名互斥量，让安装程序知道程序正在跑。

    名字必须跟 build/installer.iss 里的 AppMutex 一致，
    否则更新时安装程序不知道怎么等我们退出，会报「文件被占用」。

    返回 True 表示这是第一个实例，False 表示已经有程序在跑了。
    """
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        from ctypes import wintypes

        ERROR_ALREADY_EXISTS = 183
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        handle = kernel32.CreateMutexW(None, False, "BetterCPLearner-SingleInstance")
        if not handle:
            return True
        if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            return False
        # 故意不 CloseHandle：进程活着期间要一直持有
        return True
    except Exception:  # noqa: BLE001
        return True


def main() -> int:
    setup_logging()
    sys.excepthook = excepthook
    log = logging.getLogger("main")

    # 打包后自检：只跑内嵌浏览器检查，结果写文件后退出
    from app import selftest

    if selftest.selftest_requested():
        log.info("进入自检模式")
        try:
            from PySide6 import QtWebEngineWidgets  # noqa: F401
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QApplication

            QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
        except ImportError:
            pass
        return selftest.run_webengine_selftest()

    if not single_instance_guard():
        log.info("已经有一个实例在跑，退出")
        return 0

    log.info("启动 %s %s", cfg.APP_NAME, cfg.VERSION)

    # QtWebEngine 有个规矩：AA_ShareOpenGLContexts 必须在 QApplication 建好
    # 之前设上，否则内嵌浏览器起不来。但**不需要在这里 import WebEngine**——
    # 那样会白白把引擎加载进内存（实测多占 7MB + 一堆 OpenGL 上下文）。
    # 属性先设好，引擎等真正点「登录洛谷」时再 import。
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)

    app = QApplication(sys.argv)
    app.setApplicationName(cfg.APP_NAME)
    app.setApplicationDisplayName(cfg.APP_NAME)
    app.setOrganizationName(cfg.APP_NAME_EN)
    app.setApplicationVersion(cfg.VERSION)

    # 装 palette。少了这一步，下拉框那类控件在部分主题下会变成纯黑。
    # apply_theme 里也会装一次（换主题时），这里保证启动就是对的。
    from app.ui import theme as theme_mod

    theme_mod.apply_palette(app)

    from app.storage.store import Store
    from app.ui.mainwindow import MainWindow
    from app.ui.state import AppState

    store = Store()
    state = AppState(store)

    win = MainWindow(state)
    win.show()

    log.info("窗口已打开")
    code = app.exec()
    store.close()
    log.info("退出，代码 %s", code)
    return code


if __name__ == "__main__":
    sys.exit(main())
