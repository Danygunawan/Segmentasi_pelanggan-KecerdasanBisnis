/* =========================================================
   ZAHIR ONE — SEGMENTASI PELANGGAN SURABAYA
   Aplikasi Frontend Interaktif (Terhubung ke Backend Python)
   ========================================================= */
'use strict';

const STATE = {
  view: 'ringkasan',
  theme: 'light',
  charts: {},
  loaded: {
    ringkasan: false,
    peringkat: false,
    segmentasi: false,
    'bi-ringkasan': false,
    produk: false,
    penawaran: false,
    tentang: false,
  },
  data: {
    overview: null,
    segment: null,
    biSummary: null,
    products: null,
    offers: null,
    about: null,
  },
  ranking: {
    scope: 'Peringkat_F_Lengkap',
    priority: 'ALL',
    sort: 'f_desc',
    q: '',
    page: 1,
    totalPages: 1,
    selectedId: null,
    distribution: null,
  },
  segment: {
    cluster: 'C03',
    q: '',
  },
  offer: {
    tier: 'P1',
    cluster: 'ALL',
    quality: 'ALL',
    q: '',
    page: 1,
    totalPages: 1,
    selectedCustomer: null,
    simLine: 'acc6',
  },
  drawer: {
    customerId: null,
  },
};

