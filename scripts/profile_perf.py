"""性能剖析：内存与刷新耗时。

用法：
    py scripts/profile_perf.py                # 用假数据，造 5000 条提交
    py scripts/profile_perf.py --db <路径>     # 用真实数据库
"""

from __future__ import annotations

import argparse
import gc
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.pop("QT_QPA_PLATFORM", None)


def rss_mb() -> float:
    """当前进程的常驻内存（MB）。

    之前用 ctypes 调 GetProcessMemoryInfo，结构体定义错了一直返回 -1。
    改用 tasklist 读，慢一点但准。
    """
    import subprocess

    try:
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {os.getpid()}", "/FO", "CSV", "/NH"],
            capture_output=True, timeout=10,
        ).stdout
        for line in out.decode("gbk", "replace").splitlines():
            parts = line.strip('"').split('","')
            if len(parts) >= 5:
                return int(parts[4].replace(",", "").replace(" K", "")) / 1024
    except Exception:  # noqa: BLE001
        pass
    return -1


def seed_data(store) -> None:
    """造一批接近真实规模的数据。"""
    from app.core.models import Contest, Problem, Submission

    now = int(time.time())

    subs = []
    for i in range(5000):
        subs.append(Submission(
            oj="luogu" if i % 3 == 0 else "codeforces",
            local_id=f"P{1000 + i % 800}" if i % 3 == 0 else f"{1800 + i % 300}{chr(65 + i % 6)}",
            verdict=["AC", "WA", "TLE", "RE"][i % 4],
            submitted_at=now - i * 600,
        ))
    store.add_submissions(subs)

    probs = [
        Problem(pid=f"luogu-P{1000 + i}", oj="luogu", local_id=f"P{1000 + i}",
                title=f"题目 {i}", difficulty="普及-",
                tags=["模拟", "数学", "字符串"][: 1 + i % 3])
        for i in range(800)
    ]
    for p in probs:
        store.upsert_problem(p)

    contests = [
        Contest(oj="luogu" if i % 2 == 0 else "codeforces",
                contest_id=str(3000 + i),
                name=f"测试比赛 {i}", start_time=now + i * 3600,
                duration_seconds=7200, rated=True, kind="Div.2",
                problem_count=5)
        for i in range(60)
    ]
    store.upsert_contests(contests)

    store.upsert_cf_ratings([
        {"contestId": 5000 + i, "contestName": f"R{i}",
         "oldRating": 1200 + i * 30, "newRating": 1230 + i * 30,
         "rank": 2000 - i * 50,
         "ratingUpdateTimeSeconds": now - (60 - i) * 86400 * 7}
        for i in range(40)
    ])

    tid = store.create_training("测试题单", "这是用来压测的", "按书")
    store.add_training_items(tid, probs[:200])
    store.refresh_training_verdicts(tid)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="")
    args = ap.parse_args()

    from PySide6 import QtWebEngineWidgets  # noqa: F401
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    app = QApplication(sys.argv)

    from app.storage.store import Store

    if args.db:
        db = Path(args.db)
    else:
        db = Path(tempfile.mkdtemp()) / "perf.db"

    store = Store(db)
    if not args.db:
        print("造数据…")
        seed_data(store)

    print(f"数据库: {db}  ({db.stat().st_size / 1048576:.1f} MB)")
    print(f"提交 {len(store.get_submissions())} 条")

    gc.collect()
    base = rss_mb()
    print(f"\n[基线] 只用 Store，未建窗口: {base:.0f} MB")

    from app.ui.state import AppState
    from app.ui.mainwindow import MainWindow

    state = AppState(store)
    win = MainWindow(state)
    win.resize(1280, 830)
    win.show()
    for _ in range(10):
        app.processEvents()
    gc.collect()
    after_win = rss_mb()
    print(f"[建窗口] {after_win:.0f} MB  (+{after_win - base:.0f})")

    print("\n[各页首次刷新]")
    for name in ["概览", "题单", "比赛", "弱点", "记录", "设置"]:
        before = rss_mb()
        t0 = time.perf_counter()
        win.switch_to(name)
        for _ in range(3):
            app.processEvents()
        dt = (time.perf_counter() - t0) * 1000
        gc.collect()
        after = rss_mb()
        flag = ""
        if dt > 300:
            flag += " 慢!"
        if after - before > 20:
            flag += " 吃内存!"
        print(f"  {name:4} {dt:7.0f} ms   {before:5.0f} -> {after:5.0f} MB{flag}")

    print("\n[来回切 10 轮，看内存有没有泄漏]")
    start_mem = rss_mb()
    for r in range(10):
        for name in ["概览", "题单", "比赛", "弱点", "记录"]:
            win.switch_to(name)
            for _ in range(2):
                app.processEvents()
    gc.collect()
    for _ in range(20):
        app.processEvents()
    end_mem = rss_mb()
    print(f"  起始 {start_mem:.0f} MB -> 结束 {end_mem:.0f} MB  "
          f"(+{end_mem - start_mem:.0f} MB)")
    if end_mem - start_mem > 50:
        print("  !! 疑似泄漏")

    # 控件总数
    from PySide6.QtWidgets import QWidget

    print("\n[控件数量]")
    for name, page in win._pages.items():
        n = len(page.findChildren(QWidget))
        print(f"  {name:4} {n:6}")

    total = len(win.findChildren(QWidget))
    print(f"  全窗口 {total}")

    win.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
