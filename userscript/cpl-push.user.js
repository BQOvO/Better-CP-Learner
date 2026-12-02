// ==UserScript==
// @name         练题台 · 浏览器推送
// @namespace    bq.better-cp-learner
// @version      1.0.0
// @description  你在洛谷 / Codeforces 做题时，把提交结果和思路推给本地开着的练题台。不用登录，不用内嵌浏览器。
// @match        https://www.luogu.com.cn/problem/*
// @match        https://www.luogu.com.cn/record/*
// @match        https://codeforces.com/problemset/problem/*
// @match        https://codeforces.com/contest/*/problem/*
// @match        https://codeforces.com/submissions/*
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_registerMenuCommand
// @connect      127.0.0.1
// @connect      localhost
// ==/UserScript==

/*
 * 怎么工作
 * --------
 * 练题台在 127.0.0.1:23334 开着一个端口，等着别人推数据。
 * 这个脚本干三件事：
 *
 *   1. 你在题目页时，告诉练题台「我打开了这道题」
 *   2. 你在记录页看到新提交时，把结果推过去
 *   3. 右上角有个小面板，能一键记思路、能看练题台连没连上
 *
 * 全部走 GM_xmlhttpRequest——它不受同源策略限制，能直接连本地端口。
 */

(function () {
  'use strict';

  // ---------------------------------------------------------------------
  // 配置
  // ---------------------------------------------------------------------

  const DEFAULT_PORT = 23334;

  const getPort = () => Number(GM_getValue('port', DEFAULT_PORT)) || DEFAULT_PORT;
  const getToken = () => GM_getValue('token', '') || '';
  const baseUrl = () => `http://127.0.0.1:${getPort()}`;

  // ---------------------------------------------------------------------
  // 跟练题台通信
  // ---------------------------------------------------------------------

  function push(payload) {
    return new Promise((resolve) => {
      GM_xmlhttpRequest({
        method: 'POST',
        url: baseUrl() + '/api/push',
        headers: {
          'Content-Type': 'application/json',
          'X-CPL-Token': getToken(),
        },
        data: JSON.stringify(payload),
        timeout: 5000,
        onload: (r) => {
          let body = {};
          try { body = JSON.parse(r.responseText); } catch (e) { body = {}; }
          resolve({ status: r.status, body });
        },
        onerror: () => resolve({ status: 0, body: { msg: '连不上练题台' } }),
        ontimeout: () => resolve({ status: 0, body: { msg: '练题台没响应' } }),
      });
    });
  }

  function ping() {
    return new Promise((resolve) => {
      GM_xmlhttpRequest({
        method: 'GET',
        url: baseUrl() + '/api/ping',
        timeout: 3000,
        onload: (r) => {
          try { resolve(JSON.parse(r.responseText)); }
          catch (e) { resolve(null); }
        },
        onerror: () => resolve(null),
        ontimeout: () => resolve(null),
      });
    });
  }

  // ---------------------------------------------------------------------
  // 从页面里认出题目
  // ---------------------------------------------------------------------

  function detectProblem() {
    const host = location.hostname;
    const path = location.pathname;

    if (host.includes('luogu.com.cn')) {
      // /problem/P1328
      const m = path.match(/^\/problem\/([A-Za-z]+\d+)/);
      if (m) {
        return { oj: 'luogu', local_id: m[1].toUpperCase(), page: 'problem' };
      }
      return null;
    }

    if (host.includes('codeforces.com')) {
      // /problemset/problem/1921/C  或  /contest/1921/problem/C
      let m = path.match(/^\/problemset\/problem\/(\d+)\/([A-Za-z]\d*)/);
      if (m) return { oj: 'codeforces', local_id: m[1] + m[2].toUpperCase(), page: 'problem' };
      m = path.match(/^\/contest\/(\d+)\/problem\/([A-Za-z]\d*)/);
      if (m) return { oj: 'codeforces', local_id: m[1] + m[2].toUpperCase(), page: 'problem' };
      return null;
    }
    return null;
  }

  function detectTitle() {
    // 洛谷：题目名在 .header 里的 h1；CF：.problem-statement .title
    const sel = [
      '.problem-header h1',
      'h1',
      '.problem-statement .title',
      '.header .title',
    ];
    for (const s of sel) {
      const el = document.querySelector(s);
      if (el && el.textContent.trim()) {
        return el.textContent.trim().replace(/^[A-Z]\.\s*/, '').slice(0, 200);
      }
    }
    return document.title;
  }

  function detectDifficulty() {
    // 洛谷的难度挂在 .difficulty 的 title 或文字上
    const el = document.querySelector('[class*="difficulty"]');
    if (!el) return '';
    return (el.getAttribute('title') || el.textContent || '').trim().slice(0, 40);
  }

  // ---------------------------------------------------------------------
  // 界面：右下角一个小方块
  // ---------------------------------------------------------------------

  let panel = null;
  let statusDot = null;

  function buildPanel() {
    if (panel) return panel;

    panel = document.createElement('div');
    panel.id = 'cpl-panel';
    panel.style.cssText = `
      position: fixed; right: 18px; bottom: 18px; z-index: 999999;
      background: #fff; color: #1f2937; border: 1px solid #e5e7eb;
      border-radius: 10px; box-shadow: 0 6px 24px rgba(0,0,0,.12);
      font: 13px/1.5 "Microsoft YaHei UI", sans-serif; width: 240px;
      overflow: hidden;
    `;

    const head = document.createElement('div');
    head.style.cssText = `
      display: flex; align-items: center; gap: 6px; padding: 8px 10px;
      background: #f8fafc; border-bottom: 1px solid #eef2f7; cursor: move;
      user-select: none;
    `;
    statusDot = document.createElement('span');
    statusDot.style.cssText = `
      width: 8px; height: 8px; border-radius: 50%; background: #9ca3af;
      flex: none;
    `;
    const name = document.createElement('span');
    name.textContent = '练题台';
    name.style.cssText = 'font-weight:600; font-size:12.5px;';
    const spacer = document.createElement('span');
    spacer.style.flex = '1';
    const close = document.createElement('button');
    close.textContent = '×';
    close.style.cssText = `
      border: none; background: transparent; cursor: pointer; font-size: 16px;
      color: #9ca3af; line-height: 1; padding: 0 2px;
    `;
    close.onclick = () => { panel.style.display = 'none'; };

    head.append(statusDot, name, spacer, close);

    const body = document.createElement('div');
    body.style.cssText = 'padding: 9px 10px;';

    const prob = detectProblem();
    if (prob) {
      const label = document.createElement('div');
      label.textContent = `${prob.local_id}　${detectTitle().slice(0, 16)}`;
      label.style.cssText = 'font-size:12px; color:#6b7280; margin-bottom:7px;';
      body.append(label);
    }

    const mkBtn = (text, primary) => {
      const b = document.createElement('button');
      b.textContent = text;
      b.style.cssText = `
        width: 100%; padding: 6px 9px; margin-top: 5px; cursor: pointer;
        border-radius: 6px; font-size: 12.5px; font-family: inherit;
        border: 1px solid ${primary ? '#2563eb' : '#d8dee7'};
        background: ${primary ? '#2563eb' : '#fff'};
        color: ${primary ? '#fff' : '#374151'};
      `;
      return b;
    };

    if (prob) {
      const btnOpen = mkBtn('告诉练题台：我在做这题', false);
      btnOpen.onclick = async () => {
        const r = await push({
          type: 'open', oj: prob.oj, local_id: prob.local_id,
          title: detectTitle(),
        });
        toast(r.body.msg || '已发送');
      };
      body.append(btnOpen);

      const btnNote = mkBtn('记思路', true);
      btnNote.onclick = async () => {
        const note = window.prompt('这道题的思路（会存到练题台）：', '');
        if (!note || !note.trim()) return;
        const r = await push({
          type: 'note', oj: prob.oj, local_id: prob.local_id,
          title: detectTitle(), note: note.trim(),
        });
        toast(r.body.msg || '已记录');
      };
      body.append(btnNote);
    }

    const btnAC = mkBtn('我 AC 了', false);
    btnAC.onclick = async () => {
      const p = prob || detectProblem();
      if (!p) { toast('认不出这道题'); return; }
      const r = await push({
        type: 'verdict', oj: p.oj, local_id: p.local_id,
        title: detectTitle(), verdict: 'AC', difficulty: detectDifficulty(),
        submitted_at: Math.floor(Date.now() / 1000),
      });
      toast(r.body.msg || '已推送');
    };
    body.append(btnAC);

    panel.append(head, body);
    document.body.appendChild(panel);

    // 拖拽
    let drag = null;
    head.addEventListener('mousedown', (e) => {
      if (e.target === close) return;
      drag = { x: e.clientX, y: e.clientY, r: panel.getBoundingClientRect() };
      e.preventDefault();
    });
    window.addEventListener('mousemove', (e) => {
      if (!drag) return;
      panel.style.right = 'auto';
      panel.style.bottom = 'auto';
      panel.style.left = `${drag.r.left + e.clientX - drag.x}px`;
      panel.style.top = `${drag.r.top + e.clientY - drag.y}px`;
    });
    window.addEventListener('mouseup', () => { drag = null; });

    refreshStatus();
    return panel;
  }

  function toast(msg) {
    const t = document.createElement('div');
    t.textContent = msg;
    t.style.cssText = `
      position: fixed; left: 50%; bottom: 90px; transform: translateX(-50%);
      background: rgba(17,24,39,.9); color: #fff; padding: 7px 14px;
      border-radius: 7px; font: 12.5px "Microsoft YaHei UI", sans-serif;
      z-index: 1000000; pointer-events: none;
    `;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 1800);
  }

  async function refreshStatus() {
    const info = await ping();
    if (!statusDot) return;
    if (info && info.ok) {
      statusDot.style.background = '#16a34a';
      statusDot.title = `已连上 ${baseUrl()}　v${info.version || ''}`;
    } else {
      statusDot.style.background = '#dc2626';
      statusDot.title = '没连上练题台，确认它开着';
    }
  }

  // ---------------------------------------------------------------------
  // 菜单
  // ---------------------------------------------------------------------

  GM_registerMenuCommand('设置端口 / Token', () => {
    const port = window.prompt('练题台端口（设置页里能看到）:', String(getPort()));
    if (port && Number(port) > 0) GM_setValue('port', Number(port));
    const tk = window.prompt('Token（设置页「浏览器推送」里复制）:', getToken());
    if (tk !== null) GM_setValue('token', tk.trim());
    refreshStatus();
    toast('存好了');
  });

  GM_registerMenuCommand('测试连接', async () => {
    const info = await ping();
    toast(info && info.ok ? `连上了：${baseUrl()}` : '连不上，练题台开着吗');
    refreshStatus();
  });

  // ---------------------------------------------------------------------
  // 启动
  // ---------------------------------------------------------------------

  function boot() {
    buildPanel();
    setInterval(refreshStatus, 20000);

    // 打开题目页时自动告诉练题台一声
    const prob = detectProblem();
    if (prob) {
      setTimeout(() => {
        push({
          type: 'open', oj: prob.oj, local_id: prob.local_id,
          title: detectTitle(),
        });
      }, 1200);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
