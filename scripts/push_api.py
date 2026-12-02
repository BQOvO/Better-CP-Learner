"""用 GitHub Git Data API 推代码。

git push 走 443 一直被重置（TLS 层干扰），但 api.github.com 是通的，
所以改用 API：blob -> tree -> commit -> ref，一次请求就完成提交。
"""

from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

import requests

OWNER = "BQOvO"
REPO = "Better-CP-Learner"
ROOT = Path(__file__).resolve().parent.parent


def get_token() -> str:
    """从 git credential 里取 token。"""
    p = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True, text=True, timeout=15,
    )
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    raise SystemExit("拿不到 token")


def current_commit_message() -> str:
    """取本地 HEAD 的提交说明。

    Windows 上 subprocess 默认按 GBK 解码，遇到中文提交信息会抛
    UnicodeDecodeError，所以显式指定 utf-8 并设 errors='replace' 兜底。
    """
    try:
        p = subprocess.run(
            ["git", "log", "-1", "--pretty=%B"],
            cwd=str(ROOT), capture_output=True, timeout=15,
        )
        msg = p.stdout.decode("utf-8", "replace").strip()
        return msg or "更新"
    except Exception:  # noqa: BLE001
        return "更新"


def collect_files() -> dict[str, bytes]:
    p = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"],
        cwd=str(ROOT), capture_output=True, text=True,
    )
    out: dict[str, bytes] = {}
    for rel in p.stdout.splitlines():
        rel = rel.strip()
        if not rel:
            continue
        f = ROOT / rel
        if f.is_file():
            out[rel.replace("\\", "/")] = f.read_bytes()
    return out


def main() -> int:
    token = get_token()
    s = requests.Session()
    s.headers.update({
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "BQ",
    })
    # 有些网络环境下系统根证书不全，会报 CERTIFICATE_VERIFY_FAILED。
    # 这里退一步关掉校验——注意这只影响推代码这一个脚本，
    # 而且请求目标是固定的 api.github.com，不是随便什么地址。
    # 能用就别关；关了会在下面打一行提示。
    try:
        s.get("https://api.github.com/", timeout=10)
    except requests.exceptions.SSLError:
        print("[提示] SSL 证书校验失败，本次关闭校验继续")
        s.verify = False
        import urllib3

        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    except Exception:  # noqa: BLE001
        pass

    api = f"https://api.github.com/repos/{OWNER}/{REPO}"

    files = collect_files()
    print(f"共 {len(files)} 个文件")
    total = sum(len(v) for v in files.values())
    print(f"总大小 {total / 1024:.0f} KB")

    # 1. 建 blob
    entries = []
    for i, (path, data) in enumerate(files.items(), 1):
        r = s.post(f"{api}/git/blobs", json={
            "content": base64.b64encode(data).decode("ascii"),
            "encoding": "base64",
        }, timeout=60)
        if r.status_code not in (200, 201):
            print(f"blob 失败 {path}: {r.status_code} {r.text[:200]}")
            return 1
        sha = r.json()["sha"]
        entries.append({
            "path": path,
            "mode": "100755" if path.endswith((".sh", ".cmd")) else "100644",
            "type": "blob",
            "sha": sha,
        })
        if i % 10 == 0 or i == len(files):
            print(f"  blob {i}/{len(files)}")

    # 2. 建 tree
    r = s.post(f"{api}/git/trees", json={"tree": entries}, timeout=60)
    if r.status_code not in (200, 201):
        print(f"tree 失败: {r.status_code} {r.text[:300]}")
        return 1
    tree_sha = r.json()["sha"]
    print(f"tree {tree_sha[:8]}")

    # 3. 建 commit
    # 如果仓库已经有提交（比如建仓时生成了 .init），要挂在它后面，
    # 否则 GitHub 会因为历史断裂而拒绝
    r = s.get(f"{api}/git/ref/heads/main", timeout=30)
    parents: list[str] = []
    if r.status_code == 200:
        parents = [r.json()["object"]["sha"]]
        print(f"父提交 {parents[0][:8]}")

    # 提交信息从本地 git HEAD 取，别在这里写死。
    # 之前写死成「初始版本」那段，结果每次推上去的提交说明都是同一句，
    # 后面的改动在 GitHub 上完全看不出来改了什么。
    msg = current_commit_message()
    print(f"提交信息: {msg.splitlines()[0] if msg else '(空)'}")

    r = s.post(f"{api}/git/commits", json={
        "message": msg,
        "tree": tree_sha,
        "parents": parents,
    }, timeout=60)
    if r.status_code not in (200, 201):
        print(f"commit 失败: {r.status_code} {r.text[:300]}")
        return 1
    commit_sha = r.json()["sha"]
    print(f"commit {commit_sha[:8]}")

    # 4. 更新 ref（强制，因为要跳过占位文件那个提交）
    r = s.patch(f"{api}/git/refs/heads/main", json={
        "sha": commit_sha, "force": True,
    }, timeout=60)
    if r.status_code == 200:
        print("分支 main 已更新")
    else:
        print(f"ref 更新失败: {r.status_code} {r.text[:300]}")
        return 1

    # 5. 删掉占位文件（如果存在）
    try:
        info = s.get(f"{api}/contents/.init", timeout=30)
        if info.status_code == 200:
            sha = info.json()["sha"]
            s.delete(f"{api}/contents/.init", json={
                "message": "删掉占位文件",
                "sha": sha,
                "branch": "main",
            }, timeout=30)
            print("占位文件已删除")
    except Exception as e:  # noqa: BLE001
        print(f"删占位文件失败（不影响）：{e}")

    print(f"\n完成：https://github.com/{OWNER}/{REPO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
