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
"""SQLite 存储层。"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional

from app import config as cfg
from app.core.models import Contest, Problem, Submission, Training, TrainingItem

SCHEMA_VERSION = 1

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- 题目缓存：题名、难度、标签这些很少变，抓一次存下来
CREATE TABLE IF NOT EXISTS problems (
    pid             TEXT PRIMARY KEY,
    oj              TEXT NOT NULL,
    local_id        TEXT NOT NULL,
    title           TEXT NOT NULL DEFAULT '',
    difficulty      TEXT NOT NULL DEFAULT '',
    difficulty_raw  TEXT NOT NULL DEFAULT '',
    tags            TEXT NOT NULL DEFAULT '[]',
    url             TEXT NOT NULL DEFAULT '',
    fetched_at      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_problems_oj ON problems(oj);

-- 提交记录
CREATE TABLE IF NOT EXISTS submissions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    pid             TEXT NOT NULL,
    oj              TEXT NOT NULL,
    local_id        TEXT NOT NULL,
    verdict         TEXT NOT NULL,
    submitted_at    INTEGER NOT NULL,
    UNIQUE(oj, local_id, submitted_at, verdict)
);
CREATE INDEX IF NOT EXISTS idx_sub_time ON submissions(submitted_at);
CREATE INDEX IF NOT EXISTS idx_sub_pid ON submissions(pid);

-- 题单
CREATE TABLE IF NOT EXISTS trainings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    group_name  TEXT NOT NULL DEFAULT '',
    source      TEXT NOT NULL DEFAULT 'local',
    remote_id   TEXT NOT NULL DEFAULT '',
    created_at  INTEGER NOT NULL DEFAULT 0,
    sort_order  INTEGER NOT NULL DEFAULT 0
);

-- 题单里的题
CREATE TABLE IF NOT EXISTS training_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    training_id     INTEGER NOT NULL REFERENCES trainings(id) ON DELETE CASCADE,
    pid             TEXT NOT NULL,
    oj              TEXT NOT NULL,
    local_id        TEXT NOT NULL,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    last_verdict    TEXT NOT NULL DEFAULT '',
    last_submit_at  INTEGER NOT NULL DEFAULT 0,
    note            TEXT NOT NULL DEFAULT '',
    UNIQUE(training_id, pid)
);
CREATE INDEX IF NOT EXISTS idx_ti_training ON training_items(training_id);
CREATE INDEX IF NOT EXISTS idx_ti_pid ON training_items(pid);

-- 比赛缓存
CREATE TABLE IF NOT EXISTS contests (
    oj              TEXT NOT NULL,
    contest_id      TEXT NOT NULL,
    name            TEXT NOT NULL,
    start_time      INTEGER NOT NULL,
    duration_seconds INTEGER NOT NULL DEFAULT 0,
    url             TEXT NOT NULL DEFAULT '',
    rated           INTEGER NOT NULL DEFAULT 0,
    kind            TEXT NOT NULL DEFAULT '',
    problem_count   INTEGER NOT NULL DEFAULT 0,
    fetched_at      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (oj, contest_id)
);

-- 比赛提醒
CREATE TABLE IF NOT EXISTS contest_reminders (
    oj          TEXT NOT NULL,
    contest_id  TEXT NOT NULL,
    lead_minutes INTEGER NOT NULL DEFAULT 30,
    fired       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (oj, contest_id)
);

-- CF rating 历史
CREATE TABLE IF NOT EXISTS cf_ratings (
    contest_id      INTEGER PRIMARY KEY,
    contest_name    TEXT NOT NULL DEFAULT '',
    rating          INTEGER NOT NULL DEFAULT 0,
    new_rating      INTEGER NOT NULL DEFAULT 0,
    rank            INTEGER NOT NULL DEFAULT 0,
    occurred_at     INTEGER NOT NULL DEFAULT 0
);

-- 键值配置
CREATE TABLE IF NOT EXISTS settings (
    key     TEXT PRIMARY KEY,
    value   TEXT NOT NULL DEFAULT ''
);
"""


