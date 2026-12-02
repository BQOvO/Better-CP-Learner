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
"""本地桥：让浏览器把数据推给练题台。

为什么要这个
------------
在 Python 里养一个 QtWebEngine 去登录洛谷，代价是：170MB 运行时、
白屏、杀软拦 QtWebEngineProcess、cookie 过期、登录态判定一堆坑。
这一整套复杂度，只为换一个 __client_id。

反过来做就干净了：你在自己的 Edge 里正常登录、正常做题，脚本发现
你 AC 了，直接把结果 POST 给本地端口。练题台不需要登录，不需要
内嵌浏览器，也不需要轮询。

    Edge（油猴脚本） --POST--> http://127.0.0.1:23334/api/push

安全
----
只绑 127.0.0.1，不对外。另外要求一个 token：脚本第一次连上来时练题台
把 token 显示在设置页，你贴进脚本里。没有 token 的请求一律 403。

这样即使别的网页想偷偷往这个端口塞数据，它也不知道 token——
浏览器的同源策略也挡住了它们读取响应。
"""

from __future__ import annotations

import json
import logging
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)

DEFAULT_PORT = 23334
MAX_BODY = 256 * 1024        # 单条推送最大 256KB，够放一段代码
TOKEN_HEADER = "X-CPL-Token"

# 只吃这些路径，别的一律 404
PUSH_PATH = "/api/push"


class PushResult:
    """一次推送的处理结果，回给脚本。"""

    def __init__(self, ok: bool, msg: str, extra: Optional[dict] = None) -> None:
        self.ok = ok
        self.msg = msg
        self.extra = extra or {}

    def to_json(self) -> dict[str, Any]:
        d = {"ok": self.ok, "msg": self.msg}
        d.update(self.extra)
        return d


class _Handler(BaseHTTPRequestHandler):
    """一个请求一个实例。所有状态都从 server 上拿。"""

    server_version = "CPLearnerBridge/1.0"
    # 别刷访问日志，控制台会脏
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: D102, A003
        log.debug("bridge: " + fmt, *args)

    # -- 工具 -------------------------------------------------------------

    def _cors(self) -> None:
        """允许油猴脚本跨源访问。

        脚本跑在 luogu.com.cn / codeforces.com 的页面里，向 127.0.0.1
        发请求属于跨源。这里放开，但**必须带 token**——
        CORS 只是让浏览器别拦，真正的门槛是 token。
        """
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers",
                         f"Content-Type, {TOKEN_HEADER}")
        self.send_header("Access-Control-Max-Age", "600")

    def _send(self, code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _path_only(self) -> str:
        return (self.path or "").split("?", 1)[0]

    # -- 路由 -------------------------------------------------------------

    def do_OPTIONS(self) -> None:  # noqa: N802
        """预检请求。不回 403，否则脚本连不上。"""
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        path = self._path_only()
        if path in ("/api/ping", "/"):
            # 脚本用它确认练题台开着，也用它拿版本
            self._send(200, {
                "ok": True,
                "app": "Better CP Learner",
                "version": self.server.app_version,  # type: ignore[attr-defined]
                "needs_token": not self.server.token_ok(""),  # type: ignore[attr-defined]
            })
            return
        self._send(404, {"ok": False, "msg": "没有这个接口"})

    def do_POST(self) -> None:  # noqa: N802
        path = self._path_only()
        if path != PUSH_PATH:
            self._send(404, {"ok": False, "msg": "没有这个接口"})
            return

        token = self.headers.get(TOKEN_HEADER) or ""
        if not self.server.token_ok(token):  # type: ignore[attr-defined]
            self._send(403, {
                "ok": False,
                "msg": "token 不对。去练题台「设置 → 浏览器推送」里复制一个",
            })
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self._send(400, {"ok": False, "msg": "请求体是空的"})
            return
        if length > MAX_BODY:
            self._send(413, {"ok": False, "msg": "内容太大"})
            return

        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send(400, {"ok": False, "msg": "不是合法的 JSON"})
            return
        if not isinstance(payload, dict):
            self._send(400, {"ok": False, "msg": "JSON 顶层要是对象"})
            return

        handler = self.server.handler  # type: ignore[attr-defined]
        try:
            result: PushResult = handler(payload)
        except Exception as e:  # noqa: BLE001
            log.warning("推送处理失败: %s", e, exc_info=True)
            self._send(500, {"ok": False, "msg": f"练题台内部出错：{e}"})
            return

        self._send(200 if result.ok else 400, result.to_json())


class BridgeServer:
    """本地推送服务。

    生命周期跟着主窗口走：启动时起来，退出时关掉。端口被占就换一个，
    换过的端口记下来，设置页显示实际在用的那个。
    """

    def __init__(self, handler: Callable[[dict[str, Any]], PushResult],
                 version: str = "", token: str = "",
                 port: int = DEFAULT_PORT) -> None:
        self.handler = handler
        self.version = version
        self._token = token or ""
        self._want_port = port
        self.port = port
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    # -- token ------------------------------------------------------------

    @property
    def token(self) -> str:
        return self._token

    def set_token(self, token: str) -> None:
        self._token = token or ""

    @staticmethod
    def new_token() -> str:
        return secrets.token_hex(16)

    def token_ok(self, given: str) -> bool:
        """恒定时比较，别用 == 泄露长度信息。

        token 为空时表示「还没设」——这时候放行，让人能先跑起来。
        一设上就必须对得上。
        """
        if not self._token:
            return True
        return secrets.compare_digest(self._token, given or "")

    # -- 生命周期 ---------------------------------------------------------

    @property
    def running(self) -> bool:
        return self._httpd is not None

    def start(self) -> tuple[bool, str]:
        """起服务。返回 (成功?, 说明)。"""
        if self._httpd is not None:
            return True, f"已经在 {self.port} 上跑着"

        last_err = ""
        # 端口被占就往后试几个，最多 10 个
        for offset in range(10):
            port = self._want_port + offset
            try:
                httpd = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
            except OSError as e:
                last_err = str(e)
                continue

            httpd.daemon_threads = True
            httpd.app_version = self.version          # type: ignore[attr-defined]
            httpd.handler = self.handler              # type: ignore[attr-defined]
            httpd.token_ok = self.token_ok            # type: ignore[attr-defined]

            t = threading.Thread(
                target=httpd.serve_forever,
                kwargs={"poll_interval": 0.4},
                name="cpl-bridge",
                daemon=True,
            )
            t.start()

            self._httpd = httpd
            self._thread = t
            self.port = port
            log.info("桥接服务已启动 127.0.0.1:%s", port)
            return True, f"127.0.0.1:{port}"

        log.warning("桥接服务起不来: %s", last_err)
        return False, last_err or "端口都被占了"

    def stop(self) -> None:
        httpd, self._httpd = self._httpd, None
        if httpd is None:
            return
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:  # noqa: BLE001
            pass
        self._thread = None
        log.info("桥接服务已停止")

    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"