/* ---------- UTILITAS ---------- */
function esc(val) {
  return String(val ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function fmtInt(n) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return '—';
  return Number(n).toLocaleString('id-ID');
}

function fmtDec(n, digits = 1) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return '—';
  return Number(n).toLocaleString('id-ID', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function debounce(fn, ms = 220) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

async function apiGet(url) {
  const res = await fetch(url, { credentials: 'same-origin' });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function apiPost(url, payload) {
  const res = await fetch(url, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

function getCssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function chartPalette() {
  const dark = STATE.theme === 'dark';
  return {
    text: dark ? '#9CA3AF' : '#6B7280',
    title: dark ? '#F3F4F6' : '#181B20',
    grid: dark ? 'rgba(255,255,255,0.07)' : '#EDF0F4',
    c01: dark ? '#64748B' : '#181B20',
    c02: dark ? '#3B8FD4' : '#16649E',
    c03: '#C8102E',
    muted: dark ? '#4B5563' : '#CBD5E1',
    soft: dark ? '#374151' : '#94A3B8',
    amber: '#D97706',
    green: '#059669',
  };
}

function destroyChart(id) {
  if (STATE.charts[id]) {
    STATE.charts[id].destroy();
    delete STATE.charts[id];
  }
}

function mountChart(id, config) {
  destroyChart(id);
  const canvas = document.getElementById(id);
  if (!canvas || typeof Chart === 'undefined') return null;
  const ctx = canvas.getContext('2d');
  STATE.charts[id] = new Chart(ctx, config);
  return STATE.charts[id];
}

function clusterBadge(group) {
  if (group === 'C03') return '<span class="badge badge-c03">C03</span>';
  if (group === 'C02') return '<span class="badge badge-c02">C02</span>';
  if (group === 'C01') return '<span class="badge badge-c01">C01</span>';
  return `<span class="badge badge-non">${esc(group || 'Nonmodel')}</span>`;
}

function priorityBadge(code) {
  if (code === 'P1') return '<span class="badge badge-red-soft">P1</span>';
  if (code === 'P2') return '<span class="badge badge-blue-soft">P2</span>';
  if (code === 'P3') return '<span class="badge badge-ok">P3</span>';
  if (code === 'P5') return '<span class="badge badge-warn">P5</span>';
  return `<span class="badge badge-soft">${esc(code || '—')}</span>`;
}

function pkgSummaryText(item) {
  const direct = item.packages_direct || [];
  const ref = item.packages_ref || [];
  if (direct.length) {
    const head = direct.slice(0, 2).join(', ');
    return direct.length > 2 ? `${head} +${direct.length - 2}` : head;
  }
  if (ref.length) {
    return `Rujukan: ${ref[0]}`;
  }
  return 'Belum tercatat';
}

/* ---------- TEMA & SIDEBAR ---------- */
function applyTheme(theme) {
  STATE.theme = theme === 'dark' ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', STATE.theme);
  const moon = document.getElementById('icon-moon');
  const sun = document.getElementById('icon-sun');
  const lbl = document.getElementById('theme-toggle-label');
  if (STATE.theme === 'dark') {
    moon.classList.add('hidden');
    sun.classList.remove('hidden');
    lbl.textContent = 'Terang';
  } else {
    moon.classList.remove('hidden');
    sun.classList.add('hidden');
    lbl.textContent = 'Gelap';
  }
  try { localStorage.setItem('zahir_theme', STATE.theme); } catch (_) {}
  redrawActiveViewCharts();
}

function toggleTheme() {
  applyTheme(STATE.theme === 'dark' ? 'light' : 'dark');
}

function toggleSidebar() {
  if (window.innerWidth < 900) {
    const open = document.body.classList.toggle('mobile-sidebar-open');
    document.getElementById('mobile-backdrop').classList.toggle('hidden', !open);
  } else {
    document.body.classList.toggle('sidebar-collapsed');
  }
}

function closeMobileSidebar() {
  document.body.classList.remove('mobile-sidebar-open');
  document.getElementById('mobile-backdrop').classList.add('hidden');
}

/* ---------- NAVIGASI 7 MENU (2 KELOMPOK + REFERENSI) ---------- */
const VIEWS = ['ringkasan', 'peringkat', 'segmentasi', 'bi-ringkasan', 'produk', 'penawaran', 'tentang'];

function switchView(viewName) {
  if (!VIEWS.includes(viewName)) return;
  STATE.view = viewName;

  for (const v of VIEWS) {
    const sec = document.getElementById(`view-${v}`);
    const nav = document.getElementById(`nav-${v}`);
    if (sec) sec.classList.toggle('hidden', v !== viewName);
    if (nav) nav.classList.toggle('active', v === viewName);
  }

  closeMobileSidebar();
  window.scrollTo({ top: 0, behavior: 'instant' });

  if (viewName === 'ringkasan' && !STATE.loaded.ringkasan) loadOverview();
  if (viewName === 'peringkat' && !STATE.loaded.peringkat) loadRankings();
  if (viewName === 'segmentasi' && !STATE.loaded.segmentasi) loadSegment(STATE.segment.cluster);
  if (viewName === 'bi-ringkasan' && !STATE.loaded['bi-ringkasan']) loadBiSummary();
  if (viewName === 'produk' && !STATE.loaded.produk) loadProducts();
  if (viewName === 'penawaran' && !STATE.loaded.penawaran) loadOffers();
  if (viewName === 'tentang' && !STATE.loaded.tentang) loadAbout();
}

function openCluster(code) {
  STATE.segment.cluster = code;
  switchView('segmentasi');
  loadSegment(code);
}

function redrawActiveViewCharts() {
  if (STATE.data.overview && STATE.view === 'ringkasan') renderOverviewCharts(STATE.data.overview);
  if (STATE.ranking.distribution && STATE.view === 'peringkat') renderRankingChart(STATE.ranking.distribution);
  if (STATE.data.segment && STATE.view === 'segmentasi') renderSegmentCharts(STATE.data.segment);
  if (STATE.data.biSummary && STATE.view === 'bi-ringkasan') renderBiSummaryCharts(STATE.data.biSummary);
  if (STATE.data.products && STATE.view === 'produk') renderProductCharts(STATE.data.products);
  if (STATE.data.offers && STATE.view === 'penawaran') renderOfferChart(STATE.data.offers);
  if (STATE.data.about && STATE.view === 'tentang') renderAboutCharts(STATE.data.about);
}

/* ---------- 1. RINGKASAN ---------- */
async function loadOverview() {
  const data = await apiGet('/api/overview');
  STATE.data.overview = data;
  STATE.loaded.ringkasan = true;

  const k = data.kpis;
  document.getElementById('kpi-total').textContent = fmtInt(k.total_customers);
  document.getElementById('kpi-total-sub').textContent = 'Dalam arsip Surabaya yang dianalisis';
  document.getElementById('kpi-model').textContent = fmtInt(k.model_participants);
  document.getElementById('kpi-model-sub').textContent = `${fmtDec(k.model_pct, 1)}% · 3 kelompok`;
  document.getElementById('kpi-nonmodel').textContent = fmtInt(k.nonmodel_customers);
  document.getElementById('kpi-nonmodel-sub').textContent = `${fmtInt(k.parsial)} parsial · ${fmtInt(k.tertunda)} tertunda`;
  document.getElementById('kpi-m-short').textContent = k.total_m_short;
  document.getElementById('kpi-m-exact').textContent = `Dari ${fmtInt(k.model_participants)} pelanggan yang dikelompokkan`;
  document.getElementById('kpi-m-card').title = `Nilai tepat: ${k.total_m_exact}. Nominal adalah nilai tercetak faktur induk, bukan laba bersih atau kas diterima.`;
  document.getElementById('ov-cluster-meta').textContent = `n = ${fmtInt(k.model_participants)} pelanggan · Arsip 2006–2026`;
  document.getElementById('ov-pop-meta').textContent = `Model ${fmtInt(k.model_participants)} · Parsial ${fmtInt(k.parsial)} · Tertunda ${fmtInt(k.tertunda)} · Arsip 2006–2026`;

  const barColors = { C01: 'var(--zahir-c01)', C02: 'var(--zahir-blue)', C03: '#C8102E' };
  const textColors = { C01: 'var(--text-primary)', C02: 'var(--zahir-blue)', C03: 'var(--zahir-red-text)' };

  document.getElementById('ov-cluster-tbody').innerHTML = data.clusters.map(cl => `
    <tr class="clickable" onclick="openCluster('${esc(cl.code)}')">
      <td>
        <div style="display:flex;align-items:center;gap:9px">
          ${clusterBadge(cl.code)}
          <span class="font-medium">${esc(cl.label)}</span>
        </div>
      </td>
      <td>${fmtInt(cl.n)} <span class="text-muted">(${fmtDec(cl.pct_model, 1)}%)</span></td>
      <td>${fmtInt(cl.med_f)}x <span class="text-muted">(${fmtDec(cl.repeat_pct, 1)}% berulang)</span></td>
      <td class="font-medium">${esc(cl.med_m)}</td>
      <td class="text-muted">${fmtInt(cl.med_r)} hari</td>
      <td>
        <div class="bar-row">
          <span class="font-semibold" style="width:44px;color:${textColors[cl.code]}">${fmtDec(cl.m_share, 1)}%</span>
          <div class="bar-track"><div class="bar-fill" style="width:${cl.m_share}%;background:${barColors[cl.code]}"></div></div>
        </div>
      </td>
      <td class="text-right">
        <button type="button" class="btn-link" style="color:${textColors[cl.code]}" onclick="event.stopPropagation(); openCluster('${esc(cl.code)}')">Lihat &rarr;</button>
      </td>
    </tr>
  `).join('');

  document.getElementById('ov-top10-tbody').innerHTML = data.top10.map(item => `
    <tr class="clickable" onclick="openCustomerDrawer('${esc(item.id)}')">
      <td class="font-semibold text-muted">#${item.rank_comp ?? '—'}</td>
      <td>
        <div class="font-medium">${esc(item.name)}</div>
        <div class="text-muted" style="font-size:11.5px">${esc(item.id)}</div>
      </td>
      <td class="font-semibold">${esc(item.f_display)}</td>
      <td class="text-muted">${esc(item.last_date)}</td>
      <td class="font-medium">${esc(item.m_display)}</td>
      <td class="text-secondary">${esc(pkgSummaryText(item))}</td>
      <td>${clusterBadge(item.group)}</td>
    </tr>
  `).join('');

  renderOverviewCharts(data);
}

function renderOverviewCharts(data) {
  const pal = chartPalette();
  const clusters = data.clusters;
  const k = data.kpis;

  mountChart('chart-ov-contrib', {
    type: 'bar',
    data: {
      labels: clusters.map(c => c.code),
      datasets: [
        {
          label: 'Porsi Pelanggan (%)',
          data: clusters.map(c => c.pct_model),
          backgroundColor: pal.c01,
          borderRadius: 4,
          barPercentage: 0.72,
          categoryPercentage: 0.56,
        },
        {
          label: 'Nilai pembelian (%)',
          data: clusters.map(c => c.m_share),
          backgroundColor: pal.c03,
          borderRadius: 4,
          barPercentage: 0.72,
          categoryPercentage: 0.56,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: { label: ctx => `${ctx.dataset.label}: ${fmtDec(ctx.raw, 1)}%` },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: pal.text, font: { size: 12, weight: '600' } } },
        y: {
          beginAtZero: true,
          max: 55,
          grid: { color: pal.grid },
          ticks: { color: pal.text, callback: v => `${v}%`, font: { size: 11 } },
        },
      },
    },
  });

  mountChart('chart-ov-pop', {
    type: 'bar',
    data: {
      labels: ['C01', 'C02', 'C03', 'Parsial (Nonmodel)', 'Tertunda (Nonmodel)'],
      datasets: [{
        label: 'Pelanggan',
        data: [
          clusters.find(c => c.code === 'C01')?.n || 0,
          clusters.find(c => c.code === 'C02')?.n || 0,
          clusters.find(c => c.code === 'C03')?.n || 0,
          k.parsial,
          k.tertunda,
        ],
        backgroundColor: [pal.c01, pal.c02, pal.c03, pal.amber, pal.muted],
        borderRadius: 4,
        barThickness: 22,
      }],
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: ctx => `${fmtInt(ctx.raw)} pelanggan (${fmtDec(100 * ctx.raw / k.total_customers, 1)}%)`,
          },
        },
      },
      scales: {
        x: { beginAtZero: true, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
        y: { grid: { display: false }, ticks: { color: pal.text, font: { size: 11.5 } } },
      },
    },
  });
}

/* ---------- 2. PERINGKAT PELANGGAN ---------- */
async function loadRankings(resetPage = false) {
  if (resetPage) STATE.ranking.page = 1;
  const r = STATE.ranking;
  const params = new URLSearchParams({
    scope: r.scope,
    priority: r.priority,
    sort: r.sort,
    q: r.q,
    page: String(r.page),
    page_size: '25',
  });
  const data = await apiGet(`/api/rankings?${params.toString()}`);
  STATE.loaded.peringkat = true;
  r.totalPages = data.total_pages;
  r.distribution = data.distribution;

  document.getElementById('rk-count').textContent = `${fmtInt(data.total_matched)} pelanggan cocok`;
  document.getElementById('rk-page-info').textContent = `Halaman ${data.page} dari ${data.total_pages}`;
  document.getElementById('rk-prev').disabled = data.page <= 1;
  document.getElementById('rk-next').disabled = data.page >= data.total_pages;

  if (!data.items.length) {
    document.getElementById('rk-tbody').innerHTML = `
      <tr><td colspan="6" class="text-muted" style="text-align:center;padding:24px">Tidak ada pelanggan yang cocok dengan filter ini.</td></tr>`;
  } else {
    if (!r.selectedId || !data.items.some(x => x.id === r.selectedId)) {
      r.selectedId = data.items[0].id;
      loadInlineCustomerDetail(r.selectedId);
    }
    document.getElementById('rk-tbody').innerHTML = data.items.map(item => `
      <tr class="clickable ${item.id === r.selectedId ? 'row-selected' : ''}" data-cid="${esc(item.id)}" onclick="selectRankingCustomer('${esc(item.id)}')">
        <td class="font-semibold text-muted">${item.rank_comp ? `#${item.rank_comp}` : '—'}</td>
        <td>
          <div class="font-medium">${esc(item.name)}</div>
          <div class="text-muted" style="font-size:11px">${esc(item.id)}</div>
        </td>
        <td class="font-semibold">${esc(item.f_display)}</td>
        <td>${esc(item.m_display)}</td>
        <td>${clusterBadge(item.group)}</td>
        <td>${priorityBadge(item.priority_code)}</td>
      </tr>
    `).join('');
  }

  renderRankingChart(data.distribution);
}

function renderRankingChart(dist) {
  const pal = chartPalette();
  mountChart('chart-rk-dist', {
    type: 'bar',
    data: {
      labels: dist.map(d => d.label),
      datasets: [{
        label: 'Jumlah Pelanggan',
        data: dist.map(d => d.n),
        backgroundColor: [pal.c03, pal.c03, pal.c02, pal.c02, pal.c01, pal.soft],
        borderRadius: 4,
        barThickness: 18,
      }],
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: ctx => `${fmtInt(ctx.raw)} pelanggan` } },
      },
      scales: {
        x: { beginAtZero: true, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
        y: { grid: { display: false }, ticks: { color: pal.text, font: { size: 11.5 } } },
      },
    },
  });
}

function selectRankingCustomer(cid) {
  STATE.ranking.selectedId = cid;
  document.querySelectorAll('#rk-tbody tr[data-cid]').forEach(tr => {
    tr.classList.toggle('row-selected', tr.getAttribute('data-cid') === cid);
  });
  loadInlineCustomerDetail(cid);
}

async function loadInlineCustomerDetail(cid, year = 'ALL', start = '', end = '') {
  const body = document.getElementById('rk-detail-body');
  const openBtn = document.getElementById('rk-open-drawer-btn');
  body.innerHTML = '<div class="text-muted">Memuat detail pelanggan...</div>';
  const params = new URLSearchParams({ year });
  if (start) params.set('start', start);
  if (end) params.set('end', end);
  const d = await apiGet(`/api/customers/${encodeURIComponent(cid)}?${params.toString()}`);
  openBtn.classList.remove('hidden');
  body.innerHTML = renderCustomerDetailMarkup(d, 'inline');
  bindDetailFilterEvents(body, cid, 'inline');
}

function openDrawerForSelectedRanking() {
  if (STATE.ranking.selectedId) openCustomerDrawer(STATE.ranking.selectedId);
}

/* ---------- 3. SEGMENTASI PELANGGAN ---------- */
async function loadSegment(clusterCode) {
  STATE.segment.cluster = clusterCode;
  document.querySelectorAll('#seg-switcher .seg-btn').forEach(btn => {
    btn.classList.toggle('active', btn.getAttribute('data-cluster') === clusterCode);
  });

  const params = new URLSearchParams({ cluster: clusterCode, q: STATE.segment.q });
  const data = await apiGet(`/api/segments?${params.toString()}`);
  STATE.data.segment = data;
  STATE.loaded.segmentasi = true;

  document.getElementById('seg-subtitle').textContent = `${data.selected} — ${data.selected_label}`;
  document.getElementById('seg-kpi-n').textContent = fmtInt(data.kpi.n);
  document.getElementById('seg-kpi-n-sub').textContent = data.kpi.n_sub;
  document.getElementById('seg-kpi-f').textContent = data.kpi.med_f;
  document.getElementById('seg-kpi-f-sub').textContent = data.kpi.f_sub;
  document.getElementById('seg-kpi-m').textContent = data.kpi.med_m;
  document.getElementById('seg-kpi-m-sub').textContent = data.kpi.m_sub;
  document.getElementById('seg-kpi-r').textContent = data.kpi.med_r;
  document.getElementById('seg-kpi-r-sub').textContent = data.kpi.r_sub;

  document.getElementById('seg-pkg-meta').textContent = `Dari ${fmtInt(data.pkg_denom)} pelanggan berpakej tercatat`;
  const pkgColor = clusterCode === 'C03' ? '#C8102E' : (clusterCode === 'C02' ? 'var(--zahir-blue)' : 'var(--zahir-c01)');
  document.getElementById('seg-pkg-bars').innerHTML = data.pkg_mix.length
    ? data.pkg_mix.map(p => `
      <div>
        <div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:4px">
          <span class="font-medium">${esc(p.name)}</span>
          <span class="tabular-nums text-muted">${fmtInt(p.n)} (${fmtDec(p.pct, 1)}%)</span>
        </div>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, p.pct)}%;background:${pkgColor}"></div></div>
      </div>
    `).join('')
    : '<div class="text-muted">Belum ada paket spesifik yang tercatat pada kelompok ini.</div>';

  document.getElementById('seg-actions').innerHTML = data.actions.map(a => `<li>${esc(a)}</li>`).join('');
  document.getElementById('seg-members-meta').textContent =
    `Menampilkan ${fmtInt(data.members.length)} dari ${fmtInt(data.members_total)} anggota · Klik baris untuk membuka detail`;

  document.getElementById('seg-members-tbody').innerHTML = data.members.length
    ? data.members.map(m => `
      <tr class="clickable" onclick="openCustomerDrawer('${esc(m.id)}')">
        <td>
          <div class="font-medium">${esc(m.name)}</div>
          <div class="text-muted" style="font-size:11px">${esc(m.id)}</div>
        </td>
        <td class="font-semibold">${esc(m.f_display)}</td>
        <td class="text-muted">${esc(m.last_date)}</td>
        <td class="font-medium">${esc(m.m_display)}</td>
        <td class="text-secondary">${esc(pkgSummaryText(m))}</td>
        <td>${priorityBadge(m.priority_code)}</td>
      </tr>
    `).join('')
    : '<tr><td colspan="6" class="text-muted" style="text-align:center;padding:20px">Tidak ada anggota yang cocok.</td></tr>';

  renderSegmentCharts(data);
}

function renderSegmentCharts(data) {
  const pal = chartPalette();
  const cc = data.cross_clusters;

  mountChart('chart-seg-donut', {
    type: 'doughnut',
    data: {
      labels: cc.map(x => `${x.code} (${fmtDec(x.pct, 1)}%)`),
      datasets: [{
        data: cc.map(x => x.n),
        backgroundColor: [pal.c01, pal.c02, pal.c03],
        borderWidth: 0,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '64%',
      plugins: {
        legend: { position: 'right', labels: { color: pal.text, boxWidth: 12, font: { size: 12 } } },
        tooltip: { callbacks: { label: ctx => `${ctx.label}: ${fmtInt(ctx.raw)} pelanggan` } },
      },
    },
  });

  mountChart('chart-seg-cross', {
    type: 'bar',
    data: {
      labels: cc.map(x => x.code),
      datasets: [
        { label: '1x', data: cc.map(x => x.f1), backgroundColor: pal.soft, borderRadius: 3 },
        { label: '2x', data: cc.map(x => x.f2), backgroundColor: pal.c02, borderRadius: 3 },
        { label: '≥3x', data: cc.map(x => x.f3plus), backgroundColor: pal.c03, borderRadius: 3 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: 'top', labels: { color: pal.text, boxWidth: 10, font: { size: 11 } } } },
      scales: {
        x: { grid: { display: false }, ticks: { color: pal.text, font: { size: 12, weight: '600' } } },
        y: { beginAtZero: true, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
      },
    },
  });

  const barCol = data.selected === 'C03' ? pal.c03 : (data.selected === 'C02' ? pal.c02 : pal.c01);
  mountChart('chart-seg-freq', {
    type: 'bar',
    data: {
      labels: data.freq_bins.map(b => b.label),
      datasets: [{ label: 'Pelanggan', data: data.freq_bins.map(b => b.n), backgroundColor: barCol, borderRadius: 4 }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false }, ticks: { color: pal.text, font: { size: 11.5 } } },
        y: { beginAtZero: true, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
      },
    },
  });

  mountChart('chart-seg-rec', {
    type: 'bar',
    data: {
      labels: data.recency_bins.map(b => b.label),
      datasets: [{
        label: 'Pelanggan',
        data: data.recency_bins.map(b => b.n),
        backgroundColor: [pal.green, pal.c02, pal.soft, pal.amber],
        borderRadius: 4,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: ctx => `${fmtInt(ctx.raw)} pelanggan (${fmtDec(data.recency_bins[ctx.dataIndex].pct, 1)}%)`,
          },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: pal.text, font: { size: 11.5 } } },
        y: { beginAtZero: true, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
      },
    },
  });
}

const PRIORITY_SHORT_ACTION = {
  P1: 'Tindak lanjut awal',
  P2: 'Cek pemakaian aktif',
  P3: 'Tinjau kebutuhan lanjutan',
  P4: 'Tinjauan standar',
  P5: 'Konfirmasi data transaksi',
  P6: 'Verifikasi data dasar',
};

const QUALITY_FRIENDLY = {
  K1: 'Data lengkap (K1)',
  K2: 'Nilai belum lengkap (K2)',
  K3: 'Riwayat belum lengkap (K3)',
  K4: 'Data belum lengkap (K4)',
  K5A: 'Dokumen tertunda (K5A)',
  K5B: 'Uji coba / gratis (K5B)',
};

const barValueLabelsPlugin = {
  id: 'barValueLabels',
  afterDatasetsDraw(chart, args, pluginOptions) {
    if (!pluginOptions || !pluginOptions.enabled) return;
    const { ctx } = chart;
    const pal = chartPalette();
    ctx.save();
    ctx.font = '600 11px Inter, system-ui, sans-serif';
    ctx.fillStyle = pal.title;
    ctx.textBaseline = 'middle';

    const isHorizontal = chart.options.indexAxis === 'y';
    const isStacked = Boolean(chart.options.scales?.x?.stacked);

    if (isHorizontal && isStacked) {
      const meta0 = chart.getDatasetMeta(0);
      const meta1 = chart.getDatasetMeta(1);
      const totals = pluginOptions.totals || [];
      meta0.data.forEach((bar0, i) => {
        const bar1 = meta1?.data?.[i];
        const rightX = Math.max(bar0.x, bar1 ? bar1.x : bar0.x);
        const val = totals[i] ?? ((chart.data.datasets[0].data[i] || 0) + (chart.data.datasets[1]?.data?.[i] || 0));
        ctx.textAlign = 'left';
        ctx.fillText(fmtInt(val), rightX + 6, bar0.y);
      });
    } else if (isHorizontal) {
      const meta = chart.getDatasetMeta(0);
      const suffixes = pluginOptions.suffixes || [];
      meta.data.forEach((bar, i) => {
        const raw = chart.data.datasets[0].data[i];
        const extra = suffixes[i] ? ` (${suffixes[i]})` : '';
        ctx.textAlign = 'left';
        ctx.fillText(`${fmtInt(raw)}${extra}`, bar.x + 6, bar.y);
      });
    } else {
      const meta = chart.getDatasetMeta(0);
      meta.data.forEach((bar, i) => {
        const raw = chart.data.datasets[0].data[i];
        ctx.textAlign = 'center';
        ctx.fillText(fmtInt(raw), bar.x, bar.y - 8);
      });
    }
    ctx.restore();
  },
};

/* ---------- 4. RINGKASAN BI (KECERDASAN BISNIS) ---------- */
async function loadBiSummary() {
  const data = await apiGet('/api/bi/summary');
  STATE.data.biSummary = data;
  STATE.loaded['bi-ringkasan'] = true;

  const k = data.kpis;
  document.getElementById('bi-kpi-single').textContent = fmtInt(k.single_buyers_n);
  document.getElementById('bi-kpi-single-sub').textContent = `${fmtDec(k.single_buyers_pct, 1)}% dari ${fmtInt(k.f_complete_positive)} pelanggan`;
  document.getElementById('bi-kpi-repeat').textContent = fmtInt(k.repeat_buyers_n);
  document.getElementById('bi-kpi-repeat-sub').textContent = `${fmtDec(k.repeat_buyers_pct, 1)}% dari ${fmtInt(k.f_complete_positive)} pelanggan`;
  document.getElementById('bi-kpi-p1').textContent = fmtInt(k.p1_initial_priority_n ?? 48);
  document.getElementById('bi-kpi-p1-sub').textContent = 'Pembelian ≥3 kali, terakhir ≤730 hari (P1)';

  const shortFindings = data.short_findings || [];
  document.getElementById('bi-short-findings').innerHTML = shortFindings.map(f => `
    <div class="finding-item">
      <div class="font-semibold" style="font-size:13px;color:var(--text-primary)">${esc(f.title)}</div>
      <div class="text-secondary" style="font-size:12.5px;line-height:1.45">${esc(f.text)}</div>
      <div>
        <button type="button" class="btn-link" onclick="switchView('${esc(f.link_view)}')">${esc(f.link_label)}</button>
      </div>
    </div>
  `).join('');

  const subFriendly = {
    K1_Lengkap_Siap_Model: 'Data pembelian lengkap (K1)',
    K2_F_R_Lengkap_M_Parsial: 'Data belum lengkap — nilai faktur parsial (K2)',
    K3_R_Lengkap_F_M_Parsial: 'Data belum lengkap — jumlah & nilai parsial (K3)',
    K4_F_R_M_Parsial_Ada_Order_Positif: 'Data belum lengkap — riwayat parsial (K4)',
    K5A_Tertunda_Belum_Ada_Order_Positif_Terputus: 'Dokumen order positif masih tertunda (K5A)',
    K5B_Lengkap_Khusus_Nonberbayar_F0: 'Khusus transaksi uji coba / gratis (K5B)',
  };

  document.getElementById('bi-substatus-tbody').innerHTML = data.substatus_rows.map(s => `
    <tr>
      <td class="font-medium">${esc(subFriendly[s.substatus] || s.substatus)}</td>
      <td class="text-right font-semibold">${fmtInt(s.n)}</td>
      <td class="text-right">${fmtDec(s.pct, 1)}%</td>
      <td class="text-secondary" style="font-size:12px">${esc(s.explanation)}</td>
    </tr>
  `).join('');

  const cleanGroupLabel = g => String(g)
    .replace(/^\s*\d+[a-e]?\.\s*/, '')
    .replace('F lengkap = 1 order unik', '1 kali')
    .replace('F lengkap >= 2 order unik', '2 kali atau lebih')
    .replace('F lengkap = 2', '2 kali')
    .replace('F lengkap = 3', '3 kali')
    .replace('F lengkap = 4..5', '4–5 kali')
    .replace('F lengkap = 6..9', '6–9 kali')
    .replace('F lengkap >= 10', '10 kali atau lebih');

  document.getElementById('bi-behavior-tbody').innerHTML = data.behavior_rows.map(b => `
    <tr>
      <td class="font-medium">${esc(cleanGroupLabel(b.group))}</td>
      <td class="text-right font-semibold">${fmtInt(b.n)}</td>
      <td class="text-right">${fmtDec(b.pct, 1)}%</td>
      <td class="text-right">${b.f_med !== null ? `${fmtDec(b.f_med, 1)} kali` : '—'}</td>
      <td class="text-right">${b.r_med !== null ? `${fmtInt(b.r_med)} hari` : '—'}</td>
      <td class="text-right font-medium">${esc(b.m_med.replace(' (M parsial)', ''))}</td>
      <td class="text-secondary" style="font-size:12px">${esc(b.note)}</td>
    </tr>
  `).join('');

  renderCustomerReport();
  renderBiSummaryCharts(data);
}

function renderCustomerReport() {
  const dimension = document.getElementById('bi-report-dimension');
  const metric = document.getElementById('bi-report-metric').value;
  const rows = STATE.data.biSummary.report_groups[dimension.value];
  document.getElementById('bi-report-heading').textContent = dimension.selectedOptions[0].text;
  document.getElementById('bi-report-rows').innerHTML = rows.map(row =>
    `<tr><td>${esc(row.label === 'TANPA_CLUSTER' ? 'Tanpa cluster' : row.label)}</td><td class="text-right">${fmtInt(row[metric])}</td></tr>`
  ).join('');
  document.getElementById('bi-report-total').textContent = fmtInt(rows.reduce((sum, row) => sum + row[metric], 0));
}

function renderBiSummaryCharts(data) {
  const pal = chartPalette();
  const pChart = data.purchase_chart || [
    { label: '1 kali', n: 1312, pct: 60.9 },
    { label: '2 kali', n: 410, pct: 19.0 },
    { label: '3 kali', n: 179, pct: 8.3 },
    { label: '4–5 kali', n: 139, pct: 6.5 },
    { label: '6–9 kali', n: 87, pct: 4.0 },
    { label: '10 kali atau lebih', n: 26, pct: 1.2 },
  ];

  mountChart('chart-bi-behavior', {
    type: 'bar',
    plugins: [barValueLabelsPlugin],
    data: {
      labels: pChart.map(x => x.label),
      datasets: [{
        label: 'Pelanggan',
        data: pChart.map(x => x.n),
        backgroundColor: [pal.c01, pal.c02, pal.c02, pal.c03, pal.c03, pal.c03],
        borderRadius: 4,
        barThickness: 20,
      }],
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      layout: { padding: { right: 86 } },
      plugins: {
        legend: { display: false },
        barValueLabels: {
          enabled: true,
          suffixes: pChart.map(x => `${fmtDec(x.pct, 1)}%`),
        },
        tooltip: { callbacks: { label: ctx => `${fmtInt(ctx.raw)} pelanggan (${fmtDec(pChart[ctx.dataIndex].pct, 1)}%)` } },
      },
      scales: {
        x: { beginAtZero: true, max: 1520, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
        y: { grid: { display: false }, ticks: { color: pal.text, font: { size: 12, weight: '500' } } },
      },
    },
  });

  const sub = data.substatus_rows || [];
  const subShortLabels = {
    K1_Lengkap_Siap_Model: 'Data lengkap (K1)',
    K2_F_R_Lengkap_M_Parsial: 'Nilai belum lengkap (K2)',
    K3_R_Lengkap_F_M_Parsial: 'Jumlah & nilai parsial (K3)',
    K4_F_R_M_Parsial_Ada_Order_Positif: 'Riwayat belum lengkap (K4)',
    K5A_Tertunda_Belum_Ada_Order_Positif_Terputus: 'Dokumen tertunda (K5A)',
    K5B_Lengkap_Khusus_Nonberbayar_F0: 'Uji coba / gratis (K5B)',
  };
  mountChart('chart-bi-substatus', {
    type: 'bar',
    plugins: [barValueLabelsPlugin],
    data: {
      labels: sub.map(s => subShortLabels[s.substatus] || s.code),
      datasets: [{
        label: 'Pelanggan',
        data: sub.map(s => s.n),
        backgroundColor: [pal.green, pal.c02, pal.amber, pal.amber, pal.muted, pal.c03],
        borderRadius: 4,
        barThickness: 18,
      }],
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      layout: { padding: { right: 75 } },
      plugins: {
        legend: { display: false },
        barValueLabels: {
          enabled: true,
          suffixes: sub.map(s => `${fmtDec(s.pct, 1)}%`),
        },
        tooltip: { callbacks: { label: ctx => `${fmtInt(ctx.raw)} pelanggan (${fmtDec(sub[ctx.dataIndex].pct, 1)}%)` } },
      },
      scales: {
        x: { beginAtZero: true, max: 2450, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
        y: { grid: { display: false }, ticks: { color: pal.text, font: { size: 11.5 } } },
      },
    },
  });
}

/* ---------- 5. PRODUK YANG DIBELI ---------- */
async function loadProducts() {
  const data = await apiGet('/api/bi/products');
  STATE.data.products = data;
  STATE.loaded.produk = true;

  document.getElementById('prod-pkg-tbody').innerHTML = data.packages.map(p => `
    <tr>
      <td class="font-medium">${esc(p.name)}</td>
      <td class="text-right font-semibold">${fmtInt(p.customers_total)}</td>
      <td class="text-right">${fmtInt(p.customers_direct)}</td>
      <td class="text-right text-muted">${fmtInt(p.customers_ref_only)}</td>
      <td class="text-right">${fmtInt(p.repeat_overall_n)} <span class="text-muted">(${fmtDec(p.repeat_overall_pct, 1)}%)</span></td>
      <td class="text-right font-medium">${fmtInt(p.repeat_same_pkg_n)} <span class="text-muted">(${fmtDec(p.repeat_same_pkg_pct, 1)}%)</span></td>
    </tr>
  `).join('');

  // Tabel ringkas 3 kolom untuk layanan, modul, dan perangkat pendukung (berbayar)
  const serviceRoles = data.roles.filter(r => r.customers_paid > 0 && r.code !== 'paket_utama_eksplisit');
  document.getElementById('prod-role-short-tbody').innerHTML = serviceRoles.map(r => `
    <tr>
      <td class="font-medium">${esc(r.label)}</td>
      <td class="text-right font-semibold">${fmtInt(r.customers_paid)}</td>
      <td class="text-right">${fmtInt(r.repeat_role_n)} <span class="text-muted">(${fmtDec(r.repeat_role_pct, 1)}%)</span></td>
    </tr>
  `).join('');

  document.getElementById('prod-role-tbody').innerHTML = data.roles.map(r => `
    <tr>
      <td class="font-medium">${esc(r.label)}</td>
      <td class="text-right">${fmtInt(r.rows_total)}</td>
      <td class="text-right">${fmtInt(r.orders_paid)}</td>
      <td class="text-right font-semibold">${fmtInt(r.customers_paid)}</td>
      <td class="text-right">${fmtDec(r.repeat_overall_pct, 1)}%</td>
      <td class="text-right font-medium">${fmtInt(r.repeat_role_n)} <span class="text-muted">(${fmtDec(r.repeat_role_pct, 1)}%)</span></td>
    </tr>
  `).join('');

  const b = data.bonuses;
  document.getElementById('prod-bonus-summary').innerHTML =
    `Order uji coba / nonberbayar: <strong>${fmtInt(b.nonpaid_orders)}</strong> · ` +
    `Pelanggan khusus uji coba / gratis: <strong>${fmtInt(b.nonpaid_only_customers)}</strong> · ` +
    `Baris penanda gratis tertulis: <strong>${fmtInt(b.trial_written_rows)}</strong> · ` +
    `Bonus uji coba terkonfirmasi: <strong>${fmtInt(b.trial_confirmed_rows)}</strong> · ` +
    `CD demo berbayar: <strong>${fmtInt(b.cd_demo_rows)}</strong>.`;

  document.getElementById('prod-upg-tbody').innerHTML = data.upgrades.map(u => `
    <tr>
      <td>${esc(u.status)}</td>
      <td class="font-medium">${esc(u.origin)}</td>
      <td class="font-medium">${esc(u.target)}</td>
      <td class="text-right">${fmtInt(u.rows)}</td>
      <td class="text-right">${fmtInt(u.customers)}</td>
    </tr>
  `).join('');

  renderProductCharts(data);
}

function renderProductCharts(data) {
  const pal = chartPalette();
  mountChart('chart-prod-pkg', {
    type: 'bar',
    plugins: [barValueLabelsPlugin],
    data: {
      labels: data.packages.map(p => p.name),
      datasets: [
        {
          label: 'Pembelian paket',
          data: data.packages.map(p => p.customers_direct),
          backgroundColor: pal.c02,
          borderRadius: 3,
        },
        {
          label: 'Nama paket pada upgrade/layanan',
          data: data.packages.map(p => p.customers_ref_only),
          backgroundColor: pal.c03,
          borderRadius: 3,
        },
      ],
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      layout: { padding: { right: 44 } },
      plugins: {
        legend: { display: false },
        barValueLabels: {
          enabled: true,
          totals: data.packages.map(p => p.customers_total),
        },
      },
      scales: {
        x: { stacked: true, beginAtZero: true, max: 940, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
        y: { stacked: true, grid: { display: false }, ticks: { color: pal.text, font: { size: 11.5 } } },
      },
    },
  });

  mountChart('chart-prod-avail', {
    type: 'doughnut',
    data: {
      labels: data.availability_donut.map(a => `${a.label} (${fmtDec(a.pct, 1)}%)`),
      datasets: [{
        data: data.availability_donut.map(a => a.n),
        backgroundColor: [pal.c02, pal.c01, pal.muted, pal.c03],
        borderWidth: 0,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '58%',
      plugins: {
        legend: { position: 'bottom', labels: { color: pal.text, boxWidth: 11, font: { size: 11 } } },
        tooltip: { callbacks: { label: ctx => `${ctx.label}: ${fmtInt(ctx.raw)} pelanggan` } },
      },
    },
  });
}

/* ---------- 6. PRIORITAS TINDAK LANJUT ---------- */
async function loadOffers() {
  const data = await apiGet('/api/bi/priorities');
  STATE.data.offers = data;
  STATE.loaded.penawaran = true;

  const cardsEl = document.getElementById('off-tier-cards');
  if (cardsEl) {
    cardsEl.innerHTML = data.tiers.map(t => `
      <button type="button" class="prio-tile ${t.code === STATE.offer.tier ? 'active' : ''}" data-tier="${esc(t.code)}" onclick="selectOfferTier('${esc(t.code)}')">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;width:100%">
          ${priorityBadge(t.code)}
          <span class="text-muted" style="font-size:11px">${fmtDec(t.pct, 1)}%</span>
        </div>
        <div class="font-semibold" style="font-size:17px;color:var(--text-primary);margin-top:2px">${fmtInt(t.n)}</div>
        <div class="text-secondary" style="font-size:11.5px;font-weight:500;line-height:1.25">${esc(PRIORITY_SHORT_ACTION[t.code] || t.label)}</div>
      </button>
    `).join('');
  }

  document.getElementById('off-tier-tbody').innerHTML = data.tiers.map(t => `
    <tr class="clickable ${t.code === STATE.offer.tier ? 'row-selected' : ''}" data-tier="${esc(t.code)}" onclick="selectOfferTier('${esc(t.code)}')">
      <td>${priorityBadge(t.code)}</td>
      <td>
        <div class="font-medium" style="font-size:12.5px">${esc(PRIORITY_SHORT_ACTION[t.code] || t.label)}</div>
        <div class="text-muted" style="font-size:11.5px;line-height:1.35">${esc(t.action)}</div>
      </td>
      <td class="text-right font-semibold" style="white-space:nowrap">${fmtInt(t.n)} <span class="text-muted">(${fmtDec(t.pct, 1)}%)</span></td>
      <td class="text-right" style="white-space:nowrap">${fmtInt(t.med_f_obs)} kali</td>
      <td class="text-right font-medium" style="white-space:nowrap">${esc(t.med_m_obs)}</td>
    </tr>
  `).join('');

  if (data.sensitivity && document.getElementById('off-sens-tbody')) {
    document.getElementById('off-sens-tbody').innerHTML = data.sensitivity.map(s => `
      <tr>
        <td class="font-semibold">${esc(s.code)}</td>
        <td><span class="badge ${s.type.includes('Gabungan') ? 'badge-red-soft' : (s.type === 'Baseline' ? 'badge-ok' : 'badge-blue-soft')}">${esc(s.type)}</span></td>
        <td>${esc(s.f_rule)}</td>
        <td>${esc(s.r_rule)}</td>
        <td>${esc(s.m_rule)}</td>
        <td class="text-right font-semibold">${fmtInt(s.p1)}</td>
        <td class="text-right">${fmtInt(s.p2)}</td>
        <td class="text-right">${fmtInt(s.p3)}</td>
        <td class="text-right">${fmtInt(s.p4)}</td>
        <td class="text-right">${fmtInt(s.p5)}</td>
        <td class="text-right">${fmtInt(s.p6)}</td>
        <td class="text-right font-semibold">${fmtInt(s.moved_n)} <span class="text-muted">(${fmtDec(s.moved_pct, 2)}%)</span></td>
        <td class="text-secondary" style="font-size:11.5px">${esc(s.directions)}</td>
      </tr>
    `).join('');
  }

  document.getElementById('off-thresh-tbody').innerHTML = data.thresholds.map(th => `
    <tr>
      <td class="font-semibold">${esc(th.threshold)}</td>
      <td>${esc(th.tier)}</td>
      <td class="tabular-nums">${esc(th.actual)}</td>
      <td>${esc(th.basis)}</td>
      <td><span class="badge badge-soft">${esc(th.status)}</span></td>
    </tr>
  `).join('');

  // Populate simulator dropdowns (initial discount STRICTLY 'Belum dipilih')
  fillSelect('sim-acc6-product', data.acc6_products);
  fillSelect('sim-acc6-choice', data.acc6_discounts);
  fillSelect('sim-on-product', data.online_products);
  fillSelect('sim-on-choice', data.online_bonuses);

  renderOfferChart(data);
  await loadOfferCandidates(true);
  await runSimulation();
}

function fillSelect(id, options) {
  const el = document.getElementById(id);
  el.innerHTML = options.map(opt => `<option value="${esc(opt)}">${esc(opt)}</option>`).join('');
}

function renderOfferChart(data) {
  const pal = chartPalette();
  mountChart('chart-off-tiers', {
    type: 'bar',
    plugins: [barValueLabelsPlugin],
    data: {
      labels: data.tiers.map(t => t.code),
      datasets: [{
        label: 'Pelanggan',
        data: data.tiers.map(t => t.n),
        backgroundColor: [pal.c03, pal.c02, pal.green, pal.c01, pal.amber, pal.muted],
        borderRadius: 4,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      layout: { padding: { top: 18 } },
      plugins: {
        legend: { display: false },
        barValueLabels: { enabled: true },
        tooltip: {
          callbacks: {
            label: ctx => `${fmtInt(ctx.raw)} pelanggan (${fmtDec(data.tiers[ctx.dataIndex].pct, 1)}%)`,
          },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: pal.text, font: { size: 12, weight: '600' } } },
        y: { beginAtZero: true, max: 1050, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
      },
    },
  });
}

function selectOfferTier(tierCode) {
  STATE.offer.tier = tierCode;
  document.getElementById('off-tier-select').value = tierCode;
  document.querySelectorAll('#off-tier-tbody tr[data-tier]').forEach(tr => {
    tr.classList.toggle('row-selected', tr.getAttribute('data-tier') === tierCode);
  });
  document.querySelectorAll('#off-tier-cards .prio-tile[data-tier]').forEach(btn => {
    btn.classList.toggle('active', btn.getAttribute('data-tier') === tierCode);
  });
  loadOfferCandidates(true);
}

async function loadOfferCandidates(resetPage = false) {
  if (resetPage) STATE.offer.page = 1;
  const o = STATE.offer;
  const params = new URLSearchParams({
    priority: o.tier,
    cluster: o.cluster || 'ALL',
    quality: o.quality || 'ALL',
    q: o.q,
    page: String(o.page),
    page_size: '15',
  });
  const data = await apiGet(`/api/bi/followup?${params.toString()}`);
  o.totalPages = data.total_pages;

  const shortTier = o.tier === 'ALL' ? 'Semua Prioritas' : `${o.tier} — ${PRIORITY_SHORT_ACTION[o.tier] || ''}`;
  document.getElementById('off-list-title').textContent = `Daftar Pelanggan — ${shortTier}`;
  document.getElementById('off-list-meta').textContent = `${fmtInt(data.total_matched)} pelanggan · Pilih baris untuk melihat alasan dan tindakan di panel kanan`;
  document.getElementById('off-page-info').textContent = `Halaman ${data.page} dari ${data.total_pages}`;
  document.getElementById('off-prev').disabled = data.page <= 1;
  document.getElementById('off-next').disabled = data.page >= data.total_pages;

  if (!data.items.length) {
    document.getElementById('off-cand-tbody').innerHTML =
      '<tr><td colspan="5" class="text-muted" style="text-align:center;padding:20px">Tidak ada pelanggan yang cocok dengan saringan ini.</td></tr>';
    return;
  }

  if (!o.selectedCustomer || !data.items.some(x => x.id === o.selectedCustomer.id)) {
    selectOfferCustomer(data.items[0]);
  }

  document.getElementById('off-cand-tbody').innerHTML = data.items.map(item => {
    const subTag = item.substatus.startsWith('K5A') ? 'K5A' : (item.substatus.startsWith('K5B') ? 'K5B' : item.quality_code);
    const fClean = String(item.f_display).replace('x (lengkap)', ' kali').replace('x (teramati; F belum lengkap)', ' kali (teramati)');
    const mClean = String(item.m_display).replace(' (lengkap)', '');
    const partialWarn = subTag === 'K2'
      ? '<span class="badge badge-warn" style="margin-top:3px">Nilai belum lengkap</span>'
      : (subTag === 'K3' || subTag === 'K4'
        ? '<span class="badge badge-warn" style="margin-top:3px">Data belum lengkap</span>'
        : (subTag === 'K5A' ? '<span class="badge badge-warn" style="margin-top:3px">Dokumen tertunda</span>' : ''));
    const prodMain = item.packages_direct_str && item.packages_direct_str !== 'Belum ada pembelian langsung paket'
      ? item.packages_direct_str
      : (item.packages_ref_str && item.packages_ref_str !== 'Tidak ada rujukan paket'
        ? `Pada upgrade/layanan: ${item.packages_ref_str}`
        : 'Modul / layanan');
    const actionShort = PRIORITY_SHORT_ACTION[item.priority_code] || item.priority_code;

    return `
      <tr class="clickable ${o.selectedCustomer && item.id === o.selectedCustomer.id ? 'row-selected' : ''}" data-ocid="${esc(item.id)}">
        <td>
          <div class="font-medium">${esc(item.name)}</div>
          <div class="text-muted" style="font-size:11px">${esc(item.id)}</div>
        </td>
        <td>
          <div class="font-semibold">${esc(fClean)}</div>
          <div class="text-muted" style="font-size:11.5px">${esc(mClean)}</div>
          ${partialWarn}
        </td>
        <td class="text-muted" style="white-space:nowrap">${esc(item.last_date)}</td>
        <td class="text-secondary" style="font-size:12px;max-width:170px">${esc(prodMain)}</td>
        <td>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            ${priorityBadge(item.priority_code)}
            <span class="text-secondary" style="font-size:11.5px;font-weight:500">${esc(actionShort)}</span>
          </div>
        </td>
      </tr>
    `;
  }).join('');

  data.items.forEach(item => {
    const tr = document.querySelector(`#off-cand-tbody tr[data-ocid="${CSS.escape(item.id)}"]`);
    if (tr) tr.addEventListener('click', () => selectOfferCustomer(item));
  });
}