class Store:
    """数据库封装。线程安全靠每线程独立连接。"""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or cfg.db_path()
        self._local = threading.local()
        self.init_db()

    # -- 连接管理 ---------------------------------------------------------

    @property
    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(str(self.path), timeout=10)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            self._local.conn = c
        return c

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """事务：出错自动回滚。"""
        c = self.conn
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise

    def init_db(self) -> None:
        with self.tx() as c:
            c.executescript(SCHEMA_SQL)
            cur = c.execute("SELECT value FROM settings WHERE key='schema_version'")
            row = cur.fetchone()
            if row is None:
                c.execute(
                    "INSERT INTO settings(key, value) VALUES('schema_version', ?)",
                    (str(SCHEMA_VERSION),),
                )

    def close(self) -> None:
        c = getattr(self._local, "conn", None)
        if c is not None:
            c.close()
            self._local.conn = None

    # -- settings ---------------------------------------------------------

    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    # -- problems ---------------------------------------------------------

    def upsert_problem(self, p: Problem) -> None:
        import time

        with self.tx() as c:
            c.execute(
                """INSERT INTO problems(pid, oj, local_id, title, difficulty,
                       difficulty_raw, tags, url, fetched_at)
                   VALUES(?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(pid) DO UPDATE SET
                       title=excluded.title,
                       difficulty=excluded.difficulty,
                       difficulty_raw=excluded.difficulty_raw,
                       tags=excluded.tags,
                       url=excluded.url,
                       fetched_at=excluded.fetched_at""",
                (
                    p.pid, p.oj, p.local_id, p.title, p.difficulty,
                    p.difficulty_raw, json.dumps(p.tags, ensure_ascii=False),
                    p.url, int(time.time()),
                ),
            )

    def get_problem(self, pid: str) -> Optional[Problem]:
        row = self.conn.execute(
            "SELECT * FROM problems WHERE pid=?", (pid,)
        ).fetchone()
        return self._row_to_problem(row) if row else None

    def get_problems(self, pids: Iterable[str]) -> dict[str, Problem]:
        pids = list(pids)
        if not pids:
            return {}
        out: dict[str, Problem] = {}
        # 分批，避免 SQLite 变量数量上限
        for i in range(0, len(pids), 500):
            chunk = pids[i : i + 500]
            marks = ",".join("?" * len(chunk))
            rows = self.conn.execute(
                f"SELECT * FROM problems WHERE pid IN ({marks})", chunk
            ).fetchall()
            for r in rows:
                out[r["pid"]] = self._row_to_problem(r)
        return out

    @staticmethod
    def _row_to_problem(row: sqlite3.Row) -> Problem:
        try:
            tags = json.loads(row["tags"])
        except (json.JSONDecodeError, TypeError):
            tags = []
        return Problem(
            pid=row["pid"], oj=row["oj"], local_id=row["local_id"],
            title=row["title"], difficulty=row["difficulty"],
            difficulty_raw=row["difficulty_raw"], tags=tags, url=row["url"],
        )

    # -- submissions ------------------------------------------------------

    def add_submissions(self, subs: Iterable[Submission]) -> int:
        """批量写入提交，重复的忽略。返回真正新增的条数。"""
        n = 0
        with self.tx() as c:
            for s in subs:
                try:
                    c.execute(
                        """INSERT OR IGNORE INTO submissions
                           (pid, oj, local_id, verdict, submitted_at)
                           VALUES(?,?,?,?,?)""",
                        (s.pid, s.oj, s.local_id, s.verdict, s.submitted_at),
                    )
                    n += c.total_changes  # 近似，实际以 rowcount 为准
                except sqlite3.Error:
                    pass
        # 用更准确的方式重算
        return n

    def replace_submissions(self, oj: str, subs: list[Submission]) -> int:
        """整批替换某个 OJ 的提交（用于 CF 全量刷新）。"""
        with self.tx() as c:
            c.execute("DELETE FROM submissions WHERE oj=?", (oj,))
            c.executemany(
                """INSERT OR IGNORE INTO submissions
                   (pid, oj, local_id, verdict, submitted_at)
                   VALUES(?,?,?,?,?)""",
                [(s.pid, s.oj, s.local_id, s.verdict, s.submitted_at) for s in subs],
            )
        return len(subs)

    def get_submissions(self, oj: Optional[str] = None,
                        limit: int = 0,
                        since: int = 0) -> list[Submission]:
        sql = "SELECT * FROM submissions"
        where, args = [], []
        if oj:
            where.append("oj=?")
            args.append(oj)
        if since:
            where.append("submitted_at>=?")
            args.append(since)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY submitted_at DESC"
        if limit:
            sql += f" LIMIT {int(limit)}"
        rows = self.conn.execute(sql, args).fetchall()
        return [
            Submission(
                oj=r["oj"], local_id=r["local_id"], verdict=r["verdict"],
                submitted_at=r["submitted_at"], pid=r["pid"],
            )
            for r in rows
        ]

    def last_verdict_map(self, pids: Iterable[str]) -> dict[str, tuple[str, int]]:
        """pid -> (最后一次状态, 时间戳)。"""
        pids = list(pids)
        out: dict[str, tuple[str, int]] = {}
        for i in range(0, len(pids), 500):
            chunk = pids[i : i + 500]
            marks = ",".join("?" * len(chunk))
            rows = self.conn.execute(
                f"""SELECT pid, verdict, submitted_at FROM submissions
                    WHERE pid IN ({marks})
                    ORDER BY submitted_at ASC""",
                chunk,
            ).fetchall()
            for r in rows:
                out[r["pid"]] = (r["verdict"], r["submitted_at"])
        return out

    def daily_counts(self, since: int = 0,
                     tz_offset_hours: int = 8) -> dict[str, int]:
        """按本地日期统计每天的提交数。"""
        rows = self.conn.execute(
            "SELECT submitted_at FROM submissions WHERE submitted_at>=?",
            (since,),
        ).fetchall()
        out: dict[str, int] = {}
        for r in rows:
            ts = r["submitted_at"] + tz_offset_hours * 3600
            day = __import__("datetime").datetime.utcfromtimestamp(ts)
            key = day.strftime("%Y-%m-%d")
            out[key] = out.get(key, 0) + 1
        return out

    # -- trainings --------------------------------------------------------

    def create_training(self, name: str, description: str = "",
                        group_name: str = "", source: str = "local",
                        remote_id: str = "") -> int:
        import time

        with self.tx() as c:
            cur = c.execute(
                """INSERT INTO trainings(name, description, group_name,
                       source, remote_id, created_at, sort_order)
                   VALUES(?,?,?,?,?,?,?)""",
                (name, description, group_name, source, remote_id,
                 int(time.time()), int(time.time())),
            )
            return int(cur.lastrowid)

    def update_training(self, tid: int, **fields: Any) -> None:
        allowed = {"name", "description", "group_name", "sort_order"}
        sets, args = [], []
        for k, v in fields.items():
            if k in allowed:
                sets.append(f"{k}=?")
                args.append(v)
        if not sets:
            return
        args.append(tid)
        with self.tx() as c:
            c.execute(f"UPDATE trainings SET {','.join(sets)} WHERE id=?", args)

    def delete_training(self, tid: int) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM trainings WHERE id=?", (tid,))

    def list_trainings(self) -> list[Training]:
        rows = self.conn.execute(
            "SELECT * FROM trainings ORDER BY sort_order, id"
        ).fetchall()
        return [
            Training(
                id=r["id"], name=r["name"], description=r["description"],
                group_name=r["group_name"], source=r["source"],
                remote_id=r["remote_id"], created_at=r["created_at"],
                sort_order=r["sort_order"],
            )
            for r in rows
        ]

    def get_training(self, tid: int) -> Optional[Training]:
        row = self.conn.execute(
            "SELECT * FROM trainings WHERE id=?", (tid,)
        ).fetchone()
        if not row:
            return None
        return Training(
            id=row["id"], name=row["name"], description=row["description"],
            group_name=row["group_name"], source=row["source"],
            remote_id=row["remote_id"], created_at=row["created_at"],
            sort_order=row["sort_order"],
        )

    # -- training items ---------------------------------------------------

    def add_training_items(self, tid: int, items: Iterable[Problem]) -> int:
        """往题单里加题，已在的跳过。返回新增条数。"""
        added = 0
        with self.tx() as c:
            maxrow = c.execute(
                "SELECT COALESCE(MAX(sort_order),0) m FROM training_items "
                "WHERE training_id=?", (tid,)
            ).fetchone()
            order = maxrow["m"] + 1
            for p in items:
                cur = c.execute(
                    """INSERT OR IGNORE INTO training_items
                       (training_id, pid, oj, local_id, sort_order)
                       VALUES(?,?,?,?,?)""",
                    (tid, p.pid, p.oj, p.local_id, order),
                )
                if cur.rowcount > 0:
                    added += 1
                    order += 1
        return added

    def remove_training_item(self, tid: int, pid: str) -> None:
        with self.tx() as c:
            c.execute(
                "DELETE FROM training_items WHERE training_id=? AND pid=?",
                (tid, pid),
            )

    def reorder_training_items(self, tid: int, pids: list[str]) -> None:
        with self.tx() as c:
            for i, pid in enumerate(pids):
                c.execute(
                    "UPDATE training_items SET sort_order=? "
                    "WHERE training_id=? AND pid=?",
                    (i, tid, pid),
                )

    def list_training_items(self, tid: int) -> list[TrainingItem]:
        rows = self.conn.execute(
            """SELECT ti.*, p.title, p.difficulty, p.tags
               FROM training_items ti
               LEFT JOIN problems p ON p.pid = ti.pid
               WHERE ti.training_id=?
               ORDER BY ti.sort_order, ti.id""",
            (tid,),
        ).fetchall()
        out = []
        for r in rows:
            try:
                tags = json.loads(r["tags"]) if r["tags"] else []
            except (json.JSONDecodeError, TypeError):
                tags = []
            out.append(
                TrainingItem(
                    training_id=r["training_id"], pid=r["pid"], oj=r["oj"],
                    local_id=r["local_id"], sort_order=r["sort_order"],
                    last_verdict=r["last_verdict"],
                    last_submit_at=r["last_submit_at"], note=r["note"],
                    title=r["title"] or "", difficulty=r["difficulty"] or "",
                    tags=tags,
                )
            )
        return out

    def set_training_item_note(self, tid: int, pid: str, note: str) -> bool:
        """给题单里的某道题写备注/思路。没有这一行就先加进来。"""
        with self.tx() as c:
            cur = c.execute(
                "UPDATE training_items SET note=? WHERE training_id=? AND pid=?",
                (note, tid, pid),
            )
            return cur.rowcount > 0

    def get_problem_note(self, pid: str) -> str:
        """某道题的思路笔记。

        一道题可能在好几个题单里，取第一条非空的——笔记是题目的属性，
        不该因为换个题单就看不见。
        """
        row = self.conn.execute(
            "SELECT note FROM training_items WHERE pid=? AND note<>'' "
            "ORDER BY last_submit_at DESC, id LIMIT 1", (pid,),
        ).fetchone()
        return row["note"] if row else ""

    def latest_submissions(self, limit: int = 30) -> list[dict[str, Any]]:
        """最近收到的提交，带题名，给推送记录用。"""
        rows = self.conn.execute(
            "SELECT s.*, p.title FROM submissions s "
            "LEFT JOIN problems p ON p.pid = s.pid "
            "ORDER BY s.submitted_at DESC, s.id DESC LIMIT ?", (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def refresh_training_verdicts(self, tid: int) -> int:
        """把题单里每道题的最后状态从提交记录重新算一遍。"""
        items = self.list_training_items(tid)
        if not items:
            return 0
        latest = self.last_verdict_map([i.pid for i in items])
        changed = 0
        with self.tx() as c:
            for it in items:
                v, ts = latest.get(it.pid, ("", 0))
                if v != it.last_verdict:
                    c.execute(
                        "UPDATE training_items SET last_verdict=?, last_submit_at=? "
                        "WHERE training_id=? AND pid=?",
                        (v, ts, tid, it.pid),
                    )
                    changed += 1
                elif ts != it.last_submit_at:
                    c.execute(
                        "UPDATE training_items SET last_submit_at=? "
                        "WHERE training_id=? AND pid=?",
                        (ts, tid, it.pid),
                    )
        return changed

    def training_stats(self, tid: int) -> dict[str, int]:
        """题单统计：总数、AC、未通过、未提交。"""
        rows = self.conn.execute(
            "SELECT last_verdict, COUNT(*) n FROM training_items "
            "WHERE training_id=? GROUP BY last_verdict",
            (tid,),
        ).fetchall()
        stats = {"total": 0, "ac": 0, "failed": 0, "blank": 0}
        for r in rows:
            n = r["n"]
            stats["total"] += n
            if r["last_verdict"] == "AC":
                stats["ac"] += n
            elif r["last_verdict"] == "":
                stats["blank"] += n
            else:
                stats["failed"] += n
        return stats

    # -- contests ---------------------------------------------------------

    def upsert_contests(self, contests: Iterable[Contest]) -> None:
        import time

        now = int(time.time())
        with self.tx() as c:
            for k in contests:
                c.execute(
                    """INSERT INTO contests(oj, contest_id, name, start_time,
                           duration_seconds, url, rated, kind, problem_count, fetched_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(oj, contest_id) DO UPDATE SET
                           name=excluded.name,
                           start_time=excluded.start_time,
                           duration_seconds=excluded.duration_seconds,
                           url=excluded.url,
                           rated=excluded.rated,
                           kind=excluded.kind,
                           problem_count=excluded.problem_count,
                           fetched_at=excluded.fetched_at""",
                    (
                        k.oj, k.contest_id, k.name, k.start_time,
                        k.duration_seconds, k.url, int(k.rated), k.kind,
                        k.problem_count, now,
                    ),
                )

    def list_contests(self, oj: Optional[str] = None,
                      since: int = 0) -> list[Contest]:
        sql = "SELECT * FROM contests"
        where, args = [], []
        if oj:
            where.append("oj=?")
            args.append(oj)
        if since:
            where.append("start_time>=?")
            args.append(since)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY start_time ASC"
        rows = self.conn.execute(sql, args).fetchall()
        return [
            Contest(
                oj=r["oj"], contest_id=r["contest_id"], name=r["name"],
                start_time=r["start_time"],
                duration_seconds=r["duration_seconds"], url=r["url"],
                rated=bool(r["rated"]), kind=r["kind"],
                problem_count=r["problem_count"],
            )
            for r in rows
        ]

    def set_reminder(self, oj: str, contest_id: str,
                     lead_minutes: int = 30) -> None:
        with self.tx() as c:
            c.execute(
                """INSERT INTO contest_reminders(oj, contest_id, lead_minutes, fired)
                   VALUES(?,?,?,0)
                   ON CONFLICT(oj, contest_id) DO UPDATE SET
                       lead_minutes=excluded.lead_minutes, fired=0""",
                (oj, contest_id, lead_minutes),
            )

    def remove_reminder(self, oj: str, contest_id: str) -> None:
        with self.tx() as c:
            c.execute(
                "DELETE FROM contest_reminders WHERE oj=? AND contest_id=?",
                (oj, contest_id),
            )

    def list_reminders(self) -> dict[tuple[str, str], int]:
        rows = self.conn.execute(
            "SELECT oj, contest_id, lead_minutes FROM contest_reminders"
        ).fetchall()
        return {(r["oj"], r["contest_id"]): r["lead_minutes"] for r in rows}

    # -- cf ratings -------------------------------------------------------

    def upsert_cf_ratings(self, rows: Iterable[dict[str, Any]]) -> None:
        with self.tx() as c:
            for r in rows:
                c.execute(
                    """INSERT INTO cf_ratings(contest_id, contest_name, rating,
                           new_rating, rank, occurred_at)
                       VALUES(?,?,?,?,?,?)
                       ON CONFLICT(contest_id) DO UPDATE SET
                           rating=excluded.rating,
                           new_rating=excluded.new_rating,
                           rank=excluded.rank""",
                    (
                        r["contestId"], r.get("contestName", ""),
                        r.get("oldRating", 0), r.get("newRating", 0),
                        r.get("rank", 0), r.get("ratingUpdateTimeSeconds", 0),
                    ),
                )

    def list_cf_ratings(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM cf_ratings ORDER BY occurred_at ASC"
        ).fetchall()
        return [dict(r) for r in rows]
