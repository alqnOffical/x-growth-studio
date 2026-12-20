(function () {
  if (window.__xgNotifyWidgetLoaded) return;
  window.__xgNotifyWidgetLoaded = true;

  if (!window.__xgNativeTabs) return;

  window.__xgNativeTabs.register('notify', {
    label: '系统通知',
    icon: 'M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9',
    render(host) {
      host.innerHTML = `
        <header class="mac-page-head">
          <div>
            <h1 class="mac-h1">Windows 系统桌面通知</h1>
            <p class="mac-sub">可选开启原生 Windows 弹窗提醒：按回复/发帖数量节点或任务完成自动弹出</p>
          </div>
          <span class="mac-pill green" id="xgnStatusPill">读取中...</span>
        </header>
        <div class="mac-card">
          <div class="mac-card-bar">
            <span class="mac-card-title">通知规则配置</span>
            <label style="display:flex;align-items:center;gap:6px;font-size:12.5px;font-weight:600;cursor:pointer;">
              <input type="checkbox" id="xgnEnabled" checked /> 启用桌面通知
            </label>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:12px;">
            <div class="xg-field-grid">
              <div class="xg-field">
                <label>每回复多少条弹出一次（0 为关闭）</label>
                <input class="xg-input" id="xgnReplyStep" type="number" min="0" max="5000" value="100" />
              </div>
              <div class="xg-field">
                <label>每发帖多少篇弹出一次（0 为关闭）</label>
                <input class="xg-input" id="xgnPostStep" type="number" min="0" max="1000" value="20" />
              </div>
            </div>
            <label style="display:flex;align-items:center;gap:8px;font-size:13px;cursor:pointer;">
              <input type="checkbox" id="xgnOnComplete" checked />
              <span>整轮发帖 / 回复完成或触发风控停机时弹出汇总通知</span>
            </label>
            <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
              <button class="xg-btn primary" id="xgnSaveBtn" type="button">保存通知设置</button>
              <button class="xg-btn" id="xgnTestBtn" type="button">发送 Windows 测试弹窗</button>
            </div>
          </div>
        </div>
      `;

      const $ = id => document.getElementById(id);

      (async () => {
        try {
          const res = await fetch('/api/settings/notifications');
          const data = await res.json();
          if (data.ok && data.settings) {
            const s = data.settings;
            $('xgnEnabled').checked = !!s.enabled;
            $('xgnOnComplete').checked = !!s.on_complete;
            $('xgnReplyStep').value = s.reply_step ?? 100;
            $('xgnPostStep').value = s.post_step ?? 20;
            $('xgnStatusPill').textContent = s.enabled ? '已开启' : '已关闭';
          }
        } catch (_) {}
      })();

      $('xgnSaveBtn').addEventListener('click', async () => {
        const res = await fetch('/api/settings/notifications', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            enabled: $('xgnEnabled').checked,
            on_complete: $('xgnOnComplete').checked,
            reply_step: parseInt($('xgnReplyStep').value || '100', 10),
            post_step: parseInt($('xgnPostStep').value || '20', 10)
          })
        });
        const data = await res.json();
        $('xgnStatusPill').textContent = $('xgnEnabled').checked ? '已开启' : '已关闭';
        alert(data.message || '已保存');
      });

      $('xgnTestBtn').addEventListener('click', async () => {
        await fetch('/api/notifications/test', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: '{}'
        });
      });
    }
  });
})();
