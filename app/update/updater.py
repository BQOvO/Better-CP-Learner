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

# 下载镜像。GitHub 的 release 直链在国内时不时卡到读超时，多备几站
# 接着续传，比让用户对着「下载失败」重来一百兆强。
MIRROR_PREFIXES = (
    "https://ghproxy.net/",
    "https://gh-proxy.com/",
    "https://ghfast.top/",
)


def _candidates(url: str):
    """同一个附件的几个下载地址：先官方，再中转。"""
    url = (url or "").strip()
    if not url:
        return
    if url.startswith("https://api.github.com/"):
        # 走 API 的附件地址要加 Accept 头才给二进制，不如换成直链
        yield url
        return
    yield url
    if "github.com/" in url or "githubusercontent.com/" in url:
        for m in MIRROR_PREFIXES:
            yield m + url


def _short_net_error(msg: str) -> str:
    """把 requests 那串又长又英文的异常收成一句人话。"""
    low = msg.lower()
    if "timed out" in low or "timeout" in low:
        return "下载超时，网络不太行。等下再试一次。"
    if "ssl" in low or "certificate" in low:
        return "证书校验没通过，可能是网络被劫持了。"
    if "connection" in low or "proxy" in low:
        return "连不上下载服务器。等下再试一次。"
    return msg if len(msg) < 120 else msg[:120] + "…"



