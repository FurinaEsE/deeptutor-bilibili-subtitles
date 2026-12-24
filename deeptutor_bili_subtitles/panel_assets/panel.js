/* Local-only console for the DeepTutor Bilibili subtitles plugin.
 * No third-party script, analytics or network request leaves this origin.
 */
(() => {
  'use strict';

  const byId = (id) => document.getElementById(id);
  const meta = (name) => document.querySelector(`meta[name="${name}"]`)?.content || '';
  const token = meta('panel-token');
  const deepTutorUrl = meta('deep-tutor-url') || 'http://localhost:3782';
  const LAST_SOURCE_KEY = 'deep-tutor-bili-panel:last-source';
  const IMPORT_MODE_KEY = 'deep-tutor-bili-panel:import-mode';

  const state = {
    loggedIn: false,
    username: '',
    pendingLogin: false,
    loginStage: 'waiting',
    loginExpiresAt: 0,
    downloads: [],
    current: null,
    selected: new Set(),
    working: false,
    online: true,
    loginPollTimer: null,
    toastTimer: null,
  };

  const el = {};
  for (const id of [
    'connectionPill', 'connectionText', 'loginCard', 'loginLoggedOut', 'btnLoginStart',
    'loginWaiting', 'qrImage', 'loginStateChip', 'loginStateText', 'btnQrRefresh',
    'loginLoggedIn', 'accountAvatar', 'accountName', 'btnLogout', 'courseCard',
    'sourceForm', 'sourceInput', 'btnListPages', 'sourceHint', 'courseNotice',
    'pagesSection', 'videoOwner', 'videoTitle', 'videoSub', 'selectionCount', 'btnSelectAll',
    'btnSelectNone', 'pagesList', 'btnDownload', 'forceDownload', 'importMode', 'btnImport',
    'downloadResult', 'importResult', 'importText', 'openWorkspace', 'libraryCard',
    'btnRefreshLibrary', 'historyEmpty', 'workspaceList', 'watchCard', 'btnOpenBilisail',
    'btnCurrent', 'watchSource', 'watchEmpty', 'watchNotice', 'watchResult', 'watchBvid',
    'watchTitleText', 'watchPart', 'watchPosition', 'watchDuration', 'watchProgress',
    'watchFreshness', 'watchPercent', 'cueCurrent', 'cueTime', 'cueText', 'watchInsight',
    'watchContext', 'watchNote', 'footerVersion', 'toast',
  ]) {
    el[id] = byId(id);
  }

  class ApiError extends Error {
    constructor(message, status = 0, code = '') {
      super(message);
      this.name = 'ApiError';
      this.status = status;
      this.code = code;
    }
  }

  function storageGet(key) {
    try { return window.localStorage.getItem(key); } catch (_) { return null; }
  }
  function storageSet(key, value) {
    try { window.localStorage.setItem(key, value); } catch (_) { /* private mode */ }
  }

  function setConnection(online) {
    state.online = online;
    el.connectionPill.classList.toggle('is-connecting', false);
    el.connectionPill.classList.toggle('is-offline', !online);
    el.connectionText.textContent = online ? '已连接 · 仅本机' : '操作台连接中断';
  }

  async function api(path, { method = 'GET', payload = null } = {}) {
    const init = {
      method,
      cache: 'no-store',
      headers: { Accept: 'application/json' },
    };
    if (method === 'POST') {
      init.headers['Content-Type'] = 'application/json';
      init.headers['X-Panel-Token'] = token;
      init.body = JSON.stringify(payload || {});
    }
    let response;
    try {
      response = await fetch(path, init);
    } catch (_) {
      setConnection(false);
      throw new ApiError('连接不上本地操作台。请确认启动窗口没有被关闭，然后刷新页面重试。', 0, 'NETWORK');
    }
    let data = null;
    try {
      data = await response.json();
    } catch (_) {
      setConnection(false);
      throw new ApiError(`操作台返回了无法解析的内容（HTTP ${response.status}）。请刷新页面重试。`, response.status, 'BAD_RESPONSE');
    }
    setConnection(true);
    if (!response.ok || !data || data.ok === false) {
      const message = (data && data.content) || `请求失败（HTTP ${response.status}）。`;
      const code = data && data.metadata && data.metadata.error_code || '';
      throw new ApiError(message, response.status, code);
    }
    return data;
  }

  function showToast(message, duration = 3400) {
    if (!message) return;
    window.clearTimeout(state.toastTimer);
    el.toast.textContent = message;
    el.toast.classList.add('is-visible');
    state.toastTimer = window.setTimeout(() => el.toast.classList.remove('is-visible'), duration);
  }

  function showNotice(element, type, message) {
    element.className = `notice ${type}`;
    element.textContent = message;
    element.hidden = false;
  }
  function clearNotice(element) {
    element.hidden = true;
    element.textContent = '';
    element.className = 'notice';
  }
  function showWatchNotice(type, message) {
    el.watchNotice.className = `watch-notice${type === 'info' ? ' is-info' : ''}`;
    el.watchNotice.textContent = message;
    el.watchNotice.hidden = false;
  }
  function clearWatchNotice() {
    el.watchNotice.hidden = true;
    el.watchNotice.textContent = '';
    el.watchNotice.className = 'watch-notice';
  }

  function errorMessage(error) {
    if (error instanceof ApiError) return error.message;
    return `操作没有完成：${error && error.message ? error.message : '未知错误'}`;
  }

  const actionButtonIds = [
    'btnLoginStart', 'btnQrRefresh', 'btnLogout', 'btnListPages', 'btnSelectAll',
    'btnSelectNone', 'btnDownload', 'btnImport', 'btnRefreshLibrary', 'btnOpenBilisail',
    'btnCurrent',
  ];

  function refreshActions() {
    const busy = state.working;
    const noSelection = !state.current || state.selected.size === 0;
    const disabled = {
      btnLoginStart: busy || state.loggedIn || state.pendingLogin,
      btnQrRefresh: busy || !state.pendingLogin,
      btnLogout: busy || !state.loggedIn || state.pendingLogin,
      btnListPages: busy,
      btnSelectAll: busy || !state.current,
      btnSelectNone: busy || !state.current,
      btnDownload: busy || noSelection,
      btnImport: busy || noSelection,
      btnOpenBilisail: busy,
      btnCurrent: busy,
      btnRefreshLibrary: busy,
    };
    for (const id of actionButtonIds) {
      if (el[id]) el[id].disabled = Boolean(disabled[id]);
    }
    el.forceDownload.disabled = busy;
    el.importMode.disabled = busy;
  }

  async function withBusy(button, label, work) {
    if (state.working) {
      showToast('一项操作正在进行，请等它完成后再点击。');
      return null;
    }
    state.working = true;
    const previousHtml = button.innerHTML;
    const previousDisabled = button.disabled;
    button.dataset.busy = 'true';
    button.setAttribute('aria-busy', 'true');
    if (label !== null) button.textContent = label;
    refreshActions();
    button.disabled = true;
    try {
      return await work();
    } finally {
      state.working = false;
      delete button.dataset.busy;
      button.removeAttribute('aria-busy');
      button.innerHTML = previousHtml;
      button.disabled = previousDisabled;
      refreshActions();
    }
  }

  function clock(seconds, padMinutes = true) {
    const total = Math.max(0, Math.floor(Number(seconds) || 0));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    const tail = `${String(minutes).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    if (hours > 0) return `${hours}:${tail}`;
    return padMinutes ? tail : `${minutes}:${String(secs).padStart(2, '0')}`;
  }

  function compactNumbers(values) {
    const numbers = [...new Set((values || []).map(Number).filter(Number.isFinite))].sort((a, b) => a - b);
    if (!numbers.length) return '';
    const ranges = [];
    let first = numbers[0];
    let previous = first;
    for (const number of numbers.slice(1)) {
      if (number === previous + 1) { previous = number; continue; }
      ranges.push(first === previous ? String(first) : `${first}-${previous}`);
      first = number;
      previous = number;
    }
    ranges.push(first === previous ? String(first) : `${first}-${previous}`);
    return ranges.join('、');
  }

  function shortTime(epochSeconds) {
    const value = Number(epochSeconds);
    if (!value) return '';
    const date = new Date(value * 1000);
    if (Number.isNaN(date.getTime())) return '';
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    const hour = String(date.getHours()).padStart(2, '0');
    const minute = String(date.getMinutes()).padStart(2, '0');
    return `${month}-${day} ${hour}:${minute}`;
  }

  // --------------------------------------------------------------------- login
  function updateLoginChip() {
    if (!state.pendingLogin) return;
    const left = Math.max(0, Math.ceil((state.loginExpiresAt - Date.now()) / 1000));
    if (left <= 0) {
      state.loginStage = 'expired';
      el.loginStateText.textContent = '二维码可能已过期，请点下方换一张';
      return;
    }
    const mm = Math.floor(left / 60);
    const ss = String(left % 60).padStart(2, '0');
    if (state.loginStage === 'scanned') {
      el.loginStateText.textContent = `已扫描 · 请在手机上确认（${mm}:${ss}）`;
    } else {
      el.loginStateText.textContent = `等待扫码 · 有效期 ${mm}:${ss}`;
    }
  }

  function renderLogin() {
    const waiting = state.pendingLogin;
    const loggedIn = state.loggedIn && !waiting;
    el.loginLoggedOut.hidden = waiting || loggedIn;
    el.loginWaiting.hidden = !waiting;
    el.loginLoggedIn.hidden = !loggedIn;
    if (loggedIn) {
      const name = state.username || '哔哩哔哩用户';
      el.accountName.textContent = name;
      el.accountAvatar.textContent = name.trim().slice(0, 1).toUpperCase() || 'B';
    }
    if (waiting) {
      const stamp = Date.now();
      el.qrImage.src = `/api/login/qr.svg?ts=${stamp}`;
      el.loginStateChip.className = 'state-chip is-waiting';
      updateLoginChip();
    }
    refreshActions();
  }

  function stopLoginPolling() {
    window.clearTimeout(state.loginPollTimer);
    state.loginPollTimer = null;
  }

  function scheduleLoginPolling(delay = 2500) {
    window.clearTimeout(state.loginPollTimer);
    state.loginPollTimer = window.setTimeout(pollLoginStatus, delay);
  }

  function startLoginPolling() {
    stopLoginPolling();
    scheduleLoginPolling(1800);
  }

  async function pollLoginStatus() {
    state.loginPollTimer = null;
    if (!state.pendingLogin) return;
    if (state.working || document.hidden) {
      scheduleLoginPolling(1400);
      return;
    }
    try {
      const data = await api('/api/login/status', { method: 'POST', payload: {} });
      const md = data.metadata || {};
      if (md.state === 'logged_in') {
        state.pendingLogin = false;
        state.loggedIn = true;
        state.username = md.username || state.username;
        state.loginStage = 'waiting';
        stopLoginPolling();
        await loadState();
        showToast(`登录成功，欢迎 ${state.username || 'B站同学'}。`, 4200);
        return;
      }
      if (md.state === 'scanned') {
        state.loginStage = 'scanned';
        updateLoginChip();
        scheduleLoginPolling(2000);
        return;
      }
      if (md.state === 'expired' || md.state === 'logged_out') {
        state.pendingLogin = false;
        state.loginStage = 'waiting';
        stopLoginPolling();
        showToast(data.content || '登录二维码已失效，请重新生成。', 4200);
        await loadState();
        return;
      }
      if (data.success || md.state === 'waiting') {
        state.loginStage = 'waiting';
        updateLoginChip();
      }
      scheduleLoginPolling(2600);
    } catch (error) {
      if (error && error.code === 'PANEL_BUSY') {
        scheduleLoginPolling(1500);
      } else if (error && error.code === 'NETWORK') {
        scheduleLoginPolling(5000);
      } else {
        scheduleLoginPolling(5000);
      }
    }
  }

  async function startOrRefreshLogin(button) {
    await withBusy(button, '生成二维码…', async () => {
      try {
        const data = await api('/api/login/start', { method: 'POST', payload: {} });
        if (!data.success) {
          showToast(data.content || '暂时无法生成登录二维码。', 4500);
          return;
        }
        const md = data.metadata || {};
        state.pendingLogin = true;
        state.loggedIn = false;
        state.username = '';
        state.loginStage = md.state === 'scanned' ? 'scanned' : 'waiting';
        const expires = Number(md.expires_in_seconds);
        state.loginExpiresAt = Date.now() + (Number.isFinite(expires) && expires > 0 ? expires : 180) * 1000;
        renderLogin();
        startLoginPolling();
        showToast('二维码已生成，打开手机哔哩哔哩扫一扫。');
      } catch (error) {
        showToast(errorMessage(error), 5000);
      }
    });
  }

  async function logout() {
    if (!window.confirm('退出后需要重新扫码才能获取字幕，确定退出吗？')) return;
    await withBusy(el.btnLogout, '正在退出…', async () => {
      try {
        const data = await api('/api/logout', { method: 'POST', payload: {} });
        if (!data.success) {
          showToast(data.content || '退出登录没有完成。', 4500);
          return;
        }
        state.loggedIn = false;
        state.username = '';
        state.pendingLogin = false;
        state.loginStage = 'waiting';
        stopLoginPolling();
        renderLogin();
        showToast('已退出登录，插件保存的会话凭据已清除。');
      } catch (error) {
        showToast(errorMessage(error), 5000);
      }
    });
  }

  // ------------------------------------------------------------------ library
  function renderLibrary() {
    el.workspaceList.replaceChildren();
    const rows = Array.isArray(state.downloads) ? state.downloads : [];
    el.historyEmpty.hidden = rows.length > 0;
    for (const row of rows) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'course-item';
      button.setAttribute('aria-label', `把 ${row.bvid} 填入课程地址`);
      const icon = document.createElement('span');
      icon.className = 'course-item-icon';
      icon.setAttribute('aria-hidden', 'true');
      icon.textContent = '▤';
      const main = document.createElement('span');
      main.className = 'course-item-main';
      const title = document.createElement('span');
      title.className = 'course-item-title';
      title.textContent = row.title || row.bvid;
      const details = document.createElement('span');
      details.className = 'course-item-meta';
      const metaParts = [row.bvid];
      if (row.owner) metaParts.push(row.owner);
      metaParts.push(`已保存 ${Number(row.saved_pages) || 0}/${Number(row.total_pages) || 0} P`);
      const updated = shortTime(row.updated_epoch);
      if (updated) metaParts.push(`更新于 ${updated}`);
      details.textContent = metaParts.join(' · ');
      main.append(title, details);
      const side = document.createElement('span');
      side.className = 'course-item-side';
      const badge = document.createElement('span');
      badge.className = `course-item-badge${row.has_native_timeline ? '' : ' is-text'}`;
      badge.textContent = row.has_native_timeline ? '原生时间轴' : '纯文本稿';
      const cueCount = (row.pages || []).reduce((sum, page) => sum + (Number(page.cue_count) || 0), 0);
      const sub = document.createElement('span');
      sub.textContent = cueCount ? `${cueCount} 句字幕` : '';
      side.append(badge, sub);
      const arrow = document.createElement('span');
      arrow.className = 'course-item-arrow';
      arrow.setAttribute('aria-hidden', 'true');
      arrow.textContent = '›';
      button.append(icon, main, side, arrow);
      button.addEventListener('click', () => {
        if (state.working) return;
        el.sourceInput.value = row.bvid;
        storageSet(LAST_SOURCE_KEY, row.bvid);
        el.sourceInput.focus();
        el.courseCard.scrollIntoView({ behavior: 'smooth', block: 'center' });
        showToast(`已把 ${row.bvid} 填到课程地址，点击「查看分P」继续。`);
      });
      el.workspaceList.append(button);
    }
  }

  async function loadState({ quiet = false } = {}) {
    try {
      const data = await api('/api/state');
      setConnection(true);
      state.loggedIn = Boolean(data.logged_in);
      state.username = String(data.username || '');
      state.pendingLogin = Boolean(data.pending_login);
      state.downloads = Array.isArray(data.downloads) ? data.downloads : [];
      if (state.pendingLogin) {
        state.loginStage = state.loginStage === 'scanned' ? 'scanned' : 'waiting';
        state.loginExpiresAt = Date.now() + Math.max(0, Number(data.login_expires_in_seconds) || 0) * 1000;
      }
      if (data.version) {
        el.footerVersion.textContent = `v${data.version}`;
      }
      renderLogin();
      renderLibrary();
      if (state.current) renderPages();
      if (state.pendingLogin) {
        if (!state.loginPollTimer) startLoginPolling();
      } else {
        stopLoginPolling();
      }
      return data;
    } catch (error) {
      if (!quiet) showToast(errorMessage(error), 5000);
      renderLogin();
      return null;
    }
  }

  // ------------------------------------------------------------------- course
  function normalizePage(raw) {
    const page = Number(raw && raw.page);
    const duration = Number(raw && (raw.duration_seconds ?? raw.duration));
    return {
      page: Number.isFinite(page) ? page : 0,
      title: String(raw && (raw.title || raw.part || raw.part_title) || '未命名分P'),
      duration_seconds: Number.isFinite(duration) ? duration : 0,
    };
  }

  function savedPageBadgeMap() {
    const map = new Map();
    if (!state.current) return map;
    const row = (state.downloads || []).find((item) => String(item.bvid) === String(state.current.bvid));
    if (!row) return map;
    for (const page of row.pages || []) map.set(Number(page.page), Number(page.cue_count) || 0);
    return map;
  }

  function renderPages() {
    if (!state.current) {
      el.pagesSection.hidden = true;
      return;
    }
    const current = state.current;
    el.videoOwner.textContent = current.owner ? `UP主 · ${current.owner}` : 'B站课程';
    el.videoTitle.textContent = current.title || current.bvid;
    el.videoSub.textContent = `${current.bvid} · 共 ${current.totalPages} P · 已选 ${state.selected.size} P`;
    el.selectionCount.textContent = `${state.selected.size} / ${current.totalPages}`;
    const saved = savedPageBadgeMap();
    el.pagesList.replaceChildren();
    if (!current.pages.length) {
      const empty = document.createElement('p');
      empty.className = 'pages-loading';
      empty.textContent = '这个视频没有可显示的分P。';
      el.pagesList.append(empty);
      refreshActions();
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const page of current.pages) {
      const option = document.createElement('label');
      option.className = `page-option${state.selected.has(page.page) ? ' is-selected' : ''}`;
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.value = String(page.page);
      checkbox.checked = state.selected.has(page.page);
      checkbox.setAttribute('aria-label', `第 ${page.page} P ${page.title}`);
      const copy = document.createElement('span');
      copy.className = 'page-copy';
      const number = document.createElement('span');
      number.className = 'page-number';
      number.textContent = `第 ${page.page} P`;
      const title = document.createElement('span');
      title.className = 'page-title';
      title.textContent = page.title;
      title.title = page.title;
      const tags = document.createElement('span');
      tags.className = 'page-tags';
      if (page.duration_seconds > 0) {
        const duration = document.createElement('span');
        duration.className = 'page-tag page-duration';
        duration.textContent = clock(page.duration_seconds);
        tags.append(duration);
      }
      if (saved.has(page.page)) {
        const count = saved.get(page.page);
        const cached = document.createElement('span');
        cached.className = 'page-tag is-saved';
        cached.textContent = count ? `已缓存 ${count} 句` : '已缓存';
        tags.append(cached);
      }
      if (tags.childElementCount) copy.append(number, title, tags);
      else copy.append(number, title);
      checkbox.addEventListener('change', () => {
        if (checkbox.checked) state.selected.add(page.page);
        else state.selected.delete(page.page);
        option.classList.toggle('is-selected', checkbox.checked);
        el.selectionCount.textContent = `${state.selected.size} / ${current.totalPages}`;
        el.videoSub.textContent = `${current.bvid} · 共 ${current.totalPages} P · 已选 ${state.selected.size} P`;
        refreshActions();
      });
      option.append(checkbox, copy);
      fragment.append(option);
    }
    el.pagesList.append(fragment);
    refreshActions();
  }

  function setAllSelected(checked) {
    if (!state.current) return;
    if (checked) state.current.pages.forEach((page) => state.selected.add(page.page));
    else state.selected.clear();
    renderPages();
  }

  async function listPages() {
    const source = el.sourceInput.value.trim();
    if (!source) {
      showNotice(el.courseNotice, 'warning', '先输入一个 BV 号或 B 站课程链接。');
      el.sourceInput.focus();
      return;
    }
    await withBusy(el.btnListPages, '查找分P…', async () => {
      clearNotice(el.courseNotice);
      clearNotice(el.downloadResult);
      el.importResult.hidden = true;
      state.current = null;
      state.selected.clear();
      el.pagesSection.hidden = true;
      refreshActions();
      try {
        const data = await api('/api/pages', { method: 'POST', payload: { source } });
        if (!data.success) {
          showNotice(el.courseNotice, 'error', data.content || '没有查到这门课，请检查 BV 号或链接。');
          return;
        }
        const md = data.metadata || {};
        const pages = (Array.isArray(md.pages) ? md.pages : []).map(normalizePage)
          .filter((page) => page.page > 0)
          .sort((a, b) => a.page - b.page);
        const total = Number(md.total_pages) || pages.length;
        state.current = {
          source,
          bvid: String(md.bvid || source),
          title: String(md.title || md.bvid || 'B站课程'),
          owner: String(md.owner || ''),
          totalPages: total || pages.length,
          pages,
        };
        state.selected = new Set(pages.map((page) => page.page));
        el.watchSource.value = state.current.bvid;
        storageSet(LAST_SOURCE_KEY, state.current.bvid);
        renderPages();
        el.pagesSection.hidden = false;
        showNotice(el.courseNotice, 'info', `找到了 ${total || pages.length} 个分P，已默认全选。你可以取消不需要的分P，再下载字幕。`);
      } catch (error) {
        const kind = error && error.code === 'PANEL_BUSY' ? 'warning' : 'error';
        showNotice(el.courseNotice, kind, errorMessage(error));
      }
    });
  }

  function failedPagesText(failed) {
    if (!Array.isArray(failed) || !failed.length) return '';
    return failed.map((entry) => {
      if (entry && typeof entry === 'object') {
        const page = entry.page ?? entry.index ?? '';
        const reason = entry.error || entry.message || entry.reason || '';
        return page !== '' ? `P${page}${reason ? `（${reason}）` : ''}` : (reason || '未知原因');
      }
      return String(entry);
    }).join('、');
  }

  async function downloadSelected() {
    if (!state.current || !state.selected.size) return;
    const pages = [...state.selected].sort((a, b) => a - b);
    const force = el.forceDownload.checked;
    await withBusy(el.btnDownload, '正在下载字幕…', async () => {
      clearNotice(el.downloadResult);
      el.importResult.hidden = true;
      showNotice(el.downloadResult, 'info', `正在获取 ${pages.length} 个字幕分P，请保持本页打开。首次下载可能需要几十秒…`);
      try {
        const data = await api('/api/download', {
          method: 'POST',
          payload: { source: state.current.bvid, pages: pages.join(','), force },
        });
        const md = data.metadata || {};
        const newly = Array.isArray(md.newly_downloaded) ? md.newly_downloaded : [];
        const skipped = Array.isArray(md.already_saved) ? md.already_saved : [];
        const failed = Array.isArray(md.failed) ? md.failed : [];
        const pending = Array.isArray(md.pending_pages) ? md.pending_pages : [];
        await loadState({ quiet: true });
        renderPages();
        const lines = [];
        if (newly.length) lines.push(`新保存 ${newly.length} P（P${compactNumbers(newly)}）`);
        if (skipped.length) lines.push(`复用已保存 ${skipped.length} P（P${compactNumbers(skipped)}）`);
        if (failed.length) lines.push(`失败：${failedPagesText(failed)}`);
        if (pending.length) lines.push(`仍待处理：P${compactNumbers(pending)}，可以再次点击下载继续`);
        const summary = lines.length ? lines.join('\n') : '';
        if (data.success && !failed.length && !pending.length) {
          showNotice(el.downloadResult, 'success', `${summary || data.content}\n字幕已经写好，接着选好分P后点击「导入 DeepTutor」。`);
        } else {
          const kind = data.success ? 'warning' : 'error';
          const detail = summary ? `${summary}\n` : '';
          showNotice(el.downloadResult, kind, `${detail}${data.content || '有分P没有下载成功。'}`);
        }
      } catch (error) {
        const kind = error && error.code === 'PANEL_BUSY' ? 'warning' : 'error';
        showNotice(el.downloadResult, kind, errorMessage(error));
      }
    });
  }

  async function importSelected() {
    if (!state.current || !state.selected.size) return;
    const pages = [...state.selected].sort((a, b) => a - b);
    const mode = el.importMode.value === 'text' ? 'text' : 'native';
    await withBusy(el.btnImport, '正在导入 DeepTutor…', async () => {
      clearNotice(el.courseNotice);
      el.importResult.hidden = true;
      try {
        const data = await api('/api/import', {
          method: 'POST',
          payload: { source: state.current.bvid, pages: pages.join(','), mode },
        });
        if (!data.success) {
          const md = data.metadata || {};
          const missing = Array.isArray(md.not_downloaded) ? md.not_downloaded : [];
          const missingTip = missing.length ? `\n尚未取得字幕的分P：${compactNumbers(missing)}；请先下载再导入。` : '';
          showNotice(el.courseNotice, 'error', `${data.content || '导入失败。'}${missingTip}`);
          return;
        }
        const md = data.metadata || {};
        const imported = Array.isArray(md.imported_pages) ? md.imported_pages : [];
        const missing = Array.isArray(md.not_downloaded) ? md.not_downloaded : [];
        const parts = [
          md.workspace_title ? `《${md.workspace_title}》` : (state.current.title || '当前课程'),
          `${imported.length || pages.length} 个分P`,
          md.native_timed ? '原生定时媒体' : '纯文本稿',
        ];
        if (missing.length) parts.push(`未导入 P${compactNumbers(missing)}`);
        el.importText.textContent = parts.join(' · ');
        let href = deepTutorUrl;
        if (typeof md.workspace_url === 'string' && /^https?:\/\//.test(md.workspace_url)) href = md.workspace_url;
        el.openWorkspace.href = href;
        el.importResult.hidden = false;
        showToast(missing.length ? '已导入可用的分P；其余分P需要先下载字幕。' : '已成功导入 DeepTutor，原生伴读已经准备好。', 4300);
        await loadState({ quiet: true });
        renderPages();
      } catch (error) {
        const kind = error && error.code === 'PANEL_BUSY' ? 'warning' : 'error';
        showNotice(el.courseNotice, kind, errorMessage(error));
      }
    });
  }

  // ----------------------------------------------------------------- BiliSail
  function transcriptHint(reason) {
    if (reason === 'MISSING_CUES') return '这门课还没有字幕缓存。先在上方下载这个分P，再回来读取当前进度。';
    if (reason === 'CID_NOT_IN_CACHE') return '当前分P还没有缓存字幕。先在上方下载这一分P，再回来读取。';
    if (reason === 'BEFORE_FIRST_CUE') return '保存的位置还没到第一句字幕，继续在 BiliSail 播放几秒再试。';
    return '当前没有匹配到字幕，继续播放一点再试。';
  }

  function renderWatch(data) {
    const md = data.metadata || {};
    const progress = md.progress || {};
    const transcript = md.transcript || {};
    clearWatchNotice();
    el.watchEmpty.hidden = true;
    el.watchResult.hidden = false;
    el.watchBvid.textContent = progress.bvid || 'B站视频';
    el.watchTitleText.textContent = progress.title || progress.bvid || 'Bilibili 视频';
    const partBits = [];
    if (progress.part_number) partBits.push(`P${progress.part_number}`);
    if (progress.part_title) partBits.push(progress.part_title);
    if (progress.author) partBits.push(`UP主 ${progress.author}`);
    el.watchPart.textContent = partBits.join(' · ') || '当前分P';

    const position = Number(progress.position_seconds) || 0;
    const duration = Number(progress.duration_seconds) || 0;
    el.watchPosition.textContent = clock(position);
    el.watchDuration.textContent = duration > 0 ? ` / ${clock(duration)}` : ' / --:--';
    const percent = duration > 0 ? Math.max(0, Math.min(100, position / duration * 100)) : 0;
    el.watchProgress.value = percent;
    el.watchPercent.textContent = duration > 0 ? `${percent.toFixed(1)}%` : '';

    const age = md.saved_age_seconds == null ? null : Number(md.saved_age_seconds);
    let freshness = '保存时间未知';
    if (Number.isFinite(age)) {
      if (age < 2) freshness = '刚刚保存';
      else if (age < 60) freshness = `${Math.round(age)} 秒前保存`;
      else if (age < 3600) freshness = `${Math.floor(age / 60)} 分钟前保存`;
      else if (age < 86400) freshness = `${Math.floor(age / 3600)} 小时前保存`;
      else freshness = `${Math.floor(age / 86400)} 天前保存`;
    }
    freshness += md.recently_updated ? ' · 最近有更新' : ' · 可能已暂停或离开';
    el.watchFreshness.textContent = freshness;
    el.watchFreshness.classList.toggle('is-live', Boolean(md.recently_updated));

    const current = transcript.current || null;
    el.cueCurrent.classList.toggle('is-warning', !current);
    if (transcript.available && current) {
      el.cueTime.textContent = `[${clock(current.start)}–${clock(current.end)}]`;
      el.cueText.textContent = current.text;
    } else if (transcript.available) {
      el.cueTime.textContent = `[${clock(position)}]`;
      el.cueText.textContent = '这个保存位置落在两句字幕之间，当前没有正在显示的一句。下方保留了附近的上下文。';
    } else {
      el.cueTime.textContent = '';
      el.cueText.textContent = transcriptHint(transcript.reason);
    }

    if (!transcript.available) {
      el.watchInsight.hidden = true;
    } else if (!current) {
      const hints = [];
      if (transcript.previous) hints.push(`上一句：[${clock(transcript.previous.start)}] ${transcript.previous.text}`);
      if (transcript.next) hints.push(`下一句：[${clock(transcript.next.start)}] ${transcript.next.text}`);
      el.watchInsight.textContent = hints.join('\n');
      el.watchInsight.hidden = !hints.length;
    } else {
      el.watchInsight.hidden = true;
    }

    const context = Array.isArray(transcript.context) ? transcript.context : [];
    el.watchContext.replaceChildren();
    for (const cue of context) {
      const row = document.createElement('div');
      row.className = 'cue-row';
      if (current && cue.start === current.start && cue.end === current.end) row.classList.add('is-current');
      const time = document.createElement('span');
      time.className = 'cue-row-time';
      time.textContent = clock(cue.start);
      const text = document.createElement('span');
      text.className = 'cue-row-text';
      text.textContent = cue.text || '';
      row.append(time, text);
      el.watchContext.append(row);
    }
    const contextHead = el.watchContext.previousElementSibling;
    if (contextHead) contextHead.hidden = context.length === 0;
    el.watchNote.textContent = String(md.note || '这是 BiliSail 最近保存的续播检查点，不是实时读取播放器内存。');
  }

  function renderWatchError(message) {
    el.watchResult.hidden = true;
    el.watchEmpty.hidden = true;
    showWatchNotice('error', message || '暂时无法读取 BiliSail 的播放进度。');
  }

  async function openBilisail() {
    await withBusy(el.btnOpenBilisail, '正在打开…', async () => {
      try {
        const data = await api('/api/bilisail/open', { method: 'POST', payload: {} });
        if (!data.success) {
          renderWatchError(data.content || '没有找到或无法启动 BiliSail。');
          return;
        }
        const md = data.metadata || {};
        showToast(md.already_running ? 'BiliSail 原生窗口已经在运行。' : '已打开 BiliSail，去选一门课播放几秒吧。', 3900);
      } catch (error) {
        renderWatchError(errorMessage(error));
      }
    });
  }

  async function readCurrent() {
    await withBusy(el.btnCurrent, '正在读取…', async () => {
      try {
        const source = el.watchSource.value.trim();
        const data = await api('/api/bilisail/current', {
          method: 'POST',
          payload: source ? { source } : {},
        });
        if (!data.success) {
          renderWatchError(data.content || '暂时没有可用的 BiliSail 播放进度。');
          return;
        }
        renderWatch(data);
      } catch (error) {
        renderWatchError(errorMessage(error));
      }
    });
  }

  // --------------------------------------------------------------------- wiring
  function wire() {
    el.btnLoginStart.addEventListener('click', () => startOrRefreshLogin(el.btnLoginStart));
    el.btnQrRefresh.addEventListener('click', () => startOrRefreshLogin(el.btnQrRefresh));
    el.btnLogout.addEventListener('click', logout);

    el.sourceForm.addEventListener('submit', (event) => {
      event.preventDefault();
      listPages();
    });
    el.sourceInput.addEventListener('change', () => {
      const value = el.sourceInput.value.trim();
      if (value) storageSet(LAST_SOURCE_KEY, value);
    });
    el.btnSelectAll.addEventListener('click', () => setAllSelected(true));
    el.btnSelectNone.addEventListener('click', () => setAllSelected(false));
    el.btnDownload.addEventListener('click', downloadSelected);
    el.btnImport.addEventListener('click', importSelected);
    el.importMode.addEventListener('change', () => storageSet(IMPORT_MODE_KEY, el.importMode.value));
    el.btnRefreshLibrary.addEventListener('click', () => {
      withBusy(el.btnRefreshLibrary, '…', async () => {
        const loaded = await loadState({ quiet: true });
        if (loaded) showToast('课程列表已刷新。');
      });
    });
    el.btnOpenBilisail.addEventListener('click', openBilisail);
    el.btnCurrent.addEventListener('click', readCurrent);
    el.watchSource.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        if (!state.working) readCurrent();
      }
    });

    const savedSource = storageGet(LAST_SOURCE_KEY);
    if (savedSource) el.sourceInput.value = savedSource;
    const savedMode = storageGet(IMPORT_MODE_KEY);
    if (savedMode === 'text' || savedMode === 'native') el.importMode.value = savedMode;

    window.setInterval(updateLoginChip, 1000);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && state.pendingLogin && !state.loginPollTimer && !state.working) {
        scheduleLoginPolling(150);
      }
    });

    renderLogin();
    refreshActions();
    el.connectionPill.classList.add('is-connecting');
    loadState({ quiet: false });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', wire, { once: true });
  else wire();
})();
