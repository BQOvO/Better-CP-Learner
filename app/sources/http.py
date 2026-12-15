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
"""HTTP 会话封装：统一 UA、超时、重试。"""

from __future__ import annotations

import json
import time
from typing import Any, Optional

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

DEFAULT_TIMEOUT = 25
MAX_RETRY = 3

# 连接（握手）和读取（等数据）分开给超时。
#
# 以前只给一个 timeout=25，requests 会把它同时当成连接和读取超时，
# 而且**每次读取都会重新计时**：服务器一点一点往外吐数据的话，一次
# 请求能拖到几十秒。再叠加 MAX_RETRY=3 和退避 1.2s / 2.4s，
# 最坏情况单个请求 25*3 + 3.6 ≈ 78 秒。
#
# 落到界面上就是「点了按钮，几十秒没反应」。现在连接给 8 秒（连不上
# 就该早点认），读取给 20 秒（正常响应远用不了）。
CONNECT_TIMEOUT = 8
READ_TIMEOUT = 20
TIMEOUT = (CONNECT_TIMEOUT, READ_TIMEOUT)

# 重试之间等多久（秒，按次数线性递增）。
# 原来是 1.2 / 2.4，三次失败加起来光等待就 3.6 秒。
RETRY_BACKOFF = 0.6


def make_session(extra_headers: Optional[dict[str, str]] = None) -> requests.Session:
    """造一个会话。

    连接池压到很小：默认的 HTTPAdapter 会留 10 个连接、每个还缓存
    响应头，高频轮询时这些都是白占。我们一次只有一个请求在飞，
    池子给 2 就够。
    """
    from requests.adapters import HTTPAdapter

    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/json,*/*;q=0.8",
    })
    # 小连接池，别攒一堆空闲连接
    adapter = HTTPAdapter(pool_connections=2, pool_maxsize=4, max_retries=0)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    if extra_headers:
        s.headers.update(extra_headers)
    return s


def get_json(
    session: requests.Session,
    url: str,
    params: Optional[dict[str, Any]] = None,
    timeout: Any = TIMEOUT,
) -> Any:
    """GET 一个 JSON，带重试。

    注意：洛谷的部分接口会在响应体开头带 UTF-8 BOM（\\ufeff），
    直接 r.json() 在部分版本上会炸，所以手动去掉 BOM 再解析。
    """
    last: Optional[Exception] = None
    for attempt in range(MAX_RETRY):
        try:
            r = session.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            text = r.text.lstrip("\ufeff")
            return json.loads(text)
        except Exception as e:  # noqa: BLE001
            last = e
            if attempt < MAX_RETRY - 1:
                time.sleep(RETRY_BACKOFF * (attempt + 1))
    raise RuntimeError(f"请求失败 {url}: {last}")


def get_text(
    session: requests.Session,
    url: str,
    params: Optional[dict[str, Any]] = None,
    timeout: Any = TIMEOUT,
) -> str:
    last: Optional[Exception] = None
    for attempt in range(MAX_RETRY):
        try:
            r = session.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception as e:  # noqa: BLE001
            last = e
            if attempt < MAX_RETRY - 1:
                time.sleep(RETRY_BACKOFF * (attempt + 1))
    raise RuntimeError(f"请求失败 {url}: {last}")