function selectOfferCustomer(item) {
  STATE.offer.selectedCustomer = item;
  document.querySelectorAll('#off-cand-tbody tr[data-ocid]').forEach(tr => {
    tr.classList.toggle('row-selected', tr.getAttribute('data-ocid') === item.id);
  });
  const subTag = item.substatus.startsWith('K5A') ? 'K5A' : (item.substatus.startsWith('K5B') ? 'K5B' : item.quality_code);
  const clText = item.cluster === 'TANPA_CLUSTER' ? 'Belum dikelompokkan' : `Kelompok ${item.cluster}`;
  const qualText = QUALITY_FRIENDLY[subTag] || subTag;

  // Nama pelanggan hanya ditampilkan satu kali pada judul panel
  document.getElementById('sim-cust-caption').textContent = item.name;
  const subMetaEl = document.getElementById('sim-cust-submeta');
  if (subMetaEl) {
    subMetaEl.textContent = `${item.id} · ${clText} · ${qualText}`;
  }
  document.getElementById('sim-open-detail-btn').classList.remove('hidden');

  const partialAlert = subTag !== 'K1'
    ? `<div class="info-note warn" style="margin-bottom:8px;padding:7px 10px;font-size:11.5px">
         <strong>Perhatian Data Belum Lengkap (${esc(qualText)}):</strong> Nilai atau riwayat transaksi pada arsip masih parsial/tertunda dan perlu dikonfirmasi sebelum mengajukan harga.
       </div>`
    : '';
  const confirmListHtml = (item.confirm_items || []).map(c => `<li>${esc(c)}</li>`).join('');
  document.getElementById('sim-cust-summary').innerHTML =
    `${partialAlert}` +
    `<div style="margin-bottom:6px"><strong>Prioritas ${esc(item.priority_code)} (${esc(PRIORITY_SHORT_ACTION[item.priority_code] || '')}):</strong> ${esc(item.priority_reason)}</div>` +
    `<div style="margin-bottom:6px"><strong>Usulan tindakan sales:</strong> ${esc(item.sales_action)}</div>` +
    `<div style="margin-bottom:6px"><strong>Produk tercatat:</strong> Pembelian paket: <em>${esc(item.packages_direct_str)}</em> · Pada upgrade/layanan: <em>${esc(item.packages_ref_str)}</em></div>` +
    `<div><strong>Perlu dikonfirmasi sebelum penawaran:</strong><ul class="bullet-list" style="margin-top:3px">${confirmListHtml}</ul></div>`;
}

