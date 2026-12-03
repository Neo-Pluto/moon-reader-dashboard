'use strict';

/* ==========================================================================
 * 静读天下 (Moon+ Reader) 阅读统计 — 纯静态前端 (v1.1)
 * 无框架 / 无构建 / 无 CDN。数据来自 docs/api.md 定义的 HTTP API。
 * ========================================================================== */

(function () {
  'use strict';

  /* ------------------------------- 常量 ------------------------------- */

  var ROUTES = ['overview', 'books', 'devices', 'sync', 'about'];
  var ROUTE_TITLES = {
    overview: '总览', books: '书籍', devices: '设备', sync: '同步', about: '设置 / 关于'
  };
  var WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];
  var STATUS_LABEL = { '': '未设置', unread: '未读', reading: '在读', finished: '已读', dropped: '弃读' };
  var STATUS_KEYS = ['unread', 'reading', 'finished', 'dropped', ''];
  var THEME_KEY = 'mrhub-theme';

  /* ------------------------------- 状态 ------------------------------- */

  var state = {
    route: 'overview',
    segs: [],
    query: {},
    theme: 'light',
    colorMap: Object.create(null),
    colorSeq: 0,
    overview: { data: null, deviceId: '', devicesSig: '' },
    books: {
      q: '', sort: 'recent', hidden: false,
      filter: { status: '', tags: [], within: '' },
      items: [], loaded: false, reqId: 0
    },
    tagCloud: { items: [], expanded: false },
    book: null,      // { id, data, merges, tags, showMerges, showFiles, editing }
    merge: null,     // { targetId, targetTitle, sources, list, preview, busy }
    devices: [],
    deviceEdit: null, // 正在编辑的设备 id（null = 全部展示态）
    sources: []
  };

  /* ---------------------------- 基础工具 ------------------------------ */

  function $(sel, root) {
    return (root || document).querySelector(sel);
  }

  function $$(sel, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(sel));
  }

  /** HTML 转义：所有用户数据进入 innerHTML 前必须经过它 */
  function esc(v) {
    return String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function num(v, fallback) {
    var n = Number(v);
    return isFinite(n) ? n : (fallback || 0);
  }

  function clamp(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  function sleep(ms) {
    return new Promise(function (resolve) { setTimeout(resolve, ms); });
  }

  function debounce(fn, wait) {
    var timer = null;
    return function () {
      var args = arguments;
      var ctx = this;
      clearTimeout(timer);
      timer = setTimeout(function () { fn.apply(ctx, args); }, wait);
    };
  }

  function safeUrl(u) {
    var s = String(u === null || u === undefined ? '' : u).trim();
    if (!s) return '';
    if (s.charAt(0) === '/' || /^https?:\/\//i.test(s) || /^data:image\//i.test(s)) return s;
    return '';
  }

  function initial(title) {
    var s = String(title === null || title === undefined ? '' : title).trim();
    if (!s) return '?';
    return Array.from(s)[0].toUpperCase();
  }

  /**
   * 设备 / 书籍在图表里的颜色：返回 CSS 变量引用（'var(--chart-3)'），
   * 由 style.css 的 :root / [data-theme="dark"] 决定实际色值，随主题切换。
   */
  function chartVar(key) {
    var k = String(key);
    if (!(k in state.colorMap)) {
      state.colorMap[k] = (state.colorSeq % 10) + 1;
      state.colorSeq += 1;
    }
    return 'var(--chart-' + state.colorMap[k] + ')';
  }

  function deviceName(dv) {
    if (!dv) return '未知设备';
    return dv.label || dv.name || ('设备 ' + dv.id);
  }

  function deviceById(list, id) {
    if (!Array.isArray(list)) return null;
    for (var i = 0; i < list.length; i += 1) {
      if (String(list[i].id) === String(id)) return list[i];
    }
    return null;
  }

  /* ---------------------------- 主题 ---------------------------------- */

  function readStoredTheme() {
    try {
      return localStorage.getItem(THEME_KEY) === 'dark' ? 'dark' : 'light';
    } catch (err) {
      return 'light';
    }
  }

  function updateThemeButton() {
    var btn = $('#theme-toggle');
    var icon = $('#theme-icon');
    if (!btn) return;
    var dark = state.theme === 'dark';
    if (icon) icon.textContent = dark ? '☀' : '🌙';
    var label = dark ? '切换到亮色主题' : '切换到暗色主题';
    btn.setAttribute('aria-label', label);
    btn.setAttribute('title', label);
    btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
  }

  function applyTheme(theme, persist) {
    var t = theme === 'dark' ? 'dark' : 'light';
    state.theme = t;
    document.documentElement.setAttribute('data-theme', t);
    if (persist) {
      try { localStorage.setItem(THEME_KEY, t); } catch (err) { /* 隐私模式下忽略 */ }
    }
    updateThemeButton();
  }

  function toggleTheme() {
    applyTheme(state.theme === 'dark' ? 'light' : 'dark', true);
  }

  /* ---------------------------- 格式化 -------------------------------- */

  /** 时长 → 2小时13分 / 45分钟 / <1分钟（返回纯文本，插入 HTML 请用 msTxt） */
  function fmtMs(ms) {
    var v = Math.max(0, num(ms));
    if (v <= 0) return '0分钟';
    if (v < 60000) return '<1分钟';
    var mins = Math.floor(v / 60000);
    var h = Math.floor(mins / 60);
    var m = mins % 60;
    if (h <= 0) return m + '分钟';
    if (m === 0) return h + '小时';
    return h + '小时' + m + '分';
  }

  /** fmtMs 的 HTML 安全版本 */
  function msTxt(ms) {
    return esc(fmtMs(ms));
  }

  /** 紧凑时长：12.5h / 45m / <1m（返回纯文本） */
  function fmtShort(ms) {
    var v = Math.max(0, num(ms));
    if (v <= 0) return '0';
    if (v >= 3600000) {
      var h = v / 3600000;
      if (h >= 100) return Math.round(h) + 'h';
      return (Math.round(h * 10) / 10).toFixed(1) + 'h';
    }
    if (v >= 60000) return Math.round(v / 60000) + 'm';
    return '<1m';
  }

  function shortTxt(ms) {
    return esc(fmtShort(ms));
  }

  /** 单设备时长：1.0h / 30m */
  function fmtDev(ms) {
    var v = Math.max(0, num(ms));
    if (v >= 3600000) return (v / 3600000).toFixed(1) + 'h';
    if (v >= 60000) return Math.round(v / 60000) + 'm';
    return '<1m';
  }

  function devTxt(ms) {
    return esc(fmtDev(ms));
  }

  function fmtPct(v) {
    return (Math.round(num(v) * 10) / 10).toFixed(1) + '%';
  }

  function fmtAxisMs(ms) {
    var v = Math.max(0, num(ms));
    if (v <= 0) return '0';
    if (v >= 3600000) {
      var h = v / 3600000;
      return (h >= 10 ? Math.round(h) : Math.round(h * 10) / 10) + 'h';
    }
    if (v >= 60000) return Math.round(v / 60000) + 'm';
    return '<1m';
  }

  function fmtDate(d) {
    return d ? String(d) : '—';
  }

  function fmtMd(dateStr) {
    var p = String(dateStr || '').split('-');
    if (p.length !== 3) return String(dateStr || '');
    return Number(p[1]) + '/' + Number(p[2]);
  }

  function fmtDateTime(s) {
    if (!s) return '—';
    return String(s).replace('T', ' ').slice(0, 16);
  }

  function fmtBytes(b) {
    var v = num(b);
    if (v <= 0) return '0 B';
    var units = ['B', 'KB', 'MB', 'GB'];
    var i = 0;
    var x = v;
    while (x >= 1024 && i < units.length - 1) { x /= 1024; i += 1; }
    return (i === 0 ? String(Math.round(x)) : x.toFixed(1)) + ' ' + units[i];
  }

  function fmtWords(n) {
    var v = Math.max(0, num(n));
    if (v <= 0) return '—';
    if (v >= 10000) return (v / 10000).toFixed(1) + ' 万字';
    return String(v) + ' 字';
  }

  function fmtMoney(v) {
    var n = Number(v);
    if (!isFinite(n)) return '—';
    return '¥' + (Math.round(n * 100) / 100).toFixed(2);
  }

  function fmtPrice(v) {
    if (v === null || v === undefined || v === '') return '';
    var n = Number(v);
    return isFinite(n) ? String(n) : '';
  }

  function parseDay(dateStr) {
    var p = String(dateStr || '').split('-').map(Number);
    if (p.length !== 3 || !isFinite(p[0]) || !isFinite(p[1]) || !isFinite(p[2])) return null;
    return new Date(p[0], p[1] - 1, p[2]);
  }

  function statusBadge(status) {
    var s = String(status || '');
    var label = STATUS_LABEL[s] || s || '未设置';
    var cls = s && STATUS_LABEL[s] ? ('st-' + s) : 'st-none';
    return '<span class="status-badge ' + cls + '">' + esc(label) + '</span>';
  }

  function coverHtml(url, title) {
    var c = safeUrl(url);
    if (c) return '<img src="' + esc(c) + '" alt="封面">';
    return '<span class="cover-ph">' + esc(initial(title)) + '</span>';
  }

  /* ------------------------------ 网络 -------------------------------- */

  async function api(path, opts) {
    var init = Object.assign({}, opts || {});
    init.headers = Object.assign({ 'Accept': 'application/json' }, (opts && opts.headers) || {});
    var res;
    try {
      res = await fetch(path, init);
    } catch (err) {
      throw new Error('网络错误：无法连接服务器');
    }
    var data = null;
    var ct = res.headers.get('content-type') || '';
    try {
      if (ct.indexOf('application/json') >= 0) data = await res.json();
      else data = await res.text();
    } catch (err) {
      data = null;
    }
    if (!res.ok) {
      var msg = (data && data.error) || (typeof data === 'string' && data.trim()) || ('请求失败（HTTP ' + res.status + '）');
      throw new Error(String(msg));
    }
    return data;
  }

  function apiJSON(path, method, body) {
    return api(path, {
      method: method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    });
  }

  /* ------------------------------ Toast ------------------------------- */

  function toast(message, kind) {
    var box = $('#toasts');
    if (!box) return;
    var el = document.createElement('div');
    el.className = 'toast toast-' + (kind || 'info');
    var ico = document.createElement('span');
    ico.className = 'toast-ico';
    ico.textContent = kind === 'error' ? '✕' : (kind === 'ok' ? '✓' : 'i');
    var msg = document.createElement('span');
    msg.className = 'toast-msg';
    msg.textContent = String(message);
    el.appendChild(ico);
    el.appendChild(msg);
    box.appendChild(el);
    requestAnimationFrame(function () { el.classList.add('show'); });
    var life = kind === 'error' ? 6000 : 3200;
    setTimeout(function () {
      el.classList.remove('show');
      setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 260);
    }, life);
  }

  /* --------------------------- 视图错误 / 骨架 ------------------------- */

  function clearNotices(root) {
    if (!root) return;
    $$('.notice', root).forEach(function (n) { if (n.parentNode) n.parentNode.removeChild(n); });
  }

  function showViewError(root, err) {
    if (!root) return;
    clearNotices(root);
    var box = document.createElement('div');
    box.className = 'notice notice-error';
    var span = document.createElement('span');
    span.textContent = '加载失败：' + (err && err.message ? err.message : '未知错误');
    box.appendChild(span);
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn btn-sm';
    btn.textContent = '重试';
    btn.addEventListener('click', function () {
      if (box.parentNode) box.parentNode.removeChild(box);
      loadRoute();
    });
    box.appendChild(btn);
    var head = $('.page-head', root);
    if (head && head.nextSibling) root.insertBefore(box, head.nextSibling);
    else root.insertBefore(box, root.firstChild);
  }

  function skeletonKpis(n) {
    var out = '';
    for (var i = 0; i < n; i += 1) out += '<div class="kpi skeleton"></div>';
    return out;
  }

  function skeletonCards(n) {
    var out = '';
    for (var i = 0; i < n; i += 1) out += '<div class="book-card skeleton-card"></div>';
    return out;
  }

  /* ---------------------------- 图表：堆叠柱 --------------------------- */

  function niceMax(v) {
    if (!(v > 0)) return 1;
    var exp = Math.floor(Math.log(v) / Math.LN10);
    var base = Math.pow(10, exp);
    var f = v / base;
    var mult = f <= 1 ? 1 : (f <= 2 ? 2 : (f <= 2.5 ? 2.5 : (f <= 5 ? 5 : 10)));
    return mult * base;
  }

  function legendHtml(series) {
    if (!series || !series.length) return '';
    return series.map(function (s) {
      return '<span class="lg"><i style="background:' + esc(s.color || chartVar(s.key)) + '"></i>' +
        esc(s.name) + '</span>';
    }).join('');
  }

  /**
   * 手绘堆叠柱状图（颜色全部走 CSS 变量，跟随主题）
   * cfg: { rows:[{label, values:{key:ms}}], series:[{key,name,color}], height, emptyText, step }
   */
  function svgBars(cfg) {
    var rows = Array.isArray(cfg.rows) ? cfg.rows : [];
    var series = Array.isArray(cfg.series) ? cfg.series : [];
    var height = cfg.height || 300;
    var W = 960;
    var H = height;
    var PL = 60;
    var PR = 18;
    var PT = 18;
    var PB = 38;
    var plotW = W - PL - PR;
    var plotH = H - PT - PB;
    var n = rows.length;

    var totals = rows.map(function (r) {
      return series.reduce(function (sum, s) {
        return sum + Math.max(0, num(r.values && r.values[s.key]));
      }, 0);
    });

    var maxTotal = 0;
    for (var i = 0; i < totals.length; i += 1) if (totals[i] > maxTotal) maxTotal = totals[i];

    if (n === 0 || maxTotal <= 0) {
      return '<div class="empty">' + esc(cfg.emptyText || '暂无数据') + '</div>';
    }

    var yMax = niceMax(maxTotal);
    var groupW = plotW / n;
    var barW = clamp(groupW * 0.72, 3, 44);
    var step = cfg.step || (n <= 14 ? 1 : (n <= 32 ? 5 : 10));
    var out = ['<svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="xMidYMid meet" role="img">'];

    for (var g = 0; g <= 4; g += 1) {
      var gy = PT + plotH - (plotH * g) / 4;
      out.push('<line x1="' + PL + '" y1="' + gy.toFixed(1) + '" x2="' + (W - PR) + '" y2="' + gy.toFixed(1) + '" class="grid-line"/>');
      out.push('<text x="' + (PL - 10) + '" y="' + (gy + 4).toFixed(1) + '" class="axis-text" text-anchor="end">' +
        esc(fmtAxisMs((yMax * g) / 4)) + '</text>');
    }

    for (var idx = 0; idx < n; idx += 1) {
      var row = rows[idx];
      var x = PL + groupW * idx + (groupW - barW) / 2;
      var yTop = PT + plotH;
      for (var si = 0; si < series.length; si += 1) {
        var sr = series[si];
        var val = Math.max(0, num(row.values && row.values[sr.key]));
        if (val <= 0) continue;
        var segH = (val / yMax) * plotH;
        var y = yTop - segH;
        yTop = y;
        out.push('<rect class="bar-seg" x="' + x.toFixed(2) + '" y="' + y.toFixed(2) +
          '" width="' + barW.toFixed(2) + '" height="' + Math.max(0.8, segH).toFixed(2) +
          '" rx="1.5" style="fill:' + esc(sr.color || chartVar(sr.key)) + '"><title>' +
          esc(row.label + ' · ' + sr.name + ' ' + fmtMs(val)) + '</title></rect>');
      }
      if (totals[idx] <= 0) {
        out.push('<rect class="bar-zero" x="' + x.toFixed(2) + '" y="' + (PT + plotH - 1) +
          '" width="' + barW.toFixed(2) + '" height="1"/>');
      }
      if (idx % step === 0 || idx === n - 1) {
        out.push('<text x="' + (PL + groupW * idx + groupW / 2).toFixed(1) + '" y="' + (H - 14) +
          '" class="axis-text" text-anchor="middle">' + esc(fmtMd(row.label)) + '</text>');
      }
    }

    out.push('<line x1="' + PL + '" y1="' + (PT + plotH) + '" x2="' + (W - PR) + '" y2="' + (PT + plotH) + '" class="axis-line"/>');
    out.push('</svg>');
    return out.join('');
  }

  /* ---------------------------- 路由 / 视图 ---------------------------- */

  function parseHash() {
    var raw = String(location.hash || '').replace(/^#\/?/, '');
    var qi = raw.indexOf('?');
    var path = qi >= 0 ? raw.slice(0, qi) : raw;
    var qs = qi >= 0 ? raw.slice(qi + 1) : '';
    var query = {};
    if (qs) {
      qs.split('&').forEach(function (pair) {
        if (!pair) return;
        var eq = pair.indexOf('=');
        var k = eq >= 0 ? pair.slice(0, eq) : pair;
        var v = eq >= 0 ? pair.slice(eq + 1) : '';
        try {
          query[decodeURIComponent(k)] = decodeURIComponent(v.replace(/\+/g, ' '));
        } catch (err) {
          query[k] = v;
        }
      });
    }
    return { segs: path.split('/').filter(Boolean), query: query };
  }

  function navTo(hash) {
    if (location.hash === hash) loadRoute();
    else location.hash = hash;
  }

  function loadRoute() {
    var info = parseHash();
    var segs = info.segs;
    var name = segs[0] || 'overview';
    if (ROUTES.indexOf(name) < 0) name = 'overview';
    var bookId = (name === 'books' && segs[1] && /^\d+$/.test(segs[1])) ? segs[1] : null;

    state.route = name;
    state.segs = segs;
    state.query = info.query;

    var viewName = bookId ? 'book' : name;
    ROUTES.concat(['book']).forEach(function (r) {
      var view = document.getElementById('view-' + r);
      if (view) view.hidden = r !== viewName;
    });

    $$('.nav a').forEach(function (a) {
      var match = a.getAttribute('data-route') === name;
      a.classList.toggle('active', match);
      if (match) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });

    var title = bookId ? '书籍详情' : (ROUTE_TITLES[name] || '总览');
    document.title = title + ' · 静读阅读统计';
    window.scrollTo(0, 0);

    var root = document.getElementById('view-' + viewName);
    if (root) clearNotices(root);

    if (bookId) loadBookPage(bookId);
    else if (name === 'overview') loadOverview();
    else if (name === 'books') {
      applyBooksQuery(info.query);
      syncBooksToolbar();
      loadTagCloud();
      loadBooks();
    } else if (name === 'devices') loadDevices();
    else if (name === 'sync') loadSync();
    else loadAbout();
  }

  /* ================================ 总览 ============================== */

  async function loadOverview() {
    var ov = state.overview;
    var box = $('#ov-kpis');
    if (!ov.data && box) box.innerHTML = skeletonKpis(9);

    var qs = ov.deviceId ? ('?device_id=' + encodeURIComponent(ov.deviceId)) : '';
    try {
      var data = await api('/api/overview' + qs);
      ov.data = data || {};
      renderOverview(ov.data);
    } catch (err) {
      showViewError(document.getElementById('view-overview'), err);
      if (box && !ov.data) box.innerHTML = '';
      toast('总览加载失败：' + err.message, 'error');
    }
  }

  function kpiHtml(c) {
    var tag = c.href ? 'a' : 'div';
    var cls = 'kpi' + (c.href ? ' kpi-link' : '');
    var attrs = c.href ? ' href="' + esc(c.href) + '"' : '';
    return '<' + tag + ' class="' + cls + '"' + attrs + '>' +
      '<div class="kpi-label">' + esc(c.label) + '</div>' +
      '<div class="kpi-value">' + esc(c.value) +
      (c.unit ? '<span class="kpi-unit">' + esc(c.unit) + '</span>' : '') + '</div>' +
      '<div class="kpi-sub">' + esc(c.sub || '') + '</div>' +
      (c.href ? '<span class="kpi-arrow" aria-hidden="true">›</span>' : '') +
      '</' + tag + '>';
  }

  function renderOverview(d) {
    var totals = d.totals || {};
    var today = d.today || {};
    var week = d.week || {};
    var month = d.month || {};
    var streak = d.streak || {};
    var finished = d.finished || {};
    var counts = d.status_counts || {};
    var devices = Array.isArray(d.devices) ? d.devices : [];
    var daily = (Array.isArray(d.daily) ? d.daily : []).filter(function (x) { return x && x.date; });
    var topBooks = Array.isArray(d.top_books) ? d.top_books : [];
    var recent = Array.isArray(d.recent) ? d.recent : [];

    var hoursTotal = num(totals.hours) || num(totals.ms) / 3600000;

    var statusParts = [];
    ['unread', 'reading', 'dropped', ''].forEach(function (s) {
      var n = num(counts[s]);
      if (n > 0) statusParts.push(STATUS_LABEL[s] + ' ' + n);
    });

    var cards = [
      { label: '总阅读时长', value: hoursTotal.toFixed(1), unit: '小时',
        sub: fmtMs(totals.ms) + ' · ' + num(totals.books) + ' 本书' },
      { label: '今日', value: fmtMs(today.ms), sub: fmtDate(today.date) },
      { label: '本周', value: fmtMs(week.ms), sub: '本周累计' },
      { label: '本月', value: fmtMs(month.ms), sub: '本月累计' },
      { label: '活跃天数', value: String(num(totals.active_days)), unit: '天',
        sub: '最近阅读 ' + fmtDate(totals.last_date) },
      { label: '当前连续', value: String(num(streak.current)), unit: '天',
        sub: '最长 ' + num(streak.longest) + ' 天' },
      { label: '最长连续', value: String(num(streak.longest)), unit: '天',
        sub: (streak.longest_start || streak.longest_end)
          ? (fmtDate(streak.longest_start) + ' → ' + fmtDate(streak.longest_end))
          : '—' },
      { label: '总字数', value: fmtWords(totals.words), sub: '所有书籍累计' }
    ];

    $('#ov-kpis').innerHTML = cards.map(kpiHtml).join('');
    renderFinishedPair(finished, statusParts);

    renderDonut(devices);
    renderBar30(daily, devices, d.device_filter);
    renderHeatmap(daily);
    renderTopBooks(topBooks);
    renderRecent(recent);
    syncDeviceFilter(devices, d.device_filter);
  }

  /** 已读 / 近 30 天读完：并排的两张紧凑卡片（点击进入对应筛选的书籍页） */
  function renderFinishedPair(finished, statusParts) {
    var box = $('#ov-finished');
    if (!box) return;
    var f = finished || {};
    box.innerHTML =
      '<a class="kpi kpi-link kpi-compact" href="#/books?status=finished">' +
      '<span class="kpi-compact-main">' +
      '<span class="kpi-label">已读书籍</span>' +
      '<span class="kpi-value">' + esc(num(f.total)) + '<span class="kpi-unit">本</span></span>' +
      '</span>' +
      '<span class="kpi-sub">' + esc(statusParts.length ? statusParts.join(' · ') : '还没有标记状态的书籍') + '</span>' +
      '<span class="kpi-arrow" aria-hidden="true">›</span>' +
      '</a>' +
      '<a class="kpi kpi-link kpi-compact" href="#/books?finished_within=30">' +
      '<span class="kpi-compact-main">' +
      '<span class="kpi-label">近 30 天读完</span>' +
      '<span class="kpi-value">' + esc(num(f.last30)) + '<span class="kpi-unit">本</span></span>' +
      '</span>' +
      '<span class="kpi-sub">近 30 天标记为已读</span>' +
      '<span class="kpi-arrow" aria-hidden="true">›</span>' +
      '</a>';
  }

  function syncDeviceFilter(devices, filterId) {
    var sel = $('#ov-device-filter');
    if (!sel) return;
    var list = Array.isArray(devices) ? devices : [];
    var sig = list.map(function (d) { return d.id + '|' + (d.label || d.name || ''); }).join(';');

    if (sig !== state.overview.devicesSig) {
      state.overview.devicesSig = sig;
      sel.innerHTML = '<option value="">全部设备</option>' + list.map(function (d) {
        return '<option value="' + esc(d.id) + '">' + esc(deviceName(d)) + '</option>';
      }).join('');
    }

    var target = filterId ? String(filterId) : state.overview.deviceId;
    sel.value = target;
    if (sel.value !== target) {
      sel.value = '';
      state.overview.deviceId = '';
      target = '';
    }

    var name = '';
    if (target) {
      var dv = deviceById(list, target);
      name = dv ? deviceName(dv) : ('设备 ' + target);
    }
    var barNote = $('#ov-bar-note');
    var heatNote = $('#ov-heat-note');
    if (barNote) barNote.textContent = name ? '· 仅显示 ' + name : '';
    if (heatNote) heatNote.textContent = name ? '· 仅显示 ' + name : '';
  }

  function renderBar30(daily, devices, filterId) {
    var rows30 = daily.slice(-30);

    // 系列来自 overview.devices（全部设备），而不是 daily 里出现过的设备：
    // 最近 30 天没有数据的设备同样进入图例，柱子高度为 0，避免「设备消失」的错觉。
    var series = [];
    if (filterId) {
      var fd = deviceById(devices, filterId);
      series.push({
        key: String(filterId),
        name: fd ? deviceName(fd) : ('设备 ' + filterId),
        color: chartVar(filterId)
      });
    } else {
      devices.forEach(function (dv) {
        series.push({ key: String(dv.id), name: deviceName(dv), color: chartVar(dv.id) });
      });
      // 兜底：daily 里出现了但 devices 里没有的 id（例如刚被删除的设备残留）
      var known = Object.create(null);
      series.forEach(function (s) { known[s.key] = true; });
      rows30.forEach(function (row) {
        Object.keys(row.devices || {}).forEach(function (k) {
          if (!known[k] && num(row.devices[k]) > 0) {
            known[k] = true;
            series.push({ key: k, name: '设备 ' + k, color: chartVar(k) });
          }
        });
      });
    }

    var rows = rows30.map(function (row) {
      return { label: row.date, values: row.devices || {} };
    });

    $('#ov-bar').innerHTML = svgBars({
      rows: rows,
      series: series,
      height: 200,
      step: 5,
      emptyText: filterId ? '该设备最近 30 天暂无阅读数据' : '最近 30 天暂无阅读数据'
    });
    $('#ov-bar-legend').innerHTML = legendHtml(series);
  }

  function renderHeatmap(daily) {
    var box = $('#ov-heat');
    var items = daily.slice(-365);
    if (!items.length) {
      box.innerHTML = '<div class="empty">暂无热力图数据</div>';
      return;
    }
    var first = parseDay(items[0].date);
    if (!first) {
      box.innerHTML = '<div class="empty">日期数据异常</div>';
      return;
    }

    var offset = first.getDay();
    var cell = 13;
    var gap = 3;
    var pitch = cell + gap;
    var left = 26;
    var top = 16;
    var cols = Math.ceil((items.length + offset) / 7);
    var width = left + cols * pitch + 2;
    var height = top + 7 * pitch + 2;

    var max = 0;
    items.forEach(function (it) {
      var v = Math.max(0, num(it.ms));
      if (v > max) max = v;
    });

    var out = ['<svg viewBox="0 0 ' + width + ' ' + height + '" preserveAspectRatio="xMinYMin meet" role="img">'];

    for (var r = 0; r < 7; r += 2) {
      out.push('<text x="0" y="' + (top + r * pitch + cell - 3) + '" class="axis-text">' + WEEKDAYS[r] + '</text>');
    }

    var labelCol = -1;
    items.forEach(function (it, i) {
      var dt = parseDay(it.date);
      if (!dt) return;
      var col = Math.floor((i + offset) / 7);
      var row = dt.getDay();
      var v = Math.max(0, num(it.ms));
      var level = v <= 0 ? 0 : clamp(Math.floor((v / Math.max(1, max)) * 4) + 1, 1, 4);
      var x = left + col * pitch;
      var y = top + row * pitch;
      out.push('<rect class="hm-cell hm-' + level + '" x="' + x + '" y="' + y + '" width="' + cell +
        '" height="' + cell + '" rx="2.5"><title>' +
        esc(it.date + ' · ' + fmtMs(v)) + '</title></rect>');

      if ((dt.getDate() === 1 || i === 0) && col !== labelCol && col < cols - 1) {
        labelCol = col;
        out.push('<text x="' + x + '" y="' + (top - 4) + '" class="axis-text">' + (dt.getMonth() + 1) + '月</text>');
      }
    });

    out.push('</svg>');
    box.innerHTML = out.join('');
  }

  function renderDonut(devices) {
    var box = $('#ov-donut');
    var list = devices.filter(function (dv) { return num(dv.ms) > 0; });
    var total = list.reduce(function (sum, dv) { return sum + num(dv.ms); }, 0);

    if (!list.length || total <= 0) {
      box.innerHTML = '<div class="empty">暂无设备数据</div>';
      return;
    }

    var r = 52;
    var cx = 66;
    var cy = 66;
    var C = 2 * Math.PI * r;
    var acc = 0;
    var segs = [];

    list.forEach(function (dv) {
      var frac = num(dv.ms) / total;
      var len = frac * C;
      segs.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke-width="20"' +
        ' style="stroke:' + esc(chartVar(dv.id)) + '"' +
        ' stroke-dasharray="' + len.toFixed(2) + ' ' + Math.max(0, C - len).toFixed(2) + '"' +
        ' stroke-dashoffset="' + (-acc).toFixed(2) + '"' +
        ' transform="rotate(-90 ' + cx + ' ' + cy + ')"><title>' +
        esc(deviceName(dv) + ' ' + fmtMs(dv.ms)) + '</title></circle>');
      acc += len;
    });

    var legend = list.map(function (dv) {
      var p = Number(dv.percent);
      var pct = isFinite(p) && p > 0 ? p : (num(dv.ms) / total) * 100;
      return '<li><i style="background:' + esc(chartVar(dv.id)) + '"></i>' +
        '<span class="lg-name">' + esc(deviceName(dv)) + '</span>' +
        '<span class="lg-val">' + esc(fmtPct(pct)) + '</span>' +
        '<span class="lg-ms">' + msTxt(dv.ms) + '</span></li>';
    }).join('');

    box.innerHTML = '<div class="donut-wrap">' +
      '<svg viewBox="0 0 132 132" class="donut-svg" role="img">' +
      '<circle class="donut-track" cx="66" cy="66" r="52" fill="none" stroke-width="20"/>' +
      segs.join('') +
      '<text x="66" y="62" text-anchor="middle" class="donut-total">' + esc(fmtShort(total)) + '</text>' +
      '<text x="66" y="80" text-anchor="middle" class="axis-text">总计</text>' +
      '</svg>' +
      '<ul class="donut-legend">' + legend + '</ul>' +
      '</div>';
  }

  function renderTopBooks(books) {
    var box = $('#ov-top');
    if (!books.length) {
      box.innerHTML = '<div class="empty">还没有阅读记录</div>';
      return;
    }
    box.innerHTML = '<div class="rank-list">' + books.slice(0, 10).map(function (b, i) {
      var hasProg = b.progress !== null && b.progress !== undefined;
      var prog = hasProg ? clamp(num(b.progress), 0, 100) : 0;
      return '<div class="rank-item" role="button" tabindex="0" data-act="open-book" data-id="' + esc(b.id) + '">' +
        '<div class="rank-no">' + (i + 1) + '</div>' +
        '<div class="rank-main">' +
        '<div class="rank-title">' + esc(b.title || '未命名') + '</div>' +
        '<div class="rank-sub">' + esc(b.author || '未知作者') + ' · 最近 ' + esc(fmtDate(b.last_date)) + '</div>' +
        (hasProg ? '<div class="bar"><i style="width:' + prog.toFixed(1) + '%"></i></div>' : '') +
        '</div>' +
        '<div class="rank-val" title="' + msTxt(b.ms) + '">' + shortTxt(b.ms) + '</div>' +
        '</div>';
    }).join('') + '</div>';
  }

  function renderRecent(items) {
    var box = $('#ov-recent');
    if (!items.length) {
      box.innerHTML = '<div class="empty">还没有阅读记录，先到「同步」上传 .mrpro 备份</div>';
      return;
    }
    box.innerHTML = '<ul class="timeline">' + items.map(function (it) {
      var devs = (Array.isArray(it.devices) ? it.devices : []).filter(function (dv) { return num(dv.ms) > 0; });
      var chips = devs.map(function (dv) {
        return '<span class="chip"><i style="background:' + esc(chartVar(dv.id)) + '"></i>' +
          esc(deviceName(dv)) + ' ' + devTxt(dv.ms) + '</span>';
      }).join('');
      return '<li class="tl-item"><span class="tl-dot"></span><div class="tl-body">' +
        '<div class="tl-top">' +
        '<span class="tl-title" role="button" tabindex="0" data-act="open-book" data-id="' + esc(it.book_id) + '">' +
        esc(it.title || '未命名') + '</span>' +
        '<span class="tl-date">' + esc(fmtDate(it.date)) + ' · ' + msTxt(it.ms) + '</span>' +
        '</div>' +
        (chips ? '<div class="chips">' + chips + '</div>' : '<div class="tiny muted">无设备明细</div>') +
        '</div></li>';
    }).join('') + '</ul>';
  }

  /* ================================ 书籍 ============================== */

  var BOOK_SORTS = ['recent', 'time', 'title', 'finished', 'progress'];

  function applyBooksQuery(query) {
    var status = String(query.status || '');
    if (['unread', 'reading', 'finished', 'dropped'].indexOf(status) < 0) status = '';
    var within = String(query.finished_within || '');
    if (!/^\d+$/.test(within) || Number(within) <= 0) within = '';
    var tags = String(query.tags || '').split(',').map(function (t) { return t.trim(); }).filter(Boolean);
    var sort = String(query.sort || 'recent');
    if (BOOK_SORTS.indexOf(sort) < 0) sort = 'recent';
    state.books.filter = { status: status, tags: tags, within: within };
    state.books.sort = sort;
  }

  /** 把状态 / 标签 / 排序写回 URL（用 replaceState，避免每次点击都压栈） */
  function syncBooksHash() {
    var f = state.books.filter;
    var params = new URLSearchParams();
    if (f.status) params.set('status', f.status);
    if (f.tags.length) params.set('tags', f.tags.join(','));
    if (f.within) params.set('finished_within', f.within);
    params.set('sort', state.books.sort || 'recent');
    var hash = '#/books?' + params.toString();
    if (location.hash === hash) return;
    try {
      history.replaceState(null, '', hash);
    } catch (err) {
      /* 某些环境禁止 replaceState，忽略 */
    }
  }

  function syncBooksToolbar() {
    var q = $('#book-search');
    if (q) q.value = state.books.q;
    var sort = $('#book-sort');
    if (sort) sort.value = state.books.sort;
    var status = $('#book-status');
    if (status) status.value = state.books.filter.status;
    var hidden = $('#book-hidden');
    if (hidden) hidden.checked = state.books.hidden;
    updateTagPanelButton();
  }

  function updateTagPanelButton() {
    var badge = $('#tag-panel-count');
    if (!badge) return;
    var n = state.books.filter.tags.length;
    badge.textContent = String(n);
    badge.hidden = n === 0;
  }

  /* ---------------------------- 标签云 / 标签筛选 ---------------------------- */

  async function loadTagCloud() {
    try {
      var res = await api('/api/tags');
      state.tagCloud.items = Array.isArray(res && res.tags) ? res.tags : [];
    } catch (err) {
      state.tagCloud.items = [];
    }
    renderTagCloud();
    renderTagPanel();
  }

  function renderTagCloud() {
    var box = $('#books-tagcloud');
    if (!box) return;
    var items = state.tagCloud.items;
    if (!items.length) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    box.hidden = false;
    var selected = state.books.filter.tags;
    var expanded = state.tagCloud.expanded;
    box.innerHTML =
      '<div class="tag-cloud-head">' +
      '<span class="tag-cloud-title">标签云</span>' +
      '<button class="btn btn-sm" type="button" data-act="tag-cloud-toggle" id="tag-cloud-toggle">' +
      (expanded ? '收起' : '展开') + '</button>' +
      '</div>' +
      '<div class="tag-cloud-body' + (expanded ? ' is-expanded' : '') + '" id="tag-cloud-body">' +
      items.map(function (t) {
        var active = selected.indexOf(t.tag) >= 0;
        return '<button class="tag-chip' + (active ? ' is-active' : '') + '" type="button"' +
          ' data-act="tag-toggle" data-tag="' + esc(t.tag) + '">' + esc(t.tag) +
          '<span class="tag-num">' + esc(t.count) + '</span></button>';
      }).join('') +
      '</div>';
    syncTagCloudToggle();
  }

  /** 折叠两行；内容不溢出时隐藏「展开」按钮（无法测量时按数量兜底） */
  function syncTagCloudToggle() {
    var body = $('#tag-cloud-body');
    var btn = $('#tag-cloud-toggle');
    if (!btn) return;
    if (state.tagCloud.expanded) { btn.hidden = false; return; }
    var h = body ? (body.clientHeight || 0) : 0;
    var over = body ? (body.scrollHeight || 0) > h + 2 : false;
    if (!h) over = state.tagCloud.items.length > 10;
    btn.hidden = !over;
  }

  function renderTagPanel() {
    var panel = $('#tag-panel');
    if (!panel) return;
    var items = state.tagCloud.items;
    var selected = state.books.filter.tags;
    if (!items.length) {
      panel.innerHTML = '<div class="empty">还没有标签</div>';
      return;
    }
    panel.innerHTML = items.map(function (t) {
      var on = selected.indexOf(t.tag) >= 0;
      return '<button class="tag-option' + (on ? ' on' : '') + '" type="button" data-act="tag-toggle"' +
        ' data-tag="' + esc(t.tag) + '">' +
        '<span class="tag-check">' + (on ? '✓' : '') + '</span>' +
        '<span class="tag-option-name">' + esc(t.tag) + '</span>' +
        '<span class="tag-option-count">' + esc(t.count) + '</span></button>';
    }).join('');
  }

  function setTagPanel(open) {
    var panel = $('#tag-panel');
    var box = $('#books-tag-select');
    var btn = box ? box.querySelector('[data-act="tag-panel-toggle"]') : null;
    if (!panel) return;
    panel.hidden = !open;
    if (box) box.classList.toggle('is-open', !!open);
    if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function closeTagPanel() {
    setTagPanel(false);
  }

  function toggleTagFilter(tag) {
    if (!tag) return;
    var tags = state.books.filter.tags;
    var i = tags.indexOf(tag);
    if (i >= 0) tags.splice(i, 1);
    else tags.push(tag);
    syncBooksHash();
    renderBooksFilter();
    renderTagCloud();
    renderTagPanel();
    updateTagPanelButton();
    loadBooks();
  }

  function renderBooksFilter() {
    var box = $('#books-filter');
    if (!box) return;
    var f = state.books.filter;
    var parts = [];

    if (f.status) {
      parts.push('<span class="filter-chip"><span class="filter-chip-label">状态</span>' +
        esc(STATUS_LABEL[f.status] || f.status) + '</span>');
    }
    if (f.within) {
      parts.push('<span class="filter-chip"><span class="filter-chip-label">时间</span>近 ' +
        esc(f.within) + ' 天读完</span>');
    }
    f.tags.forEach(function (t) {
      parts.push('<span class="filter-chip"><span class="filter-chip-label">标签</span>' + esc(t) +
        '<button class="chip-x" type="button" data-act="tag-remove" data-tag="' + esc(t) +
        '" aria-label="移除标签">✕</button></span>');
    });

    if (!parts.length) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    box.hidden = false;
    var count = state.books.loaded ? ' · ' + state.books.items.length + ' 本' : '';
    box.innerHTML = '<span class="filter-chip-label">已筛选' + esc(count) + '</span>' +
      parts.join('') +
      '<button class="btn btn-sm" type="button" data-act="clear-books-filter">清除筛选</button>';
  }

  async function loadBooks() {
    var grid = $('#books-grid');
    if (!grid) return;
    var reqId = state.books.reqId + 1;
    state.books.reqId = reqId;
    state.books.loaded = false;
    renderBooksFilter();
    updateTagPanelButton();

    if (!state.books.items.length) grid.innerHTML = skeletonCards(6);

    var params = new URLSearchParams();
    if (state.books.q) params.set('q', state.books.q);
    params.set('sort', state.books.sort || 'recent');
    if (state.books.hidden) params.set('hidden', '1');
    if (state.books.filter.status) params.set('status', state.books.filter.status);
    if (state.books.filter.within) params.set('finished_within', state.books.filter.within);
    if (state.books.filter.tags.length) {
      params.set('tags', state.books.filter.tags.join(','));
      params.set('tag_mode', 'any');
    }

    try {
      var data = await api('/api/books?' + params.toString());
      if (reqId !== state.books.reqId) return;
      state.books.items = Array.isArray(data && data.books) ? data.books : [];
      state.books.loaded = true;
      renderBooks();
      renderBooksFilter();
    } catch (err) {
      if (reqId !== state.books.reqId) return;
      grid.innerHTML = '<div class="empty">加载失败：' + esc(err.message) + '</div>';
      toast('书籍列表加载失败：' + err.message, 'error');
    }
  }

  /** 卡片上的百分比：整数不带小数（62%），否则保留一位（62.5%） */
  function fmtPctShort(v) {
    var n = Math.round(num(v) * 10) / 10;
    return (n % 1 === 0 ? String(Math.round(n)) : n.toFixed(1)) + '%';
  }

  function bookCard(b) {
    var hasProg = b.progress !== null && b.progress !== undefined && isFinite(Number(b.progress));
    var prog = hasProg ? clamp(num(b.progress), 0, 100) : 0;
    var cover = safeUrl(b.cover);
    var status = String(b.status || '');
    var tags = Array.isArray(b.tags) ? b.tags : [];
    var recent = b.last_date ? ('最近阅读 ' + fmtDate(b.last_date)) : '暂无阅读记录';
    var maxTags = 3;
    var shown = tags.slice(0, maxTags);
    var rest = tags.length - shown.length;

    var tagHtml = '';
    if (tags.length) {
      tagHtml = '<div class="book-tags">' + shown.map(function (t) {
        return '<button class="tag-chip" type="button" data-act="filter-tag" data-tag="' + esc(t) +
          '" title="筛选此标签">' + esc(t) + '</button>';
      }).join('') +
        (rest > 0
          ? '<span class="tag-chip tag-more" title="' + esc(tags.slice(maxTags).join('、')) + '">+' + rest + '</span>'
          : '') +
        '</div>';
    }

    return '<article class="book-card" role="button" tabindex="0" data-act="open-book" data-id="' + esc(b.id) + '">' +
      '<div class="book-cover-col">' +
      '<div class="cover">' + coverHtml(cover, b.title) + '</div>' +
      (hasProg
        ? '<div class="cover-progress">' +
          '<div class="mini-bar"><i style="width:' + prog.toFixed(1) + '%"></i></div>' +
          '<span class="mini-pct">' + esc(fmtPctShort(prog)) + '</span>' +
          '</div>'
        : '') +
      '</div>' +
      '<div class="book-info">' +
      '<div class="book-title">' + esc(b.title || '未命名') +
      (Number(b.visible) === 0 ? '<span class="badge">已隐藏</span>' : '') + '</div>' +
      '<div class="book-author">' + esc(b.author || '未知作者') +
      (status ? ' ' + statusBadge(status) : '') + '</div>' +
      '<div class="book-meta-line"><span>' + esc(recent) + '</span><span>' + shortTxt(b.ms) + '</span></div>' +
      tagHtml +
      '</div></article>';
  }

  function renderBooks() {
    var grid = $('#books-grid');
    if (!grid) return;
    var items = state.books.items;
    if (!items.length) {
      var f = state.books.filter;
      var filtered = f.status || f.within || f.tags.length;
      var hint = state.books.q
        ? '没有找到匹配「' + esc(state.books.q) + '」的书籍'
        : (filtered ? '没有符合筛选条件的书籍' : (state.books.hidden ? '没有已隐藏的书籍' : '还没有导入任何书籍，先去「同步」上传备份'));
      grid.innerHTML = '<div class="empty">' + hint + '</div>';
      return;
    }
    grid.innerHTML = items.map(bookCard).join('');
  }

  /* ============================ 书籍详情页 ============================ */

  function bookData() {
    if (!state.book) return null;
    if (!state.book.data) state.book.data = {};
    if (!state.book.data.book) state.book.data.book = {};
    return state.book.data;
  }

  async function loadBookPage(id) {
    state.book = {
      id: String(id), data: null, merges: [], tags: [],
      showMerges: false, showFiles: false, editing: false
    };
    var host = $('#book-detail');
    if (host) host.innerHTML = '<div class="card"><div class="empty">正在加载书籍详情…</div></div>';
    var crumb = $('#book-crumb');
    if (crumb) crumb.textContent = '书籍详情';

    try {
      var data = await api('/api/books/' + encodeURIComponent(id));
      var merges = null;
      try {
        merges = await api('/api/merges?book_id=' + encodeURIComponent(id));
      } catch (e) {
        merges = null;
      }
      if (!state.book || state.book.id !== String(id) || state.segs[1] !== String(id)) return;
      state.book.data = data || {};
      state.book.merges = Array.isArray(merges && merges.merges) ? merges.merges : [];
      renderBookPage();
    } catch (err) {
      if (!state.book || state.book.id !== String(id)) return;
      if (host) {
        host.innerHTML = '<div class="card">' +
          '<div class="notice notice-error"><span>加载失败：' + esc(err.message) + '</span></div>' +
          '<a class="btn btn-sm" href="#/books">返回书籍列表</a></div>';
      }
      toast('书籍详情加载失败：' + err.message, 'error');
    }
  }

  function renderBookPage() {
    var b = state.book;
    if (!b || !b.data) return;
    var data = b.data;
    var book = data.book || {};
    var host = $('#book-detail');
    if (!host) return;

    var crumb = $('#book-crumb');
    if (crumb) crumb.textContent = book.title || '书籍详情';
    if (book.title) document.title = book.title + ' · 静读阅读统计';

    host.innerHTML = b.editing ? bookEditHtml(b) : bookViewHtml(b);
  }

  function bookKpis(data, book) {
    var totals = data.totals || {};
    var cards = [
      { label: '总时长', value: fmtMs(totals.ms) },
      { label: '阅读天数', value: num(totals.days) + ' 天' },
      { label: '首次阅读', value: fmtDate(totals.first_date) },
      { label: '最近阅读', value: fmtDate(totals.last_date) },
      { label: '字数', value: fmtWords(totals.words) }
    ];
    if (book.finished_at) cards.push({ label: '完成日期', value: fmtDate(book.finished_at) });
    return '<div class="kpi-grid detail-kpis">' + cards.map(kpiHtml).join('') + '</div>';
  }

  function devicesBlock(devices, totalMs) {
    if (!devices.length) return '<div class="empty">没有设备记录</div>';
    return '<ul class="dev-list">' + devices.map(function (dv) {
      var pct = totalMs > 0 ? (num(dv.ms) / totalMs) * 100 : 0;
      return '<li class="dev-list-row">' +
        '<span class="dev-list-name"><i style="background:' + esc(chartVar(dv.id)) + '"></i>' +
        esc(deviceName(dv)) + '</span>' +
        '<span class="dev-list-ms">' + msTxt(dv.ms) + '</span>' +
        '<span class="dev-list-pct">' + esc(fmtPct(pct)) + '</span>' +
        '</li>';
    }).join('') + '</ul>';
  }

  function filesBlock(files, bookId, expanded) {
    if (!files.length) return '<div class="empty">没有关联文件</div>';
    var limit = 3;
    var shown = expanded ? files : files.slice(0, limit);
    var cross = files.length - shown.length;
    var html = '<ul class="file-list">' + shown.map(function (f) {
      var fp = f.progress !== null && f.progress !== undefined;
      return '<li class="file-row">' +
        '<div class="file-main">' +
        '<div class="file-key">' + esc(f.key || '未命名文件') + '</div>' +
        '<div class="file-path">' + esc(f.path || '') + '</div>' +
        '</div>' +
        '<div class="file-stat">' + msTxt(f.ms) +
        (fp ? ' · ' + esc(fmtPct(clamp(num(f.progress), 0, 100))) : '') + '</div>' +
        '<button class="btn btn-sm" type="button" data-act="unlink-file" data-id="' + esc(bookId) +
        '" data-file="' + esc(f.id) + '">拆分到新书</button>' +
        '</li>';
    }).join('') + '</ul>';

    if (files.length > limit) {
      html += '<button class="btn btn-sm fold-btn" type="button" data-act="toggle-files">' +
        (expanded ? '收起' : '展开其余 ' + cross + ' 个') + '</button>';
    }
    return html;
  }

  function mergesBlock(merges, expanded) {
    if (!merges.length) return '<div class="empty">没有合并记录</div>';
    var limit = 3;
    var shown = expanded ? merges : merges.slice(0, limit);
    var cross = merges.length - shown.length;
    var html = '<ul class="merge-list">' + shown.map(function (m) {
      var sources = Array.isArray(m.sources) ? m.sources : [];
      var names = sources.map(function (s) { return s.title || ('书籍 #' + s.id); }).join('、');
      return '<li class="merge-row">' +
        '<div class="merge-main">' +
        '<div class="merge-title">合并了 ' + esc(num(m.file_count)) + ' 个文件</div>' +
        '<div class="merge-sub">' + esc(names || '（来源已删除）') + ' · ' + esc(fmtDateTime(m.created_at)) + '</div>' +
        '</div>' +
        '<button class="btn btn-sm" type="button" data-act="merge-undo" data-id="' + esc(m.id) + '">撤销</button>' +
        '</li>';
    }).join('') + '</ul>';

    if (merges.length > limit) {
      html += '<button class="btn btn-sm fold-btn" type="button" data-act="toggle-merges">' +
        (expanded ? '收起' : '展开全部 ' + merges.length + ' 条') + '</button>';
    }
    return html;
  }

  function timelineBlock(timeline) {
    if (!timeline.length) return '<div class="empty">暂无按日记录</div>';
    return '<ul class="tl-rows">' + timeline.map(function (t) {
      var devs = (Array.isArray(t.devices) ? t.devices : []).filter(function (dv) { return num(dv.ms) > 0; });
      var hasPct = t.percent !== null && t.percent !== undefined;
      var pct = hasPct ? clamp(num(t.percent), 0, 100) : 0;
      return '<li class="tl-row">' +
        '<div class="tl-row-head">' +
        '<span class="tl-date">' + esc(fmtDate(t.date)) + '</span>' +
        '<span class="tl-ms">' + msTxt(t.ms) + '</span>' +
        (hasPct ? '<span class="tl-pct">' + esc(fmtPct(pct)) + '</span>' : '') +
        '</div>' +
        (devs.length ? '<div class="chips">' + devs.map(function (dv) {
          return '<span class="chip"><i style="background:' + esc(chartVar(dv.id)) + '"></i>' +
            esc(deviceName(dv)) + ' ' + devTxt(dv.ms) + '</span>';
        }).join('') + '</div>' : '') +
        (hasPct ? '<div class="bar bar-sm"><i style="width:' + pct.toFixed(1) + '%"></i></div>' : '') +
        '</li>';
    }).join('') + '</ul>';
  }

  function bookViewHtml(b) {
    var data = b.data || {};
    var book = data.book || {};
    var totals = data.totals || {};
    var files = Array.isArray(data.files) ? data.files : [];
    var devices = Array.isArray(data.devices) ? data.devices : [];
    var timeline = Array.isArray(data.timeline) ? data.timeline : [];
    var merges = Array.isArray(b.merges) ? b.merges : [];

    var cover = safeUrl(book.cover);
    var hasProg = totals.progress !== null && totals.progress !== undefined;
    var prog = hasProg ? clamp(num(totals.progress), 0, 100) : 0;
    var status = String(book.status || '');
    var totalMs = num(totals.ms);

    var out = [];

    out.push('<div class="card book-hero">');
    out.push('<div class="book-hero-cover">' + coverHtml(cover, book.title) + '</div>');
    out.push('<div class="book-hero-main">');
    out.push('<div class="book-hero-top"><h1>' + esc(book.title || '未命名') + '</h1>' +
      '<button class="btn btn-sm btn-primary" type="button" data-act="book-edit">编辑</button></div>');
    out.push('<div class="book-hero-sub">' + esc(book.author || '未知作者') +
      statusBadge(status) + '</div>');
    if (Array.isArray(book.tags) && book.tags.length) {
      out.push('<div class="chips book-tag-chips">' + book.tags.map(function (t) {
        return '<button class="tag-chip" type="button" data-act="tag-filter-jump" data-tag="' + esc(t) +
          '" title="按此标签筛选">' + esc(t) + '</button>';
      }).join('') + '</div>');
    }
    if (hasProg) {
      out.push('<div class="book-progress">' +
        '<div class="bar"><i style="width:' + prog.toFixed(1) + '%"></i></div>' +
        '<div class="book-progress-meta">' + esc(fmtPct(prog)) + ' · 总计 ' + msTxt(totalMs) + '</div>' +
        '</div>');
    }
    if (book.description) {
      out.push('<p class="book-desc" title="' + esc(book.description) + '">' +
        esc(book.description) + '</p>');
    }
    out.push('</div></div>');

    out.push(bookKpis(data, book));

    out.push('<div class="card"><div class="card-head"><h2>我的简评</h2></div>' +
      '<div class="review-box' + (book.review ? '' : ' is-empty') + '">' +
      (book.review ? esc(book.review) : '还没有写简评') + '</div>' +
      '</div>');

    out.push('<div class="grid-2">');
    out.push('<div class="card"><div class="card-head"><h2>涉及设备</h2>' +
      '<span class="tiny muted">' + esc(devices.length) + ' 台</span></div>' +
      devicesBlock(devices, totalMs) + '</div>');

    out.push('<div class="card"><div class="card-head"><h2>合并记录</h2>' +
      '<button class="btn btn-sm" type="button" data-act="merge-open" data-id="' + esc(b.id) +
      '">把其他书合并进来</button></div>' +
      mergesBlock(merges, !!b.showMerges) + '</div>');
    out.push('</div>');

    out.push('<div class="card"><div class="card-head"><h2>文件（' + esc(files.length) + '）</h2></div>' +
      filesBlock(files, b.id, !!b.showFiles) + '</div>');

    out.push('<div class="card"><div class="card-head"><h2>按日阅读记录</h2>' +
      '<span class="tiny muted">' + esc(timeline.length) + ' 条（最多 400 条）</span></div>' +
      timelineBlock(timeline) + '</div>');

    return out.join('');
  }

  function statusSelectHtml(selected) {
    return '<select class="input" id="bd-status">' + ['', 'unread', 'reading', 'finished', 'dropped'].map(function (s) {
      return '<option value="' + esc(s) + '"' + (String(selected || '') === s ? ' selected' : '') + '>' +
        esc(STATUS_LABEL[s]) + '</option>';
    }).join('') + '</select>';
  }

  function coverBoxHtml(cover, title) {
    return '<div class="book-hero-cover" id="edit-cover-preview">' + coverHtml(cover, title) + '</div>' +
      '<input type="file" id="bd-cover-file" accept="image/png,image/jpeg,image/webp,image/gif" hidden>' +
      '<div class="cover-actions">' +
      '<button class="btn btn-sm" type="button" data-act="pick-cover">上传封面</button>' +
      (safeUrl(cover) ? '<button class="btn btn-sm btn-danger-ghost" type="button" data-act="remove-cover">删除封面</button>' : '') +
      '</div>' +
      '<p class="tiny muted">PNG / JPEG / WebP / GIF，≤ 5MB</p>';
  }

  /* ---------------------------- 编辑态：标签编辑器 --------------------------- */

  function editTags() {
    if (!state.book) return [];
    if (!Array.isArray(state.book.tags)) state.book.tags = [];
    return state.book.tags;
  }

  function tagEditChipsHtml() {
    var tags = editTags();
    if (!tags.length) return '<span class="tiny muted">还没有标签</span>';
    return tags.map(function (t, i) {
      return '<span class="tag-edit-chip">' +
        '<button class="tag-move" type="button" data-act="tag-move-left" data-index="' + i + '"' +
        (i === 0 ? ' disabled' : '') + ' aria-label="前移">←</button>' +
        '<span class="tag-edit-name">' + esc(t) + '</span>' +
        '<button class="tag-move" type="button" data-act="tag-move-right" data-index="' + i + '"' +
        (i === tags.length - 1 ? ' disabled' : '') + ' aria-label="后移">→</button>' +
        '<button class="tag-x" type="button" data-act="tag-editor-remove" data-index="' + i + '"' +
        ' aria-label="删除标签">×</button>' +
        '</span>';
    }).join('');
  }

  function renderTagEditorChips() {
    var box = $('#bd-tag-chips');
    if (box) box.innerHTML = tagEditChipsHtml();
  }

  function addTagFromInput() {
    var input = $('#bd-tag-input');
    if (!input) return;
    var v = String(input.value || '').replace(/\s+/g, ' ').trim();
    if (!v) { if (input.focus) input.focus(); return; }
    var tags = editTags();
    var dup = tags.some(function (t) { return t.toLowerCase() === v.toLowerCase(); });
    if (dup) {
      toast('标签「' + v + '」已存在', 'error');
      input.value = '';
      return;
    }
    if (tags.length >= 30) {
      toast('一本书最多 30 个标签', 'error');
      return;
    }
    tags.push(v.slice(0, 40));
    input.value = '';
    renderTagEditorChips();
    if (input.focus) input.focus();
  }

  function removeEditTag(index) {
    var tags = editTags();
    if (index < 0 || index >= tags.length) return;
    tags.splice(index, 1);
    renderTagEditorChips();
  }

  function moveEditTag(index, delta) {
    var tags = editTags();
    var j = index + delta;
    if (index < 0 || index >= tags.length || j < 0 || j >= tags.length) return;
    var tmp = tags[index];
    tags[index] = tags[j];
    tags[j] = tmp;
    renderTagEditorChips();
  }

  function bookEditHtml(b) {
    var data = b.data || {};
    var book = data.book || {};
    var cover = safeUrl(book.cover);
    var status = String(book.status || '');
    var finishedAt = book.finished_at ? String(book.finished_at).slice(0, 10) : '';
    var manual = book.progress_manual === null || book.progress_manual === undefined
      ? '' : String(book.progress_manual);
    var autoPct = book.progress_auto === null || book.progress_auto === undefined
      ? null : num(book.progress_auto);

    return '<div class="card">' +
      '<div class="card-head"><h2>编辑书籍</h2><span class="tiny muted"># ' + esc(b.id) + '</span></div>' +
      '<div class="edit-grid">' +
      '<div class="edit-cover" id="edit-cover-box">' + coverBoxHtml(cover, book.title) + '</div>' +
      '<div class="edit-fields">' +
      '<div class="field"><label for="bd-title">书名</label>' +
      '<input class="input" id="bd-title" type="text" value="' + esc(book.title || '') + '"></div>' +
      '<div class="field"><label for="bd-author">作者</label>' +
      '<input class="input" id="bd-author" type="text" value="' + esc(book.author || '') + '"></div>' +
      '<div class="field"><label for="bd-status">阅读状态</label>' + statusSelectHtml(status) + '</div>' +
      '<div class="field"><label for="bd-progress">阅读进度（%）</label>' +
      '<input class="input" id="bd-progress" type="number" min="0" max="100" step="0.1" value="' +
      esc(manual) + '" placeholder="0–100，留空表示自动">' +
      '<span class="field-hint">若备份里的进度大于 1%，会自动覆盖这里的手动值' +
      (autoPct === null ? '' : '（当前备份进度 ' + esc(fmtPctShort(autoPct)) + '）') + '</span>' +
      '</div>' +
      '<div class="field" id="bd-finished-wrap"' + (status === 'finished' ? '' : ' hidden') + '>' +
      '<label for="bd-finished-at">完成日期</label>' +
      '<input class="input" id="bd-finished-at" type="date" value="' + esc(finishedAt) + '"></div>' +
      '<div class="field"><label for="bd-visible">是否展示</label>' +
      '<label class="switch-row"><input type="checkbox" id="bd-visible"' +
      (num(book.visible, 1) ? ' checked' : '') + '><span>在书籍列表中展示</span></label></div>' +
      '<div class="field field-full"><span class="field-label">标签</span>' +
      '<div class="tag-editor" id="bd-tag-editor">' +
      '<div class="tag-edit-chips" id="bd-tag-chips">' + tagEditChipsHtml() + '</div>' +
      '<div class="tag-add-row">' +
      '<label class="sr-only" for="bd-tag-input">新增标签</label>' +
      '<input class="input" id="bd-tag-input" type="text" maxlength="40" placeholder="输入标签后回车或点「添加」">' +
      '<button class="btn btn-sm" type="button" data-act="tag-add">添加</button>' +
      '</div></div></div>' +
      '<div class="field field-full"><label for="bd-desc">简介</label>' +
      '<textarea class="input" id="bd-desc" rows="3">' + esc(book.description || '') + '</textarea></div>' +
      '<div class="field field-full"><label for="bd-review">我的简评</label>' +
      '<textarea class="input" id="bd-review" rows="4" placeholder="写点什么…">' + esc(book.review || '') + '</textarea></div>' +
      '<p class="field-full form-hint">阅读进度 ≥ 97% 会自动标记为已读，完成日期默认取最后阅读日，可手动修改。</p>' +
      '</div>' +
      '</div>' +
      '<div class="form-actions">' +
      '<button class="btn btn-primary" type="button" data-act="book-save" data-id="' + esc(b.id) + '">保存</button>' +
      '<button class="btn" type="button" data-act="book-cancel">取消</button>' +
      '</div>' +
      '</div>';
  }

  /** 状态切到「已读」时显示完成日期，切走时隐藏并清空 */
  function toggleFinishedField() {
    var sel = $('#bd-status');
    var wrap = $('#bd-finished-wrap');
    if (!sel || !wrap) return;
    var isFinished = sel.value === 'finished';
    wrap.hidden = !isFinished;
    if (!isFinished) {
      var input = $('#bd-finished-at');
      if (input) input.value = '';
    }
  }

  async function saveBookDetail() {
    var b = state.book;
    if (!b || !b.data) return;
    var titleEl = $('#bd-title');
    var status = $('#bd-status') ? $('#bd-status').value : '';
    var payload = {
      title: titleEl ? titleEl.value.trim() : '',
      author: $('#bd-author') ? $('#bd-author').value.trim() : '',
      description: $('#bd-desc') ? $('#bd-desc').value : '',
      review: $('#bd-review') ? $('#bd-review').value : '',
      status: status,
      visible: ($('#bd-visible') && $('#bd-visible').checked) ? 1 : 0
    };
    // 后端只在状态为 finished 时接受 finished_at；留空表示「取最后阅读日」
    if (status === 'finished') {
      var fin = $('#bd-finished-at');
      payload.finished_at = fin ? fin.value : '';
    }
    // 手动进度：留空 = 清除（回落到备份进度）
    var progEl = $('#bd-progress');
    var progRaw = progEl ? String(progEl.value || '').trim() : '';
    if (progRaw !== '') {
      var pv = Number(progRaw);
      if (!isFinite(pv) || pv < 0 || pv > 100) {
        toast('阅读进度需要在 0–100 之间', 'error');
        return;
      }
      payload.progress_manual = pv;
    } else {
      payload.progress_manual = '';
    }
    if (!payload.title) {
      toast('书名不能为空', 'error');
      return;
    }

    var tags = editTags().slice();
    var btn = $('[data-act="book-save"]');
    if (btn) { btn.disabled = true; btn.textContent = '保存中…'; }
    try {
      await apiJSON('/api/books/' + encodeURIComponent(b.id), 'PATCH', payload);
      await apiJSON('/api/books/' + encodeURIComponent(b.id) + '/tags', 'PATCH', { tags: tags });
      toast('已保存', 'ok');
      state.books.loaded = false;
      state.tagCloud.items = [];
      await loadBookPage(b.id);
    } catch (err) {
      toast('保存失败：' + err.message, 'error');
      if (btn) { btn.disabled = false; btn.textContent = '保存'; }
    }
  }

  async function uploadCover(file) {
    var b = state.book;
    if (!b || !file) return;
    var okTypes = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'];
    if (okTypes.indexOf(file.type) < 0 && !/\.(png|jpe?g|webp|gif)$/i.test(file.name || '')) {
      toast('只支持 PNG / JPEG / WebP / GIF 图片', 'error');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      toast('图片不能超过 5MB', 'error');
      return;
    }
    var fd = new FormData();
    fd.append('cover', file);
    try {
      var res = await api('/api/books/' + encodeURIComponent(b.id) + '/cover', { method: 'POST', body: fd });
      var data = bookData();
      if (data && res && res.cover) data.book.cover = res.cover;
      var box = $('#edit-cover-box');
      if (box) box.innerHTML = coverBoxHtml(safeUrl(res && res.cover), (data && data.book.title) || '');
      toast('封面已更新', 'ok');
      state.books.loaded = false;
    } catch (err) {
      toast('封面上传失败：' + err.message, 'error');
    }
  }

  async function removeCover() {
    var b = state.book;
    if (!b) return;
    if (!window.confirm('确定删除这本书的封面吗？')) return;
    try {
      await api('/api/books/' + encodeURIComponent(b.id) + '/cover', { method: 'DELETE' });
      var data = bookData();
      if (data) data.book.cover = '';
      var box = $('#edit-cover-box');
      if (box) box.innerHTML = coverBoxHtml('', (data && data.book.title) || '');
      toast('封面已删除', 'ok');
      state.books.loaded = false;
    } catch (err) {
      toast('删除封面失败：' + err.message, 'error');
    }
  }

  async function unlinkFile(bookId, fileId) {
    if (fileId === undefined || fileId === null || fileId === '') {
      toast('缺少文件 ID，无法拆分', 'error');
      return;
    }
    if (!window.confirm('把该文件拆分成一本新书？拆分后阅读时间线会按文件分开统计。')) return;
    try {
      var res = await apiJSON('/api/books/' + encodeURIComponent(bookId) + '/unlink-file', 'POST', {
        file_id: Number(fileId)
      });
      toast('已拆分，新书 ID：' + (res && res.new_book_id !== undefined ? res.new_book_id : '未知'), 'ok');
      state.books.loaded = false;
      loadBookPage(bookId);
    } catch (err) {
      toast('拆分失败：' + err.message, 'error');
    }
  }

  async function undoMerge(mergeId) {
    if (!window.confirm('撤销这次合并？合并进来的文件会回到原来的书籍。')) return;
    try {
      var res = await api('/api/merges/' + encodeURIComponent(mergeId) + '/undo', { method: 'POST' });
      toast('已撤销合并：恢复 ' + num(res && res.restored_books) + ' 本书、' +
        num(res && res.files_restored) + ' 个文件', 'ok');
      state.books.loaded = false;
      if (state.book) loadBookPage(state.book.id);
    } catch (err) {
      toast('撤销失败：' + err.message, 'error');
    }
  }

  /* ============================== 合并向导 ============================ */

  function openMerge(targetId, targetTitle) {
    state.merge = {
      targetId: targetId,
      targetTitle: targetTitle || ('书籍 #' + targetId),
      sources: Object.create(null),
      list: [],
      preview: null,
      busy: false
    };
    openModal(
      '<div class="modal-head"><h2>合并书籍</h2>' +
      '<button class="icon-btn" type="button" data-act="modal-close" aria-label="关闭">✕</button></div>' +
      '<div class="modal-body" id="merge-body"></div>' +
      '<div class="modal-foot" id="merge-foot"></div>',
      'wide'
    );
    renderMergePick();
    loadMergeCandidates('');
  }

  function closeMerge() {
    state.merge = null;
    closeModal();
  }

  function renderMergePick() {
    var m = state.merge;
    if (!m) return;
    var body = $('#merge-body');
    var foot = $('#merge-foot');
    if (!body || !foot) return;

    body.innerHTML =
      '<div class="notice"><span>目标书籍：<b>' + esc(m.targetTitle) + '</b>。' +
      '被选中的源书籍会并入目标，源书籍本身将被删除（之后可在详情页的合并记录里撤销）。</span></div>' +
      '<div class="search" style="margin-bottom:4px">' +
      '<label class="sr-only" for="merge-search">搜索源书籍</label>' +
      '<input class="input" id="merge-search" type="search" placeholder="搜索源书籍（书名 / 作者）…" autocomplete="off" spellcheck="false">' +
      '</div>' +
      '<div class="chips selected-chips" id="merge-selected" style="margin-top:10px"></div>' +
      '<div class="pick-list" id="merge-candidates"><div class="empty">加载中…</div></div>';

    foot.innerHTML = '<button class="btn" type="button" data-act="modal-close">取消</button>' +
      '<button class="btn btn-primary" type="button" data-act="merge-preview" id="merge-next" disabled>预览合并</button>';

    var input = $('#merge-search');
    if (input) {
      input.addEventListener('input', debounce(function () {
        loadMergeCandidates(input.value.trim());
      }, 300));
    }
    renderMergeSelected();
  }

  async function loadMergeCandidates(q) {
    var m = state.merge;
    if (!m) return;
    var box = $('#merge-candidates');
    if (box) box.innerHTML = '<div class="empty">加载中…</div>';
    var params = new URLSearchParams();
    if (q) params.set('q', q);
    params.set('sort', 'title');
    try {
      var data = await api('/api/books?' + params.toString());
      if (!state.merge) return;
      var list = Array.isArray(data && data.books) ? data.books : [];
      m.list = list.filter(function (b) { return String(b.id) !== String(m.targetId); });
      renderMergeCandidates();
    } catch (err) {
      if (box) box.innerHTML = '<div class="empty">加载失败：' + esc(err.message) + '</div>';
      toast('候选书籍加载失败：' + err.message, 'error');
    }
  }

  function renderMergeCandidates() {
    var m = state.merge;
    var box = $('#merge-candidates');
    if (!m || !box) return;
    if (!m.list.length) {
      box.innerHTML = '<div class="empty">没有可选的书籍</div>';
      return;
    }
    box.innerHTML = m.list.map(function (b) {
      var on = !!m.sources[String(b.id)];
      return '<button class="pick-row' + (on ? ' on' : '') + '" type="button" data-act="merge-toggle" data-id="' + esc(b.id) + '">' +
        '<span class="pick-check">' + (on ? '✓' : '') + '</span>' +
        '<span class="pick-title">' + esc(b.title || '未命名') + '</span>' +
        '<span class="pick-sub">' + shortTxt(b.ms) + ' · ' + esc(num(b.days)) + ' 天</span>' +
        '</button>';
    }).join('');
  }

  function renderMergeSelected() {
    var m = state.merge;
    if (!m) return;
    var box = $('#merge-selected');
    if (!box) return;
    var keys = Object.keys(m.sources);
    box.innerHTML = keys.map(function (k) {
      var s = m.sources[k];
      return '<span class="chip">' + esc(s.title || ('书籍 #' + k)) +
        '<button class="chip-x" type="button" data-act="merge-remove" data-id="' + esc(k) +
        '" aria-label="移除">✕</button></span>';
    }).join('');
    var next = $('#merge-next');
    if (next) next.disabled = keys.length === 0 || m.busy;
  }

  function mergeToggle(id) {
    var m = state.merge;
    if (!m) return;
    var key = String(id);
    if (m.sources[key]) {
      delete m.sources[key];
    } else {
      var found = null;
      for (var i = 0; i < m.list.length; i += 1) {
        if (String(m.list[i].id) === key) { found = m.list[i]; break; }
      }
      m.sources[key] = { id: Number(id), title: found ? found.title : ('书籍 #' + key) };
    }
    renderMergeCandidates();
    renderMergeSelected();
  }

  function mergeRemove(id) {
    var m = state.merge;
    if (!m) return;
    delete m.sources[String(id)];
    renderMergeCandidates();
    renderMergeSelected();
  }

  async function doMergePreview() {
    var m = state.merge;
    if (!m || m.busy) return;
    var ids = Object.keys(m.sources).map(Number).filter(function (n) { return isFinite(n); });
    if (!ids.length) {
      toast('请先选择至少一本源书籍', 'error');
      return;
    }
    m.busy = true;
    var btn = $('#merge-next');
    if (btn) { btn.disabled = true; btn.textContent = '预览中…'; }
    try {
      var data = await apiJSON('/api/merge/preview', 'POST', {
        target_book_id: Number(m.targetId),
        source_book_ids: ids
      });
      if (!state.merge) return;
      m.preview = data || {};
      renderMergePreview();
    } catch (err) {
      toast('预览失败：' + err.message, 'error');
    } finally {
      if (state.merge) {
        m.busy = false;
        var again = $('#merge-next');
        if (again) { again.disabled = false; again.textContent = '预览合并'; }
        renderMergeSelected();
      }
    }
  }

  function mergeSeries(p) {
    var series = [];
    var target = p.target || {};
    series.push({
      key: String(target.id !== undefined ? target.id : 'target'),
      name: '目标 · ' + (target.title || '未命名'),
      color: 'var(--chart-1)'
    });
    (Array.isArray(p.sources) ? p.sources : []).forEach(function (s, i) {
      series.push({
        key: String(s.id),
        name: '源 · ' + (s.title || ('书籍 #' + s.id)),
        color: 'var(--chart-' + (((i + 1) % 10) + 1) + ')'
      });
    });
    return series;
  }

  function renderMergePreview() {
    var m = state.merge;
    if (!m || !m.preview) return;
    var p = m.preview;
    var body = $('#merge-body');
    var foot = $('#merge-foot');
    if (!body || !foot) return;

    var before = p.before || {};
    var after = p.after || {};
    var daily = Array.isArray(p.daily) ? p.daily : [];
    var series = mergeSeries(p);

    var rows = daily.map(function (row) {
      return { label: row.date, values: row.per_book || {} };
    });

    var chart = svgBars({
      rows: rows,
      series: series,
      height: 280,
      step: 10,
      emptyText: '最近 60 天没有可对比的阅读记录'
    });

    body.innerHTML =
      '<div class="notice"><span>确认后：源书籍的文件与阅读记录合并进「' +
      esc((p.target && p.target.title) || m.targetTitle) +
      '」，源书籍会被删除。合并后可在书籍详情的「合并记录」里撤销。</span></div>' +
      '<div class="cmp-grid">' +
      '<div class="cmp"><div class="cmp-label">合并前（仅目标书）</div>' +
      '<div class="cmp-v">' + msTxt(before.target_ms) + '</div>' +
      '<div class="cmp-sub">' + esc(num(before.target_days)) + ' 个阅读日</div></div>' +
      '<div class="cmp-arrow" aria-hidden="true">→</div>' +
      '<div class="cmp"><div class="cmp-label">合并后</div>' +
      '<div class="cmp-v">' + msTxt(after.ms) + '</div>' +
      '<div class="cmp-sub">' + esc(num(after.days)) + ' 个阅读日 · ' +
      esc(num(after.file_count)) + ' 个文件 · ' + esc(num(after.device_count)) + ' 台设备</div></div>' +
      '</div>' +
      '<h3 style="margin-top:6px">最近 60 天每日对比</h3>' +
      '<div class="legend" style="margin-bottom:8px">' + legendHtml(series) + '</div>' +
      '<div class="chart-box">' + chart + '</div>';

    foot.innerHTML = '<button class="btn" type="button" data-act="merge-back">返回选择</button>' +
      '<button class="btn btn-primary" type="button" data-act="merge-apply" id="merge-confirm">确认合并</button>';
  }

  async function doMergeApply() {
    var m = state.merge;
    if (!m || !m.preview) return;
    var ids = Object.keys(m.sources).map(Number).filter(function (n) { return isFinite(n); });
    var btn = $('#merge-confirm');
    if (btn) { btn.disabled = true; btn.textContent = '合并中…'; }
    try {
      var res = await apiJSON('/api/merge/apply', 'POST', {
        target_book_id: Number(m.targetId),
        source_book_ids: ids
      });
      var moved = num(res && res.files_moved);
      var targetId = m.targetId;
      closeMerge();
      toast('已合并 ' + moved + ' 个文件', 'ok');
      state.books.loaded = false;
      if (state.route === 'books' && state.segs[1] && state.segs[1] === String(targetId)) {
        loadBookPage(targetId);
      }
    } catch (err) {
      toast('合并失败：' + err.message, 'error');
      if (btn) { btn.disabled = false; btn.textContent = '确认合并'; }
    }
  }

  /* ================================ 设备 ============================== */

  function devStatHtml(value, label, title) {
    return '<div class="dev-stat"' + (title ? ' title="' + esc(title) + '"' : '') + '>' +
      '<b>' + value + '</b><span>' + esc(label) + '</span></div>';
  }

  async function loadDevices() {
    var box = $('#devices-grid');
    if (!box) return;
    box.innerHTML = '<div class="card"><div class="empty">加载中…</div></div>';
    try {
      var data = await api('/api/devices');
      state.devices = Array.isArray(data && data.devices) ? data.devices : [];
      renderDevices();
    } catch (err) {
      if (box) box.innerHTML = '<div class="card"><div class="empty">加载失败：' + esc(err.message) + '</div></div>';
      toast('设备列表加载失败：' + err.message, 'error');
    }
  }

  function devPriceNum(dv) {
    if (dv.price === null || dv.price === undefined || dv.price === '') return null;
    var n = Number(dv.price);
    return isFinite(n) ? n : null;
  }

  function devStatsHtml(dv) {
    var hasUtil = dv.utilization !== null && dv.utilization !== undefined;
    var hasCost = dv.cost_per_hour !== null && dv.cost_per_hour !== undefined;
    var daysOwned = dv.days_owned === null || dv.days_owned === undefined ? null : num(dv.days_owned);
    var price = devPriceNum(dv);
    var utilTitle = hasUtil
      ? '阅读 ' + num(dv.days) + ' 天 / 拥有 ' + (daysOwned === null ? '?' : daysOwned) + ' 天'
      : '未填写购买日期';

    return '<div class="dev-stats">' +
      devStatHtml(msTxt(dv.ms), '总时长') +
      devStatHtml(esc(num(dv.days)) + ' 天', '阅读天数') +
      devStatHtml(esc(num(dv.books)), '书籍数') +
      devStatHtml(hasUtil ? esc(fmtPct(dv.utilization)) : '—', '利用率', utilTitle) +
      devStatHtml(hasCost ? esc(fmtMoney(dv.cost_per_hour)) + '/小时' : '—', '每小时成本',
        price === null ? '未填写价格' : '价格 ' + fmtMoney(price) + ' / 总小时数') +
      devStatHtml(esc(num(dv.imports)), '导入次数') +
      '</div>';
  }

  /** 展示态：只读，右上角一个编辑按钮 */
  function deviceViewCard(dv) {
    var name = dv.name || '未知设备';
    var label = dv.label || '';
    var purchased = dv.purchased_on || '';
    var price = devPriceNum(dv);
    var daysOwned = dv.days_owned === null || dv.days_owned === undefined ? null : num(dv.days_owned);
    var sub = (label && label !== name ? '备注：' + label + ' · ' : '') +
      '最近阅读 ' + fmtDate(dv.last_date) + ' · 导入 ' + num(dv.imports) + ' 次';

    return '<div class="dev-card" data-device="' + esc(dv.id) + '">' +
      '<div class="dev-card-head">' +
      '<div class="dev-head-main">' +
      '<div class="dev-name">' + esc(name) + '</div>' +
      '<div class="dev-sub">' + esc(sub) + '</div>' +
      '</div>' +
      '<div class="dev-head-actions">' +
      (daysOwned !== null ? '<span class="dev-owned">已拥有 ' + esc(daysOwned) + ' 天</span>' : '') +
      '<button class="btn btn-sm" type="button" data-act="device-edit" data-id="' + esc(dv.id) +
      '">编辑</button>' +
      '</div>' +
      '</div>' +
      devStatsHtml(dv) +
      '<div class="dev-meta">' +
      '<div class="dev-meta-item"><span>购买日期</span><b>' + esc(purchased || '—') + '</b></div>' +
      '<div class="dev-meta-item"><span>价格</span><b>' +
      (price === null ? '—' : esc(fmtMoney(price))) + '</b></div>' +
      '</div>' +
      '</div>';
  }

  /** 编辑态：输入框 + 保存/取消 + 合并/删除（这两项只在编辑态出现） */
  function deviceEditCard(dv) {
    var label = dv.label || '';
    var purchased = dv.purchased_on || '';
    var price = fmtPrice(dv.price);
    var name = deviceName(dv);
    var others = state.devices.filter(function (x) { return String(x.id) !== String(dv.id); });
    var mergeOptions = others.length
      ? others.map(function (o) {
        return '<option value="' + esc(o.id) + '">' + esc(deviceName(o)) + '</option>';
      }).join('')
      : '<option value="">没有其它设备</option>';

    return '<div class="dev-card is-editing" data-device="' + esc(dv.id) + '">' +
      '<div class="dev-card-head">' +
      '<div class="dev-head-main">' +
      '<div class="dev-name">' + esc(dv.name || '未知设备') + '</div>' +
      '<div class="dev-sub">编辑中 · 保存后回到展示</div>' +
      '</div>' +
      '</div>' +
      devStatsHtml(dv) +
      '<div class="dev-form">' +
      '<label class="dev-field"><span>备注名</span>' +
      '<input class="input input-sm" data-field="label" type="text" value="' + esc(label) +
      '" placeholder="例如：手机"></label>' +
      '<label class="dev-field"><span>购买日期</span>' +
      '<input class="input input-sm" data-field="purchased_on" type="date" value="' + esc(purchased) + '"></label>' +
      '<label class="dev-field"><span>价格（元）</span>' +
      '<input class="input input-sm" data-field="price" type="number" min="0" step="0.01" value="' +
      esc(price) + '" placeholder="例如 1999"></label>' +
      '<div class="dev-form-actions">' +
      '<button class="btn btn-primary btn-sm" type="button" data-act="device-save" data-id="' +
      esc(dv.id) + '">保存</button>' +
      '<button class="btn btn-sm" type="button" data-act="device-cancel">取消</button>' +
      '</div>' +
      '</div>' +
      '<div class="dev-actions">' +
      '<div class="dev-merge">' +
      '<label class="sr-only" for="dev-merge-' + esc(dv.id) + '">合并到其它设备</label>' +
      '<select class="input input-sm dev-merge-select" id="dev-merge-' + esc(dv.id) + '"' +
      (others.length ? '' : ' disabled') + '>' + mergeOptions + '</select>' +
      '<button class="btn btn-sm" type="button" data-act="device-merge" data-id="' + esc(dv.id) +
      '" data-name="' + esc(name) + '"' + (others.length ? '' : ' disabled') +
      ' aria-label="合并到所选设备">合并</button>' +
      '</div>' +
      '<button class="btn btn-sm btn-danger-ghost" type="button" data-act="device-delete" data-id="' +
      esc(dv.id) + '" data-name="' + esc(name) + '" data-days="' + esc(num(dv.days)) +
      '">删除设备</button>' +
      '</div>' +
      '</div>';
  }

  function renderDevices() {
    var box = $('#devices-grid');
    if (!box) return;
    if (!state.devices.length) {
      box.innerHTML = '<div class="card"><div class="empty">还没有设备数据</div></div>';
      return;
    }
    // 顺序完全沿用后端返回（已按购买日期从新到旧），前端不再重排
    box.innerHTML = state.devices.map(function (dv) {
      var editing = state.deviceEdit !== null && String(state.deviceEdit) === String(dv.id);
      return editing ? deviceEditCard(dv) : deviceViewCard(dv);
    }).join('');
  }

  async function mergeDevice(btn) {
    var id = btn.getAttribute('data-id');
    var name = btn.getAttribute('data-name') || ('#' + id);
    var card = btn.closest('.dev-card');
    var sel = card ? card.querySelector('.dev-merge-select') : null;
    var targetId = sel ? String(sel.value || '') : '';
    if (!targetId) {
      toast('请先选择要合并到的目标设备', 'error');
      return;
    }
    var targetName = '设备 ' + targetId;
    if (sel && sel.options && sel.selectedIndex >= 0 && sel.options[sel.selectedIndex]) {
      targetName = sel.options[sel.selectedIndex].text || targetName;
    }
    if (!window.confirm('把「' + name + '」合并到「' + targetName + '」？\n同一天的重复数据会取较大值（不会相加），合并后「' +
      name + '」会被删除。')) return;

    btn.disabled = true;
    btn.textContent = '合并中…';
    try {
      var res = await apiJSON('/api/devices/' + encodeURIComponent(id) + '/merge', 'POST', {
        target_id: Number(targetId)
      });
      toast('已合并「' + name + '」→「' + targetName + '」：迁移 ' + num(res && res.moved_days) +
        ' 天，重叠 ' + num(res && res.overlapping_days) + ' 天（重复数据取较大值）', 'ok');
      state.deviceEdit = null;
      state.overview.deviceId = '';
      state.overview.data = null;
      await loadDevices();
      loadOverview();
    } catch (err) {
      toast('合并设备失败：' + err.message, 'error');
      btn.disabled = false;
      btn.textContent = '合并';
    }
  }

  async function deleteDevice(btn) {
    var id = btn.getAttribute('data-id');
    var name = btn.getAttribute('data-name') || ('#' + id);
    var days = num(btn.getAttribute('data-days'));
    if (!window.confirm('删除设备「' + name + '」？\n将删除该设备的全部阅读记录（' + days +
      ' 天），且不可撤销。')) return;

    btn.disabled = true;
    btn.textContent = '删除中…';
    try {
      var res = await api('/api/devices/' + encodeURIComponent(id), { method: 'DELETE' });
      toast('已删除设备「' + name + '」：移除 ' + num(res && res.removed_days) + ' 天记录', 'ok');
      state.deviceEdit = null;
      state.overview.deviceId = '';
      state.overview.data = null;
      await loadDevices();
      loadOverview();
    } catch (err) {
      toast('删除设备失败：' + err.message, 'error');
      btn.disabled = false;
      btn.textContent = '删除设备';
    }
  }

  async function saveDevice(btn) {
    var id = btn.getAttribute('data-id');
    var card = btn.closest('.dev-card');
    if (!card || !id) return;
    var labelEl = card.querySelector('[data-field="label"]');
    var dateEl = card.querySelector('[data-field="purchased_on"]');
    var priceEl = card.querySelector('[data-field="price"]');

    var label = labelEl ? labelEl.value.trim() : '';
    var purchased = dateEl ? dateEl.value.trim() : '';
    var priceRaw = priceEl ? priceEl.value.trim() : '';
    var price = '';
    if (priceRaw !== '') {
      var n = Number(priceRaw);
      if (!isFinite(n) || n < 0) {
        toast('价格必须是非负数字', 'error');
        return;
      }
      price = n;
    }

    btn.disabled = true;
    btn.textContent = '保存中…';
    try {
      await apiJSON('/api/devices/' + encodeURIComponent(id), 'PATCH', {
        label: label, purchased_on: purchased, price: price
      });
      toast('设备信息已保存', 'ok');
      state.deviceEdit = null;
      await loadDevices();
    } catch (err) {
      toast('保存失败：' + err.message, 'error');
      btn.disabled = false;
      btn.textContent = '保存';
    }
  }

  /* ================================ 同步 ============================== */

  async function loadSync() {
    var list = $('#sources-list');
    if (list) list.innerHTML = '<div class="empty">加载中…</div>';

    var results = await Promise.all([
      api('/api/sources').catch(function (err) { return { __error: err }; }),
      api('/api/imports').catch(function (err) { return { __error: err }; })
    ]);

    var srcRes = results[0];
    var impRes = results[1];

    if (srcRes && srcRes.__error) {
      if (list) list.innerHTML = '<div class="empty">加载失败：' + esc(srcRes.__error.message) + '</div>';
      toast('WebDAV 源加载失败：' + srcRes.__error.message, 'error');
    } else {
      state.sources = Array.isArray(srcRes && srcRes.sources) ? srcRes.sources : [];
      renderSources();
    }

    if (impRes && impRes.__error) {
      var impBox = $('#imports-list');
      if (impBox) impBox.innerHTML = '<div class="empty">加载失败：' + esc(impRes.__error.message) + '</div>';
    } else {
      renderImports(Array.isArray(impRes && impRes.imports) ? impRes.imports : []);
    }
  }

  function sourceStatusText(status) {
    if (!status) return '从未运行';
    if (status === 'ok') return '成功';
    if (status === 'error') return '失败';
    if (status === 'running') return '运行中';
    return String(status);
  }

  function renderSources() {
    var box = $('#sources-list');
    if (!box) return;
    var items = state.sources;
    if (!items.length) {
      box.innerHTML = '<div class="empty">还没有配置 WebDAV 源，点击右上角「新建源」添加</div>';
      return;
    }
    box.innerHTML = items.map(function (s) {
      var url = String(s.url || '');
      var remote = String(s.remote_path || '');
      var lastCls = s.last_status === 'ok' ? 'ok' : (s.last_status === 'error' ? 'err' : '');
      return '<div class="src-card">' +
        '<div class="src-head">' +
        '<span class="src-name">' + esc(s.name || '未命名源') + '</span>' +
        '<label class="switch" title="启用 / 停用">' +
        '<input type="checkbox" class="src-toggle" data-id="' + esc(s.id) + '"' +
        (num(s.enabled) ? ' checked' : '') + '><span></span></label>' +
        '</div>' +
        '<div class="src-url">' + esc(url || '未配置地址') +
        (remote ? '<br>' + esc(remote) : '') + '</div>' +
        '<div class="src-meta">' +
        '<div>计划：<code>' + esc(s.schedule || '未设置') + '</code></div>' +
        '<div>上次：<b class="' + lastCls + '">' + esc(sourceStatusText(s.last_status)) + '</b> · ' +
        esc(fmtDateTime(s.last_run_at)) + '</div>' +
        '<div>下次：' + esc(fmtDateTime(s.next_run_at)) + '</div>' +
        (s.last_message ? '<div>消息：' + esc(s.last_message) + '</div>' : '') +
        '</div>' +
        '<div class="src-actions">' +
        '<button class="btn btn-sm" type="button" data-act="source-test" data-id="' + esc(s.id) + '">测试连接</button>' +
        '<button class="btn btn-sm btn-primary" type="button" data-act="source-fetch" data-id="' + esc(s.id) + '">立即拉取</button>' +
        '<button class="btn btn-sm" type="button" data-act="source-edit" data-id="' + esc(s.id) + '">编辑</button>' +
        '<button class="btn btn-sm btn-danger" type="button" data-act="source-delete" data-id="' + esc(s.id) + '">删除</button>' +
        '</div>' +
        '<div class="src-job" id="job-' + esc(s.id) + '"></div>' +
        '</div>';
    }).join('');
  }

  function renderImports(items) {
    var box = $('#imports-list');
    if (!box) return;
    if (!items.length) {
      box.innerHTML = '<div class="empty">还没有导入记录</div>';
      return;
    }
    box.innerHTML = '<div class="table-wrap"><table class="table table-imports">' +
      '<thead><tr><th class="col-file">文件名</th><th>备份日期</th><th>设备</th><th>时间</th>' +
      '<th>书籍</th><th>天数</th><th>大小</th><th>操作</th></tr></thead>' +
      '<tbody>' + items.map(function (it) {
        var device = it.device_label || it.device || '—';
        var fname = it.filename || '—';
        return '<tr>' +
          '<td class="col-file"><div class="cell-main" title="' + esc(fname) + '">' + esc(fname) + '</div>' +
          (it.note ? '<div class="cell-note tiny muted" title="' + esc(it.note) + '">' + esc(it.note) + '</div>' : '') +
          '</td>' +
          '<td class="num">' + esc(fmtDate(it.backup_date)) + '</td>' +
          '<td>' + esc(device) + '</td>' +
          '<td class="num">' + esc(fmtDateTime(it.imported_at)) + '</td>' +
          '<td class="num">' + esc(num(it.books_seen)) + '</td>' +
          '<td class="num">' + esc(num(it.days_written)) + '</td>' +
          '<td class="num">' + esc(fmtBytes(it.size)) + '</td>' +
          '<td class="num"><button class="btn btn-sm btn-danger" type="button" data-act="import-delete" ' +
          'data-id="' + esc(it.id) + '" data-name="' + esc(it.filename || '') +
          '" data-days="' + esc(num(it.days_written)) + '">删除</button></td>' +
          '</tr>';
      }).join('') + '</tbody></table></div>';
  }

  async function deleteImport(id, name, days) {
    if (!window.confirm('删除导入「' + (name || ('#' + id)) + '」？\n会移除这次导入写入的 ' +
      num(days) + ' 天阅读记录，且不可撤销。')) return;
    try {
      var res = await api('/api/imports/' + encodeURIComponent(id), { method: 'DELETE' });
      toast('已删除导入：移除 ' + num(res && res.removed_days) + ' 天记录，影响 ' +
        num(res && res.affected_books) + ' 本书', 'ok');
      if (res && res.legacy) {
        toast('注意：这是 v1.1 之前的旧导入记录，没有逐行关联，可能没有移除任何每日记录', 'error');
      }
      state.overview.data = null;
      loadOverview();
      await loadSync();
    } catch (err) {
      toast('删除失败：' + err.message, 'error');
    }
  }

  function openSourceForm(source) {
    var s = source || {};
    var isEdit = !!(source && source.id !== undefined && source.id !== null);
    var checked = isEdit ? !!num(s.enabled) : true;

    openModal(
      '<div class="modal-head"><h2>' + (isEdit ? '编辑 WebDAV 源' : '新建 WebDAV 源') + '</h2>' +
      '<button class="icon-btn" type="button" data-act="modal-close" aria-label="关闭">✕</button></div>' +
      '<div class="modal-body">' +
      '<div class="field"><label for="sf-name">名称</label>' +
      '<input class="input" id="sf-name" type="text" value="' + esc(s.name || '') + '" placeholder="例如：家里 NAS"></div>' +
      '<div class="field"><label for="sf-url">WebDAV 地址</label>' +
      '<input class="input" id="sf-url" type="text" value="' + esc(s.url || '') + '" placeholder="https://dav.example.com/remote.php/dav"></div>' +
      '<div class="field"><label for="sf-username">用户名</label>' +
      '<input class="input" id="sf-username" type="text" value="' + esc(s.username || '') + '" autocomplete="off"></div>' +
      '<div class="field"><label for="sf-password">密码</label>' +
      '<input class="input" id="sf-password" type="password" value="" autocomplete="new-password" placeholder="' +
      (isEdit ? '留空则保持原密码不变' : '登录密码') + '"></div>' +
      '<div class="field"><label for="sf-path">远端路径</label>' +
      '<input class="input" id="sf-path" type="text" value="' + esc(s.remote_path || '') + '" placeholder="/Books/.mrpro"></div>' +
      '<div class="field"><label for="sf-schedule">定时计划（cron）</label>' +
      '<input class="input" id="sf-schedule" type="text" value="' + esc(s.schedule || '0 4 * * *') + '" placeholder="0 4 * * *"></div>' +
      '<div class="field"><label for="sf-device">设备名</label>' +
      '<input class="input" id="sf-device" type="text" value="' + esc(s.device_name || '') + '" placeholder="拉取到的数据记到哪台设备"></div>' +
      '<label class="switch-row" style="margin-bottom:10px"><input type="checkbox" id="sf-insecure"' +
      (num(s.insecure_tls) ? ' checked' : '') + '><span>忽略证书错误（自签名证书）</span></label>' +
      '<label class="switch-row"><input type="checkbox" id="sf-enabled"' + (checked ? ' checked' : '') +
      '><span>启用（按 cron 自动拉取）</span></label>' +
      '</div>' +
      '<div class="modal-foot">' +
      '<button class="btn" type="button" data-act="modal-close">取消</button>' +
      '<button class="btn btn-primary" type="button" data-act="source-save" data-id="' +
      (isEdit ? esc(s.id) : '') + '">保存</button></div>'
    );
  }

  async function saveSource(id) {
    var getVal = function (sel) {
      var el = $(sel);
      return el ? String(el.value || '').trim() : '';
    };
    var payload = {
      name: getVal('#sf-name'),
      url: getVal('#sf-url'),
      username: getVal('#sf-username'),
      remote_path: getVal('#sf-path'),
      schedule: getVal('#sf-schedule'),
      device_name: getVal('#sf-device'),
      insecure_tls: ($('#sf-insecure') && $('#sf-insecure').checked) ? 1 : 0,
      enabled: ($('#sf-enabled') && $('#sf-enabled').checked) ? 1 : 0
    };
    var password = getVal('#sf-password');
    if (password) payload.password = password;

    if (!payload.name) { toast('请填写名称', 'error'); return; }
    if (!payload.url) { toast('请填写 WebDAV 地址', 'error'); return; }

    var btn = $('[data-act="source-save"]');
    if (btn) btn.disabled = true;
    try {
      if (id) await apiJSON('/api/sources/' + encodeURIComponent(id), 'PATCH', payload);
      else await apiJSON('/api/sources', 'POST', payload);
      closeModal();
      toast(id ? '已保存' : '已创建', 'ok');
      await loadSync();
    } catch (err) {
      toast('保存失败：' + err.message, 'error');
      if (btn) btn.disabled = false;
    }
  }

  async function deleteSource(id) {
    var src = null;
    for (var i = 0; i < state.sources.length; i += 1) {
      if (String(state.sources[i].id) === String(id)) { src = state.sources[i]; break; }
    }
    if (!window.confirm('确定删除「' + ((src && src.name) || ('#' + id)) + '」这个 WebDAV 源吗？')) return;
    try {
      await api('/api/sources/' + encodeURIComponent(id), { method: 'DELETE' });
      toast('已删除', 'ok');
      await loadSync();
    } catch (err) {
      toast('删除失败：' + err.message, 'error');
    }
  }

  async function toggleSource(input) {
    var id = input.getAttribute('data-id');
    var enabled = input.checked ? 1 : 0;
    try {
      await apiJSON('/api/sources/' + encodeURIComponent(id), 'PATCH', { enabled: enabled });
      toast(enabled ? '已启用' : '已停用', 'ok');
      for (var i = 0; i < state.sources.length; i += 1) {
        if (String(state.sources[i].id) === String(id)) state.sources[i].enabled = enabled;
      }
    } catch (err) {
      input.checked = !input.checked;
      toast('切换失败：' + err.message, 'error');
    }
  }

  async function testSource(id, btn) {
    if (btn) { btn.disabled = true; btn.textContent = '测试中…'; }
    try {
      var res = await api('/api/sources/' + encodeURIComponent(id) + '/test', { method: 'POST' });
      var files = Array.isArray(res && res.files) ? res.files : [];
      var ok = res && res.ok !== false;
      var msg = (res && res.message) || (ok ? '连接成功' : '连接失败');
      openModal(
        '<div class="modal-head"><h2>连接测试</h2>' +
        '<button class="icon-btn" type="button" data-act="modal-close" aria-label="关闭">✕</button></div>' +
        '<div class="modal-body">' +
        '<div class="notice ' + (ok ? 'notice-ok' : 'notice-error') + '"><span>' + esc(msg) + '</span></div>' +
        '<h3 style="margin-top:0">远端 .mrpro 文件（' + files.length + '）</h3>' +
        (files.length
          ? '<ul class="file-list">' + files.map(function (f) {
            return '<li class="file-row"><div class="file-main">' +
              '<div class="file-key">' + esc(f.name || '—') + '</div>' +
              '<div class="file-path">' + esc(fmtDateTime(f.modified)) + '</div></div>' +
              '<div class="file-stat">' + esc(fmtBytes(f.size)) + '</div></li>';
          }).join('') + '</ul>'
          : '<div class="empty">远端没有找到 .mrpro 文件</div>') +
        '</div>' +
        '<div class="modal-foot"><button class="btn" type="button" data-act="modal-close">关闭</button></div>'
      );
    } catch (err) {
      toast('测试连接失败：' + err.message, 'error');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = '测试连接'; }
    }
  }

  async function fetchSource(id, btn) {
    var slot = document.getElementById('job-' + id);
    if (btn) { btn.disabled = true; btn.textContent = '拉取中…'; }
    if (slot) slot.innerHTML = '<span>正在启动任务…</span>';

    try {
      var res = await api('/api/sources/' + encodeURIComponent(id) + '/fetch', { method: 'POST' });
      var jobId = res && (res.job_id !== undefined && res.job_id !== null ? res.job_id : res.jobId);
      if (jobId === undefined || jobId === null) throw new Error('服务器未返回任务 ID');

      var started = Date.now();
      var finalJob = null;
      while (true) {
        await sleep(1500);
        var jr = await api('/api/jobs/' + encodeURIComponent(jobId));
        var job = (jr && jr.job) || {};
        if (slot) {
          slot.innerHTML = '<span>任务 #' + esc(jobId) + ' · ' +
            esc(sourceStatusText(job.status)) + '</span>' +
            (job.message ? '<div>' + esc(job.message) + '</div>' : '');
        }
        if (job.status === 'ok' || job.status === 'error') { finalJob = job; break; }
        if (Date.now() - started > 10 * 60 * 1000) throw new Error('任务超时（超过 10 分钟）');
      }

      if (finalJob && finalJob.status === 'ok') {
        toast('拉取完成' + (finalJob.message ? '：' + finalJob.message : ''), 'ok');
      } else {
        toast('拉取失败：' + ((finalJob && finalJob.message) || '未知错误'), 'error');
      }
      state.overview.data = null;
      await loadSync();

      var freshSlot = document.getElementById('job-' + id);
      if (freshSlot) {
        var okFinal = !!(finalJob && finalJob.status === 'ok');
        freshSlot.innerHTML = '<span class="' + (okFinal ? 'ok' : 'err') + '">任务 #' + esc(jobId) + ' · ' +
          esc(okFinal ? '成功' : '失败') +
          (finalJob && finalJob.message ? ' · ' + esc(finalJob.message) : '') + '</span>';
      }
    } catch (err) {
      toast('拉取失败：' + err.message, 'error');
      if (slot) slot.textContent = '拉取失败：' + err.message;
      if (btn) { btn.disabled = false; btn.textContent = '立即拉取'; }
    }
  }

  function importSummaryText(summary) {
    var s = summary || {};
    var bits = [];
    var books = s.books_seen !== undefined ? s.books_seen : s.books;
    var days = s.days_written !== undefined ? s.days_written : s.days;
    if (books !== undefined && books !== null) bits.push(books + ' 本书');
    if (days !== undefined && days !== null) bits.push(days + ' 天');
    if (s.stale) bits.push('较旧的备份，仅补充缺失日期');
    return bits.length ? '：' + bits.join(' / ') : '';
  }

  async function submitImport() {
    var fileInput = $('#import-file');
    var deviceInput = $('#import-device');
    var forceInput = $('#import-force');
    var btn = $('#import-submit');

    var file = fileInput && fileInput.files ? fileInput.files[0] : null;
    if (!file) { toast('请先选择一个 .mrpro 文件', 'error'); return; }

    var fd = new FormData();
    fd.append('file', file);
    fd.append('device_name', deviceInput ? deviceInput.value.trim() : '');
    if (forceInput && forceInput.checked) fd.append('force', '1');

    if (btn) { btn.disabled = true; btn.textContent = '上传中…'; }
    try {
      var res = await api('/api/import', { method: 'POST', body: fd });
      toast('导入完成' + importSummaryText(res && res.summary), 'ok');
      if (fileInput) fileInput.value = '';
      state.overview.data = null;
      loadOverview();
      await loadSync();
    } catch (err) {
      toast('导入失败：' + err.message, 'error');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = '上传并导入'; }
    }
  }

  /* ============================== 设置 / 关于 ========================= */

  async function loadAbout() {
    var box = $('#about-version');
    if (!box) return;
    box.innerHTML = '<span class="muted">正在读取…</span>';
    var health = null;
    try {
      health = await api('/api/health');
    } catch (err) {
      health = null;
    }
    if (!health) {
      box.innerHTML = '<span class="muted">无法获取版本信息（后端未响应）</span>';
      return;
    }
    box.innerHTML =
      '<div><div class="ver-num">v' + esc(health.version || '未知') + '</div>' +
      '<div class="tiny muted">Moon Reader Hub</div></div>' +
      '<div class="tiny muted">已收录 <b>' + esc(num(health.books)) + '</b> 本书 · ' +
      '<b>' + esc(num(health.days)) + '</b> 个阅读日</div>';
  }

  /* ============================ 模态框基础 ============================ */

  function openModal(html, size) {
    var root = $('#modal-root');
    if (!root) return;
    root.innerHTML = '<div class="modal-overlay" data-act="modal-close"></div>' +
      '<div class="modal' + (size === 'wide' ? ' modal-wide' : '') + '" role="dialog" aria-modal="true">' +
      html + '</div>';
    document.body.classList.add('no-scroll');
  }

  function closeModal() {
    var root = $('#modal-root');
    if (root) root.innerHTML = '';
    document.body.classList.remove('no-scroll');
  }

  /* ============================== 事件绑定 ============================ */

  function onClick(ev) {
    var target = ev.target;
    if (!target || !target.closest) return;

    // 点到标签下拉面板外面时收起面板
    if (!target.closest('#books-tag-select')) closeTagPanel();

    var el = target.closest('[data-act]');
    if (!el) return;

    var act = el.getAttribute('data-act');
    var id = el.getAttribute('data-id');

    switch (act) {
      case 'toggle-theme':
        toggleTheme();
        break;
      case 'open-book':
        ev.preventDefault();
        navTo('#/books/' + encodeURIComponent(id));
        break;
      case 'clear-books-filter':
        state.books.filter = { status: '', tags: [], within: '' };
        syncBooksToolbar();
        syncBooksHash();
        renderTagCloud();
        renderTagPanel();
        loadBooks();
        break;
      case 'tag-toggle':
        toggleTagFilter(el.getAttribute('data-tag'));
        break;
      case 'filter-tag':
        toggleTagFilter(el.getAttribute('data-tag'));
        break;
      case 'tag-filter-jump': {
        var tag = el.getAttribute('data-tag') || '';
        var params = new URLSearchParams();
        if (tag) params.set('tags', tag);
        navTo('#/books?' + params.toString());
        break;
      }
      case 'tag-remove': {
        var removeTag = el.getAttribute('data-tag') || '';
        var list = state.books.filter.tags;
        var idx = list.indexOf(removeTag);
        if (idx >= 0) {
          list.splice(idx, 1);
          syncBooksHash();
          renderBooksFilter();
          renderTagCloud();
          renderTagPanel();
          updateTagPanelButton();
          loadBooks();
        }
        break;
      }
      case 'tag-cloud-toggle':
        state.tagCloud.expanded = !state.tagCloud.expanded;
        renderTagCloud();
        break;
      case 'tag-panel-toggle':
        setTagPanel($('#tag-panel') ? $('#tag-panel').hidden : true);
        break;
      case 'tag-add':
        addTagFromInput();
        break;
      case 'tag-editor-remove':
        removeEditTag(Number(el.getAttribute('data-index')));
        break;
      case 'tag-move-left':
        moveEditTag(Number(el.getAttribute('data-index')), -1);
        break;
      case 'tag-move-right':
        moveEditTag(Number(el.getAttribute('data-index')), 1);
        break;
      case 'toggle-merges':
        if (state.book) { state.book.showMerges = !state.book.showMerges; renderBookPage(); }
        break;
      case 'toggle-files':
        if (state.book) { state.book.showFiles = !state.book.showFiles; renderBookPage(); }
        break;
      case 'book-edit':
        if (state.book) {
          var bk = (state.book.data && state.book.data.book) || {};
          state.book.tags = Array.isArray(bk.tags) ? bk.tags.slice() : [];
          state.book.editing = true;
          renderBookPage();
        }
        break;
      case 'book-cancel':
        if (state.book) { state.book.editing = false; renderBookPage(); }
        break;
      case 'book-save':
        saveBookDetail();
        break;
      case 'pick-cover': {
        var fi = $('#bd-cover-file');
        if (fi) fi.click();
        break;
      }
      case 'remove-cover':
        removeCover();
        break;
      case 'unlink-file':
        unlinkFile(id, el.getAttribute('data-file'));
        break;
      case 'merge-open': {
        var title = '';
        if (state.book && state.book.data && state.book.data.book) title = state.book.data.book.title || '';
        openMerge(id, title);
        break;
      }
      case 'merge-undo':
        undoMerge(id);
        break;
      case 'merge-toggle':
        mergeToggle(id);
        break;
      case 'merge-remove':
        mergeRemove(id);
        break;
      case 'merge-preview':
        doMergePreview();
        break;
      case 'merge-back':
        if (state.merge) {
          state.merge.preview = null;
          renderMergePick();
          loadMergeCandidates('');
        }
        break;
      case 'merge-apply':
        doMergeApply();
        break;
      case 'device-edit':
        state.deviceEdit = id;
        renderDevices();
        break;
      case 'device-cancel':
        state.deviceEdit = null;
        renderDevices();
        break;
      case 'device-save':
        saveDevice(el);
        break;
      case 'device-merge':
        mergeDevice(el);
        break;
      case 'device-delete':
        deleteDevice(el);
        break;
      case 'import-delete':
        deleteImport(id, el.getAttribute('data-name'), el.getAttribute('data-days'));
        break;
      case 'modal-close':
        closeModal();
        break;
      case 'source-new':
        openSourceForm(null);
        break;
      case 'source-edit': {
        var src = null;
        for (var i = 0; i < state.sources.length; i += 1) {
          if (String(state.sources[i].id) === String(id)) { src = state.sources[i]; break; }
        }
        openSourceForm(src || { id: id });
        break;
      }
      case 'source-delete':
        deleteSource(id);
        break;
      case 'source-save':
        saveSource(id);
        break;
      case 'source-test':
        testSource(id, el);
        break;
      case 'source-fetch':
        fetchSource(id, el);
        break;
      case 'import-submit':
        submitImport();
        break;
      default:
        break;
    }
  }

  function onChange(ev) {
    var t = ev.target;
    if (!t || !t.classList) return;
    if (t.id === 'bd-cover-file') {
      var file = t.files && t.files[0];
      if (file) uploadCover(file);
      t.value = '';
      return;
    }
    if (t.id === 'ov-device-filter') {
      state.overview.deviceId = t.value;
      loadOverview();
      return;
    }
    if (t.id === 'bd-status') {
      toggleFinishedField();
      return;
    }
    if (t.classList.contains('src-toggle')) toggleSource(t);
  }

  function onKeyDown(ev) {
    var t = ev.target;

    if (ev.key === 'Escape') {
      if ($('#tag-panel') && !$('#tag-panel').hidden) { closeTagPanel(); return; }
      if ($('#modal-root .modal')) { closeModal(); return; }
    }

    // 标签编辑器：输入框里回车 = 添加
    if (ev.key === 'Enter' && t && t.id === 'bd-tag-input') {
      ev.preventDefault();
      addTagFromInput();
      return;
    }

    if ((ev.key === 'Enter' || ev.key === ' ') && t && t.getAttribute &&
        t.getAttribute('role') === 'button' && t.getAttribute('data-act')) {
      ev.preventDefault();
      t.click();
    }
  }

  function bindStaticControls() {
    var search = $('#book-search');
    if (search) {
      search.addEventListener('input', debounce(function () {
        state.books.q = search.value.trim();
        loadBooks();
      }, 300));
    }
    var sort = $('#book-sort');
    if (sort) {
      sort.addEventListener('change', function () {
        state.books.sort = sort.value || 'recent';
        syncBooksHash();
        loadBooks();
      });
    }
    var status = $('#book-status');
    if (status) {
      status.addEventListener('change', function () {
        state.books.filter.status = status.value || '';
        syncBooksHash();
        loadBooks();
      });
    }
    var hidden = $('#book-hidden');
    if (hidden) {
      hidden.addEventListener('change', function () {
        state.books.hidden = !!hidden.checked;
        loadBooks();
      });
    }
  }

  function boot() {
    applyTheme(readStoredTheme(), false);
    document.addEventListener('click', onClick);
    document.addEventListener('change', onChange);
    document.addEventListener('keydown', onKeyDown);
    window.addEventListener('hashchange', function () { loadRoute(); });

    bindStaticControls();

    if (!location.hash) {
      try { history.replaceState(null, '', '#/overview'); } catch (err) { /* 忽略 */ }
    }
    loadRoute();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
