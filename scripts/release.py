"""发布：把打包好的 zip 传到 GitHub Release。

git push 走 443 会被重置，但 api.github.com 和上传接口是通的，
所以用 Releases API 上传附件。

用法：
    py scripts/release.py              # 用当前版本号
    py scripts/release.py --draft      # 存成草稿先看看
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import requests

OWNER = "BQOvO"
REPO = "Better-CP-Learner"
ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"


def read_version() -> str:
    for line in (ROOT / "app" / "__init__.py").read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__"):
            return line.split("=")[1].strip().strip('"').strip("'")
    return "0.0.0"


def get_token() -> str:
    p = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True, text=True, timeout=15,
    )
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    raise SystemExit("拿不到 token")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--notes", default="", help="更新说明")
    ap.add_argument("--notes-file", default="",
                    help="从文件读更新说明（多行 markdown 用这个，省得转义）")
    args = ap.parse_args()

    notes = args.notes
    if args.notes_file:
        from pathlib import Path as _P

        notes = _P(args.notes_file).read_text(encoding="utf-8")
    args.notes = notes

    version = read_version()
    zip_path = DIST / f"CPPLearner-{version}-windows-x64.zip"
    if not zip_path.exists():
        print(f"找不到发布包：{zip_path}")
        print("先跑 py scripts/build.py --release")
        return 1

    token = get_token()
    s = requests.Session()
    s.headers.update({
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "BQ",
    })
    # 网络环境证书不全时会报 SSLError，退一步关掉校验
    try:
        s.get("https://api.github.com/", timeout=10)
    except requests.exceptions.SSLError:
        print("[提示] SSL 证书校验失败，本次关闭校验继续")
        s.verify = False
        import urllib3

        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    except Exception:
        pass

    api = f"https://api.github.com/repos/{OWNER}/{REPO}"
    tag = f"v{version}"

    # 已经有这个 tag 的 release 吗
    r = s.get(f"{api}/releases/tags/{tag}", timeout=30)
    if r.status_code == 200:
        rel = r.json()
        print(f"Release {tag} 已存在，往上面加附件")
        upload_url = rel["upload_url"].split("{")[0]
        rel_id = rel["id"]
    else:
        body = args.notes or (
            f"## 练题台 {version}\n\n"
            f"首次发布。\n\n"
            f"### 怎么用\n\n"
            f"1. 下载下面的 `CPPLearner-{version}-windows-x64.zip`\n"
            f"2. 解压到任意目录\n"
            f"3. 双击 `CPPLearner.exe`\n\n"
            f"不用装 Python。第一次用先去「设置」填 CF 用户名、登录洛谷。\n"
        )
        payload = {
            "tag_name": tag,
            "name": f"练题台 {version}",
            "body": body,
            "draft": args.draft,
            "prerelease": False,
        }
        r = s.post(f"{api}/releases", json=payload, timeout=60)
        if r.status_code not in (200, 201):
            print(f"建 Release 失败: {r.status_code} {r.text[:300]}")
            return 1
        rel = r.json()
        upload_url = rel["upload_url"].split("{")[0]
        rel_id = rel["id"]
        print(f"Release 已创建：{rel.get('html_url', '')}")

    # 上传附件
    url = f"{upload_url}?name={zip_path.name}"
    size_mb = zip_path.stat().st_size / 1048576
    print(f"上传 {zip_path.name}（{size_mb:.1f} MB）…")
    with open(zip_path, "rb") as f:
        r = s.post(
            url,
            data=f,
            headers={
                "Content-Type": "application/zip",
                "Content-Length": str(zip_path.stat().st_size),
            },
            timeout=600,
        )
    if r.status_code not in (200, 201):
        print(f"上传失败: {r.status_code} {r.text[:300]}")
        return 1

    asset = r.json()
    print(f"上传成功：{asset['name']}  {asset['size'] / 1048576:.1f} MB")
    print(f"下载地址：{asset['browser_download_url']}")
    print(f"Release 页面：https://github.com/{OWNER}/{REPO}/releases/tag/{tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