function openDrawerForSelectedOffer() {
  if (STATE.offer.selectedCustomer) openCustomerDrawer(STATE.offer.selectedCustomer.id);
}

function switchSimLine(line) {
  STATE.offer.simLine = line;
  document.getElementById('sim-tab-acc6').classList.toggle('active', line === 'acc6');
  document.getElementById('sim-tab-online').classList.toggle('active', line === 'online');
  document.getElementById('sim-form-acc6').classList.toggle('hidden', line !== 'acc6');
  document.getElementById('sim-form-online').classList.toggle('hidden', line !== 'online');
  runSimulation();
}

async function runSimulation() {
  if (STATE.offer.simLine === 'acc6') {
    const price = Number(document.getElementById('sim-acc6-price').value || 0);
    const choice = document.getElementById('sim-acc6-choice').value || 'Belum dipilih';
    const res = await apiPost('/api/simulate', { line: 'acc6', price, choice });
    document.getElementById('sim-res-before').textContent = res.harga_sebelum_rp;
    document.getElementById('sim-res-disc').textContent = res.potongan_rp;
    document.getElementById('sim-res-after').textContent = res.harga_setelah_rp;
    document.getElementById('sim-note').textContent = res.catatan;
  } else {
    const base_months = Number(document.getElementById('sim-on-months').value || 12);
    const price = Number(document.getElementById('sim-on-price').value || 0);
    const choice = document.getElementById('sim-on-choice').value || 'Belum dipilih';
    const res = await apiPost('/api/simulate', { line: 'online', base_months, price, choice });
    document.getElementById('sim-on-res-price').textContent = res.harga_langganan_rp;
    document.getElementById('sim-on-res-bonus').textContent = res.tambahan_bulan ? `+${res.tambahan_bulan} bulan` : 'Belum dipilih';
    document.getElementById('sim-on-res-total').textContent = res.total_masa_aktif_bulan ? `${res.total_masa_aktif_bulan} bulan` : 'Belum dipilih';
    document.getElementById('sim-note').textContent = res.catatan;
  }
}