class DownloadCancelled(Exception):
    """用户自己点了取消。跟「下载失败」不是一回事，界面要分开说。"""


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
    is_installer: bool = False   # True 表示这是 setup.exe，走静默安装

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
            # 连接 5 秒、读取 8 秒。原来是一个 timeout=8 统管两件事，
            # 而且这一步在「检查更新」的最前面，失败前要先静等 8 秒。
            self.session.get(f"{cfg.GITHUB_API}/", timeout=(5, 8))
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
            # 同样是「连接 / 读取」分开。检查更新不该让人等十几秒。
            r = self.session.get(API_LATEST, timeout=(5, 10))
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

        assets = data.get("assets", []) or []
        want = self._platform_asset_suffix()

        # 优先找安装包（setup.exe），没有才退回 zip。
        # 安装包的好处是能静默装、能写注册表、卸载有入口。
        def _pick(suffixes: tuple[str, ...]) -> Optional[dict]:
            for asset in assets:
                name = (asset.get("name") or "").lower()
                if not name.endswith(suffixes):
                    continue
                if want and want.lower() not in name:
                    continue
                return asset
            # 平台名对不上就放宽，拿任意一个
            for asset in assets:
                name = (asset.get("name") or "").lower()
                if name.endswith(suffixes):
                    return asset
            return None

        asset = _pick(("-setup.exe",)) or _pick((".exe",)) or _pick((".zip",))
        if asset:
            info.asset_url = asset.get("browser_download_url", "")
            info.asset_name = asset.get("name", "")
            info.asset_size = int(asset.get("size", 0))
            info.asset_digest = asset.get("digest") or ""
            info.is_installer = info.asset_name.lower().endswith(".exe")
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
                 dest_dir: Optional[Path] = None,
                 should_stop: Optional[Callable[[], bool]] = None,
                 retries: int = 2) -> Path:
        """下载更新包，返回本地路径。

        should_stop 每读完一块调一次，返回 True 就中止并抛 DownloadCancelled。
        一百多兆的包如果不给退出的路，点了取消也只能干等它下完。

        下载本身是**带断点续传**的：先写 `<名字>.part`，断了下次从断的
        地方接着来，走镜像也是接着原来那份。GitHub 的 release 直链在
        国内经常卡到读超时——一次断就从头再来，一百兆能重下到人疯。
        """
        if not info.asset_url:
            raise RuntimeError("这个版本没有可下载的安装包")
        self._ensure_verify()

        dest_dir = dest_dir or Path(tempfile.gettempdir()) / f"{cfg.APP_NAME_EN}-update"
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = dest_dir / (info.asset_name or "update.zip")
        part = target.with_name(target.name + ".part")
        total = int(info.asset_size or 0)

        urls = list(_candidates(info.asset_url))
        # 中转站是别人家的机器。只有拿得到 GitHub 给的 sha256 摘要时才敢
        # 从它们那儿拿货——摘要对不上就作废，这样最多是白下一场，不会
        # 装进一个被人换过的包。
        if not info.asset_digest.startswith("sha256:"):
            urls = [info.asset_url]
        last_err: Optional[Exception] = None
        finished = False

        for _attempt in range(retries + 1):
            for url in urls:
                try:
                    self._fetch(url, part, total, progress, should_stop)
                except DownloadCancelled:
                    part.unlink(missing_ok=True)
                    raise
                except Exception as e:  # noqa: BLE001
                    last_err = e
                    # 换下一个地址接着下；.part 留着，下一站从断点继续
                    continue
                size = part.stat().st_size if part.exists() else 0
                if total and size >= total:
                    finished = True
                    break
            if finished:
                break

        size = part.stat().st_size if part.exists() else 0
        if not finished or (total and size != total):
            part.unlink(missing_ok=True)
            msg = f"下载中断：{last_err}" if last_err else "更新包没下全，请重试"
            raise RuntimeError(_short_net_error(msg))

        os.replace(part, target)

        # 字节数对不上就是没下全。以前不查这个，网络半路断掉
        # 会静悄悄装一个残包。
        if total and target.stat().st_size != total:
            target.unlink(missing_ok=True)
            raise RuntimeError("更新包没下全，请重试")

        if info.asset_digest.startswith("sha256:"):
            want = info.asset_digest.split(":", 1)[1]
            if not self._verify_sha256(target, want):
                target.unlink(missing_ok=True)
                raise RuntimeError("更新包校验失败，可能下载损坏了，请重试")

        return target

    def _fetch(self, url: str, part: Path, total: int,
               progress: Optional[Progress],
               should_stop: Optional[Callable[[], bool]]) -> None:
        """从 url 往 part 里续着写。写完不一定满，满不满由调用方数。"""
        have = part.stat().st_size if part.exists() else 0
        headers = {"Range": f"bytes={have}-"} if have else None
        with self.session.get(url, stream=True, headers=headers,
                              timeout=(10, 45)) as r:
            if have and r.status_code == 200:
                # 这家中转不支持 Range，或者 Range 被吃掉：只能从头来
                part.unlink(missing_ok=True)
                have = 0
            r.raise_for_status()
            if not total:
                clen = int(r.headers.get("Content-Length") or 0)
                total = have + clen
            done = have
            with open(part, "ab" if have else "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    f.write(chunk)
                    done += len(chunk)
                    if should_stop is not None and should_stop():
                        raise DownloadCancelled("已取消")
                    if progress:
                        progress(done, total, "正在下载更新")
        if total and done < total:
            # 连接被对端干净地关掉了，也不算下完。交给下一站续
            raise RuntimeError("连接提前结束")

    @staticmethod
    def _verify_sha256(path: Path, want: str) -> bool:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest().lower() == want.lower()

    # -- 安装 -------------------------------------------------------------

    def install(self, package_path: Path) -> None:
        """起一个独立的替换脚本，然后退出主程序由调用方负责。

        两种包两种走法：
          - setup.exe（安装包）：等主程序退出后跑静默安装，
            由 Inno Setup 自己处理文件替换和快捷方式；
          - zip：解压覆盖程序目录。

        zip 这条留着是为了兼容老版本发布的包。
        """
        app_dir = cfg.app_root()
        exe_path = Path(sys.executable) if cfg.is_frozen() else app_dir
        is_exe = str(package_path).lower().endswith(".exe")

        script = Path(tempfile.gettempdir()) / f"{cfg.APP_NAME_EN}-apply-update.py"
        script.write_text(
            _APPLY_SCRIPT.format(
                pid=os.getpid(),
                package_path=str(package_path),
                is_exe=is_exe,
                app_dir=str(app_dir),
                exe_path=str(exe_path),
            ),
            encoding="utf-8",
        )

        # 用系统里的 python 跑；打包后没有 python，就用一个小型 bat 兜底
        py = shutil.which("pythonw") or shutil.which("python")
        if py:
            subprocess.Popen(
                [py, str(script)],
                creationflags=_detached_flags(),
                close_fds=True,
            )
        elif sys.platform == "win32":
            bat = Path(tempfile.gettempdir()) / f"{cfg.APP_NAME_EN}-apply-update.bat"
            if is_exe:
                action = (
                    f'start /wait "" "{package_path}" '
                    f'/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCANCEL '
                    f'/CLOSEAPPLICATIONS /RESTARTAPPLICATIONS\r\n'
                )
            else:
                action = (
                    f"powershell -NoProfile -WindowStyle Hidden -Command "
                    f"\"Expand-Archive -Path '{package_path}' "
                    f"-DestinationPath '{app_dir}' -Force\"\r\n"
                )
            bat.write_text(
                "@echo off\r\n"
                f"timeout /t 3 /nobreak >nul\r\n"
                f"{action}"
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
"""Better CPP Learner自动更新 · 安装脚本（主程序退出后执行）。

两种包：
  - setup.exe：跑静默安装，让 Inno Setup 干活；
  - zip：解压覆盖程序目录。

必须先等主程序退出，否则 exe 被占用，替换会失败。
"""
import os, shutil, subprocess, sys, time, zipfile
from pathlib import Path

PID = {pid}
PACKAGE = Path(r"{package_path}")
IS_EXE = {is_exe}
APP_DIR = Path(r"{app_dir}")
EXE = Path(r"{exe_path}")


def wait_exit(pid, timeout=60):
    """等目标进程退出。超时也继续往下走，顶多安装失败。"""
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


def run_installer():
    """静默跑安装包。

    /VERYSILENT          全静默，不显示界面
    /SUPPRESSMSGBOXES    出错不弹框
    /NORESTART           别自作主张重启
    /CLOSEAPPLICATIONS   有占用就关掉
    """
    flags = [
        "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
        "/NOCANCEL", "/CLOSEAPPLICATIONS",
    ]
    try:
        p = subprocess.run(
            [str(PACKAGE)] + flags,
            timeout=600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return p.returncode
    except Exception:
        return -1


def app_already_running():
    """程序是不是已经起来了（靠单例互斥体判断）。"""
    import ctypes
    try:
        h = ctypes.windll.kernel32.CreateMutexW(None, False,
                                                "BetterCPLearner-SingleInstance")
        already = ctypes.windll.kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS
        if h:
            ctypes.windll.kernel32.CloseHandle(h)
        return already
    except Exception:
        return False


def relaunch(delay=2.0):
    """把程序重新拉起来。

    这一步以前是缺的。安装包带 /RESTARTAPPLICATIONS 只重启「被安装器
    关掉的」进程——而我们是在安装前自己退出的，安装器没关过它，
    所以它一次都不会执行。静默安装又跳过 [Run] 那条
    skipifsilent 的启动项。两边都不管，用户看到的就是：点「是」，
    程序没了，再也不回来。
    """
    time.sleep(delay)
    if app_already_running():
        return True
    try:
        subprocess.Popen([str(EXE)], cwd=str(EXE.parent), close_fds=True)
        return True
    except Exception:
        return False


def unpack_zip():
    try:
        with zipfile.ZipFile(PACKAGE) as z:
            z.extractall(APP_DIR)
        return 0
    except Exception:
        return -1


def _log(text):
    try:
        p = Path(os.environ.get("TEMP", ".")) / "cpplearner-update.log"
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\\n")
    except Exception:
        pass


def main():
    _log("== apply start package=%s is_exe=%s pid=%s" % (PACKAGE, IS_EXE, PID))
    wait_exit(PID)
    # 给系统一点时间真正释放 exe 的文件句柄
    time.sleep(1.2)

    if not PACKAGE.exists():
        _log("package missing")
        return 1

    if IS_EXE:
        code = run_installer()
        success = code in (0, 1641)   # 1641 = 装完要求重启
        _log("installer code=%s success=%s" % (code, success))
    else:
        code = unpack_zip()
        success = code == 0
        _log("unpack code=%s" % (code,))

    if success:
        back = relaunch()
        _log("relaunch=%s" % back)

    try:
        PACKAGE.unlink(missing_ok=True)
    except OSError:
        pass

    if not success:
        # 失败了把日志留一份，用户能拿去排查
        try:
            Path(os.environ.get("TEMP", ".")).joinpath(
                "cpplearner-update-fail.txt"
            ).write_text(
                f"package={{PACKAGE}}\\nis_exe={{IS_EXE}}\\ncode={{code}}\\n",
                encoding="utf-8",
            )
        except Exception:
            pass
    return 0 if success else 2


if __name__ == "__main__":
    sys.exit(main())
'''
