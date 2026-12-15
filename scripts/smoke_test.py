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
"""存储层冒烟测试：不连网络，只验证 schema 和基本读写。"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.models import Problem, Submission, Training  # noqa: E402
from app.core.parser import parse_input  # noqa: E402
from app.core.timeest import estimate_sessions, streak_days  # noqa: E402
from app.storage.store import Store  # noqa: E402

ok = 0
fail = 0


def check(name: str, cond: bool, extra: str = "") -> None:
    global ok, fail
    if cond:
        ok += 1
        print(f"  OK   {name}")
    else:
        fail += 1
        print(f"  FAIL {name} {extra}")


def main() -> int:
    tmp = Path(tempfile.mkdtemp()) / "test.db"
    store = Store(tmp)

    print("[1] 题目读写")
    p = Problem(pid="luogu-P1328", oj="luogu", local_id="P1328",
                title="生活大爆炸版石头剪刀布", difficulty="普及-",
                difficulty_raw="2", tags=["模拟", "打表"])
    store.upsert_problem(p)
    got = store.get_problem("luogu-P1328")
    check("题名", got is not None and got.title == "生活大爆炸版石头剪刀布")
    check("标签", got is not None and got.tags == ["模拟", "打表"])
    check("URL 自动生成", got is not None and "P1328" in got.url,
          got.url if got else "")

    print("[2] CF 题号 URL")
    p2 = Problem(pid="codeforces-1921C", oj="codeforces", local_id="1921C")
    check("CF URL 拆分", p2.url == "https://codeforces.com/problemset/problem/1921/C",
          p2.url)

    print("[3] 提交写入与去重")
    subs = [
        Submission("luogu", "P1328", "WA", 1000),
        Submission("luogu", "P1328", "AC", 2000),
        Submission("luogu", "P1328", "AC", 2000),  # 重复
    ]
    store.add_submissions(subs)
    allsubs = store.get_submissions()
    check("去重后 2 条", len(allsubs) == 2, f"实际 {len(allsubs)}")

    print("[4] 最后状态")
    m = store.last_verdict_map(["luogu-P1328"])
    check("最后是 AC", m.get("luogu-P1328", ("", 0))[0] == "AC", str(m))

    print("[5] 题单")
    tid = store.create_training("深基·第三章", "循环和边界", "按书")
    added = store.add_training_items(tid, [p, p2])
    check("加入 2 题", added == 2, f"实际 {added}")
    dup = store.add_training_items(tid, [p])
    check("重复加入被跳过", dup == 0, f"实际 {dup}")

    store.refresh_training_verdicts(tid)
    stats = store.training_stats(tid)
    check("统计 AC=1", stats["ac"] == 1, str(stats))
    check("统计 blank=1", stats["blank"] == 1, str(stats))
    check("统计 total=2", stats["total"] == 2, str(stats))

    print("[6] 题单删除级联")
    store.delete_training(tid)
    items = store.list_training_items(tid)
    check("级联删掉题目", len(items) == 0, f"剩 {len(items)}")

    print("[7] 解析粘贴文本")
    r = parse_input("P1328 P1055\nhttps://www.luogu.com.cn/problem/P1035\n1921C 1850F")
    check("认出洛谷 3 个", len(r.luogu_ids) == 3, str(r.luogu_ids))
    check("认出 CF 2 个", len(r.cf_ids) == 2, str(r.cf_ids))

    r2 = parse_input("https://www.luogu.com.cn/training/102")
    check("认出题单号", r2.training_ids == ["102"], str(r2.training_ids))

    print("[8] 时长推算")
    # 三条提交：0, 10分钟, 60分钟 -> 两段
    ts = [0, 600, 3600]
    s = estimate_sessions(ts)
    check("切成 2 段", len(s) == 2, f"实际 {len(s)}")

    print("[9] 连续天数")
    cur, longest = streak_days(["2026-11-01", "2026-11-02", "2026-11-03"])
    check("历史最长 3", longest == 3, f"实际 {longest}")

    print()
    print(f"通过 {ok}，失败 {fail}")
    store.close()
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