/* ---------- 6. TENTANG ANALISIS ---------- */
async function loadAbout() {
  const data = await apiGet('/api/about');
  STATE.data.about = data;
  STATE.loaded.tentang = true;

  if (data.scope_summary) {
    const s = data.scope_summary;
    document.getElementById('ab-period-full').textContent = s.period_full;
    document.getElementById('ab-ref-date').textContent = s.reference_r;
    document.getElementById('ab-model-prod').textContent =
      `Model ${fmtInt(s.model_participants)} · Peran produk lengkap ${fmtInt(s.product_complete_10)} (irisan ${fmtInt(s.overlap_model_product)})`;
  }

  document.getElementById('ab-funnel').innerHTML = data.funnel.map(f => `
    <div class="funnel-step">
      <div>
        <div class="font-semibold">${esc(f.step)}</div>
        <div class="text-muted" style="font-size:12px">${esc(f.detail)}</div>
      </div>
      <div class="font-semibold" style="font-size:16px;color:var(--zahir-red-text)">${esc(f.value)}</div>
    </div>
  `).join('');

  document.getElementById('ab-limits').innerHTML = data.limitations.map(l => `<li>${esc(l)}</li>`).join('');

  document.getElementById('ab-policy-tbody').innerHTML = data.policy.map(p => `
    <tr>
      <td class="font-medium">${esc(p.line)}</td>
      <td>${esc(p.options)}</td>
      <td>${esc(p.authority)}</td>
      <td class="text-secondary">${esc(p.control)}</td>
    </tr>
  `).join('');

  document.getElementById('ab-linkage-tbody').innerHTML = data.linkage_exp.map(x => `
    <tr>
      <td class="font-medium">${esc(x.linkage)}</td>
      <td class="text-right">${fmtDec(x.silhouette, 4)}</td>
      <td class="text-right">${fmtDec(x.dbi, 4)}</td>
      <td class="text-right">${fmtDec(x.ch, 1)}</td>
      <td>${esc(x.sizes)}</td>
      <td class="text-secondary">${esc(x.note)}</td>
    </tr>
  `).join('');

  document.getElementById('ab-mapping-tbody').innerHTML = data.mapping_audit.map(m => `
    <tr>
      <td class="font-medium">${esc(m.metric)}</td>
      <td class="text-muted">${esc(m.old)}</td>
      <td class="font-semibold">${esc(m.new)}</td>
      <td class="text-secondary">${esc(m.note)}</td>
    </tr>
  `).join('');

  document.getElementById('ab-prov-tbody').innerHTML = data.provenance_files.map(p => `
    <tr>
      <td class="font-medium">${esc(p.path)}</td>
      <td class="text-muted">${esc(p.source)}</td>
      <td class="text-muted" style="font-family:monospace;font-size:11.5px">${esc(p.sha256)}</td>
    </tr>
  `).join('');

  renderAboutCharts(data);
}

