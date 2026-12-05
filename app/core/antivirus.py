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
"""杀软白名单：自动识别本机的安全软件，给出加白指引。

为什么需要这个：QtWebEngine 会拉一个 QtWebEngineProcess.exe 子进程，
它没有代码签名，火绒这类国产杀软会拦它、弹窗要「通行密钥」。
用户每次开登录窗口都被拦一次，体验很差。

三种做法：
  1. 能自动加白的（火绒的部分配置项、Windows Defender）——直接写配置；
  2. 只能给指引的——告诉用户点哪儿，把路径复到剪贴板；
  3. 完全没法动的——老实说清楚，别假装做到了。

现状：火绒的信任区存在加密的 db 里，外部写不了；Defender 可以用
Add-MpPreference 命令行加排除项。所以火绒走第 2 种，Defender 走第 1 种。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class Antivirus:
    """探测到的一个杀软。"""

    key: str
    name: str
    process_hints: tuple[str, ...] = ()
    path_hints: tuple[str, ...] = ()
    # 能不能程序化加白
    can_auto_whitelist: bool = False
    # 加白要用的命令（模板）
    whitelist_cmd: str = ""
    # 手动加白时给用户看的操作步骤
    manual_steps: str = ""


# 常见杀软。顺序决定优先级，越靠前越优先处理。
KNOWN: tuple[Antivirus, ...] = (
    Antivirus(
        key="huorong",
        name="火绒安全软件",
        process_hints=("HipsTray", "HipsDaemon", "HipsMain"),
        path_hints=("Huorong",),
        can_auto_whitelist=False,
        manual_steps=(
            "1. 打开火绒，点右上角「三」→「信任区」\n"
            "2. 点「添加文件」，把这个文件加进去：\n"
            "   {qtprocess}\n"
            "3. 再点「添加目录」，把整个程序目录加进去：\n"
            "   {appdir}\n"
            "4. 如果还有「联网控制」的弹窗，选「允许」并勾选「记住」\n\n"
            "加完之后，打开登录窗口就不会再被拦了。"
        ),
    ),
    Antivirus(
        key="defender",
        name="Windows Defender",
        process_hints=("MsMpEng",),
        can_auto_whitelist=True,
        whitelist_cmd=(
            'powershell -NoProfile -Command "'
            'Add-MpPreference -ExclusionPath \'{path}\'"'
        ),
        manual_steps=(
            "Windows 安全中心 → 病毒和威胁防护 → 管理设置 → "
            "排除项 → 添加或删除排除项，把下面这个目录加进去：\n{appdir}"
        ),
    ),
    Antivirus(
        key="360",
        name="360 安全卫士",
        process_hints=("360tray", "360sd", "ZhuDongFangYu"),
        path_hints=("360safe", "360"),
        manual_steps=(
            "360 安全卫士 → 木马查杀 → 信任区 → 添加文件/目录，"
            "把 {appdir} 加进去。"
        ),
    ),
    Antivirus(
        key="qqpc",
        name="腾讯电脑管家",
        process_hints=("QQPCTray", "QQPCRTP"),
        manual_steps=(
            "腾讯电脑管家 → 病毒查杀 → 信任区 → 添加目录，把 {appdir} 加进去。"
        ),
    ),
    Antivirus(
        key="kaspersky",
        name="卡巴斯基",
        process_hints=("avp",),
        manual_steps=(
            "卡巴斯基 → 设置 → 安全 → 排除项 → 添加，把 {appdir} 加进去。"
        ),
    ),
)


def _running_processes() -> set[str]:
    """当前在跑的进程名（不含 .exe，小写）。"""
    names: set[str] = set()
    try:
        out = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, timeout=10,
        ).stdout.decode("gbk", "replace")
        for line in out.splitlines():
            parts = line.strip('"').split('","')
            if len(parts) >= 1:
                n = parts[0].lower()
                if n.endswith(".exe"):
                    n = n[:-4]
                names.add(n)
    except Exception:  # noqa: BLE001
        pass
    return names


def _installed_dirs() -> set[str]:
    """常见安装目录里有哪些杀软文件夹。"""
    dirs: set[str] = set()
    for base in (
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("ProgramData", r"C:\ProgramData"),
    ):
        if not base or not Path(base).is_dir():
            continue
        try:
            for entry in Path(base).iterdir():
                dirs.add(entry.name)
        except PermissionError:
            pass
    return dirs


def detect() -> list[Antivirus]:
    """探测本机装了哪些杀软。"""
    procs = _running_processes()
    dirs = _installed_dirs()

    found: list[Antivirus] = []
    for av in KNOWN:
        hit = False
        for hint in av.process_hints:
            # 进程名可能带后缀，做子串匹配
            if any(hint.lower() in p for p in procs):
                hit = True
                break
        if not hit:
            for hint in av.path_hints:
                if any(hint.lower() in d.lower() for d in dirs):
                    hit = True
                    break
        if hit:
            found.append(av)
    return found


def app_dir() -> Path:
    """程序自己所在的目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent.parent


