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
"""改版本号。

用法：
    py scripts/bump.py 0.2.0        # 指定版本
    py scripts/bump.py patch        # 0.1.0 -> 0.1.1
    py scripts/bump.py minor        # 0.1.1 -> 0.2.0
    py scripts/bump.py major        # 0.2.0 -> 1.0.0
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT = ROOT / "app" / "__init__.py"

PATTERN = re.compile(r'__version__\s*=\s*"([^"]+)"')


def current() -> str:
    m = PATTERN.search(INIT.read_text(encoding="utf-8"))
    if not m:
        raise SystemExit("app/__init__.py 里找不到 __version__")
    return m.group(1)


def bump(kind: str, cur: str) -> str:
    parts = [int(x) for x in cur.split(".") if x.isdigit()]
    while len(parts) < 3:
        parts.append(0)
    if kind == "major":
        parts = [parts[0] + 1, 0, 0]
    elif kind == "minor":
        parts = [parts[0], parts[1] + 1, 0]
    elif kind == "patch":
        parts = [parts[0], parts[1], parts[2] + 1]
    else:
        return kind
    return ".".join(str(p) for p in parts)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        print(f"当前版本 {current()}")
        return 1

    arg = sys.argv[1]
    cur = current()
    new = bump(arg, cur)

    if new == cur:
        print("版本没变")
        return 0

    text = INIT.read_text(encoding="utf-8")
    text = PATTERN.sub(f'__version__ = "{new}"', text, count=1)
    INIT.write_text(text, encoding="utf-8")
    print(f"{cur} -> {new}")
    print(f"记得提交并打 tag：git tag v{new} && git push --tags")
    return 0


if __name__ == "__main__":
    sys.exit(main())