function renderAboutCharts(data) {
  const pal = chartPalette();
  mountChart('chart-ab-eval', {
    type: 'line',
    data: {
      labels: data.eval_rows.map(r => `k=${r.k}`),
      datasets: [
        {
          label: 'Silhouette (lebih tinggi lebih baik)',
          data: data.eval_rows.map(r => r.silhouette),
          borderColor: pal.c03,
          backgroundColor: pal.c03,
          tension: 0.25,
          pointRadius: data.eval_rows.map(r => r.selected ? 6 : 3.5),
        },
        {
          label: 'Davies–Bouldin (lebih rendah lebih baik)',
          data: data.eval_rows.map(r => r.dbi),
          borderColor: pal.c02,
          backgroundColor: pal.c02,
          tension: 0.25,
          pointRadius: data.eval_rows.map(r => r.selected ? 6 : 3.5),
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: 'top', labels: { color: pal.text, boxWidth: 10, font: { size: 11 } } } },
      scales: {
        x: { grid: { display: false }, ticks: { color: pal.text, font: { size: 12, weight: '600' } } },
        y: { beginAtZero: true, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
      },
    },
  });

  mountChart('chart-ab-ari', {
    type: 'bar',
    data: {
      labels: data.ari_bars.map(a => a.label),
      datasets: [{
        label: 'ARI vs Baseline',
        data: data.ari_bars.map(a => a.ari),
        backgroundColor: [pal.c02, pal.c02, pal.c03, pal.c01],
        borderRadius: 4,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false }, ticks: { color: pal.text, font: { size: 11 } } },
        y: { beginAtZero: true, max: 1.0, grid: { color: pal.grid }, ticks: { color: pal.text, font: { size: 11 } } },
      },
    },
  });
}

