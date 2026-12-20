(function () {
  if (window.__xgAnalysisWidgetLoaded) return;
  window.__xgAnalysisWidgetLoaded = true;

  const style = document.createElement('style');
  style.textContent = `
    body[data-xg-tab] .mac-main-inner > :not(#xgCustomPageHost) {
      display: none !important;
    }
    #xgCustomPageHost {
      display: none;
      flex-direction: column;
      gap: 14px;
    }
    body[data-xg-tab] #xgCustomPageHost {
      display: flex;
    }
    .xg-nav-btn {
      width: 100%;
      display: flex;
      align-items: center;
      gap: 9px;
      padding: 7px 10px;
      border-radius: 9px;
      border: none;
      background: transparent;
      color: inherit;
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      text-align: left;
      transition: background 0.14s ease, color 0.14s ease;
    }
    .xg-nav-btn:hover {
      background: var(--subtle, rgba(128,128,128,0.12));
    }
    .xg-nav-btn.active {
      background: rgba(10, 132, 255, 0.16);
      color: #0a84ff;
      font-weight: 600;
    }
    .xg-nav-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      list-style: none;
    }
    .xg-field-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    .xg-field label {
      display: block;
      font-size: 12px;
      color: var(--muted, #6e6e73);
      margin-bottom: 6px;
      font-weight: 600;
    }
    .xg-input, .xg-textarea, .xg-select {
      width: 100%;
      box-sizing: border-box;
      border-radius: 10px;
      border: 1px solid var(--line, rgba(128,128,128,0.22));
      background: var(--subtle, rgba(128,128,128,0.08));
      color: inherit;
      padding: 8px 11px;
      font-size: 13px;
      outline: none;
      font-family: inherit;
    }
    .xg-input:focus, .xg-textarea:focus, .xg-select:focus {
      border-color: #0a84ff;
    }
    .xg-btn {
      border-radius: 10px;
      border: 1px solid var(--line, rgba(128,128,128,0.22));
      background: var(--subtle, rgba(128,128,128,0.12));
      color: inherit;
      padding: 8px 14px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: filter 0.14s ease;
    }
    .xg-btn:hover:not(:disabled) { filter: brightness(1.08); }
    .xg-btn.primary {
      background: #0a84ff;
      border-color: #0a84ff;
      color: #fff;
    }
    .xg-btn.success {
      background: #30d158;
      border-color: #30d158;
      color: #052e16;
    }
    .xg-btn:disabled { opacity: 0.45; cursor: not-allowed; }
    .xg-report-box {
      border-radius: 10px;
      border: 1px solid var(--line, rgba(128,128,128,0.2));
      background: var(--subtle, rgba(128,128,128,0.06));
      padding: 14px;
      font-size: 13px;
      line-height: 1.65;
      white-space: pre-wrap;
      max-height: 460px;
      overflow-y: auto;
    }
    @media (max-width: 640px) {
      .xg-field-grid { grid-template-columns: 1fr; }
    }
  `;
  document.head.appendChild(style);

  // Shared native tab bridge
  if (!window.__xgNativeTabs) {
    const views = {};
    const navButtons = {};
    let activeTab = '';

    function ensureHost() {
      const inner = document.querySelector('.mac-main-inner');
      if (!inner) return null;
      let host = document.getElementById('xgCustomPageHost');
      if (!host) {
        host = document.createElement('div');
        host.id = 'xgCustomPageHost';
        inner.appendChild(host);
      }
      return host;
    }

    function activate(tabId) {
      const host = ensureHost();
      if (!host) return;
      activeTab = tabId;
      document.body.setAttribute('data-xg-tab', tabId);
      Object.keys(navButtons).forEach(k => {
        navButtons[k].classList.toggle('active', k === tabId);
      });
      host.innerHTML = '';
      if (views[tabId]) {
        views[tabId].render(host);
      }
    }

    function deactivate() {
      if (!activeTab) return;
      activeTab = '';
      document.body.removeAttribute('data-xg-tab');
      Object.keys(navButtons).forEach(k => {
        navButtons[k].classList.remove('active');
      });
    }

    function findScheduleList() {
      const spans = document.querySelectorAll('aside span, aside div, nav span, nav div');
      for (const el of spans) {
        if ((el.textContent || '').trim() === '调度与系统') {
          const group = el.parentElement;
          if (group) {
            const ul = group.querySelector('ul');
            if (ul) return ul;
          }
        }
      }
      return null;
    }

    function syncSidebar() {
      const ul = findScheduleList();
      if (!ul) return;
      Object.keys(views).forEach(id => {
        if (ul.querySelector(`[data-xg-nav="${id}"]`)) return;
        const v = views[id];
        const li = document.createElement('li');
        li.className = 'xg-nav-row';
        li.setAttribute('data-xg-nav', id);
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'xg-nav-btn' + (activeTab === id ? ' active' : '');
        btn.innerHTML = `
          <svg class="mac-nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <path stroke-linecap="round" stroke-linejoin="round" d="${v.icon}"></path>
          </svg>
          <span style="flex:1;">${v.label}</span>
          ${v.badgeHtml || ''}
        `;
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          activate(id);
        });
        li.appendChild(btn);
        ul.appendChild(li);
        navButtons[id] = btn;
      });
    }

    // Any click on a native sidebar item restores React's native view
    document.addEventListener('click', (e) => {
      if (!activeTab) return;
      const inCustomNav = e.target.closest('[data-xg-nav]');
      const inSidebar = e.target.closest('aside, nav, .mac-mobile-tabbar');
      if (inSidebar && !inCustomNav) {
        deactivate();
      }
    }, true);

    setInterval(syncSidebar, 800);

    window.__xgNativeTabs = {
      register(id, cfg) {
        views[id] = cfg;
        syncSidebar();
      },
      activate,
      deactivate
    };
  }

  let latestPosts = [];
  let latestTrack = '';

  window.__xgNativeTabs.register('analysis', {
    label: '500K 赛道分析',
    icon: 'M3 3v18h18M7 14l4-4 3 3 5-6',
    badgeHtml: '<span class="mac-pro-badge">API</span>',
    render(host) {
      host.innerHTML = `
        <header class="mac-page-head">
          <div>
            <h1 class="mac-h1">500K 赛道分析（API 驱动）</h1>
            <p class="mac-sub" id="xgaBaselineHint">读取本地过去 7 天数据，调用当前激活的大模型 API 生成分析与出稿</p>
          </div>
          <span class="mac-pill blue" id="xgaProviderPill">API 模式</span>
        </header>
        <div class="mac-card">
          <div class="mac-card-bar">
            <span class="mac-card-title">今日基线参数输入</span>
            <span class="mac-pill" id="xgaStatusText">就绪</span>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:12px;">
            <div class="xg-field-grid">
              <div class="xg-field">
                <label>合格曝光进度（/ 500,000）</label>
                <input class="xg-input" id="xgaImpInput" placeholder="例如: 12500 / 500000（留空则标缺失）" />
              </div>
              <div class="xg-field">
                <label>认证粉丝数（/ 500）</label>
                <input class="xg-input" id="xgaFolInput" placeholder="例如: 68 / 500（留空则标缺失）" />
              </div>
            </div>
            <div class="xg-field">
              <label>今日热点（可选）</label>
              <input class="xg-input" id="xgaHotInput" placeholder="例如: AI Agent 微支付 / 后量子安全 / 新开源模型实测" />
            </div>
            <div class="xg-field">
              <label>补充粘贴单帖或 X Analytics 数据（可选）</label>
              <textarea class="xg-textarea" id="xgaExtraInput" rows="2" placeholder="可粘贴最近几条主帖的真实曝光/收藏/涨粉数据，不填则由系统标注缺失"></textarea>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
              <button class="xg-btn primary" id="xgaRunBtn" type="button">使用 API 执行赛道分析</button>
              <button class="xg-btn success" id="xgaPublishBtn" type="button" disabled>将分析生成的 5 条帖入库并发布</button>
            </div>
          </div>
        </div>
        <div class="mac-card">
          <div class="mac-card-bar">
            <span class="mac-card-title">赛道分析报告</span>
          </div>
          <div style="padding:14px;">
            <div class="xg-report-box" id="xgaReportBox">点击「使用 API 执行赛道分析」，将自动读取本地 7 天发帖记录并调用大模型 API 生成 6 段式赛道分析与今日 5 条原创帖。</div>
          </div>
        </div>
      `;

      const $ = (id) => document.getElementById(id);

      (async () => {
        try {
          const res = await fetch('/api/analysis/status');
          const data = await res.json();
          if (data.baseline && $('xgaBaselineHint')) {
            $('xgaBaselineHint').textContent = `近 7 天本地主帖: ${data.baseline.total_main_posts} 条 | 独立回复: ${data.baseline.total_replies} 条 | 分析引擎: API`;
          }
          if (data.report && $('xgaReportBox')) {
            $('xgaReportBox').textContent = data.report;
          }
          if (data.meta && Array.isArray(data.meta.posts) && data.meta.posts.length > 0) {
            latestPosts = data.meta.posts;
            latestTrack = data.meta.recommended_track || '';
            if ($('xgaPublishBtn')) $('xgaPublishBtn').disabled = false;
            if ($('xgaStatusText')) $('xgaStatusText').textContent = `上次: ${data.analyzed_at || ''} | ${latestTrack}`;
          }
        } catch (_) {}
      })();

      $('xgaRunBtn').addEventListener('click', async () => {
        const btn = $('xgaRunBtn');
        btn.disabled = true;
        $('xgaPublishBtn').disabled = true;
        $('xgaStatusText').textContent = '分析中...';
        try {
          const res = await fetch('/api/analysis/run', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              qualified_impressions: $('xgaImpInput').value.trim() || '缺失',
              verified_followers: $('xgaFolInput').value.trim() || '缺失',
              hot_topics: $('xgaHotInput').value.trim(),
              extra_data: $('xgaExtraInput').value.trim()
            })
          });
          const data = await res.json();
          if (!data.ok) {
            $('xgaStatusText').textContent = '分析失败: ' + (data.message || '未知错误');
          } else {
            $('xgaReportBox').textContent = data.report || '';
            latestPosts = (data.meta && Array.isArray(data.meta.posts)) ? data.meta.posts : [];
            latestTrack = (data.meta && data.meta.recommended_track) || '';
            $('xgaPublishBtn').disabled = latestPosts.length === 0;
            $('xgaStatusText').textContent = `${data.provider} 完成 | ${latestTrack || '见报告'} | ${latestPosts.length} 条`;
          }
        } catch (err) {
          $('xgaStatusText').textContent = '请求异常: ' + err;
        } finally {
          btn.disabled = false;
        }
      });

      $('xgaPublishBtn').addEventListener('click', async () => {
        if (!latestPosts.length) return;
        const btn = $('xgaPublishBtn');
        btn.disabled = true;
        $('xgaStatusText').textContent = '入库发布中...';
        try {
          const res = await fetch('/api/analysis/publish', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              posts: latestPosts,
              topic: latestTrack,
              clear_pending: false,
              start_now: true
            })
          });
          const data = await res.json();
          if (data.ok) {
            $('xgaStatusText').textContent = `已入库 ${data.added} 条 | ${data.started ? '已启动发帖' : (data.message || '')}`;
          } else {
            $('xgaStatusText').textContent = '发布失败: ' + (data.message || '');
          }
        } catch (err) {
          $('xgaStatusText').textContent = '请求异常: ' + err;
        } finally {
          btn.disabled = false;
        }
      });
    }
  });
})();
