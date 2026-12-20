(function () {
  if (window.__xgLearnedWidgetLoaded) return;
  window.__xgLearnedWidgetLoaded = true;

  const style = document.createElement('style');
  style.textContent = `
    .mac-pill.green[data-learned-trigger="1"] {
      cursor: pointer;
      transition: filter 0.15s ease;
    }
    .mac-pill.green[data-learned-trigger="1"]:hover {
      filter: brightness(1.16);
    }
    .xgl-toolbar {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      padding: 12px 14px;
      border-bottom: 1px solid var(--line, rgba(128,128,128,0.18));
    }
    .xgl-toolbar .xg-input { flex: 1; min-width: 180px; }
    .xgl-toolbar .xg-select { width: auto; min-width: 130px; }
    .xgl-list {
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .xgl-row {
      border: 1px solid var(--line, rgba(128,128,128,0.2));
      background: var(--subtle, rgba(128,128,128,0.05));
      border-radius: 12px;
      padding: 11px 13px;
      display: flex;
      flex-direction: column;
      gap: 7px;
    }
    .xgl-row-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
      font-size: 12px;
      color: var(--muted, #8e8e93);
    }
    .xgl-del {
      border-radius: 8px;
      border: 1px solid rgba(255, 69, 58, 0.35);
      background: rgba(255, 69, 58, 0.12);
      color: #ff453a;
      padding: 2px 9px;
      font-size: 11px;
      font-weight: 600;
      cursor: pointer;
    }
    .xgl-del:hover { background: rgba(255, 69, 58, 0.22); }
    .xgl-ctx {
      font-size: 12.5px;
      color: var(--muted, #8e8e93);
      line-height: 1.5;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .xgl-reply {
      font-size: 13.5px;
      line-height: 1.55;
      border-radius: 9px;
      border: 1px solid rgba(48, 209, 88, 0.25);
      background: rgba(48, 209, 88, 0.08);
      padding: 8px 10px;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .xgl-pager {
      padding: 12px 14px;
      border-top: 1px solid var(--line, rgba(128,128,128,0.18));
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      font-size: 12.5px;
      color: var(--muted, #8e8e93);
    }
  `;
  document.head.appendChild(style);

  const state = { page: 1, pageSize: 50, total: 0, q: '', category: '', source: '' };

  function esc(str) {
    return String(str || '').replace(/[&<>"']/g, s => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
  }

  function fmtTime(ts) {
    if (!ts) return '';
    try {
      return new Date(Number(ts) * 1000).toLocaleString('zh-CN', { hour12: false });
    } catch (_) { return ''; }
  }

  if (window.__xgNativeTabs) {
    window.__xgNativeTabs.register('learned', {
      label: '本地自学语料',
      icon: 'M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253',
      render(host) {
        host.innerHTML = `
          <header class="mac-page-head">
            <div>
              <h1 class="mac-h1">本地自学语料库</h1>
              <p class="mac-sub">本地思考引擎沉淀的真实上下文与回复语料，支持检索、筛选与清理</p>
            </div>
            <span class="mac-pill green" id="xglTotalBadge">加载中...</span>
          </header>
          <div class="mac-card">
            <div class="xgl-toolbar">
              <input class="xg-input" id="xglSearchInput" type="text" value="${esc(state.q)}" placeholder="搜索原帖语境或学习到的回复内容..." />
              <select class="xg-select" id="xglCategorySelect"><option value="">全部类别</option></select>
              <select class="xg-select" id="xglSourceSelect"><option value="">全部来源</option></select>
              <button class="xg-btn primary" id="xglSearchBtn" type="button">搜索</button>
            </div>
            <div class="xgl-list" id="xglListBody">
              <div style="text-align:center;color:var(--muted);padding:28px;">正在加载语料...</div>
            </div>
            <div class="xgl-pager">
              <span id="xglPageInfo">第 1 页</span>
              <div style="display:flex;gap:8px;">
                <button class="xg-btn" id="xglPrevBtn" type="button">上一页</button>
                <button class="xg-btn" id="xglNextBtn" type="button">下一页</button>
              </div>
            </div>
          </div>
        `;

        const elBadge = document.getElementById('xglTotalBadge');
        const elSearch = document.getElementById('xglSearchInput');
        const elCat = document.getElementById('xglCategorySelect');
        const elSrc = document.getElementById('xglSourceSelect');
        const elBody = document.getElementById('xglListBody');
        const elPageInfo = document.getElementById('xglPageInfo');
        const elPrev = document.getElementById('xglPrevBtn');
        const elNext = document.getElementById('xglNextBtn');

        async function loadData(resetPage) {
          if (resetPage) state.page = 1;
          const params = new URLSearchParams({
            page: String(state.page),
            page_size: String(state.pageSize),
            q: state.q,
            category: state.category,
            source: state.source
          });
          elBody.innerHTML = '<div style="text-align:center;color:var(--muted);padding:28px;">正在加载语料...</div>';
          try {
            const res = await fetch('/api/learned?' + params.toString());
            const data = await res.json();
            state.total = data.total || 0;
            const totalPages = Math.max(1, Math.ceil(state.total / state.pageSize));
            elBadge.textContent = `共 ${state.total} 条`;
            elPageInfo.textContent = `第 ${state.page} / ${totalPages} 页（每页 ${state.pageSize} 条）`;
            elPrev.disabled = state.page <= 1;
            elNext.disabled = state.page >= totalPages;

            if (elCat.options.length <= 1 && Array.isArray(data.categories)) {
              data.categories.forEach(c => {
                const opt = document.createElement('option');
                opt.value = c.name;
                opt.textContent = `${c.name} (${c.count})`;
                if (state.category === c.name) opt.selected = true;
                elCat.appendChild(opt);
              });
            }
            if (elSrc.options.length <= 1 && Array.isArray(data.sources)) {
              data.sources.forEach(s => {
                const opt = document.createElement('option');
                opt.value = s.name;
                opt.textContent = `${s.name} (${s.count})`;
                if (state.source === s.name) opt.selected = true;
                elSrc.appendChild(opt);
              });
            }

            const items = data.items || [];
            if (!items.length) {
              elBody.innerHTML = '<div style="text-align:center;color:var(--muted);padding:28px;">没有匹配的本地自学记录</div>';
              return;
            }
            elBody.innerHTML = items.map(it => `
              <div class="xgl-row" data-id="${it.id}">
                <div class="xgl-row-top">
                  <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                    <span>#${it.id}</span>
                    <span class="mac-pill blue">${esc(it.category || '未分类')}</span>
                    <span class="mac-pill">${esc(it.source || 'api')}</span>
                    <span>${esc(fmtTime(it.created_at))}</span>
                  </div>
                  <button class="xgl-del" type="button" data-del-id="${it.id}">删除</button>
                </div>
                <div class="xgl-ctx"><strong>原帖语境：</strong>${esc(it.prompt_context || '(无)')}</div>
                <div class="xgl-reply"><strong>学习回复：</strong>${esc(it.generated_reply || '')}</div>
              </div>
            `).join('');
          } catch (e) {
            elBody.innerHTML = `<div style="text-align:center;color:#ff453a;padding:28px;">加载失败: ${esc(e.message || e)}</div>`;
          }
        }

        document.getElementById('xglSearchBtn').addEventListener('click', () => {
          state.q = elSearch.value.trim();
          state.category = elCat.value;
          state.source = elSrc.value;
          loadData(true);
        });
        elSearch.addEventListener('keydown', e => {
          if (e.key === 'Enter') {
            state.q = elSearch.value.trim();
            loadData(true);
          }
        });
        elCat.addEventListener('change', () => { state.category = elCat.value; loadData(true); });
        elSrc.addEventListener('change', () => { state.source = elSrc.value; loadData(true); });
        elPrev.addEventListener('click', () => { if (state.page > 1) { state.page -= 1; loadData(false); } });
        elNext.addEventListener('click', () => { state.page += 1; loadData(false); });

        elBody.addEventListener('click', async e => {
          const btn = e.target.closest('[data-del-id]');
          if (!btn) return;
          const id = Number(btn.getAttribute('data-del-id'));
          btn.disabled = true;
          btn.textContent = '删除中...';
          try {
            const res = await fetch('/api/learned/delete', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ id })
            });
            const r = await res.json();
            if (r.ok) {
              const card = btn.closest('.xgl-row');
              if (card) card.remove();
              state.total = Math.max(0, state.total - 1);
              elBadge.textContent = `共 ${state.total} 条`;
            } else {
              btn.disabled = false;
              btn.textContent = '删除';
            }
          } catch (_) {
            btn.disabled = false;
            btn.textContent = '删除';
          }
        });

        loadData(false);
      }
    });
  }

  function bindInspectorPill() {
    document.querySelectorAll('.mac-pill.green').forEach(el => {
      if ((el.textContent || '').trim().startsWith('自学') && !el.dataset.learnedTrigger) {
        el.dataset.learnedTrigger = '1';
        el.title = '点击进入本地自学语料库';
        el.addEventListener('click', () => {
          if (window.__xgNativeTabs) window.__xgNativeTabs.activate('learned');
        });
      }
    });
  }
  setInterval(bindInspectorPill, 1500);
  bindInspectorPill();
})();