/* ---------- DETAIL PELANGGAN (DRAWER & INLINE) ---------- */
function renderCustomerDetailMarkup(d, mode) {
  const rfm = d.rfm_completeness;
  const partialBanner = !rfm.semua_lengkap_model
    ? `<div class="info-note warn" style="margin-bottom:12px">
         <strong>Data belum lengkap untuk model (${esc(d.readiness)} · ${esc(d.quality_code)})</strong><br/>
         ${esc(d.incomplete_reason || d.quality_explanation)}
         ${d.f_obs > 0 && !rfm.F_lengkap ? `<br/>Teramati di arsip: ${fmtInt(d.f_obs)}x · Nilai teramati: ${esc(d.m_obs_display)}` : ''}
         ${rfm.F_lengkap && !rfm.M_lengkap ? `<br/>Pembelian lengkap (${esc(d.f_display)}), tetapi nilai faktur parsial (teramati: ${esc(d.m_obs_display)}).` : ''}
       </div>`
    : '';

  const directChips = (d.packages_direct || []).map(p => `<span class="chip chip-primary">${esc(p)}</span>`).join('');
  const refChips = (d.packages_ref || []).map(p => `<span class="chip">Rujukan: ${esc(p)}</span>`).join('');
  const roleChips = (d.roles || []).map(r => `<span class="chip">${esc(r)}</span>`).join('');

  const readinessLabel = d.readiness === 'siap_uji_dengan_asumsi_arsip'
    ? 'Data lengkap'
    : (d.readiness === 'parsial' ? 'Data parsial' : 'Data tertunda');

  const ordersRows = d.orders.length
    ? d.orders.map(o => {
      const shortOid = o.order_id.length > 18 ? `${o.order_id.slice(0, 7)}…${o.order_id.slice(-6)}` : o.order_id;
      return `
      <tr>
        <td class="font-medium">${esc(o.date)}<div class="text-muted" style="font-size:10.5px" title="${esc(o.order_id)}">${esc(shortOid)}</div></td>
        <td>${esc(o.nominal_m)}${o.nominal_m === 'Belum pasti' ? `<div class="text-muted" style="font-size:10.5px">Tercetak ${esc(o.nominal_printed)}</div>` : ''}</td>
        <td><span class="badge ${o.status === 'Valid' ? 'badge-ok' : (o.status === 'Nonberbayar' ? 'badge-soft' : 'badge-warn')}">${esc(o.status)}</span></td>
        <td class="text-secondary" style="font-size:12px">${esc(o.packages.length ? o.packages.join(', ') : (o.roles.slice(0, 2).join(', ') || '—'))}</td>
      </tr>
    `;
    }).join('')
    : `<tr><td colspan="4" class="text-muted" style="text-align:center;padding:14px">${d.history_date_error ? 'Rentang tanggal tidak valid (tanggal awal > akhir).' : 'Tidak ada order pada rentang filter ini.'}</td></tr>`;

  return `
    <div style="margin-bottom:12px">
      <div style="font-size:16px;font-weight:700;color:var(--text-primary)">${esc(d.name)}</div>
      <div class="text-muted tabular-nums" style="font-size:12px;margin-top:2px">
        ${esc(d.id)} · Periode ${esc(d.period)} ${d.rank_comp ? `· Peringkat #${d.rank_comp}` : ''}
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px">
        ${clusterBadge(d.group)}
        ${priorityBadge(d.priority_code)}
        <span class="badge badge-soft">${esc(readinessLabel)}</span>
      </div>
    </div>

    ${partialBanner}

    <div class="detail-metrics tabular-nums" style="margin-bottom:14px">
      <div class="metric-mini">
        <div class="metric-mini-label">Jumlah pembelian</div>
        <div class="metric-mini-val">${esc(d.f_display)}</div>
        <div class="metric-mini-sub">${rfm.F_lengkap ? 'Arsip lengkap' : `Teramati ${fmtInt(d.f_obs)}x`}</div>
      </div>
      <div class="metric-mini">
        <div class="metric-mini-label">Terakhir membeli</div>
        <div class="metric-mini-val">${esc(d.last_date)}</div>
        <div class="metric-mini-sub">Jeda: ${esc(d.r_display)}</div>
      </div>
      <div class="metric-mini">
        <div class="metric-mini-label">Nilai pembelian</div>
        <div class="metric-mini-val">${esc(d.m_display)}</div>
        <div class="metric-mini-sub">${rfm.M_lengkap ? `Rata-rata ${esc(d.aov_display)}` : `Teramati ${esc(d.m_obs_display)}`}</div>
      </div>
      <div class="metric-mini">
        <div class="metric-mini-label">Prioritas</div>
        <div class="metric-mini-val">${esc(d.priority_code)}</div>
        <div class="metric-mini-sub">${esc(d.priority_label)}</div>
      </div>
    </div>

    <div style="margin-bottom:12px">
      <div class="field-label">Paket yang dibeli</div>
      <div class="chip-list">
        ${directChips || refChips || '<span class="text-muted" style="font-size:12px">Belum ada nama paket spesifik pada arsip</span>'}
      </div>
      ${roleChips ? `<div class="chip-list" style="margin-top:6px">${roleChips}</div>` : ''}
    </div>

    <div style="margin-bottom:12px">
      <div class="field-label">Tindak lanjut</div>
      <div class="info-note">
        <div class="font-medium" style="margin-bottom:4px">${esc(d.sales_action)}</div>
        <ul class="bullet-list">${d.followup_points.map(pt => `<li>${esc(pt)}</li>`).join('')}</ul>
        <div class="text-muted" style="font-size:11.5px;margin-top:6px">
          Status penggunaan: ${esc(d.usage_status)} · Potensi anak perusahaan: ${esc(d.subsidiary_potential)} · Penawaran: ${esc(d.offer_amount)}
        </div>
      </div>
    </div>

    <div>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px">
        <div class="field-label" style="margin:0">Riwayat Order</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <select class="surface-input js-hist-year" style="height:28px;font-size:12px;padding:0 8px" aria-label="Filter tahun riwayat">
            <option value="ALL">Semua tahun</option>
            <option value="2026">2026</option>
            <option value="2025">2025</option>
            <option value="<=2024">≤ 2024</option>
          </select>
        </div>
      </div>
      <div class="text-muted tabular-nums" style="font-size:11.5px;margin-bottom:8px">
        Tampil: ${fmtInt(d.history_summary.rows)} order (${fmtInt(d.history_summary.purchases)} pembelian valid · Nilai tampil ${esc(d.history_summary.m_display)}). Filter riwayat tidak mengubah nilai historis atau cluster.
      </div>
      <div class="table-wrap" style="border:1px solid var(--border-color);border-radius:7px;max-height:${mode === 'inline' ? '260px' : '380px'};overflow-y:auto">
        <table class="data-table">
          <thead>
            <tr>
              <th>Tanggal</th>
              <th>Nilai</th>
              <th>Status</th>
              <th>Paket / Peran</th>
            </tr>
          </thead>
          <tbody class="tabular-nums">${ordersRows}</tbody>
        </table>
      </div>
    </div>
  `;
}

function bindDetailFilterEvents(container, cid, mode, currentYear = 'ALL') {
  const sel = container.querySelector('.js-hist-year');
  if (!sel) return;
  sel.value = currentYear;
  sel.addEventListener('change', async () => {
    const yr = sel.value;
    const d = await apiGet(`/api/customers/${encodeURIComponent(cid)}?year=${encodeURIComponent(yr)}`);
    container.innerHTML = renderCustomerDetailMarkup(d, mode);
    bindDetailFilterEvents(container, cid, mode, yr);
  });
}

async function openCustomerDrawer(cid) {
  STATE.drawer.customerId = cid;
  const drawer = document.getElementById('customer-drawer');
  const backdrop = document.getElementById('drawer-backdrop');
  const body = document.getElementById('drawer-body');
  document.getElementById('drawer-title').textContent = 'Detail Pelanggan';
  document.getElementById('drawer-sub').textContent = cid;
  body.innerHTML = '<div class="text-muted">Memuat detail pelanggan...</div>';

  backdrop.classList.remove('hidden');
  drawer.classList.add('open');

  const d = await apiGet(`/api/customers/${encodeURIComponent(cid)}`);
  document.getElementById('drawer-title').textContent = d.name;
  document.getElementById('drawer-sub').textContent = `${d.id} · ${d.group}`;
  body.innerHTML = renderCustomerDetailMarkup(d, 'drawer');
  bindDetailFilterEvents(body, cid, 'drawer');
}

function closeDrawer() {
  document.getElementById('customer-drawer').classList.remove('open');
  document.getElementById('drawer-backdrop').classList.add('hidden');
}

/* ---------- PENCARIAN HEADER ---------- */
function setupHeaderSearch() {
  const input = document.getElementById('top-search-input');
  const dropdown = document.getElementById('top-search-dropdown');
  const resultsEl = document.getElementById('top-search-results');

  const runSearch = debounce(async () => {
    const q = input.value.trim();
    if (!q) {
      dropdown.classList.add('hidden');
      return;
    }
    const data = await apiGet(`/api/search?q=${encodeURIComponent(q)}&limit=10`);
    if (!data.items.length) {
      resultsEl.innerHTML = '<div style="padding:12px;font-size:12.5px" class="text-muted">Pelanggan tidak ditemukan.</div>';
    } else {
      resultsEl.innerHTML = data.items.map(item => `
        <button type="button" class="search-item" data-scid="${esc(item.id)}">
          <div>
            <div class="font-medium" style="font-size:13px">${esc(item.name)}</div>
            <div class="text-muted tabular-nums" style="font-size:11.5px">${esc(item.id)} · ${esc(item.f_display)} · ${esc(item.m_display)}</div>
          </div>
          ${clusterBadge(item.group)}
        </button>
      `).join('');
      resultsEl.querySelectorAll('.search-item').forEach(btn => {
        btn.addEventListener('click', () => {
          dropdown.classList.add('hidden');
          openCustomerDrawer(btn.getAttribute('data-scid'));
        });
      });
    }
    dropdown.classList.remove('hidden');
  }, 180);

  input.addEventListener('input', runSearch);
  input.addEventListener('focus', () => {
    if (input.value.trim()) runSearch();
  });
  input.addEventListener('keydown', e => {
    if (e.key === 'Escape') dropdown.classList.add('hidden');
    if (e.key === 'Enter') {
      const first = resultsEl.querySelector('.search-item');
      if (first) {
        dropdown.classList.add('hidden');
        openCustomerDrawer(first.getAttribute('data-scid'));
      }
    }
  });
  document.addEventListener('click', e => {
    if (!document.getElementById('top-search-wrapper').contains(e.target)) {
      dropdown.classList.add('hidden');
    }
  });
}

/* ---------- INISIALISASI EVENT ---------- */
function bindEvents() {
  setupHeaderSearch();

  // Peringkat controls
  document.getElementById('rk-scope').addEventListener('change', e => {
    STATE.ranking.scope = e.target.value;
    loadRankings(true);
  });
  document.getElementById('rk-priority').addEventListener('change', e => {
    STATE.ranking.priority = e.target.value;
    loadRankings(true);
  });
  document.getElementById('rk-sort').addEventListener('change', e => {
    STATE.ranking.sort = e.target.value;
    loadRankings(true);
  });
  document.getElementById('rk-query').addEventListener('input', debounce(e => {
    STATE.ranking.q = e.target.value.trim();
    loadRankings(true);
  }, 220));
  document.getElementById('rk-prev').addEventListener('click', () => {
    if (STATE.ranking.page > 1) { STATE.ranking.page--; loadRankings(false); }
  });
  document.getElementById('rk-next').addEventListener('click', () => {
    if (STATE.ranking.page < STATE.ranking.totalPages) { STATE.ranking.page++; loadRankings(false); }
  });

  // Segment member search
  document.getElementById('seg-member-search').addEventListener('input', debounce(e => {
    STATE.segment.q = e.target.value.trim();
    loadSegment(STATE.segment.cluster);
  }, 220));

  // Offer controls
  document.getElementById('off-tier-select').addEventListener('change', e => {
    selectOfferTier(e.target.value);
  });
  const clSel = document.getElementById('off-cluster-select');
  if (clSel) {
    clSel.addEventListener('change', e => {
      STATE.offer.cluster = e.target.value;
      loadOfferCandidates(true);
    });
  }
  const qSel = document.getElementById('off-quality-select');
  if (qSel) {
    qSel.addEventListener('change', e => {
      STATE.offer.quality = e.target.value;
      loadOfferCandidates(true);
    });
  }
  document.getElementById('off-search').addEventListener('input', debounce(e => {
    STATE.offer.q = e.target.value.trim();
    loadOfferCandidates(true);
  }, 220));
  document.getElementById('off-prev').addEventListener('click', () => {
    if (STATE.offer.page > 1) { STATE.offer.page--; loadOfferCandidates(false); }
  });
  document.getElementById('off-next').addEventListener('click', () => {
    if (STATE.offer.page < STATE.offer.totalPages) { STATE.offer.page++; loadOfferCandidates(false); }
  });

  // Simulator controls
  ['sim-acc6-price', 'sim-acc6-choice', 'sim-on-months', 'sim-on-price', 'sim-on-choice'].forEach(id => {
    const el = document.getElementById(id);
    el.addEventListener('change', runSimulation);
    if (el.tagName === 'INPUT') el.addEventListener('input', debounce(runSimulation, 180));
  });

  // Redraw charts inside collapsible <details> when opened
  const qualDetails = document.getElementById('bi-qual-details');
  if (qualDetails) {
    qualDetails.addEventListener('toggle', () => {
      if (qualDetails.open && STATE.data.biSummary) renderBiSummaryCharts(STATE.data.biSummary);
    });
  }
  const prodDetails = document.getElementById('prod-tech-details');
  if (prodDetails) {
    prodDetails.addEventListener('toggle', () => {
      if (prodDetails.open && STATE.data.products) renderProductCharts(STATE.data.products);
    });
  }
  const sensDetails = document.getElementById('bi-sens-details');
  if (sensDetails) {
    sensDetails.addEventListener('toggle', () => {
      if (sensDetails.open && STATE.data.offers) renderOfferChart(STATE.data.offers);
    });
  }

  // Escape closes drawer/mobile sidebar
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      closeDrawer();
      closeMobileSidebar();
    }
  });
}

/* ---------- BOOT ---------- */
document.addEventListener('DOMContentLoaded', () => {
  // Mode terang default (tetap hormati pilihan pengguna jika sebelumnya mengganti tema)
  let saved = 'light';
  try { saved = localStorage.getItem('zahir_theme') || 'light'; } catch (_) {}
  applyTheme(saved);
  bindEvents();
  loadOverview();
});
