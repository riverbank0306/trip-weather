<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0" />
  <title>⛰️ 切地瓜環島即時天氣看板 (12/24–12/28)</title>
  <style>
    :root {
      --bg: #0f172a;
      --surface: #1e293b;
      --surface-2: #273549;
      --border: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --cwa-bg: rgba(16, 185, 129, 0.14);
      --cwa-fg: #34d399;
      --cwa-bd: rgba(52, 211, 153, 0.38);
      --google-bg: rgba(59, 130, 246, 0.14);
      --google-fg: #60a5fa;
      --google-bd: rgba(96, 165, 250, 0.42);
      --warn-bg: rgba(245, 158, 11, 0.16);
      --warn-fg: #fbbf24;
      --warn-bd: rgba(251, 191, 36, 0.45);
      --red: #ef4444;
      --yellow: #f59e0b;
      --green: #22c55e;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", sans-serif;
      line-height: 1.45;
      -webkit-font-smoothing: antialiased;
    }
    .container {
      max-width: 560px;
      margin: 0 auto;
      padding: 14px 12px 48px;
    }
    header {
      background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 14px 14px 12px;
      margin-bottom: 12px;
    }
    .header-top {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
    }
    h1 {
      margin: 0;
      font-size: 1.12rem;
      font-weight: 700;
      letter-spacing: 0.01em;
    }
    .refresh-btn {
      background: var(--surface-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 6px 10px;
      font-size: 0.78rem;
      cursor: pointer;
      white-space: nowrap;
    }
    .refresh-btn:active { transform: scale(0.97); }
    .meta-line {
      margin-top: 6px;
      font-size: 0.78rem;
      color: var(--muted);
    }
    .rule-banner {
      margin-top: 10px;
      padding: 8px 10px;
      background: rgba(15, 23, 42, 0.7);
      border-left: 3px solid var(--cwa-fg);
      border-radius: 8px;
      font-size: 0.78rem;
      color: #cbd5e1;
    }
    .source-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 8px;
    }
    .pill {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 3px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 600;
      border: 1px solid transparent;
    }
    .pill-cwa { background: var(--cwa-bg); color: var(--cwa-fg); border-color: var(--cwa-bd); }
    .pill-google { background: var(--google-bg); color: var(--google-fg); border-color: var(--google-bd); }
    .pill-warn { background: var(--warn-bg); color: var(--warn-fg); border-color: var(--warn-bd); }

    /* Tabs */
    .tabs {
      display: flex;
      gap: 6px;
      overflow-x: auto;
      padding-bottom: 6px;
      margin-bottom: 10px;
      scrollbar-width: none;
    }
    .tabs::-webkit-scrollbar { display: none; }
    .tab-btn {
      flex: 1 0 auto;
      background: var(--surface);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 8px 11px;
      font-size: 0.84rem;
      font-weight: 600;
      cursor: pointer;
      text-align: center;
    }
    .tab-btn.active {
      background: #2563eb;
      color: #fff;
      border-color: #3b82f6;
    }

    /* Filters */
    .toolbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 10px;
      flex-wrap: wrap;
    }
    .day-summary {
      font-size: 0.84rem;
      color: #e2e8f0;
      font-weight: 600;
    }
    .filters {
      display: flex;
      gap: 5px;
    }
    .filter-btn {
      background: var(--surface);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 4px 9px;
      font-size: 0.75rem;
      cursor: pointer;
    }
    .filter-btn.active {
      background: var(--surface-2);
      color: var(--text);
      border-color: #64748b;
    }

    /* Cards */
    .cards {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 12px;
      transition: border-color 0.15s ease;
    }
    .card.risk-red { border-left: 4px solid var(--red); }
    .card.risk-yellow { border-left: 4px solid var(--yellow); }
    .card.risk-green { border-left: 4px solid var(--green); }

    .card-top {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
    }
    .time-loc {
      display: flex;
      align-items: baseline;
      gap: 6px;
      flex-wrap: wrap;
    }
    .time-tag {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.94rem;
      font-weight: 700;
      color: #38bdf8;
    }
    .loc-name {
      font-size: 1.02rem;
      font-weight: 700;
    }
    .elev-tag {
      font-size: 0.72rem;
      color: var(--muted);
      background: rgba(15, 23, 42, 0.65);
      padding: 1px 6px;
      border-radius: 6px;
    }
    .status-line {
      margin-top: 4px;
      font-size: 0.83rem;
      color: #e2e8f0;
    }
    .alt-warn-tag {
      display: inline-block;
      margin-top: 5px;
      font-size: 0.72rem;
      color: var(--warn-fg);
      background: var(--warn-bg);
      border: 1px solid var(--warn-bd);
      border-radius: 6px;
      padding: 2px 7px;
    }

    /* Direct Dual Source Comparison Grid */
    .compare-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      margin-top: 10px;
    }
    .source-box {
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      background: rgba(15, 23, 42, 0.78);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 9px 9px 8px;
      text-decoration: none;
      color: inherit;
      min-width: 0;
    }
    .source-box.is-primary-cwa {
      border-color: var(--cwa-bd);
      background: linear-gradient(180deg, rgba(16, 185, 129, 0.10) 0%, rgba(15, 23, 42, 0.85) 100%);
    }
    .source-box.is-primary-google {
      border-color: var(--google-bd);
      background: linear-gradient(180deg, rgba(59, 130, 246, 0.12) 0%, rgba(15, 23, 42, 0.85) 100%);
    }
    a.source-box-link {
      cursor: pointer;
      transition: transform 0.12s ease, border-color 0.15s ease, background 0.15s ease;
    }
    a.source-box-link:hover,
    a.source-box-link:active {
      border-color: #60a5fa;
      background: rgba(37, 99, 235, 0.18);
    }
    .source-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 4px;
      font-size: 0.72rem;
      font-weight: 700;
      margin-bottom: 4px;
    }
    .source-head.cwa { color: var(--cwa-fg); }
    .source-head.google { color: var(--google-fg); }
    .primary-chip {
      font-size: 0.64rem;
      padding: 1px 5px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.1);
      color: #f8fafc;
      font-weight: 600;
      white-space: nowrap;
    }
    .box-temp {
      font-size: 1.18rem;
      font-weight: 800;
      color: #ffffff;
      line-height: 1.2;
      margin-bottom: 3px;
    }
    .box-temp.empty {
      font-size: 0.84rem;
      font-weight: 600;
      color: #64748b;
    }
    .box-wx {
      font-size: 0.76rem;
      color: #e2e8f0;
      word-break: break-word;
    }
    .box-meta {
      margin-top: 3px;
      font-size: 0.70rem;
      color: var(--muted);
    }
    .link-cta {
      margin-top: 6px;
      font-size: 0.70rem;
      color: #93c5fd;
      font-weight: 600;
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-top: 1px solid rgba(148, 163, 184, 0.18);
      padding-top: 5px;
    }
    .cwa-cta {
      margin-top: 6px;
      font-size: 0.70rem;
      color: #6ee7b7;
      font-weight: 600;
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-top: 1px solid rgba(148, 163, 184, 0.18);
      padding-top: 5px;
    }

    /* Optional Notes Toggle */
    .note-toggle {
      margin-top: 8px;
      width: 100%;
      background: transparent;
      border: none;
      padding: 4px 0 0;
      color: #94a3b8;
      font-size: 0.73rem;
      text-align: left;
      cursor: pointer;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .card-details {
      display: none;
      margin-top: 6px;
      padding-top: 8px;
      border-top: 1px dashed var(--border);
      font-size: 0.78rem;
      color: #cbd5e1;
    }
    .card.expanded .card-details { display: block; }
    .detail-row { margin-bottom: 5px; }
    .detail-label { color: var(--muted); font-weight: 600; }

    footer {
      margin-top: 20px;
      text-align: center;
      font-size: 0.74rem;
      color: var(--muted);
    }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="header-top">
        <h1>⛰️ 切地瓜環島即時天氣</h1>
        <button class="refresh-btn" id="refreshBtn" type="button">🔄 重新載入</button>
      </div>
      <div class="meta-line" id="updatedAt">資料載入中…</div>
      <div class="rule-banner" id="priorityRule">
        每站同步顯示「中央氣象署（高海拔優先取風景區／國家公園／森林遊樂區專區）」與「Google 天氣」；點擊任一區塊可直接另開官方網頁比對。
      </div>
      <div class="source-pills" id="sourceSummary"></div>
    </header>

    <div class="tabs" id="dayTabs"></div>

    <div class="toolbar">
      <div class="day-summary" id="daySummary"></div>
      <div class="filters" id="riskFilters">
        <button class="filter-btn active" data-risk="all">全部</button>
        <button class="filter-btn" data-risk="red">🔴</button>
        <button class="filter-btn" data-risk="yellow">🟡</button>
        <button class="filter-btn" data-risk="green">🟢</button>
      </div>
    </div>

    <div class="cards" id="cards"></div>

    <footer>
      固定分享網址 · 由 GitHub Actions 每 6 小時自動更新 · 點擊任一來源區塊可直接開啟官網／Google 比對
    </footer>
  </div>

  <script>
    let weatherData = null;
    let activeDayIdx = 0;
    let activeRisk = 'all';

    // 高海拔站點直達 CWA 官方對應專頁（原鄉部落／國家森林遊樂區／國家公園）
    const CWA_URL_MAP = {
      d1_nanshan: { url: 'https://www.cwa.gov.tw/V8/C/L/Tribes/Tribes.html?PID=007-1000211A04', label: 'CWA 原鄉部落專頁' },
      d1_lishan: { url: 'https://www.cwa.gov.tw/V8/C/L/Tribes/Tribes.html?PID=007-6600029A08', label: 'CWA 原鄉部落專頁' },
      d1_wuling: { url: 'https://www.cwa.gov.tw/V8/C/L/NatForest/NatForest.html?PID=E007', label: 'CWA 合歡山專頁' },
      d2_tataka: { url: 'https://www.cwa.gov.tw/V8/C/L/NatPark/NatPark.html?PID=E013', label: 'CWA 塔塔加專頁' },
      d2_alishan: { url: 'https://www.cwa.gov.tw/V8/C/L/NatForest/NatForest.html?PID=E032', label: 'CWA 阿里山專頁' }
    };

    const GOOGLE_QUERY_MAP = {
      d1_luzhou_xizhi: '新北市汐止區 天氣',
      d1_nangang: '台北市南港區 天氣',
      d1_pinglin: '新北市坪林區 天氣',
      d1_yilan: '宜蘭市 天氣',
      d1_nanshan: '宜蘭縣大同鄉南山村 天氣',
      d1_lishan: '台中市和平區梨山 天氣',
      d1_wuling: '南投縣仁愛鄉武嶺 天氣',
      d1_puli: '南投縣埔里鎮 天氣',
      d1_shuili: '南投縣水里鄉 天氣',
      d2_shuili: '南投縣水里鄉 天氣',
      d2_tataka: '南投縣信義鄉塔塔加 天氣',
      d2_alishan: '嘉義縣阿里山 天氣',
      d2_namaxia: '高雄市那瑪夏區 天氣',
      d2_jiaxian: '高雄市甲仙區 天氣',
      d2_fangliao: '屏東縣枋寮鄉 天氣',
      d3_fangliao: '屏東縣枋寮鄉 天氣',
      d3_xuhai: '屏東縣牡丹鄉旭海 天氣',
      d3_jinlun: '台東縣太麻里鄉金崙 天氣',
      d3_taitung: '台東市 天氣',
      d4_taitung: '台東市 天氣',
      d4_yuli: '花蓮縣玉里鎮 天氣',
      d4_fenglin: '花蓮縣鳳林鎮 天氣',
      d4_hualien: '花蓮市 天氣',
      d5_hualien: '花蓮市 天氣',
      d5_xiulin: '花蓮縣秀林鄉和平村 天氣',
      d5_yilan: '宜蘭市 天氣',
      d5_pinglin: '新北市坪林區 天氣',
      d5_taipei_return: '台北市南港區 天氣'
    };

    function getCwaLink(stop) {
      return CWA_URL_MAP[stop.id] || {
        url: 'https://www.cwa.gov.tw/V8/C/W/Town/index.html',
        label: 'CWA 鄉鎮預報'
      };
    }

    function getGoogleWeatherUrl(stop) {
      const q = GOOGLE_QUERY_MAP[stop.id] || `${stop.county || ''}${stop.name} 天氣`;
      return `https://www.google.com/search?q=${encodeURIComponent(q)}`;
    }

    function riskDot(risk) {
      if (risk === 'red') return '🔴';
      if (risk === 'yellow') return '🟡';
      return '🟢';
    }

    function renderHeader() {
      const s = weatherData.sourcesStatus || {};
      document.getElementById('updatedAt').textContent = `最後更新：${weatherData.updatedAt}`;
      const specialTxt = s.cwaSpecialStopsCount ? `（含高海拔專區 ${s.cwaSpecialStopsCount} 站）` : '';
      const summary = document.getElementById('sourceSummary');
      summary.innerHTML = `
        <span class="pill pill-cwa">🏛️ 中央氣象署為主：${s.cwaStopsCount ?? 0} 站${specialTxt}</span>
        <span class="pill pill-google">📍 Google 天氣為主：${s.googleStopsCount ?? 0} 站</span>
        ${(s.baselineStopsCount ?? 0) > 0 ? `<span class="pill pill-warn">⚠️ 基準：${s.baselineStopsCount} 站</span>` : ''}
      `;
    }

    function renderTabs() {
      const el = document.getElementById('dayTabs');
      el.innerHTML = '';
      weatherData.days.forEach((d, idx) => {
        const btn = document.createElement('button');
        btn.className = 'tab-btn' + (idx === activeDayIdx ? ' active' : '');
        btn.textContent = d.label;
        btn.onclick = () => {
          activeDayIdx = idx;
          renderTabs();
          renderDay();
        };
        el.appendChild(btn);
      });
    }

    function renderDay() {
      const day = weatherData.days[activeDayIdx];
      document.getElementById('daySummary').textContent = `${day.label}｜${day.summary}`;
      const container = document.getElementById('cards');
      container.innerHTML = '';

      const stops = day.stops.filter(st => activeRisk === 'all' || st.risk === activeRisk);
      if (stops.length === 0) {
        container.innerHTML = '<div class="card" style="text-align:center;color:#94a3b8;">此篩選條件下無站點</div>';
        return;
      }

      stops.forEach(st => {
        const card = document.createElement('div');
        card.className = `card risk-${st.risk}`;

        const cwa = st.comparison && st.comparison.cwa ? st.comparison.cwa : null;
        const ggl = st.comparison && st.comparison.google ? st.comparison.google : null;
        const isCwaPrimary = st.sourceType === 'cwa';
        const isGooglePrimary = st.sourceType === 'google';
        const cwaLink = getCwaLink(st);
        const googleUrl = getGoogleWeatherUrl(st);
        const cwaTitle = cwa && cwa.isSpecial ? '🏛️ 中央氣象署(專區)' : '🏛️ 中央氣象署';

        const cwaTempHtml = cwa
          ? `<div class="box-temp">${cwa.temp || '—'}</div>`
          : `<div class="box-temp empty">尚未發布該時段</div>`;

        const cwaSubHtml = cwa
          ? `<div class="box-wx">${cwa.wx || '—'}${cwa.pop != null ? ` · ☔${cwa.pop}%` : ''}${cwa.rh != null ? ` · 💧${cwa.rh}%` : ''}</div>
             <div class="box-meta">${cwa.location || ''}${cwa.window ? `｜${cwa.window}` : ''}</div>`
          : `<div class="box-meta">尚未進入官方預報區間</div>`;

        const gglTempHtml = ggl
          ? `<div class="box-temp">${ggl.temp || '—'}</div>`
          : `<div class="box-temp empty">無即時數據</div>`;

        const gglSubHtml = ggl
          ? `<div class="box-wx">${ggl.wx || '—'}${ggl.pop != null ? ` · ☔${ggl.pop}%` : ''}${ggl.rh != null ? ` · 💧${ggl.rh}%` : ''}</div>
             <div class="box-meta">${ggl.granularity === 'hourly' ? '逐時' : '每日'}${ggl.window ? `｜${ggl.window}` : ''}</div>`
          : `<div class="box-meta">點擊下方直接搜尋比對</div>`;

        card.innerHTML = `
          <div class="card-top">
            <div>
              <div class="time-loc">
                <span class="time-tag">${st.time}</span>
                <span class="loc-name">${st.name}</span>
                <span class="elev-tag">${st.elevation}</span>
              </div>
              <div class="status-line">${riskDot(st.risk)} ${st.emoji} ${st.status}</div>
              ${st.altitudeWarning ? '<div class="alt-warn-tag">⚠️ 高海拔提示：此站尚無公開專區代碼，請點左側 CWA 專頁查核實溫</div>' : ''}
            </div>
          </div>

          <div class="compare-grid">
            <a class="source-box source-box-link ${isCwaPrimary ? 'is-primary-cwa' : ''}" href="${cwaLink.url}" target="_blank" rel="noopener noreferrer">
              <div>
                <div class="source-head cwa">
                  <span>${cwaTitle}</span>
                  ${isCwaPrimary ? '<span class="primary-chip">為主</span>' : ''}
                </div>
                ${cwaTempHtml}
                ${cwaSubHtml}
              </div>
              <div class="cwa-cta"><span>${cwaLink.label}</span><span>↗</span></div>
            </a>

            <a class="source-box source-box-link ${isGooglePrimary ? 'is-primary-google' : ''}" href="${googleUrl}" target="_blank" rel="noopener noreferrer">
              <div>
                <div class="source-head google">
                  <span>📍 Google 天氣</span>
                  ${isGooglePrimary ? '<span class="primary-chip">為主</span>' : ''}
                </div>
                ${gglTempHtml}
                ${gglSubHtml}
              </div>
              <div class="link-cta"><span>Google 網頁比對</span><span>↗</span></div>
            </a>
          </div>

          <button class="note-toggle" type="button">
            <span>🛣️ 地形提醒與來源備註</span>
            <span class="toggle-arrow">展開 ▾</span>
          </button>
          <div class="card-details">
            <div class="detail-row"><span class="detail-label">📌 來源備註：</span>${st.sourceRemark}</div>
            <div class="detail-row"><span class="detail-label">🛣️ 地形提醒：</span>${st.terrainNote}</div>
          </div>
        `;

        const toggleBtn = card.querySelector('.note-toggle');
        const arrow = card.querySelector('.toggle-arrow');
        toggleBtn.onclick = () => {
          const isOpen = card.classList.toggle('expanded');
          arrow.textContent = isOpen ? '收合 ▴' : '展開 ▾';
        };

        container.appendChild(card);
      });
    }

    async function loadWeather() {
      try {
        const res = await fetch(`./data/weather.json?t=${Date.now()}`, { cache: 'no-store' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        weatherData = await res.json();
        renderHeader();
        renderTabs();
        renderDay();
      } catch (err) {
        document.getElementById('updatedAt').textContent = `載入失敗：${err.message}`;
      }
    }

    document.getElementById('refreshBtn').onclick = loadWeather;
    document.querySelectorAll('.filter-btn').forEach(btn => {
      btn.onclick = () => {
        document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        activeRisk = btn.dataset.risk;
        renderDay();
      };
    });

    loadWeather();
  </script>
</body>
</html>
