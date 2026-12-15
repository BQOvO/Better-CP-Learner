# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置。

用法：
    pyinstaller build/app.spec --noconfirm --clean

产物：
    dist/BCL/BCL.exe
    dist/BCL-<版本>-windows-x64.zip   （由 make_release.py 生成）

注意：QtWebEngine 体积很大（约 150MB），但洛谷登录必须用它，
所以只能一起打进去。想去掉的话功能会残废。
"""

import os
import sys
from pathlib import Path

# spec 文件所在目录的上一级就是项目根
ROOT = Path(SPECPATH).resolve().parent  # noqa: F821
sys.path.insert(0, str(ROOT))

# CI 上的 Windows runner 控制台是 cp1252，print 中文会抛
# UnicodeEncodeError。这个 spec 是被 PyInstaller 直接 exec 的，
# 不经过 build.py 的入口，所以这里也得自己设一遍。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

# 版本号从 app/__init__.py 里读，避免两处维护
_version = "0.0.0"
try:
    init_py = ROOT / "app" / "__init__.py"
    for line in init_py.read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__"):
            _version = line.split("=")[1].strip().strip('"').strip("'")
            break
except Exception:
    pass

block_cipher = None

# 只打进来的资源（图标等）
datas = []
res_dir = ROOT / "app" / "resources"
if res_dir.exists() and any(res_dir.iterdir()):
    datas.append((str(res_dir), "app/resources"))

# 隐藏导入：PySide6 有些模块是运行时才 import 的，PyInstaller 静态扫不到
hiddenimports = [
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebChannel",
    "PySide6.QtNetwork",
    "PySide6.QtSvg",
    "PySide6.QtPrintSupport",
    "sqlite3",
    "requests",
    "urllib3",
    # 页面模块显式列出来。
    # 1.0.0 出过一个事故：mainwindow 用 importlib.import_module("app.ui.pages.xxx")
    # 动态导入做懒加载，PyInstaller 静态扫不到字符串，包里没这些模块，
    # 结果打包版每个页面都「No module named」，整个程序等于空壳。
    # 现在已经改成模块级静态 import，正常能被收集到；这里再写一遍是
    # 双保险——将来谁再改成动态导入也不会又炸一次。
    "app.ui.pages.overview",
    "app.ui.pages.trainings",
    "app.ui.pages.contests",
    "app.ui.pages.weakness",
    "app.ui.pages.records",
    "app.ui.pages.settings",
    "app.ui.pages.templates",
    "app.ui.pages.login_dialog",
    "app.ui.pages.manual_log",
    "app.ui.pages.sync_worker",
    "app.core.poller",
    "app.core.cookies",
    "app.core.pack",
    "app.core.analysis",
    # 模板页这几个都是静态 import，正常能扫到；列出来同样是双保险。
    "app.core.mdparser",
    "app.core.cpphl",
    "app.core.mdexport",
    "app.ui.mdrender",
    "app.ui.paginate",
    "app.ui.icons",
    "app.ui.preview_theme",
]

# 明确排除，减点体积（用不到的东西）
# 注意：这里也不能排掉 QtQuick / QtQml —— QtWebEngine 依赖它们
excludes = [
    "tkinter", "unittest", "pydoc", "doctest", "test",
    "numpy", "pandas", "matplotlib", "scipy", "PIL",
    "PyQt5", "PyQt6", "PySide2",
    "PySide6.QtBluetooth", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtMultimedia",
    "PySide6.QtNfc", "PySide6.QtPositioning", "PySide6.QtRemoteObjects",
    "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtSpatialAudio",
    "PySide6.QtSql", "PySide6.QtStateMachine", "PySide6.QtTest",
    "PySide6.QtTextToSpeech", "PySide6.QtVirtualKeyboard",
]

a = Analysis(  # noqa: F821
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BCL",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX 压 Qt 库容易出问题，关掉
    console=False,      # 不弹黑框
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "app" / "resources" / "app.ico")
    if (ROOT / "app" / "resources" / "app.ico").exists() else None,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="BCL",
)

# ---------------------------------------------------------------------------
# 打包后瘦身
#
# PySide6 会把一堆用不到的东西塞进来。这几样删掉不影响功能，但能省一百多 MB：
#   - devtools_resources.debug.pak   72MB，调试用的符号文件
#   - translations                   50MB，Qt 自带的多语言包（我们是中文界面，
#                                    用自己的字体渲染，不靠 Qt 的翻译文件）
#   - opengl32sw.dll                 20MB，软件 OpenGL 兜底，有独显用不上
#   - Qt 的多媒体 / 位置 / 传感器等模块
# ---------------------------------------------------------------------------
import os
import shutil
from pathlib import Path

_DROP_FILES = [
    "PySide6/resources/qtwebengine_devtools_resources.debug.pak",
    "PySide6/resources/qtwebengine_devtools_resources.pak",
    "PySide6/opengl32sw.dll",
    "PySide6/d3dcompiler_47.dll",
]

# 注意：Qt6Quick / Qt6Qml 千万别删！
# QtWebEngine 的渲染层是建立在 Qt Quick 之上的，少了这两个 dll，
# 内嵌浏览器会静默起不来（登录洛谷就废了）。之前为了减体积删过，
# 结果是源码能跑、打包版一打开登录窗口就白屏，很难查。
_DROP_DIRS = [
    "PySide6/translations",
    "PySide6/Qt6Pdf.dll",
    "PySide6/cryptography",
]

# QML 组件的源码目录。QtWebEngine 要的是 Qt Quick 的运行时 dll，
# 不是这些 QML 控件定义（那 2500 个文件是给写 QML 界面的人用的）。
# 留着能省 24MB 和两千多个文件，删掉不影响内嵌浏览器。
# 删完必须跑一次自检（BCL_SELFTEST=webengine）确认没坏。
_DROP_QML_SUBDIRS = [
    "PySide6/qml/QtQuick/Controls",
    "PySide6/qml/QtQuick/Controls2",
    "PySide6/qml/QtQuick/Templates",
    "PySide6/qml/QtQuick/Dialogs",
    "PySide6/qml/QtQuick/Layouts",
    "PySide6/qml/QtQuick/Window",
    "PySide6/qml/QtQuick/Shapes",
    "PySide6/qml/QtQuick/Particles",
    "PySide6/qml/QtQuick/Timeline",
    "PySide6/qml/QtQuick/VectorImage",
    "PySide6/qml/QtQuick3D",
    "PySide6/qml/QtCharts",
    "PySide6/qml/QtDataVisualization",
    "PySide6/qml/QtGraphs",
    "PySide6/qml/QtMultimedia",
    "PySide6/qml/QtSensors",
    "PySide6/qml/QtTest",
    "PySide6/qml/QtTextToSpeech",
    "PySide6/qml/QtVirtualKeyboard",
    "PySide6/qml/QtQuick3DPhysics",
    "PySide6/qml/QtQuick3DAssetImport",
    "PySide6/qml/QtQuick3DAssetUtils",
    "PySide6/qml/QtQuick/Scene3D",
    "PySide6/qml/QtQuick/Scene2D",
    "PySide6/qml/QtQuick/Pdf",
]

# 这些 dll 只有写 QML 界面才用得上
_DROP_QML_DLLS = [
    "PySide6/Qt6Quick3DRuntimeRender.dll",
    "PySide6/Qt6Quick3DUtils.dll",
    "PySide6/Qt6Quick3DAssetImport.dll",
    "PySide6/Qt6Quick3DAssetUtils.dll",
    "PySide6/Qt6Quick3DParticles.dll",
    "PySide6/Qt6ShaderTools.dll",
    "PySide6/Qt6Charts.dll",
    "PySide6/Qt6Multimedia.dll",
    "PySide6/Qt6Graphs.dll",
]

_output = Path(DISTPATH) / "BCL" / "_internal"  # noqa: F821
if _output.exists():
    saved = 0
    for rel in _DROP_FILES:
        p = _output / rel
        if p.is_file():
            saved += p.stat().st_size
            p.unlink()
    for rel in _DROP_DIRS:
        p = _output / rel
        if p.is_dir():
            saved += sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            shutil.rmtree(p, ignore_errors=True)
        elif p.is_file():
            saved += p.stat().st_size
            p.unlink()
    for rel in _DROP_QML_SUBDIRS:
        p = _output / rel
        if p.is_dir():
            saved += sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            shutil.rmtree(p, ignore_errors=True)
    for rel in _DROP_QML_DLLS:
        p = _output / rel
        if p.is_file():
            saved += p.stat().st_size
            p.unlink()
    print(f"[瘦身] 删掉 {saved / 1048576:.1f} MB")

    # 顺手把 qml 目录里剩下的 .qml 源码也清掉——运行时根本不读它们
    qml_dir = _output / "PySide6" / "qml"
    if qml_dir.is_dir():
        n = 0
        for f in qml_dir.rglob("*.qml"):
            try:
                f.unlink()
                n += 1
            except OSError:
                pass
        if n:
            print(f"[瘦身] 清掉 {n} 个 .qml 源码文件")

