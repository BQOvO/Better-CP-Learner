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
"""洛谷数据源。

洛谷没有公开 API。数据藏在页面里的
`<script id="lentille-context" type="application/json">...</script>` 这个块里。

实测（2026-12）各接口的真实结构，别再猜了：

题目页 /problem/<pid>
  data.problem.name        题名        <- 不是 title
  data.problem.difficulty  难度 1~7
  data.problem.tags        [1, 31, 83] <- 是 id 数组，不是对象数组
  未登录也能拿到这些，不需要 cookie

题单页 /training/<id>
  data.training.name / description
  data.training.problems   [{pid, name, difficulty, tags, ...}]
                            <- 条目直接在顶层，没有 problem 包一层

比赛列表 /contest/list
  data.contests.result[]   {id, name, startTime, endTime, ...}
                            <- 公开，不需要登录

提交记录 /record/list?user=<uid>
  必须登录，不带 cookie 返回 401
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Optional

import requests
from requests.cookies import RequestsCookieJar

from app import config as cfg
from app.core.models import Contest, Problem, Submission
from app.sources.http import get_text, make_session
from app.sources.luogu_tags import normalize_tags, tag_name_map

BASE = "https://www.luogu.com.cn"
HOST = "www.luogu.com.cn"

_LENTILLE_RE = re.compile(
    r'<script id="lentille-context" type="application/json">(.*?)</script>',
    re.DOTALL,
)

# 洛谷的反爬挑战脚本长这样（约 345 字节）：
#   <script>var _$xx=["\x64\x6f\x63..."];
#   window.open("/", "_self");
#   window[_$xx[0]].cookie="C3VK=138331; path=/; max-age=300;"</script>
# 意思是「先设这个 C3VK，再重新来一次」。requests 不会跑 JS，
# 所以得自己解析出来设上，再请求一遍。
_CHALLENGE_RE = re.compile(r'cookie="C3VK=([0-9a-fA-F]+)')
_CHALLENGE_MAX_LEN = 2000   # 挑战脚本很短，超过这个长度就不当它是挑战

# 洛谷判题状态码 -> 我们的四态
VERDICT_MAP = {
    12: "AC",
    7: "WA",
    6: "TLE",
    4: "MLE",
    5: "RE",
    3: "CE",
    2: "WA",    # Compiling
    1: "WA",    # Waiting
    14: "OLE",
    13: "PE",
}

STATUS_TEXT = {
    "AC": "Accepted",
    "WA": "Wrong Answer",
    "TLE": "Time Limit Exceeded",
    "MLE": "Memory Limit Exceeded",
    "RE": "Runtime Error",
    "CE": "Compile Error",
}


def extract_lentille(html: str) -> Optional[dict[str, Any]]:
    """从页面里抠出 lentille-context 那个 JSON。"""
    m = _LENTILLE_RE.search(html)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


def _difficulty(raw: Any) -> tuple[str, str]:
    """洛谷难度数字 -> (显示名, 原始值)。"""
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return "暂无评定", ""
    name, _ = cfg.LUOGU_DIFFICULTY.get(n, ("暂无评定", "#98a2b3"))
    return name, str(n)


def _problem_from_node(node: dict[str, Any]) -> Optional[Problem]:
    """把洛谷的题目节点（题目页和题单页共用同一套字段）转成 Problem。"""
    local_id = node.get("pid") or ""
    if not local_id:
        return None

    title = node.get("name") or node.get("title") or ""
    diff_text, diff_raw = _difficulty(node.get("difficulty"))
    tags = normalize_tags(node.get("tags"))
    return Problem(
        pid=f"luogu-{local_id}",
        oj="luogu",
        local_id=local_id,
        title=title,
        difficulty=diff_text,
        difficulty_raw=diff_raw,
        tags=tags,
    )


class LuoguSource:
    """洛谷抓取。cookie 由外部注入。"""

    def __init__(self, uid: str = "",
                 cookies: Optional[dict[str, str]] = None) -> None:
        self.uid = uid.strip()
        # 这一次真正在用的 C3VK。调用方可以把它存回去，省得下次冷启动
        # 拿着一份早就过期的值去撞第一堵墙。
        self.last_c3vk = ""
        # 验通过时顺手记下的真实 uid
        self.last_uid = ""
        # 调用方有没有给过凭据（跟「jar 里现在有没有」是两回事）
        self._given = False
        # 最近一次请求为什么失败，给调用方分辨「没权限」和「被风控」
        self.last_error = ""
        self.session: requests.Session = make_session({
            "Referer": f"{BASE}/",
        })
        if cookies:
            self.set_cookies(cookies)

    def set_cookies(self, cookies: dict[str, str]) -> None:
        for k, v in cookies.items():
            if not v:
                continue
            if k == "C3VK":
                # 洛谷自己是在 `www.luogu.com.cn`（主机域）下发的。
                # 如果我们写成 `.luogu.com.cn`，jar 里就会同时躺着两个
                # 同名 C3VK，Cookie 头里也是两项，服务端取哪个说不准。
                self.session.cookies.set(k, v, domain=HOST, path="/")
            else:
                self.session.cookies.set(k, v, domain=".luogu.com.cn")
        if cookies.get("__client_id"):
            self._given = True

    def set_uid(self, uid: str) -> None:
        self.uid = uid.strip()

    def has_auth(self) -> bool:
        """调用方**给过**凭据没有。

        不能用 jar 里有没有 __client_id 来判断：洛谷给每个访客都会下发一个，
        我们发一次请求 jar 里就有了。那样 has_auth 永远为真，
        check_login 也就永远说不出「还没登录」。
        """
        return self._given and bool(self.session.cookies.get("__client_id"))

    def is_guest(self) -> bool:
        """凭据是不是游客票。

        洛谷给每个没登录的访客也发 __client_id、并把 _uid 设成 "0"。
        所以「有 __client_id」根本不能说明登录过——这曾经让界面上
        一直显示「已登录」，同步却一条记录也拿不到。

        不知道 _uid 时返回 False（保守：别急着下结论，让 check_login 去问）。
        """
        uid = (self.session.cookies.get("_uid") or "").strip()
        return uid == "0"

    # -- 反爬挑战 ---------------------------------------------------------

    def get_html(self, path: str, params: Optional[dict] = None,
                 retries: int = 3) -> str:
        """带反爬挑战处理的 GET。

        洛谷有时候不直接给页面，而是返回一段 345 字节的脚本：

            <script>var _$x=["\\x64\\x6f\\x63..."];
            window.open("/", "_self");
            window[_$x[0]].cookie="C3VK=6e2b31; path=/; max-age=300;"</script>

        requests 不跑 JS，所以这里自己解析那个 C3VK、设进 session、重发。

        两个坑：
          1. 脚本里的 C3VK 只是「敲门用」的。第二遍真请求时洛谷会在响应头
             里再下发一个新的 C3VK，requests 会自己覆盖进 jar——最终生效的
             是那个，不是脚本里这个。所以每次设之前要先清掉旧的，不然 jar
             里会躺两个同名 C3VK，拼出来的 Cookie 头里也是两项。
          2. 重试用完要把最后一次的 html 返回出去，不能返回循环外那个
             第一遍的变量——不然调用方拿到的是挑战脚本本身。
        """
        url = path if path.startswith("http") else f"{BASE}{path}"
        html = ""

        for _ in range(retries + 1):
            html = get_text(self.session, url, params=params)

            # 页面够长就是正常内容
            if len(html) > _CHALLENGE_MAX_LEN:
                self._sync_c3vk_from_jar()
                return html

            # 短页面里找挑战
            m = _CHALLENGE_RE.search(html)
            if not m:
                # 不是挑战也不是正常页面（比如 401 的登录提示页），
                # 原样返回让调用方判断
                return html

            self._set_c3vk(m.group(1))
            # 挑战说过 C3VK 只管 5 分钟，中间隔一下，别连着打
            time.sleep(0.35)

        return html

    def _set_c3vk(self, value: str) -> None:
        """设 C3VK，把同名旧值全部清掉再放一个。

        requests 的 cookie jar 按 (domain, path, name) 存，同一个 C3VK
        写成 `.luogu.com.cn` 和 `www.luogu.com.cn` 算两条，Cookie 头里
        就出现两项：

            __client_id=...; C3VK=20e731; _uid=0; C3VK=20e732

        服务端取哪一项是不确定的。这里直接重建 jar，保证只剩一个。
        """
        jar = RequestsCookieJar()
        for c in self.session.cookies:
            if c.name != "C3VK":
                jar.set_cookie(c)
        jar.set("C3VK", value, domain=HOST, path="/")
        self.session.cookies = jar

    def _sync_c3vk_from_jar(self) -> None:
        """把 jar 里最新的 C3VK 记下来，存进设置供下次冷启动用。

        同一个 session 里洛谷已经换过好几轮 C3VK 了，存下来的那个
        下次启动基本一定过期。所以调用方拿到的是「这一次真正在用的」。"""
        for c in self.session.cookies:
            if c.name == "C3VK" and c.value:
                self.last_c3vk = c.value

    # -- 登录校验 ---------------------------------------------------------

    def check_login(self) -> tuple[bool, str]:
        """返回 (是否已登录, 说明)。

        判据是 lentille-context 里的 `user`：没登录时是 null，登录后才有
        uid 和 name。光看有没有 __client_id 不够——游客也有。
        """
        if not self.has_auth():
            return False, "还没登录洛谷"

        # 先看存着的那张票是不是游客的。洛谷给访客也发 _uid=0，
        # 这时候页面里的 user 是 null，再往下问就是一句笼统的
        # 「登录态无效」，很容易被当成「过期了」。
        if self.is_guest():
            return False, "存的是游客凭据（没真正登录过），要重新登一次"

        try:
            html = self.get_html(f"/")
        except Exception as e:  # noqa: BLE001
            return False, f"网络异常：{e}"

        self._sync_c3vk_from_jar()
        data = extract_lentille(html)
        if data is None:
            return False, "洛谷返回空壳页面，登录可能已过期"

        user = data.get("user")
        if not user:
            return False, "登录态无效，请重新登录"

        uid = str(user.get("uid") or "").strip()
        if not uid or uid == "0":
            # 拿到了 __client_id 但它是游客票
            return False, "这份凭据是游客的，得重新登录一次"

        self.last_uid = uid
        return True, user.get("name") or "已登录"

    def whoami(self) -> Optional[str]:
        """取当前登录用户的 uid。拿不到真实 uid 就返回 None。"""
        try:
            html = self.get_html(f"/")
        except Exception:  # noqa: BLE001
            return None
        data = extract_lentille(html)
        if not data:
            return None
        user = data.get("user")
        if not user:
            return None
        uid = str(user.get("uid") or "").strip()
        if not uid or uid == "0":
            return None
        return uid

    # -- 比赛 -------------------------------------------------------------

    def fetch_contests(self, pages: int = 3) -> list[Contest]:
        """比赛列表。公开，不需要登录。"""
        out: list[Contest] = []
        for page in range(1, pages + 1):
            try:
                html = self.get_html(f"/contest/list",
                                params={"page": page})
            except Exception:  # noqa: BLE001
                break
            data = extract_lentille(html)
            if not data:
                break
            block = ((data.get("data") or {}).get("contests") or {})
            results = block.get("result") or []
            if not results:
                break

            for row in results:
                start = int(row.get("startTime") or 0)
                end = int(row.get("endTime") or 0)
                out.append(Contest(
                    oj="luogu",
                    contest_id=str(row.get("id") or ""),
                    name=row.get("name") or "",
                    start_time=start,
                    duration_seconds=max(0, end - start),
                    url=f"{BASE}/contest/{row.get('id')}",
                    rated=bool(row.get("rated")),
                    kind=self._contest_kind(row),
                    problem_count=int(row.get("problemCount") or 0),
                ))

            total = block.get("count") or 0
            per = block.get("perPage") or 20
            if page * per >= total:
                break
        return out

    @staticmethod
    def _contest_kind(row: dict[str, Any]) -> str:
        name = row.get("name") or ""
        for tag in ("Div.4", "Div.3", "Div.2", "Div.1", "LGR", "GLR",
                    "入门赛", "基础赛", "月赛"):
            if tag in name:
                return tag
        host = row.get("host") or {}
        if host.get("id") == 1000:
            return "官方"
        return ""

    # -- 题单 -------------------------------------------------------------

    def fetch_training_list(self, category: str = "") -> list[dict[str, Any]]:
        """题单列表（公开）。"""
        params = {}
        if category:
            params["type"] = category
        html = self.get_html(f"/training/list", params=params)
        data = extract_lentille(html)
        if not data:
            return []
        block = ((data.get("data") or {}).get("trainings") or {})
        return block.get("result") or []

    def fetch_training_categories(self) -> list[dict[str, str]]:
        html = self.get_html(f"/training/list")
        data = extract_lentille(html)
        if not data:
            return []
        return (data.get("data") or {}).get("categories") or []

    def fetch_training(self, remote_id: str) -> Optional[dict[str, Any]]:
        """题单详情。"""
        try:
            html = self.get_html(f"/training/{remote_id}")
        except Exception:  # noqa: BLE001
            return None
        data = extract_lentille(html)
        if not data:
            return None
        return (data.get("data") or {}).get("training")

    def training_to_problems(self, training: dict[str, Any]) -> list[Problem]:
        """题单详情 -> Problem 列表。

        注意：条目直接在 problems[] 顶层，字段跟题目页的 problem 节点一样。
        """
        out: list[Problem] = []
        for row in training.get("problems") or []:
            # 两种形态都兜一下：直接是题目字段，或者包了一层 problem
            node = row.get("problem") if isinstance(row.get("problem"), dict) else row
            p = _problem_from_node(node)
            if p:
                out.append(p)
        return out

    # -- 题目 -------------------------------------------------------------

    def fetch_problem(self, local_id: str) -> Optional[Problem]:
        """单题详情。未登录也能拿到题名、难度、标签。

        拿不到时记一笔在 self.last_error 上（"401" / "风控" / "空壳"），
        调用方据此区分「这题本来就没权限」和「被风控拦了」——
        前者跳过就行，后者要停手。
        """
        self.last_error = ""
        try:
            html = self.get_html(f"/problem/{local_id}")
        except Exception as e:  # noqa: BLE001
            self.last_error = f"网络异常：{e}"
            return None

        data = extract_lentille(html)
        if not data:
            # 短页面 + 没 lentille：要么 401（没有权限），要么还在反爬
            if len(html) < _CHALLENGE_MAX_LEN:
                self.last_error = "401"
            else:
                self.last_error = "空壳"
            return None

        payload = data.get("data") or {}
        node = payload.get("problem")
        if not node:
            self.last_error = "无题目节点"
            return None

        p = _problem_from_node(node)
        if p is None:
            self.last_error = "题目节点解析失败"
            return None

        # 有些题的 name 是空的，退回 translations
        if not p.title:
            trans = payload.get("translations") or {}
            for lang in ("zh-CN", "zh", "en"):
                entry = trans.get(lang)
                if isinstance(entry, dict) and entry.get("title"):
                    p.title = entry["title"]
                    break
        return p

    def fetch_problems_batch(self, local_ids: list[str]) -> list[Problem]:
        """批量抓题。逐题请求，别并发太猛被限流。"""
        out: list[Problem] = []
        for lid in local_ids:
            p = self.fetch_problem(lid)
            if p:
                out.append(p)
        return out

    def fetch_problems_parallel(self, local_ids: list[str],
                                workers: int = 4,
                                interval: float = 0.12,
                                progress=None) -> list[Problem]:
        """并发抓题，但**限速**。

        为什么要并发：逐题串行一次 0.7 秒，300 道就是三分半，第一次
        同步基本等于卡死。4 路并发能压到一分钟内。

        为什么要限速：洛谷有风控，一股脑打过去会被拦（之前反爬挑战
        就是这么来的）。所以每个请求之间留 interval 秒，而且只用
        4 个线程——不追求极致速度，追求「不被封」。

        每个线程有自己的 session：requests.Session 不是线程安全的，
        共用会串 cookie。
        """
        import threading
        import time as _time
        from concurrent.futures import ThreadPoolExecutor, as_completed

        if not local_ids:
            return []

        total = len(local_ids)
        done = 0
        lock = threading.Lock()
        out: list[Problem] = []
        stop = threading.Event()
        # thread-local 必须建在**外面**：建在 work 里面的话每次调用都是
        # 新的，等于每个请求都要重新过一次反爬（实测 2.3 秒一次，
        # 30 道题反而比串行还慢一倍）。
        local = threading.local()

        # 连续「可疑失败」计数。401（这题没权限）不涨这个数——
        # 一屏里有几道受限题很正常，把它当风控会误判停手。
        suspicious = 0

        def work(lid: str) -> tuple[str, Optional[Problem], str]:
            if stop.is_set():
                return lid, None, "skipped"
            # 每个线程一个独立 session，避免 cookie 串台
            if not hasattr(local, "src"):
                local.src = LuoguSource()
                try:
                    local.src.get_html("/")     # 各自过一遍反爬，只一次
                except Exception:  # noqa: BLE001
                    pass
            try:
                _time.sleep(interval)
                p = local.src.fetch_problem(lid)
                return lid, p, ("" if p is not None else local.src.last_error)
            except Exception as e:  # noqa: BLE001
                return lid, None, f"异常 {e}"

        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {pool.submit(work, lid): lid for lid in local_ids}
            for fut in as_completed(futures):
                _lid, p, err = fut.result()
                with lock:
                    done += 1
                    if p:
                        out.append(p)
                        suspicious = 0
                    elif err == "401":
                        pass    # 这题没权限，跳过，不算风控
                    else:
                        suspicious += 1
                    if progress and (done % 5 == 0 or done == total):
                        progress(done, total)
                    if suspicious >= 12 and not out:
                        stop.set()

        return out

    # -- 打卡 -------------------------------------------------------------

    def fetch_checkin_days(self, uid: str = "") -> dict[str, int]:
        """洛谷自己的打卡记录：{日期: 通过题数}。

        用户主页的 `dailyCounts` 就是它：`{日期: [提交数, 通过数]}`。
        这是洛谷认的「哪天刷了题」，用它比本地按提交时间戳推更准——
        洛谷那边可能还有纸面练习、别的 OJ 的记录也在里面。
        """
        target = (uid or self.uid).strip()
        if not target:
            return {}
        try:
            html = self.get_html(f"/user/{target}")
        except Exception:  # noqa: BLE001
            return {}
        data = extract_lentille(html)
        if not data:
            return {}
        raw = (data.get("data") or {}).get("dailyCounts") or {}

        out: dict[str, int] = {}
        if isinstance(raw, dict):
            for day, pair in raw.items():
                n = 0
                if isinstance(pair, list) and len(pair) >= 2:
                    # [提交数, 通过数]，取通过数
                    try:
                        n = int(pair[1])
                    except (TypeError, ValueError):
                        n = 0
                elif isinstance(pair, (int, float)):
                    n = int(pair)
                if day:
                    out[str(day)] = n
        return out

    # -- 提交 -------------------------------------------------------------

    def fetch_recent(self, since_ts: int = 0, pages: int = 2) -> list[Submission]:
        """只拉最近几页，用于高频轮询。

        全量是 30 页，每 10 秒跑一次不现实（而且容易被风控）。
        这里只翻前两页，碰到比 since_ts 更早的就停。
        """
        if not self.has_auth():
            return []
        if not self.uid:
            self.uid = self.whoami() or ""
        if not self.uid:
            return []

        out: list[Submission] = []
        for page in range(1, pages + 1):
            try:
                html = self.get_html(
                    f"/record/list",
                    params={"page": page, "user": self.uid},
                )
            except Exception:  # noqa: BLE001
                break

            data = extract_lentille(html)
            if not data:
                break
            block = ((data.get("data") or {}).get("records") or {})
            rows = block.get("result") or []
            if not rows:
                break

            oldest_on_page = None
            for row in rows:
                ts = int(row.get("submitTime") or 0)
                if oldest_on_page is None or ts < oldest_on_page:
                    oldest_on_page = ts
                if since_ts and ts <= since_ts:
                    continue
                prob = row.get("problem") or {}
                local_id = prob.get("pid") or ""
                if not local_id:
                    continue
                verdict = VERDICT_MAP.get(row.get("status"), "")
                if not verdict:
                    continue
                out.append(Submission(
                    oj="luogu",
                    local_id=local_id,
                    verdict=verdict,
                    submitted_at=ts,
                    title=prob.get("name") or "",
                ))

            # 这一页已经比 since 还旧了，后面不用翻
            if since_ts and oldest_on_page and oldest_on_page <= since_ts:
                break

        self._sync_c3vk_from_jar()
        return out

    def fetch_submissions(self, pages: int = 30) -> list[Submission]:
        """拉用户提交记录。必须登录。"""
        if not self.has_auth():
            raise RuntimeError("洛谷未登录，拿不到提交记录")
        if not self.uid:
            self.uid = self.whoami() or ""
        if not self.uid:
            raise RuntimeError("不知道你的洛谷 uid")

        out: list[Submission] = []
        for page in range(1, pages + 1):
            try:
                html = self.get_html(f"/record/list",
                    params={"page": page, "user": self.uid},
                )
            except Exception:  # noqa: BLE001
                break

            data = extract_lentille(html)
            if not data:
                break

            block = ((data.get("data") or {}).get("records") or {})
            rows = block.get("result") or []
            if not rows:
                break

            for row in rows:
                prob = row.get("problem") or {}
                local_id = prob.get("pid") or ""
                if not local_id:
                    continue
                status = row.get("status")
                verdict = VERDICT_MAP.get(status, "")
                if not verdict:
                    continue
                out.append(Submission(
                    oj="luogu",
                    local_id=local_id,
                    verdict=verdict,
                    submitted_at=int(row.get("submitTime") or 0),
                    title=prob.get("name") or "",
                ))

            total = block.get("count") or 0
            per = block.get("perPage") or 50
            if page * per >= total:
                break
        return out
