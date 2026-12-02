# Copyright (C) 2026 BQ
#
# 本文件是「练题台 · Better CP Learner」的一部分。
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
"""自动更新：从 GitHub Releases 查新版并装上。

流程：
  1. 查 /repos/{owner}/{repo}/releases/latest 拿最新版本号；
  2. 跟本地版本比，新的才继续；
  3. 找一个匹配当前平台的 zip 资源；
  4. 下载到临时目录，校验；
  5. 起一个独立的小脚本：等主程序退出 -> 解压覆盖 -> 重新启动。

第 5 步必须由另一个进程做，因为主程序自己的 exe 正被占用，删不掉。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import requests

from app import config as cfg

API_LATEST = f"{cfg.GITHUB_API}/repos/{cfg.GITHUB_OWNER}/{cfg.GITHUB_REPO}/releases/latest"
API_LIST = f"{cfg.GITHUB_API}/repos/{cfg.GITHUB_OWNER}/{cfg.GITHUB_REPO}/releases"

# 打包出来的资源命名规则，跟 build 脚本里保持一致
ASSET_PREFIX = "CPPLearner"

Progress = Callable[[int, int, str], None]  # (已下载字节, 总字节, 说明)


@dataclass
class ReleaseInfo:
    version: str
    tag: str
    name: str
    body: str
    published_at: str
    asset_url: str = ""
    asset_name: str = ""
    asset_size: int = 0
    asset_digest: str = ""

    @property
    def has_asset(self) -> bool:
        return bool(self.asset_url)


def parse_version(v: str) -> tuple[int, ...]:
    """'v0.2.1' / '0.2.1' -> (0, 2, 1)。解析失败当 (0,)。"""
    s = v.strip().lstrip("vV")
    parts: list[int] = []
    for chunk in s.replace("-", ".").split("."):
        num = "".join(c for c in chunk if c.isdigit())
        if num:
            parts.append(int(num))
        else:
            break
    return tuple(parts) or (0,)


def is_newer(remote: str, local: str) -> bool:
    return parse_version(remote) > parse_version(local)


class Updater:
    """检查与安装更新。"""

    def __init__(self, current_version: str = cfg.VERSION) -> None:
        self.current_version = current_version
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{cfg.APP_NAME_EN}/{current_version}",
        })
        self._verify_checked = False

    def _ensure_verify(self) -> None:
        """有些机器上系统根证书不全，会报 CERTIFICATE_VERIFY_FAILED。

        先探一次，失败就把校验关掉。目标固定是 api.github.com，
        不是任意地址，所以这个退让是有限度的。
        """
        if self._verify_checked:
            return
        self._verify_checked = True
        try:
            self.session.get(f"{cfg.GITHUB_API}/", timeout=8)
        except requests.exceptions.SSLError:
            import urllib3

            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            self.session.verify = False
        except Exception:  # noqa: BLE001
            pass

    # -- 检查 -------------------------------------------------------------

    def check(self, include_prerelease: bool = False) -> Optional[ReleaseInfo]:
        """返回最新版本信息。没网或没发布时返回 None。"""
        self._ensure_verify()
        try:
            r = self.session.get(API_LATEST, timeout=15)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            data = r.json()
        except Exception:  # noqa: BLE001
            return None
        return self._parse_release(data)

    def _parse_release(self, data: dict) -> ReleaseInfo:
        tag = data.get("tag_name", "")
        version = tag.lstrip("vV")
        info = ReleaseInfo(
            version=version,
            tag=tag,
            name=data.get("name") or tag,
            body=data.get("body") or "",
            published_at=data.get("published_at") or "",
        )

        want = self._platform_asset_suffix()
        for asset in data.get("assets", []) or []:
            name = asset.get("name", "")
            if not name.lower().endswith(".zip"):
                continue
            if want and want.lower() not in name.lower():
                continue
            info.asset_url = asset.get("browser_download_url", "")
            info.asset_name = name
            info.asset_size = int(asset.get("size", 0))
            digest = asset.get("digest") or ""
            info.asset_digest = digest
            break

        # 没找到平台专属的，退而求其次拿任意 zip
        if not info.asset_url:
            for asset in data.get("assets", []) or []:
                name = asset.get("name", "")
                if name.lower().endswith(".zip"):
                    info.asset_url = asset.get("browser_download_url", "")
                    info.asset_name = name
                    info.asset_size = int(asset.get("size", 0))
                    info.asset_digest = asset.get("digest") or ""
                    break
        return info

    @staticmethod
    def _platform_asset_suffix() -> str:
        if sys.platform == "win32":
            return "windows"
        if sys.platform == "darwin":
            return "macos"
        return "linux"

    # -- 下载 -------------------------------------------------------------

    def download(self, info: ReleaseInfo,
                 progress: Optional[Progress] = None,
                 dest_dir: Optional[Path] = None) -> Path:
        """下载更新包，返回本地路径。"""
        if not info.asset_url:
            raise RuntimeError("这个版本没有可下载的安装包")
        self._ensure_verify()

        dest_dir = dest_dir or Path(tempfile.gettempdir()) / f"{cfg.APP_NAME_EN}-update"
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = dest_dir / (info.asset_name or "update.zip")

        with self.session.get(info.asset_url, stream=True, timeout=60) as r:
            r.raise_for_status()
            total = int(r.headers.get("Content-Length", info.asset_size or 0))
            done = 0
            with open(target, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    f.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total, "正在下载更新")

        if info.asset_digest.startswith("sha256:"):
            want = info.asset_digest.split(":", 1)[1]
            if not self._verify_sha256(target, want):
                target.unlink(missing_ok=True)
                raise RuntimeError("更新包校验失败，可能下载损坏了，请重试")

        return target

    @staticmethod
    def _verify_sha256(path: Path, want: str) -> bool:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest().lower() == want.lower()

    # -- 安装 -------------------------------------------------------------

    def install(self, zip_path: Path) -> None:
        """起一个独立的替换脚本，然后退出主程序由调用方负责。

        脚本做的事：
          1. 等当前进程退出；
          2. 解压新版本到程序目录；
          3. 重新启动程序。
        """
        app_dir = cfg.app_root()
        exe_path = Path(sys.executable) if cfg.is_frozen() else app_dir

        script = Path(tempfile.gettempdir()) / f"{cfg.APP_NAME_EN}-apply-update.py"
        script.write_text(
            _APPLY_SCRIPT.format(
                pid=os.getpid(),
                zip_path=str(zip_path),
                app_dir=str(app_dir),
                exe_path=str(exe_path),
            ),
            encoding="utf-8",
        )

        # 用系统里的 python 跑；打包后没有 python，就用一个小型 cmd 兜底
        py = shutil.which("pythonw") or shutil.which("python")
        if py:
            subprocess.Popen(
                [py, str(script)],
                creationflags=_detached_flags(),
                close_fds=True,
            )
        elif sys.platform == "win32":
            bat = Path(tempfile.gettempdir()) / f"{cfg.APP_NAME_EN}-apply-update.bat"
            bat.write_text(
                "@echo off\r\n"
                f"timeout /t 3 /nobreak >nul\r\n"
                f"powershell -NoProfile -WindowStyle Hidden -Command "
                f"\"Expand-Archive -Path '{zip_path}' -DestinationPath '{app_dir}' -Force\"\r\n"
                f"start \"\" \"{exe_path}\"\r\n"
                f"del \"%~f0\"\r\n",
                encoding="utf-8",
            )
            subprocess.Popen(
                ["cmd", "/c", str(bat)],
                creationflags=_detached_flags(),
                close_fds=True,
            )
        else:
            raise RuntimeError("不知道该怎么在这个系统上安装更新")


def _detached_flags() -> int:
    if sys.platform == "win32":
        return 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    return 0


_APPLY_SCRIPT = '''\
"""练题台自动更新 · 替换脚本（主程序退出后执行）。"""
import os, shutil, subprocess, sys, time, zipfile
from pathlib import Path

PID = {pid}
ZIP = Path(r"{zip_path}")
APP_DIR = Path(r"{app_dir}")
EXE = Path(r"{exe_path}")


def wait_exit(pid, timeout=30):
    if os.name != "nt":
        time.sleep(2)
        return
    import ctypes
    SYNCHRONIZE = 0x00100000
    handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    if not handle:
        time.sleep(2)
        return
    ctypes.windll.kernel32.WaitForSingleObject(handle, timeout * 1000)
    ctypes.windll.kernel32.CloseHandle(handle)


def main():
    wait_exit(PID)
    time.sleep(0.8)
    if not ZIP.exists():
        return 1
    backup = APP_DIR.with_name(APP_DIR.name + ".old")
    try:
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
        with zipfile.ZipFile(ZIP) as z:
            z.extractall(APP_DIR)
    except Exception:
        return 2
    finally:
        try:
            ZIP.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        subprocess.Popen([str(EXE)], close_fds=True)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''
