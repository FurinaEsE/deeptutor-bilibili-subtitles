(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const token = document.body.dataset.token || '';
  const deepTutorUrl = document.body.dataset.deeptutor || '';
  const state = { loggedIn: false, pending: false, busy: false, pollTimer: null, importSource: '' };

  const el = {
    message: $('message'),
    accountLoading: $('accountLoading'),
    accountLoggedOut: $('accountLoggedOut'),
    accountLoggedIn: $('accountLoggedIn'),
    loginIdle: $('loginIdle'),
    loginQrPanel: $('loginQrPanel'),
    qrImage: $('qrImage'),
    loginHint: $('loginHint'),
    username: $('username'),
    btnLogin: $('btnLogin'),
    btnRefreshQr: $('btnRefreshQr'),
    btnLogout: $('btnLogout'),
    importForm: $('importForm'),
    videoSource: $('videoSource'),
    btnImport: $('btnImport'),
    openWorkspace: $('openWorkspace'),
    importResult: $('importResult'),
    scopeDialog: $('scopeDialog'),
    btnScopeAll: $('btnScopeAll'),
    btnScopeCurrent: $('btnScopeCurrent'),
    btnScopeCancel: $('btnScopeCancel'),
  };

  function showMessage(text, tone = '') {
    const content = String(text || '').trim();
    if (!content) {
      el.message.hidden = true;
      el.message.textContent = '';
      el.message.className = 'message';
      return;
    }
    el.message.hidden = false;
    el.message.textContent = content;
    el.message.className = `message ${tone}`.trim();
  }

  function setResult(text, tone = 'loading') {
    const content = String(text || '').trim();
    if (!content) {
      el.importResult.hidden = true;
      el.importResult.textContent = '';
      el.importResult.className = 'result';
      return;
    }
    el.importResult.hidden = false;
    el.importResult.textContent = content;
    el.importResult.className = `result ${tone}`.trim();
  }

  function setBusy(value) {
    state.busy = Boolean(value);
    for (const button of [el.btnLogin, el.btnRefreshQr, el.btnLogout, el.btnImport, el.btnScopeAll, el.btnScopeCurrent]) {
      if (button) button.disabled = state.busy;
    }
    if (!state.busy) {
      el.btnImport.textContent = '导入到 DeepTutor';
    }
  }

  async function request(path, { method = 'GET', payload = null } = {}) {
    const options = { method, cache: 'no-store', headers: { Accept: 'application/json' } };
    if (method !== 'GET') {
      options.headers['Content-Type'] = 'application/json';
      options.headers['X-Panel-Token'] = token;
      options.body = JSON.stringify(payload || {});
    }
    let response;
    try {
      response = await fetch(path, options);
    } catch (_) {
      throw new Error('无法连接本机操作台。请确认桌面快捷方式或后台服务仍在运行。');
    }
    let data;
    try {
      data = await response.json();
    } catch (_) {
      throw new Error('操作台返回了无法识别的结果，请刷新页面后重试。');
    }
    if (!response.ok && data && data.ok !== false) {
      data.ok = false;
      data.success = false;
      data.content = data.content || data.error || '操作失败，请重试。';
    }
    return data || {};
  }

  function stopPolling() {
    if (state.pollTimer !== null) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function renderLoading() {
    el.accountLoading.hidden = false;
    el.accountLoggedOut.hidden = true;
    el.accountLoggedIn.hidden = true;
  }

  function renderLoggedOut(pending = false) {
    state.loggedIn = false;
    state.pending = Boolean(pending);
    el.accountLoading.hidden = true;
    el.accountLoggedIn.hidden = true;
    el.accountLoggedOut.hidden = false;
    el.loginIdle.hidden = state.pending;
    el.loginQrPanel.hidden = !state.pending;
  }

  function renderLoggedIn(username) {
    state.loggedIn = true;
    state.pending = false;
    stopPolling();
    el.accountLoading.hidden = true;
    el.accountLoggedOut.hidden = true;
    el.accountLoggedIn.hidden = false;
    el.username.textContent = username || 'B站用户';
  }

  function loadQrImage() {
    el.qrImage.src = `/api/login/qr.svg?t=${Date.now()}`;
  }

  function startPolling() {
    if (state.pollTimer !== null) return;
    state.pollTimer = window.setInterval(pollLogin, 1800);
  }

  async function pollLogin() {
    if (state.busy) return;
    let data;
    try {
      data = await request('/api/login/status', { method: 'POST', payload: {} });
    } catch (error) {
      stopPolling();
      showMessage(error.message, 'error');
      return;
    }
    const loginState = String((data.metadata || {}).state || '');
    if (loginState === 'logged_in' || loginState === 'success') {
      renderLoggedIn((data.metadata || {}).username || 'B站用户');
      showMessage(`登录成功：${el.username.textContent}。`, 'success');
      return;
    }
    if (loginState === 'expired' || loginState === 'logged_out') {
      stopPolling();
      renderLoggedOut(false);
      showMessage(loginState === 'expired' ? '二维码已过期，请重新点击“扫码登录 B站”。' : '还没有登录，请扫码登录 B站。', loginState === 'expired' ? 'warning' : '');
      return;
    }
    if (loginState === 'scanned') {
      el.loginHint.textContent = '二维码已扫描，请在手机哔哩哔哩 App 中确认登录。';
      return;
    }
    if (loginState === 'waiting') {
      el.loginHint.textContent = '请使用哔哩哔哩 App 扫描二维码，并在手机上确认登录。';
      return;
    }
    if (loginState === 'unknown') {
      el.loginHint.textContent = '正在确认登录状态，请稍候…';
    }
  }

  async function beginLogin() {
    if (state.busy) return;
    setBusy(true);
    showMessage('');
    try {
      const data = await request('/api/login/start', { method: 'POST', payload: {} });
      if (!data.success) {
        showMessage(data.content || '暂时无法生成二维码，请稍后重试。', 'error');
        return;
      }
      renderLoggedOut(true);
      el.loginHint.textContent = '请使用哔哩哔哩 App 扫描二维码，并在手机上确认登录。';
      loadQrImage();
      startPolling();
      showMessage('二维码已生成。请用手机哔哩哔哩 App 扫码并确认登录；二维码约 3 分钟内有效。');
    } catch (error) {
      showMessage(error.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    if (state.busy) return;
    setBusy(true);
    try {
      const data = await request('/api/logout', { method: 'POST', payload: {} });
      if (!data.success) {
        showMessage(data.content || '退出登录失败，请稍后重试。', 'error');
        return;
      }
      stopPolling();
      renderLoggedOut(false);
      el.openWorkspace.hidden = true;
      setResult('');
      showMessage('已退出 B站登录，并清除插件保存的会话 Cookie。', 'success');
    } catch (error) {
      showMessage(error.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  function closeScopeDialog() {
    if (el.scopeDialog.open) el.scopeDialog.close();
  }

  function openScopeDialog(source) {
    state.importSource = source;
    if (typeof el.scopeDialog.showModal === 'function') {
      if (!el.scopeDialog.open) el.scopeDialog.showModal();
    } else if (window.confirm('要导入全部P吗？点击“确定”导入全部P，点击“取消”只导入此P。')) {
      selectScope('all');
    } else {
      selectScope('current');
    }
  }

  function selectScope(scope) {
    closeScopeDialog();
    if (scope !== 'all' && scope !== 'current') return;
    runImport(scope);
  }

  async function runImport(scope) {
    if (state.busy) return;
    const source = state.importSource;
    if (!source) return;
    setBusy(true);
    el.btnImport.textContent = '正在处理…';
    el.openWorkspace.hidden = true;
    el.openWorkspace.removeAttribute('href');
    const scopeLabel = scope === 'all' ? '全部P' : '此P';
    setResult(`正在按「${scopeLabel}」下载缺失字幕并导入 DeepTutor，请稍候。\n全部分P的首次导入可能需要一点时间。`, 'loading');
    try {
      const data = await request('/api/import', { method: 'POST', payload: { source, scope } });
      const metadata = data.metadata || {};
      let tone;
      if (!data.success) {
        tone = 'error';
      } else if (metadata.complete === false) {
        tone = 'warning';
      } else {
        tone = 'success';
      }
      setResult(data.content || (data.success ? '导入流程已完成。' : '导入失败，请重试。'), tone);
      if (data.success && metadata.workspace_url) {
        el.openWorkspace.href = metadata.workspace_url;
        el.openWorkspace.hidden = false;
      }
    } catch (error) {
      setResult(error.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  async function loadInitialState() {
    renderLoading();
    try {
      const data = await request('/api/state');
      if (!data.ok) {
        showMessage(data.content || '无法读取账号状态，请刷新页面。', 'error');
        renderLoggedOut(false);
        return;
      }
      if (data.logged_in) {
        renderLoggedIn(data.username || 'B站用户');
      } else if (data.pending_login) {
        renderLoggedOut(true);
        loadQrImage();
        startPolling();
      } else {
        renderLoggedOut(false);
      }
    } catch (error) {
      showMessage(error.message, 'error');
      renderLoggedOut(false);
    }
  }

  el.btnLogin.addEventListener('click', beginLogin);
  el.btnRefreshQr.addEventListener('click', beginLogin);
  el.btnLogout.addEventListener('click', logout);
  el.qrImage.addEventListener('error', () => {
    el.loginHint.textContent = '二维码暂时没有加载成功，请点击“刷新二维码”。';
  });

  el.importForm.addEventListener('submit', (event) => {
    event.preventDefault();
    if (state.busy) return;
    const source = el.videoSource.value.trim();
    if (!source) {
      showMessage('请先粘贴 B站视频链接或 BV 号。', 'error');
      el.videoSource.focus();
      return;
    }
    if (!state.loggedIn) {
      showMessage('请先在上方登录 B站账号，再导入视频链接。', 'error');
      return;
    }
    showMessage('');
    openScopeDialog(source);
  });

  el.btnScopeAll.addEventListener('click', () => selectScope('all'));
  el.btnScopeCurrent.addEventListener('click', () => selectScope('current'));
  el.btnScopeCancel.addEventListener('click', closeScopeDialog);
  el.scopeDialog.addEventListener('click', (event) => {
    if (event.target === el.scopeDialog) closeScopeDialog();
  });

  loadInitialState();
})();
