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
"""构建与发布脚本。

用法：
    py scripts/build.py              # 只打包，产出 dist/BCL/
    py scripts/build.py --release    # 打包并压成 zip，可直接传 GitHub Release

不管哪种模式，最后都会顺手把一份拷到 E:\\BCL-BQ。
"""

from __future__ import annotations

import argparse
import io
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Optional

# GitHub Actions 的 Windows runner 控制台编码是 cp1252（西欧），
# 不是 UTF-8。脚本里只要 print 一句中文就抛：
#   UnicodeEncodeError: 'charmap' codec can't encode characters
# 本地看不出这个问题（中文 Windows 是 GBK，能输出汉字），
# 但 CI 上从 v0.6.0 起每次都红在这一步。
#
# 在入口处把 stdout/stderr 换成 UTF-8 最省事，不用逐个改 print。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        # 老版本 Python 或者被重定向成管道时没有 reconfigure
        pass

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
APP_DIR = DIST / "BCL"
DEPLOY_DIR = Path(r"E:\BCL-BQ")


def read_version() -> str:
    init_py = ROOT / "app" / "__init__.py"
    for line in init_py.read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__"):
            return line.split("=")[1].strip().strip('"').strip("'")
    return "0.0.0"


def run(cmd: list[str], cwd: Path = ROOT) -> int:
    print(">", " ".join(cmd))
    p = subprocess.run(cmd, cwd=str(cwd))
    return p.returncode


def clean() -> None:
    for d in (DIST, ROOT / "build" / "BCL"):
        if d.exists():
            print(f"清理 {d}")
            shutil.rmtree(d, ignore_errors=True)


def install_deps() -> None:
    run([sys.executable, "-m", "pip", "install", "-q", "-r",
         str(ROOT / "requirements.txt")])


def build(fast: bool = False) -> bool:
    cmd = [sys.executable, "-m", "PyInstaller",
           str(ROOT / "build" / "app.spec"),
           "--noconfirm",
           "--distpath", str(DIST),
           "--workpath", str(ROOT / "build" / "work")]
    if not fast:
        cmd.append("--clean")
    code = run(cmd)
    if code != 0:
        print(f"\n打包失败，退出码 {code}")
        return False
    exe = APP_DIR / "BCL.exe"
    if not exe.exists():
        print(f"\n没找到 exe：{exe}")
        return False
    size = sum(f.stat().st_size for f in APP_DIR.rglob("*") if f.is_file())
    print(f"\n打包完成：{exe}")
    print(f"总大小 {size / 1048576:.1f} MB")
    return True


def find_iscc() -> Optional[Path]:
    """找 Inno Setup 的命令行编译器。"""
    candidates = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
    ]
    for p in candidates:
        if p.is_file():
            return p
    found = shutil.which("iscc")
    return Path(found) if found else None


def make_installer(version: str) -> Optional[Path]:
    """用 Inno Setup 打一个 setup.exe。

    setup.exe 比 zip 好用：双击就能装、有卸载入口、能静默升级。
    """
    iscc = find_iscc()
    if iscc is None:
        print("\n[跳过] 没找到 Inno Setup（ISCC.exe），只出 zip。")
        print("       装一下：winget install JRSoftware.InnoSetup")
        return None

    iss = ROOT / "build" / "installer.iss"
    if not iss.is_file():
        print(f"\n[跳过] 找不到安装脚本 {iss}")
        return None

    print(f"\n打安装包（{iscc.name}）…")
    code = run([str(iscc), f"/DAppVersion={version}", str(iss)])
    if code != 0:
        print(f"安装包编译失败，退出码 {code}")
        return None

    out = DIST / f"BCL-{version}-windows-x64-setup.exe"
    if not out.is_file():
        print(f"没生成 {out.name}")
        return None
    print(f"安装包完成 {out.stat().st_size / 1048576:.1f} MB")
    return out


def make_zip(version: str, keep: bool = False) -> Optional[Path]:
    """压成 zip（老格式，留着做兜底）。

    现在主推 setup.exe，zip 只在 Inno Setup 没装时才生成。
    """
    out = DIST / f"BCL-{version}-windows-x64.zip"
    if out.exists():
        out.unlink()
    print(f"压缩到 {out.name} …")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in APP_DIR.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(APP_DIR))
    print(f"压缩完成 {out.stat().st_size / 1048576:.1f} MB")
    return out


def deploy(target: Path = DEPLOY_DIR) -> bool:
    """拷一份到 E:\\BCL-BQ。"""
    print(f"\n部署到 {target} …")
    try:
        target.mkdir(parents=True, exist_ok=True)
        # 清空旧内容，避免残留旧文件
        for item in target.iterdir():
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                try:
                    item.unlink()
                except OSError:
                    pass

        for f in APP_DIR.rglob("*"):
            if f.is_dir():
                continue
            rel = f.relative_to(APP_DIR)
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest)
        print(f"部署完成：{target}")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"部署失败：{e}")
        return False


def make_launcher(target: Path = DEPLOY_DIR) -> None:
    """在部署目录放一个说明文件和一个快捷方式说明。"""
    readme = target / "说明.txt"
    readme.write_text(
        "Better CPP Learner\n"
        "========================\n\n"
        "双击 BCL.exe 打开。\n\n"
        "第一次用：\n"
        "  1. 打开「设置」页\n"
        "  2. 填 Codeforces 用户名（不用登录）\n"
        "  3. 点「登录洛谷」，在弹出来的窗口里正常登录\n"
        "  4. 回到主界面点右上角「同步数据」\n\n"
        "数据存在 C:\\Users\\<你的用户名>\\AppData\\Local\\Better CPP Learner\\ 下面，\n"
        "重装程序不会丢。想备份就复制那个文件夹。\n\n"
        "更新：设置页有「检查更新」，会从 GitHub 拉最新版。\n",
        encoding="utf-8",
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="打包Better CPP Learner")
    ap.add_argument("--release", action="store_true", help="压成可发布的 zip")
    ap.add_argument("--fast", action="store_true", help="不清缓存，快一点")
    ap.add_argument("--no-deploy", action="store_true", help="不拷到 E:\\BCL-BQ")
    ap.add_argument("--no-deps", action="store_true", help="不装依赖")
    ap.add_argument("--with-zip", action="store_true",
                    help="出了安装包之外，再压一份 zip")
    args = ap.parse_args()

    version = read_version()
    print(f"Better CPP Learner {version}")
    t0 = time.time()

    if not args.no_deps:
        install_deps()
    if not args.fast:
        clean()

    if not build(fast=args.fast):
        return 1

    if args.release:
        # 主推安装包；没装 Inno Setup 就退回 zip
        setup = make_installer(version)
        if setup is None:
            make_zip(version)
        elif args.with_zip:
            make_zip(version)

    ok = True
    if not args.no_deploy:
        ok = deploy()
        if ok:
            make_launcher()

    print(f"\n用了 {time.time() - t0:.0f} 秒")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