def qt_webengine_process() -> Optional[Path]:
    """QtWebEngineProcess.exe 的路径，这是最常被拦的那个。

    打包后它在 程序目录\\_internal\\PySide6\\ 下面；
    源码环境才去 PySide6 包里找。优先认打包路径。
    """
    base = app_dir()

    if getattr(sys, "frozen", False):
        # 打包版：只在程序目录里找，别去 Python 目录瞎转
        for c in (
            base / "_internal" / "PySide6" / "QtWebEngineProcess.exe",
            base / "PySide6" / "QtWebEngineProcess.exe",
            base / "QtWebEngineProcess.exe",
        ):
            if c.is_file():
                return c
        return base / "_internal" / "PySide6" / "QtWebEngineProcess.exe"

    # 源码环境
    for c in (
        base / "_internal" / "PySide6" / "QtWebEngineProcess.exe",
        base / "PySide6" / "QtWebEngineProcess.exe",
    ):
        if c.is_file():
            return c

    try:
        import PySide6

        pkg = Path(PySide6.__file__).parent
        c = pkg / "QtWebEngineProcess.exe"
        if c.is_file():
            return c
    except Exception:  # noqa: BLE001
        pass
    return None


def try_auto_whitelist(av: Antivirus, path: Path) -> tuple[bool, str]:
    """尝试程序化加白。返回 (成功?, 说明)。"""
    if not av.can_auto_whitelist or not av.whitelist_cmd:
        return False, "这个杀软不支持自动加白"

    cmd = av.whitelist_cmd.format(path=str(path))
    try:
        r = subprocess.run(
            cmd, shell=True, capture_output=True, timeout=30,
        )
        if r.returncode == 0:
            return True, "已加入排除项"
        err = (r.stderr or r.stdout).decode("gbk", "replace").strip()
        return False, f"命令返回 {r.returncode}：{err[:120]}"
    except Exception as e:  # noqa: BLE001
        return False, f"执行失败：{e}"


def build_report() -> str:
    """生成一段给人看的说明。顺手把能自动加的都加了。"""
    avs = detect()
    if not avs:
        return "没检测到常见的安全软件，应该不会拦截。"

    base = app_dir()
    qt = qt_webengine_process()

    lines: list[str] = []
    lines.append(f"检测到 {len(avs)} 个安全软件：")
    for a in avs:
        lines.append(f"  · {a.name}")

    # 先试自动
    auto_done: list[str] = []
    for a in avs:
        if a.can_auto_whitelist:
            ok1, msg1 = try_auto_whitelist(a, base)
            if not ok1 and qt is not None:
                ok2, msg2 = try_auto_whitelist(a, qt)
                ok1, msg1 = ok2, msg2
            if ok1:
                auto_done.append(a.name)

    if auto_done:
        lines.append("")
        lines.append(f"已自动为这些加白：{'、'.join(auto_done)}")

    # 剩下的给指引
    manual = [a for a in avs if a.name not in auto_done]
    if manual:
        lines.append("")
        lines.append("下面这些需要你点几下（它们的白名单在加密数据库里，外部写不了）：")
        for a in manual:
            lines.append("")
            lines.append(f"【{a.name}】")
            steps = a.manual_steps
            if steps:
                lines.append(
                    steps.format(
                        appdir=str(base),
                        qtprocess=str(qt) if qt else (base / "QtWebEngineProcess.exe"),
                    )
                )
            else:
                lines.append("  这个没写操作步骤，需要你手动在它的设置里找「信任区」加白。")

    return "\n".join(lines)
