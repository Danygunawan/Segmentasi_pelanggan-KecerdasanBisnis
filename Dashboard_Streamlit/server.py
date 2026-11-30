"""Backend web ringan (Starlette + Uvicorn) untuk Dashboard Zahir ONE Surabaya.
Menyajikan antarmuka HTML/CSS/JS referensi yang terhubung penuh ke lapisan data Python tervalidasi."""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any

import pandas as pd
from starlette.applications import Starlette
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from access_control import evaluate_request_access, load_oidc_settings
from data_access import (
    BASE, ID, START, END,
    DISCOUNT_OPTIONS_ACC6, ONLINE_BONUS_OPTIONS,
    Bundle, PackageError, load_bundle, verify_release, sha256,
    integer, decimal_id, money, money_cents, date_id,
    customer_subset, search_customers, find_customer, check_rfm_completeness,
    order_history, history_summary, repeat_summary,
    simulate_accounting6_offer, simulate_zahir_online_offer,
)

FRONTEND_DIR = BASE / 'frontend'
ASSETS_DIR = BASE / 'assets'

DISPLAY_NAMES = {
    'C01': 'Dominan sekali beli — nominal lebih rendah',
    'C02': 'Dominan sekali beli — nominal lebih tinggi',
    'C03': 'Pembelian berulang — nominal kumulatif tinggi',
    'Tanpa cluster': 'Belum dikelompokkan',
}

ROLE_LABELS = {
    'paket_utama_eksplisit': 'Paket Utama',
    'addon_plugin_modul': 'Modul & Add-on',
    'layanan_dukungan_pelatihan': 'Layanan & Pelatihan',
    'perangkat_dongle_mandiri': 'Dongle Mandiri',
    'upgrade_tertulis': 'Upgrade',
    'lisensi_user_tambahan': 'Tambah User / Lisensi',
    'software_umum_tanpa_nama_paket': 'Software Umum',
    'bundel_beberapa_paket': 'Bundel Paket',
    'media_cd_demo_berbayar': 'Media CD Demo',
    'penanda_gratis_uji_coba_tertulis': 'Uji Coba / Gratis',
    'bonus_uji_coba_terkonfirmasi': 'Bonus Uji Coba',
    'ambigu_belum_terpetakan': 'Belum Terpetakan',
}

PRIORITY_LABELS = {
    'P1_Prioritas_Utama_Berulang_Pembelian_Terakhir_Maks_730_Hari': ('P1', 'Tindak lanjut awal'),
    'P2_Prioritas_Tinggi_Berulang_Pembelian_Terakhir_Lebih_730_Hari': ('P2', 'Cek pemakaian aktif'),
    'P3_Prioritas_Menengah_Berulang_Awal_atau_Tunggal_Nominal_Di_Atas_Median': ('P3', 'Tinjau kebutuhan lanjutan'),
    'P4_Tinjauan_Standar_Pembeli_Tunggal_Nominal_Lengkap_Di_Bawah_Median': ('P4', 'Tinjauan standar'),
    'P5_Prioritas_Klarifikasi_Data_Parsial_Riwayat_Teramati_Menengah_Tinggi': ('P5', 'Konfirmasi data transaksi'),
    'P6_Klarifikasi_Data_Dasar_Tertunda_atau_Hanya_Nonberbayar': ('P6', 'Verifikasi data dasar'),
}

SEGMENT_ACTIONS = {
    'C01': [
        'Verifikasi status penggunaan Zahir saat ini sebelum menawarkan produk baru.',
        'Periksa riwayat individu karena 191 anggota (20,4%) adalah pembeli berulang.',
        'Jajaki kebutuhan pembaruan versi atau modul tambahan secara selektif.',
    ],
    'C02': [
        'Tindak lanjuti kebutuhan pascapembelian bernilai besar untuk modul atau user tambahan.',
        'Tawarkan layanan dukungan atau pelatihan bila relevan dengan paket yang dibeli.',
        'Pembeli tunggal bernilai tinggi tetap layak diprioritaskan berdasarkan potensi usaha.',
    ],
    'C03': [
        'Tinjau rangkaian pembelian berulang untuk peluang upgrade, tambah user, atau perpanjangan.',
        'Konfirmasi versi aktif, hak lisensi, serta potensi kebutuhan anak perusahaan.',
        'Gunakan simulasi penawaran sesuai produk berikutnya dan prinsip negosiasi cabang.',
    ],
    'Tanpa cluster': [
        'Selesaikan klarifikasi dokumen tertunda sambil meninjau kebutuhan bisnis pelanggan.',
        '41 pelanggan K2 memiliki jumlah pembelian lengkap dan masuk peringkat frekuensi.',
        'Data parsial tidak berarti nilai pembelian rendah; tinjau nominal teramati secara utuh.',
    ],
}

_BUNDLE_CACHE: dict[str, Any] = {'hash': None, 'bundle': None}


def get_bundle() -> Bundle:
    manifest_hash = sha256(BASE / 'release_manifest.json')
    if _BUNDLE_CACHE['bundle'] is None or _BUNDLE_CACHE['hash'] != manifest_hash:
        verify_release(BASE)
        _BUNDLE_CACHE['bundle'] = load_bundle(BASE, verify=False)
        _BUNDLE_CACHE['hash'] = manifest_hash
    return _BUNDLE_CACHE['bundle']


def short_money_miliar(total_sen: int) -> str:
    return 'Rp' + decimal_id(total_sen / 100 / 1_000_000_000, 2) + ' miliar'


def followup_points(row) -> list[str]:
    codes = set(row.kode_aturan_json) if isinstance(row.kode_aturan_json, list) else set()
    points = []
    if codes.intersection({'D01', 'H03', 'H00', 'R04'}):
        points.append('Pastikan data pembelian yang belum lengkap.')
    if codes.intersection({'P01', 'P02', 'P03', 'B01'}):
        points.append('Periksa kebutuhan produk saat ini.')
    if 'H01' in codes:
        points.append('Tinjau riwayat pembelian berulang sebelum menyusun penawaran.')
    elif codes.intersection({'H02', 'H03', 'H00'}):
        points.append('Tinjau riwayat pembelian sebelum menyusun penawaran.')
    return points[:3]


def _bind_host() -> str:
    return os.environ.get('DASHBOARD_BIND_HOST', '127.0.0.1').strip()


def _guard(request: Request) -> tuple[str, dict[str, Any]]:
    client_host = request.client.host if request.client else None
    sess = request.session if 'session' in request.scope else {}
    return evaluate_request_access(BASE, _bind_host(), client_host, sess)


def _access_gate_html(decision: str) -> HTMLResponse:
    if decision == 'blocked_local':
        msg = 'Mode lokal hanya diizinkan pada alamat loopback (127.0.0.1). Jalankan melalui run_local.py.'
        action = ''
        status = 403
    elif decision == 'unconfigured':
        msg = 'Akses daring belum dikonfigurasi. Data bisnis belum dimuat. Untuk pengujian lokal, jalankan run_local.py.'
        action = ''
        status = 503
    elif decision == 'login_required':
        msg = 'Masuk dengan akun internal berwenang untuk membuka dashboard Zahir Surabaya.'
        action = '<a href="/auth/login" style="display:inline-block;margin-top:16px;padding:10px 18px;background:#C8102E;color:#fff;border-radius:6px;text-decoration:none;font-weight:600;font-size:13px">Masuk dengan akun berwenang</a>'
        status = 401
    else:
        msg = 'Akun ini belum berwenang mengakses data bisnis Zahir Surabaya.'
        action = '<a href="/auth/logout" style="display:inline-block;margin-top:16px;padding:9px 16px;background:#181B20;color:#fff;border-radius:6px;text-decoration:none;font-weight:600;font-size:13px">Keluar</a>'
        status = 403

    html = f"""<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Akses Terbatas — Zahir Surabaya</title></head>
<body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#F5F7FA;font-family:Inter,system-ui,sans-serif;color:#181B20">
  <div style="max-width:440px;width:90%;background:#fff;border:1px solid #E5E7EB;border-radius:10px;padding:28px;box-shadow:0 2px 8px rgba(17,24,39,.06)">
    <div style="font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#C8102E;margin-bottom:8px">Zahir Surabaya · Akses Internal</div>
    <h1 style="margin:0 0 10px;font-size:19px;font-weight:700">Akses Data Dibatasi</h1>
    <p style="margin:0;font-size:13.5px;line-height:1.5;color:#4B5563">{msg}</p>
    {action}
  </div>
</body></html>"""
    return HTMLResponse(html, status_code=status)


def _api_unauthorized(decision: str) -> JSONResponse:
    status_map = {'unconfigured': 503, 'login_required': 401, 'denied': 403, 'blocked_local': 403}
    return JSONResponse({'error': 'access_restricted', 'decision': decision}, status_code=status_map.get(decision, 403))


def _serialize_customer_row(r, authorized_internal: bool = True) -> dict[str, Any]:
    rfm = check_rfm_completeness(r)
    prio_code, prio_label = PRIORITY_LABELS.get(r.prioritas_tindak_lanjut, (str(r.prioritas_tindak_lanjut).split('_')[0], r.prioritas_tindak_lanjut))
    group_code = r.cluster if r.cluster else ('Parsial' if r.status_kesiapan == 'parsial' else 'Tertunda')
    return {
        'id': r.id_pelanggan_kerja,
        'name': r.nama_tampilan_internal if authorized_internal else 'Terbatas',
        'name_variants': int(r.jumlah_variasi_nama_asli) if pd.notna(r.jumlah_variasi_nama_asli) else 1,
        'group': group_code,
        'cluster': r.cluster,
        'cluster_label': DISPLAY_NAMES.get(r.cluster, DISPLAY_NAMES['Tanpa cluster']),
        'in_model': bool(r.masuk_model),
        'readiness': r.status_kesiapan,
        'quality_code': r.kode_kualitas_data_fitur,
        'in_ranking': bool(r.masuk_peringkat_F_lengkap),
        'rank_comp': int(r.peringkat_F_kompetisi) if pd.notna(r.peringkat_F_kompetisi) else None,
        'rank_dense': int(r.peringkat_F_padat) if pd.notna(r.peringkat_F_padat) else None,
        'tie_count': int(r.jumlah_pelanggan_F_sama) if pd.notna(r.jumlah_pelanggan_F_sama) else None,
        'f': int(r.F_pembelian) if rfm['F_lengkap'] else None,
        'f_obs': int(r.F_pembelian_teramati) if pd.notna(r.F_pembelian_teramati) else 0,
        'f_display': (f"{integer(r.F_pembelian)}x" if float(r.F_pembelian) > 0 else '0x (nonberbayar)') if rfm['F_lengkap'] else 'Belum lengkap',
        'r': int(r.R_hari) if rfm['R_lengkap'] else None,
        'r_obs': int(r.R_hari_teramati) if pd.notna(r.R_hari_teramati) else None,
        'r_display': f"{integer(r.R_hari)} hari" if rfm['R_lengkap'] else ('Tidak berlaku' if rfm['F_nol_nonberbayar'] else 'Belum lengkap'),
        'last_date': date_id(r.tanggal_pembelian_terakhir_teramati) if rfm['R_lengkap'] else 'Belum tersedia',
        'last_date_obs': date_id(r.tanggal_pembelian_terakhir_teramati) if pd.notna(r.tanggal_pembelian_terakhir_teramati) else 'Belum tersedia',
        'm_sen': int(r.M_rupiah_sen) if rfm['M_lengkap'] else None,
        'm_obs_sen': int(r.M_rupiah_teramati_sen) if pd.notna(r.M_rupiah_teramati_sen) else None,
        'm_display': money_cents(r.M_rupiah_sen, 0) if rfm['M_lengkap'] else 'Belum lengkap',
        'm_obs_display': money_cents(r.M_rupiah_teramati_sen, 0) if pd.notna(r.M_rupiah_teramati_sen) else 'Belum tersedia',
        'aov_display': money(r.AOV_rupiah, 0) if rfm['AOV_lengkap'] else 'Belum lengkap',
        'priority_code': prio_code,
        'priority_label': prio_label,
        'packages_direct': r.paket_pembelian_langsung_json if isinstance(r.paket_pembelian_langsung_json, list) else [],
        'packages_ref': r.paket_rujukan_pendukung_json if isinstance(r.paket_rujukan_pendukung_json, list) else [],
    }


async def home(request: Request):
    decision, _ = _guard(request)
    if decision != 'allowed':
        return _access_gate_html(decision)
    try:
        get_bundle()
    except PackageError as exc:
        return HTMLResponse(f'<h1>Paket data tidak valid</h1><p>{exc}</p>', status_code=500)
    return FileResponse(FRONTEND_DIR / 'index.html', media_type='text/html; charset=utf-8')


async def api_overview(request: Request):
    decision, ctx = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    c = b['customers']
    model = c[c.masuk_model]
    total_sen = int(model.M_rupiah_sen.sum())
    cp10 = b['cluster_profiles_10']
    rk10 = b['rankings_10']
    pc10 = b['product_completeness_10']

    clusters = []
    for _, row in cp10.iterrows():
        clusters.append({
            'code': row.cluster,
            'label': row.nama_tampilan_singkat,
            'n': int(row.n_pelanggan),
            'pct_model': round(float(row.persen_pelanggan_dari_2112), 1),
            'repeat_n': int(row.n_pembeli_berulang_F_min_2),
            'repeat_pct': round(float(row.persen_berulang_dalam_cluster), 1),
            'med_f': int(row.F_median),
            'med_m': money(row.M_rupiah_median, 0),
            'med_r': int(row.R_hari_median),
            'r_le730_n': int(row.n_R_maks_730_hari),
            'r_le730_pct': round(float(row.persen_R_maks_730_hari), 1),
            'm_total_display': short_money_miliar(int(round(float(row.M_total_kelompok_rp) * 100))),
            'm_share': round(float(row.persen_kontribusi_M_dari_peserta), 1),
        })

    top10_ids = rk10.head(10)[ID].tolist()
    c_idx = c.set_index(ID, drop=False)
    top10 = [_serialize_customer_row(c_idx.loc[cid], ctx['authorized_internal']) for cid in top10_ids]

    prod_complete = int((pc10['status_kelengkapan_peran_produk_10'] == 'lengkap_peran_produk_arsip').sum())
    overlap_model_prod = int((c.masuk_model & c.status_kelengkapan_peran_produk.eq('lengkap_peran_produk_arsip')).sum())

    return JSONResponse({
        'period': {'start': '8 Des 2006', 'end': '10 Sep 2026', 'reference_r': '11 Sep 2026'},
        'kpis': {
            'total_customers': len(c),
            'model_participants': len(model),
            'model_pct': round(100 * len(model) / len(c), 1),
            'nonmodel_customers': int((~c.masuk_model).sum()),
            'parsial': int(c.status_kesiapan.eq('parsial').sum()),
            'tertunda': int(c.status_kesiapan.eq('tertunda').sum()),
            'total_m_short': short_money_miliar(total_sen),
            'total_m_exact': money_cents(total_sen, 2),
            'ranked_f_complete': int(c.masuk_peringkat_F_lengkap.sum()),
            'product_complete_10': prod_complete,
            'overlap_model_product': overlap_model_prod,
        },
        'clusters': clusters,
        'top10': top10,
    })


async def api_rankings(request: Request):
    decision, ctx = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    c = b['customers']
    rk10 = b['rankings_10']

    scope = request.query_params.get('scope', 'Peringkat_F_Lengkap')
    priority = request.query_params.get('priority', 'ALL')
    sort_by = request.query_params.get('sort', 'f_desc')
    query = request.query_params.get('q', '').strip()
    page = max(int(request.query_params.get('page', '1') or 1), 1)
    page_size = min(max(int(request.query_params.get('page_size', '50') or 50), 10), 200)

    sub = customer_subset(c, cluster=scope, priority=priority)
    sub = search_customers(sub, query=query, allow_names=ctx['authorized_internal'])

    if sort_by == 'f_desc':
        sub = sub.assign(_f=sub['F_pembelian'].fillna(-1), _fo=sub['F_pembelian_teramati'].fillna(-1), _mo=sub['M_rupiah_teramati'].fillna(-1))
        sub = sub.sort_values(['_f', '_fo', '_mo', ID], ascending=[False, False, False, True])
    elif sort_by == 'm_desc':
        sub = sub.assign(_m=sub['M_rupiah'].fillna(-1), _mo=sub['M_rupiah_teramati'].fillna(-1))
        sub = sub.sort_values(['_m', '_mo', ID], ascending=[False, False, True])
    elif sort_by == 'r_asc':
        sub = sub.assign(_r=sub['R_hari'].fillna(999999), _ro=sub['R_hari_teramati'].fillna(999999))
        sub = sub.sort_values(['_r', '_ro', ID], ascending=[True, True, True])
    else:
        sub = sub.sort_values(ID, ascending=True)

    total_matched = len(sub)
    start_idx = (page - 1) * page_size
    slice_df = sub.iloc[start_idx:start_idx + page_size]
    items = [_serialize_customer_row(r, ctx['authorized_internal']) for _, r in slice_df.iterrows()]

    f_vals = rk10['F_pembelian']
    r3_comp = int(rk10.loc[f_vals == 3, 'peringkat_F_kompetisi'].iloc[0])
    r2_comp = int(rk10.loc[f_vals == 2, 'peringkat_F_kompetisi'].iloc[0])
    r1_comp = int(rk10.loc[f_vals == 1, 'peringkat_F_kompetisi'].iloc[0])
    dist = [
        {'label': '≥ 10x (#1–#23)', 'n': int((f_vals >= 10).sum())},
        {'label': '6–9x (#24–#111)', 'n': int(((f_vals >= 6) & (f_vals <= 9)).sum())},
        {'label': '4–5x (#112–#244)', 'n': int(((f_vals >= 4) & (f_vals <= 5)).sum())},
        {'label': f'3x (#{r3_comp} · {int((f_vals == 3).sum())} seri)', 'n': int((f_vals == 3).sum())},
        {'label': f'2x (#{r2_comp} · {int((f_vals == 2).sum())} seri)', 'n': int((f_vals == 2).sum())},
        {'label': f'1x (#{r1_comp} · {integer((f_vals == 1).sum())} seri)', 'n': int((f_vals == 1).sum())},
    ]

    return JSONResponse({
        'total_matched': total_matched,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total_matched + page_size - 1) // page_size),
        'summary': {
            'ranked_total': len(rk10),
            'repeat_total': int((rk10['F_pembelian'] >= 2).sum()),
            'repeat_3plus': int((rk10['F_pembelian'] >= 3).sum()),
            'nonmodel_ranked_k2': int(((~c.masuk_model) & c.masuk_peringkat_F_lengkap).sum()),
        },
        'distribution': dist,
        'items': items,
    })


async def api_segments(request: Request):
    decision, ctx = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    c = b['customers']
    cp10 = b['cluster_profiles_10']
    dp08 = b['detail_profiles'].set_index('cluster')

    selected = request.query_params.get('cluster', 'C03')
    if selected not in ('C01', 'C02', 'C03', 'Tanpa cluster'):
        selected = 'C03'
    q = request.query_params.get('q', '').strip()

    # Data perbandingan lintas cluster (untuk Donut n=2.112 dan Grouped Bar F=1 / F=2 / F>=3)
    cross = []
    for _, row in cp10.iterrows():
        cross.append({
            'code': row.cluster,
            'label': row.nama_tampilan_singkat,
            'n': int(row.n_pelanggan),
            'pct': round(float(row.persen_pelanggan_dari_2112), 1),
            'f1': int(row.n_F_sama_1),
            'f2': int(row.n_F_sama_2),
            'f3plus': int(row.n_F_sama_3 + row.n_F_4_ke_atas),
        })

    subset = customer_subset(c, selected)
    rep_n, rep_den, rep_pct = repeat_summary(subset)

    # Sebaran frekuensi pada kelompok terpilih
    full_f = subset[subset.F_pembelian.notna() & subset.F_pembelian.gt(0)]['F_pembelian']
    freq_bins = [
        {'label': '1x', 'n': int((full_f == 1).sum())},
        {'label': '2x', 'n': int((full_f == 2).sum())},
        {'label': '3x', 'n': int((full_f == 3).sum())},
        {'label': '4–5x', 'n': int(((full_f >= 4) & (full_f <= 5)).sum())},
        {'label': '6–10x', 'n': int(((full_f >= 6) & (full_f <= 10)).sum())},
        {'label': '>10x', 'n': int((full_f > 10).sum())},
    ]

    # Distribusi keterbaruan (Recency) pada kelompok terpilih
    rec_df = b['recency'][b['recency'].kelompok.eq(selected)]
    rec_labels = ['≤ 365 hari', '366–730 hari', '> 730 hari', 'Belum lengkap']
    recency_bins = [
        {'label': lbl, 'n': int(n), 'pct': round(float(pc), 1)}
        for lbl, n, pc in zip(rec_labels, rec_df.n.tolist(), rec_df.persen_dalam_kelompok.tolist())
    ]

    # Paket yang tercatat pada kelompok terpilih (dari paket_produk_teramati_json tahap 10)
    has_pkg_sub = subset[subset.paket_produk_teramati_json.map(bool)]
    pkg_denom = len(has_pkg_sub)
    pkg_counts = {}
    for lst in has_pkg_sub.paket_produk_teramati_json:
        for pkt in set(lst):
            pkg_counts[pkt] = pkg_counts.get(pkt, 0) + 1
    top_pkgs = sorted(pkg_counts.items(), key=lambda x: (-x[1], x[0]))[:6]
    pkg_mix = [
        {'name': name, 'n': cnt, 'pct': round(100 * cnt / pkg_denom, 1) if pkg_denom else 0.0}
        for name, cnt in top_pkgs
    ]

    if selected != 'Tanpa cluster':
        r10 = cp10.set_index('cluster').loc[selected]
        r08 = dp08.loc[selected]
        kpi = {
            'n': int(r10.n_pelanggan),
            'n_sub': f"{decimal_id(r10.persen_pelanggan_dari_2112, 1)}% peserta · Berulang {decimal_id(r10.persen_berulang_dalam_cluster, 1)}%",
            'med_f': f"{int(r10.F_median)}x",
            'f_sub': f"{integer(r10.n_pembeli_berulang_F_min_2)} pembeli berulang (Q25–Q75: {int(r10.F_q25)}–{int(r10.F_q75)})",
            'med_m': money(r10.M_rupiah_median, 0),
            'm_sub': f"Kontribusi {decimal_id(r10.persen_kontribusi_M_dari_peserta, 1)}% ({short_money_miliar(int(round(float(r10.M_total_kelompok_rp) * 100)))})",
            'med_r': f"{integer(r10.R_hari_median)} hari",
            'r_sub': f"≤730 hari: {integer(r10.n_R_maks_730_hari)} ({decimal_id(r10.persen_R_maks_730_hari, 1)}%) · Rata-rata/order {money(r08.AOV_median_rupiah, 0)}",
        }
    else:
        n_k2 = int(subset.masuk_peringkat_F_lengkap.sum())
        kpi = {
            'n': len(subset),
            'n_sub': f"{int(subset.status_kesiapan.eq('parsial').sum())} parsial · {int(subset.status_kesiapan.eq('tertunda').sum())} tertunda",
            'med_f': f"{integer(n_k2)} K2",
            'f_sub': f"Memiliki F & R lengkap ({integer(rep_n)} berulang dari {integer(rep_den)} F lengkap)",
            'med_m': 'Belum lengkap',
            'm_sub': 'Nilai M parsial tidak diganti nol',
            'med_r': f"{integer(subset.R_hari.notna().sum())} R pasti",
            'r_sub': 'Pelanggan tanpa cluster yang tanggal terakhirnya pasti',
        }

    # Daftar anggota (maks 60 teratas atau hasil filter pencarian)
    members_df = search_customers(subset, query=q, allow_names=ctx['authorized_internal'])
    members_df = members_df.assign(_f=members_df['F_pembelian'].fillna(-1), _m=members_df['M_rupiah_teramati'].fillna(-1))
    members_df = members_df.sort_values(['_f', '_m', ID], ascending=[False, False, True])
    members = [_serialize_customer_row(r, ctx['authorized_internal']) for _, r in members_df.head(60).iterrows()]

    return JSONResponse({
        'selected': selected,
        'selected_label': DISPLAY_NAMES[selected],
        'cross_clusters': cross,
        'kpi': kpi,
        'freq_bins': freq_bins,
        'recency_bins': recency_bins,
        'pkg_denom': pkg_denom,
        'pkg_mix': pkg_mix,
        'actions': SEGMENT_ACTIONS[selected],
        'members_total': len(members_df),
        'members': members,
    })


async def api_products(request: Request):
    decision, _ = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    pkg_bi = b['bi_products']
    role_bi = b['bi_roles']
    pc10 = b['product_completeness_10']
    ie10 = b['item_evidence_10']
    induk_ie = ie10[ie10['dipakai_rincian_induk']]
    pendukung_ie = ie10[~ie10['dipakai_rincian_induk']]

    packages = []
    for _, r in pkg_bi.iterrows():
        packages.append({
            'name': r.kategori_paket,
            'orders_total': int(r.n_order_valid_terkait_paket),
            'orders_direct': int(r.n_order_pembelian_langsung_paket),
            'customers_total': int(r.n_pelanggan_teramati_total),
            'customers_direct': int(r.n_pelanggan_pembelian_langsung),
            'customers_ref_only': int(r.n_pelanggan_hanya_rujukan_upgrade_layanan),
            'customers_f_complete': int(r.n_pelanggan_F_lengkap),
            'repeat_overall_n': int(r.berulang_keseluruhan_F_lengkap_n),
            'repeat_overall_pct': round(float(r.persen_berulang_keseluruhan_dari_F_lengkap), 1),
            'repeat_same_pkg_n': int(r.berulang_membeli_paket_ini_n),
            'repeat_same_pkg_pct': round(float(r.persen_berulang_membeli_paket_ini), 1),
            'repeat_direct_same_n': int(r.berulang_pembelian_langsung_paket_ini_n),
            'gap_repeat_n': int(r.selisih_berulang_umum_vs_paket_sama_n),
        })

    # Status ketersediaan paket spesifik saling terpisah (n = 2.747 = 100%)
    n_direct = int((pc10['status_ketersediaan_paket_spesifik_10'] == 'paket_utama_spesifik_teridentifikasi').sum())
    n_role_only = int((pc10['status_ketersediaan_paket_spesifik_10'] == 'peran_terpetakan_tanpa_nama_paket_spesifik').sum())
    n_none = int((pc10['status_ketersediaan_paket_spesifik_10'] == 'belum_ada_order_produk_berbayar_valid').sum())
    n_ref = int((pc10['status_ketersediaan_paket_spesifik_10'] == 'hanya_rujukan_paket_pada_upgrade_lisensi_layanan_modul').sum())

    availability_donut = [
        {'label': 'Beli langsung paket spesifik', 'n': n_direct, 'pct': round(100 * n_direct / len(pc10), 1)},
        {'label': 'Modul, layanan, atau dongle saja', 'n': n_role_only, 'pct': round(100 * n_role_only / len(pc10), 1)},
        {'label': 'Belum ada order berbayar valid', 'n': n_none, 'pct': round(100 * n_none / len(pc10), 1)},
        {'label': 'Hanya rujukan upgrade / layanan', 'n': n_ref, 'pct': round(100 * n_ref / len(pc10), 1)},
    ]

    roles = []
    for _, r in role_bi.iterrows():
        roles.append({
            'code': r.peran_item,
            'label': ROLE_LABELS.get(r.peran_item, r.peran_item),
            'rows_total': int(r.baris_detail_induk_total),
            'rows_paid': int(r.baris_berbayar_valid),
            'orders_paid': int(r.n_order_berbayar_valid),
            'customers_paid': int(r.n_pelanggan_berbayar_teramati),
            'customers_f_complete': int(r.n_pelanggan_F_lengkap),
            'repeat_overall_n': int(r.berulang_keseluruhan_F_lengkap_n),
            'repeat_overall_pct': round(float(r.persen_berulang_keseluruhan_F_lengkap), 1),
            'repeat_role_n': int(r.berulang_peran_ini_n),
            'repeat_role_pct': round(float(r.persen_berulang_peran_ini), 1),
        })

    # Rincian transaksi upgrade tertulis (240 baris induk)
    upg_df = induk_ie[induk_ie['peran_item'] == 'upgrade_tertulis']
    upg_grp = upg_df.groupby(['status_paket_item', 'paket_asal_upgrade', 'paket_tujuan_upgrade'], dropna=False).agg(
        rows=('id_order_kerja', 'size'),
        orders=('id_order_kerja', 'nunique'),
        customers=('id_pelanggan_kerja', 'nunique'),
    ).reset_index()
    status_upg_labels = {
        'upgrade_antar_paket_asal_dan_tujuan_terbaca': 'Upgrade antar-paket (asal & tujuan terbaca)',
        'upgrade_versi_pada_paket_sama': 'Upgrade versi pada paket sama',
        'upgrade_paket_tujuan_terpotong_hanya_asal_terbaca': 'Tujuan terpotong ("Ke Zahir"), hanya asal terbaca',
    }
    upgrades = [
        {
            'status': status_upg_labels.get(r.status_paket_item, r.status_paket_item),
            'origin': r.paket_asal_upgrade or 'Tidak disebut',
            'target': r.paket_tujuan_upgrade or 'Terpotong / tidak disebut',
            'rows': int(r.rows),
            'orders': int(r.orders),
            'customers': int(r.customers),
        }
        for _, r in upg_grp.iterrows()
    ]

    bonuses = {
        'nonpaid_orders': int(b['orders'].nonberbayar_terjelaskan_data.sum()),
        'nonpaid_only_customers': int(b['customers'].F_pembelian.eq(0).sum()),
        'trial_written_rows': int((induk_ie['peran_item'] == 'penanda_gratis_uji_coba_tertulis').sum()),
        'trial_confirmed_rows': int((induk_ie['peran_item'] == 'bonus_uji_coba_terkonfirmasi').sum()),
        'cd_demo_rows': int((induk_ie['peran_item'] == 'media_cd_demo_berbayar').sum()),
        'general_software_rows': int((induk_ie['peran_item'] == 'software_umum_tanpa_nama_paket').sum()),
        'working_rows_total': len(ie10),
        'root_rows_effective': len(induk_ie),
        'supporting_rows_excluded': len(pendukung_ie),
    }

    denominators = {
        'total_customers': len(pc10),
        'packaged_customers': n_direct + n_ref,
        'direct_package_customers': n_direct,
        'ref_only_customers': n_ref,
        'role_only_no_package_customers': n_role_only,
        'no_paid_product_customers': n_none,
        'customer_package_pairs': int(pkg_bi['n_pelanggan_teramati_total'].sum()),
        'working_detail_rows': len(ie10),
        'effective_root_rows': len(induk_ie),
        'supporting_detail_rows': len(pendukung_ie),
    }

    return JSONResponse({
        'denominators': denominators,
        'packages': packages,
        'availability_donut': availability_donut,
        'roles': roles,
        'upgrades': upgrades,
        'bonuses': bonuses,
    })


async def api_bi_summary(request: Request):
    decision, _ = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    beh = b['bi_behavior']
    sub = b['bi_substatus']
    find = b['bi_findings']
    c = b['customers']

    behavior_rows = []
    for _, r in beh.iterrows():
        behavior_rows.append({
            'group': r.kelompok_perilaku,
            'n': int(r.jumlah_pelanggan),
            'pct': round(float(r.persen_dari_penyebut), 2),
            'denom': int(r.penyebut_acuan),
            'k1': int(r.n_peserta_model_K1),
            'k2': int(r.n_M_parsial_K2),
            'f_med': round(float(r.F_median), 1) if pd.notna(r.F_median) else None,
            'r_med': int(round(float(r.R_hari_median))) if pd.notna(r.R_hari_median) else None,
            'r_le365': int(r.n_R_maks_365_hari),
            'r_366_730': int(r.n_R_366_730_hari),
            'r_gt730': int(r.n_R_lebih_730_hari),
            'm_complete_n': int(r.n_M_lengkap),
            'm_med': r.M_lengkap_median_rp,
            'm_total': r.M_lengkap_total_rp,
            'm_obs_med': r.M_teramati_median_rp,
            'note': r.catatan_penanganan_M,
        })

    # Agregasikan substatus kualitas ke 6 baris bersih: K1, K2, K3, K4, K5A, K5B
    sub_grouped = sub.groupby(['kode_kualitas', 'substatus_kualitas', 'status_kesiapan', 'penjelasan_substatus_kualitas'], sort=False, as_index=False).agg(
        n=('jumlah_pelanggan', 'sum'),
        pct=('persen_dari_2747', 'sum'),
    )
    substatus_rows = [
        {
            'code': r.kode_kualitas,
            'substatus': r.substatus_kualitas,
            'readiness': r.status_kesiapan,
            'n': int(r.n),
            'pct': round(float(r.pct), 2),
            'explanation': r.penjelasan_substatus_kualitas,
        }
        for _, r in sub_grouped.iterrows()
    ]

    findings_rows = [
        {
            'no': int(r.no_temuan),
            'title': r.judul_temuan,
            'numbers_and_scope': r.angka_dan_cakupan,
            'sales_action': r.tindakan_yang_dapat_dipertimbangkan_sales,
        }
        for _, r in find.sort_values('no_temuan').iterrows()
    ]

    f_pos = c[c.masuk_peringkat_F_lengkap]
    n_f1 = int((f_pos['F_pembelian'] == 1).sum())
    n_frep = int((f_pos['F_pembelian'] >= 2).sum())
    n_f2 = int((f_pos['F_pembelian'] == 2).sum())
    n_f3 = int((f_pos['F_pembelian'] == 3).sum())
    n_f4_5 = int(((f_pos['F_pembelian'] >= 4) & (f_pos['F_pembelian'] <= 5)).sum())
    n_f6_9 = int(((f_pos['F_pembelian'] >= 6) & (f_pos['F_pembelian'] <= 9)).sum())
    n_f10p = int((f_pos['F_pembelian'] >= 10).sum())
    n_p1 = int(c.prioritas_tindak_lanjut.str.startswith('P1').sum())
    n_p2 = int(c.prioritas_tindak_lanjut.str.startswith('P2').sum())
    n_partial = int(c.status_kesiapan.eq('parsial').sum())

    purchase_chart = [
        {'label': '1 kali', 'n': n_f1, 'pct': round(100.0 * n_f1 / len(f_pos), 1)},
        {'label': '2 kali', 'n': n_f2, 'pct': round(100.0 * n_f2 / len(f_pos), 1)},
        {'label': '3 kali', 'n': n_f3, 'pct': round(100.0 * n_f3 / len(f_pos), 1)},
        {'label': '4–5 kali', 'n': n_f4_5, 'pct': round(100.0 * n_f4_5 / len(f_pos), 1)},
        {'label': '6–9 kali', 'n': n_f6_9, 'pct': round(100.0 * n_f6_9 / len(f_pos), 1)},
        {'label': '10 kali atau lebih', 'n': n_f10p, 'pct': round(100.0 * n_f10p / len(f_pos), 1)},
    ]

    pkg_idx = b['bi_products'].set_index('kategori_paket')
    role_idx = b['bi_roles'].set_index('peran_item')
    ft_tot = integer(pkg_idx.loc['Flexy Trade', 'n_pelanggan_teramati_total'])
    ft_same = integer(pkg_idx.loc['Flexy Trade', 'berulang_membeli_paket_ini_n'])
    sb_tot = integer(pkg_idx.loc['Small Business', 'n_pelanggan_teramati_total'])
    zo_tot = integer(pkg_idx.loc['Zahir Online', 'n_pelanggan_teramati_total'])
    zo_same = integer(pkg_idx.loc['Zahir Online', 'berulang_membeli_paket_ini_n'])
    mod_tot = integer(role_idx.loc['addon_plugin_modul', 'n_pelanggan_berbayar_teramati'])
    svc_tot = integer(role_idx.loc['layanan_dukungan_pelatihan', 'n_pelanggan_berbayar_teramati'])

    short_findings = [
        {
            'title': '39,1% pelanggan membeli lebih dari sekali',
            'text': f'Dari {integer(len(f_pos))} pelanggan dengan jumlah pembelian lengkap, {integer(n_frep)} pelanggan membeli lebih dari sekali (termasuk {integer(n_f3 + n_f4_5 + n_f6_9 + n_f10p)} pelanggan yang membeli ≥3 kali) dan {integer(n_f1)} pelanggan membeli 1 kali.',
            'link_view': 'peringkat',
            'link_label': 'Lihat Peringkat Pelanggan →',
        },
        {
            'title': 'Pembelian berulang banyak mengarah ke modul dan layanan',
            'text': f'Pelanggan Flexy Trade ({ft_tot} pelanggan; {ft_same} dengan ≥2 order paket sama) dan Small Business ({sb_tot} pelanggan) banyak menambah modul ({mod_tot} pelanggan) atau pelatihan ({svc_tot} pelanggan), sedangkan Zahir Online ({zo_tot} pelanggan) didominasi perpanjangan paket yang sama ({zo_same} pelanggan).',
            'link_view': 'produk',
            'link_label': 'Lihat Produk yang Dibeli →',
        },
        {
            'title': f'{integer(n_p1)} pelanggan masuk prioritas awal tindak lanjut',
            'text': f'{integer(n_p1)} pelanggan berulang (≥3 kali) dengan transaksi terakhir ≤730 hari dapat dihubungi lebih awal (P1), {integer(n_p2)} pelanggan berulang dengan jeda >730 hari perlu dicek pemakaian aktifnya (P2), dan {integer(n_partial)} pelanggan dengan data belum lengkap perlu konfirmasi dokumen sebelum penawaran.',
            'link_view': 'penawaran',
            'link_label': 'Buka Prioritas Tindak Lanjut →',
        },
    ]

    return JSONResponse({
        'kpis': {
            'total_customers': len(c),
            'f_complete_positive': len(f_pos),
            'k1_model': int(c.masuk_model.sum()),
            'k2_f_complete_m_partial': int(((~c.masuk_model) & c.masuk_peringkat_F_lengkap).sum()),
            'single_buyers_n': n_f1,
            'single_buyers_pct': round(100.0 * n_f1 / len(f_pos), 2),
            'repeat_buyers_n': n_frep,
            'repeat_buyers_pct': round(100.0 * n_frep / len(f_pos), 2),
            'p1_initial_priority_n': n_p1,
            'partial_k2_k4': n_partial,
            'k5a_pending_orders': 75,
            'k5b_nonpaid_f0': 22,
        },
        'purchase_chart': purchase_chart,
        'report_groups': report_groups(b['bi_followup_anon']),
        'short_findings': short_findings,
        'behavior_rows': behavior_rows,
        'substatus_rows': substatus_rows,
        'findings': findings_rows,
    })


def report_groups(customers):
    counts = customers.assign(repeat=customers['F_pembelian'].ge(2))
    groups = {}
    for dimension in ['kode_prioritas', 'kode_cluster']:
        summary = counts.groupby(dimension).agg(
            customers=('id_pelanggan_kerja', 'size'),
            repeat=('repeat', 'sum'),
        )
        groups[dimension] = summary.rename_axis('label').reset_index().to_dict('records')
    return groups


async def api_offers(request: Request):
    decision, _ = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    ps10 = b['priority_summary_10']
    pt10 = b['priority_thresholds_10']

    tiers = []
    for _, r in ps10.iterrows():
        code, short_lbl = PRIORITY_LABELS.get(r.prioritas_tindak_lanjut, (str(r.prioritas_tindak_lanjut).split('_')[0], r.prioritas_tindak_lanjut))
        tiers.append({
            'code': code,
            'full_key': r.prioritas_tindak_lanjut,
            'label': short_lbl,
            'n': int(r.n_pelanggan),
            'pct': round(float(r.persen_dari_2747), 1),
            'k1': int(r.n_peserta_model_K1),
            'k2': int(r.n_F_R_lengkap_M_parsial_K2),
            'k3_k5': int(r.n_F_parsial_R_lengkap_K3 + r.n_F_R_parsial_K4 + r.n_tertunda_nonbayar_K5),
            'med_f_obs': int(r.F_teramati_median) if pd.notna(r.F_teramati_median) else 0,
            'med_m_obs': money(r.M_teramati_median_rp, 0) if pd.notna(r.M_teramati_median_rp) else 'Belum tersedia',
            'reason': r.alasan_prioritas,
            'action': r.usulan_tindakan_sales,
        })

    thresholds = [
        {
            'threshold': r.batas_angka,
            'tier': r.digunakan_pada_tier,
            'actual': r.nilai_aktual_acuan,
            'basis': r.dasar_empiris_dan_alasan,
            'status': r.status_penetapan,
        }
        for _, r in pt10.iterrows()
    ]

    sens_rows = [
        {
            'code': r.kode_skenario,
            'type': r.jenis_skenario,
            'desc': r.deskripsi_perubahan_parameter,
            'f_rule': r.F_utama,
            'r_rule': r.R_maks_hari,
            'm_rule': r.M_tunggal_min,
            'm_obs_rule': r.M_obs_parsial_min,
            'p1': int(r.P1),
            'p2': int(r.P2),
            'p3': int(r.P3),
            'p4': int(r.P4),
            'p5': int(r.P5),
            'p6': int(r.P6),
            'moved_n': int(r.n_pelanggan_berpindah_dari_baseline),
            'moved_pct': round(float(r.persen_berpindah_dari_2747), 2),
            'directions': r.rincian_arah_perpindahan,
        }
        for _, r in b['bi_sensitivity'].iterrows()
    ]

    trans_rows = [
        {
            'code': r.kode_skenario,
            'type': r.jenis_skenario,
            'from_tier': r.dari_prioritas_baseline,
            'to_tier': r.ke_prioritas_skenario,
            'n': int(r.jumlah_pelanggan_berpindah),
            'pct': round(float(r.persen_dari_2747), 2),
            'reason': r.penjelasan_penyebab,
        }
        for _, r in b['bi_transitions'].iterrows()
    ]

    return JSONResponse({
        'tiers': tiers,
        'thresholds': thresholds,
        'sensitivity': sens_rows,
        'transitions': trans_rows,
        'acc6_discounts': DISCOUNT_OPTIONS_ACC6,
        'online_bonuses': ONLINE_BONUS_OPTIONS,
        'acc6_products': [
            'Zahir Flexy Trade 6',
            'Zahir Small Business 6',
            'Zahir Standard 6',
            'Zahir Enterprise 6',
            'Zahir POS 6',
            'Zahir Personal 6',
            'Upgrade Paket / Versi Accounting 6',
            'Modul Tambahan / Unlock Accounting 6',
            'Lisensi User Tambahan / Report Server',
        ],
        'online_products': [
            'Zahir Online — Perpanjangan Tahunan',
            'Zahir Online — Langganan Baru',
            'Zahir Online — Tambah User / Cabang',
        ],
    })


async def api_bi_followup(request: Request):
    """Daftar kerja tindak lanjut sales (2.747 pelanggan) dari paket_bi_03b / paket_bi_03 dengan filter prioritas, cluster, kualitas, dan pencarian."""
    decision, ctx = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    df = b['bi_followup_internal'].copy() if ctx['authorized_internal'] else b['bi_followup_anon'].copy()

    priority = request.query_params.get('priority', 'P1').strip()
    cluster = request.query_params.get('cluster', 'ALL').strip()
    quality = request.query_params.get('quality', 'ALL').strip()
    q = request.query_params.get('q', '').strip()
    page = max(int(request.query_params.get('page', '1') or 1), 1)
    page_size = min(max(int(request.query_params.get('page_size', '15') or 15), 5), 100)

    if priority and priority != 'ALL':
        df = df[df['kode_prioritas'] == priority]
    if cluster and cluster != 'ALL':
        df = df[df['kode_cluster'] == cluster]
    if quality and quality != 'ALL':
        if quality in ('K5A', 'K5B'):
            df = df[df['substatus_kualitas'].str.startswith(quality)]
        elif quality == 'K3_K4':
            df = df[df['kode_kualitas'].isin(['K3', 'K4'])]
        elif quality == 'K2_K4':
            df = df[df['kode_kualitas'].isin(['K2', 'K3', 'K4'])]
        else:
            df = df[df['kode_kualitas'] == quality]
    if q:
        q_low = q.casefold()
        mask = df[ID].str.casefold().str.contains(q_low, regex=False, na=False)
        if ctx['authorized_internal'] and 'nama_tampilan_internal' in df.columns:
            mask = mask | df['nama_tampilan_internal'].str.casefold().str.contains(q_low, regex=False, na=False)
        mask = mask | df['paket_pembelian_langsung'].str.casefold().str.contains(q_low, regex=False, na=False)
        df = df[mask]

    total_matched = len(df)
    start_idx = (page - 1) * page_size
    slice_df = df.iloc[start_idx:start_idx + page_size]

    items = []
    for _, r in slice_df.iterrows():
        confirm_list = [x.strip() for x in str(r.informasi_perlu_dikonfirmasi).split('|') if x.strip()]
        items.append({
            'id': r.id_pelanggan_kerja,
            'name': getattr(r, 'nama_tampilan_internal', 'Terbatas') if ctx['authorized_internal'] else 'Terbatas',
            'priority_code': r.kode_prioritas,
            'priority_full': r.prioritas_tindak_lanjut,
            'priority_reason': r.alasan_prioritas,
            'cluster': r.kode_cluster,
            'cluster_label': r.nama_tampilan_cluster,
            'quality_code': r.kode_kualitas,
            'substatus': r.substatus_kualitas,
            'f_display': r.F_tampilan_dan_status,
            'r_display': r.R_tampilan_dan_status,
            'last_date': date_id(r.tanggal_pembelian_terakhir_teramati) if pd.notna(r.tanggal_pembelian_terakhir_teramati) and str(r.tanggal_pembelian_terakhir_teramati).strip() else 'Belum tersedia',
            'm_display': r.M_tampilan_dan_status,
            'packages_direct_str': r.paket_pembelian_langsung,
            'packages_ref_str': r.paket_rujukan_pendukung,
            'roles_str': r.peran_item_teramati,
            'product_role_status': r.status_kelengkapan_peran_produk,
            'package_avail_status': r.status_ketersediaan_paket_spesifik,
            'sales_action': r.usulan_tindakan_sales,
            'confirm_items': confirm_list,
            'usage_status': r.status_penggunaan_produk_saat_ini,
            'subsidiary_potential': r.potensi_anak_perusahaan,
            'offer_amount': r.besaran_penawaran,
        })

    return JSONResponse({
        'total_matched': total_matched,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total_matched + page_size - 1) // page_size),
        'items': items,
    })


async def api_search(request: Request):
    decision, ctx = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    q = request.query_params.get('q', '').strip()
    limit = min(max(int(request.query_params.get('limit', '12') or 12), 1), 50)
    if not q:
        return JSONResponse({'items': []})
    matches = search_customers(b['customers'], query=q, allow_names=ctx['authorized_internal'])
    matches = matches.assign(_f=matches['F_pembelian'].fillna(-1), _m=matches['M_rupiah_teramati'].fillna(-1))
    matches = matches.sort_values(['_f', '_m', ID], ascending=[False, False, True])
    return JSONResponse({
        'total': len(matches),
        'items': [_serialize_customer_row(r, ctx['authorized_internal']) for _, r in matches.head(limit).iterrows()],
    })


async def api_customer_detail(request: Request):
    decision, ctx = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    cid = request.path_params['customer_id'].strip().upper()
    r = find_customer(b['customers'], cid)
    if r is None:
        return JSONResponse({'error': 'not_found'}, status_code=404)

    year_filter = request.query_params.get('year', 'ALL')
    start_str = request.query_params.get('start', str(START))
    end_str = request.query_params.get('end', str(END))
    try:
        start_d = pd.Timestamp(start_str).date()
        end_d = pd.Timestamp(end_str).date()
    except Exception:
        start_d, end_d = START, END

    date_error = start_d > end_d
    hist = order_history(b['orders'], cid, start_d, end_d, year_filter=year_filter) if not date_error else b['orders'].iloc[0:0]
    hsum = history_summary(hist)

    orders_list = []
    for _, o in hist.iterrows():
        status_str = 'Valid' if o.F_dapat_dihitung else ('Nonberbayar' if o.nonberbayar_terjelaskan_data else 'Belum pasti')
        pkgs = o.paket_teramati_10_json if isinstance(o.paket_teramati_10_json, list) else []
        roles = [ROLE_LABELS.get(x, x) for x in (o.peran_item_10_json if isinstance(o.peran_item_10_json, list) else [])]
        orders_list.append({
            'order_id': o.id_order_kerja,
            'date': date_id(o.tanggal_order),
            'date_iso': str(o.tanggal_order.date()),
            'year': int(o.tanggal_order.year),
            'nominal_printed': money_cents(o.nominal_tercetak_sen, 0),
            'nominal_m': money_cents(o.nilai_M_sen, 0) if pd.notna(o.nilai_M_sen) else 'Belum pasti',
            'status': status_str,
            'packages': pkgs,
            'roles': roles,
            'upgrade': o.ringkasan_upgrade_10 or '',
        })

    base = _serialize_customer_row(r, ctx['authorized_internal'])
    rfm = check_rfm_completeness(r)
    first_yr = pd.Timestamp(r.tanggal_pembelian_pertama_teramati).year if pd.notna(r.tanggal_pembelian_pertama_teramati) else None
    last_yr = pd.Timestamp(r.tanggal_pembelian_terakhir_teramati).year if pd.notna(r.tanggal_pembelian_terakhir_teramati) else None
    period_str = f'{first_yr}–{last_yr}' if (first_yr and last_yr and first_yr != last_yr) else (str(last_yr) if last_yr else 'Belum ada order positif')

    base.update({
        'period': period_str,
        'rfm_completeness': rfm,
        'quality_explanation': r.penjelasan_kualitas_data_fitur,
        'incomplete_reason': r.alasan_belum_siap or '',
        'roles': [ROLE_LABELS.get(x, x) for x in (r.peran_item_teramati_json if isinstance(r.peran_item_teramati_json, list) else [])],
        'product_role_status': r.status_kelengkapan_peran_produk,
        'package_availability_status': r.status_ketersediaan_paket_spesifik,
        'priority_reason': r.alasan_prioritas,
        'sales_action': r.usulan_tindakan_sales,
        'followup_points': followup_points(r),
        'usage_status': r.status_penggunaan_produk_saat_ini,
        'subsidiary_potential': r.potensi_anak_perusahaan,
        'offer_amount': 'Belum ditentukan',
        'rule_codes': r.kode_aturan_json if isinstance(r.kode_aturan_json, list) else [],
        'history_date_error': date_error,
        'history_summary': {
            'rows': hsum['rows'],
            'purchases': hsum['purchases'],
            'valued_orders': hsum['valued_orders'],
            'm_display': money_cents(hsum['M_sen'], 0) if hsum['M_sen'] is not None else 'Belum tersedia',
            'unresolved_rows': hsum['unresolved_rows'],
            'free_rows': hsum['free_rows'],
        },
        'orders': orders_list,
    })
    return JSONResponse(base)


async def api_simulate(request: Request):
    decision, _ = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    try:
        body = await request.json()
        line = body.get('line', 'acc6')
        if line == 'online':
            res = simulate_zahir_online_offer(
                base_months=int(body.get('base_months', 12) or 12),
                subscription_price=body.get('price', 0),
                bonus_choice=str(body.get('choice', 'Belum dipilih')),
            )
            return JSONResponse(res)
        res = simulate_accounting6_offer(
            price_before_discount=body.get('price', 0),
            discount_choice=str(body.get('choice', 'Belum dipilih')),
        )
        return JSONResponse(res)
    except Exception as exc:
        return JSONResponse({'error': str(exc)}, status_code=400)


async def api_about(request: Request):
    decision, _ = _guard(request)
    if decision != 'allowed':
        return _api_unauthorized(decision)
    b = get_bundle()
    ev = b['evaluation']
    ev_base = ev[ev['transformasi'].eq('baseline')].copy()
    ar = b['stability'].loc[b['stability'].k.eq(3), 'ARI_vs_baseline_ID_sama']
    sens = b['sensitivity'].set_index('skenario')['ARI_vs_baseline']

    eval_rows = [
        {
            'k': int(r.k),
            'selected': bool(r.dipilih_sementara),
            'silhouette': round(float(r.silhouette), 3),
            'dbi': round(float(r.davies_bouldin), 3),
            'ch': round(float(r.calinski_harabasz), 1),
            'min_n': int(r.anggota_min),
            'max_n': int(r.anggota_max),
        }
        for _, r in ev_base.iterrows()
    ]

    ari_bars = [
        {'label': 'Cap M P99', 'ari': round(float(sens.loc['cap_M_p99']), 3)},
        {'label': '+Lama Teramati', 'ari': round(float(sens.loc['tambah_lama']), 3)},
        {'label': 'Subsampling 20×80%', 'ari': round(float(ar.median()), 3)},
        {'label': 'Log1p(R_hari)', 'ari': round(float(sens.loc['logR']), 3)},
    ]

    funnel = [
        {'step': '1. Faktur Sumber', 'value': '7.519', 'detail': '20.572 baris detail mentah'},
        {'step': '2. Kandidat Surabaya (SBY)', 'value': '7.146', 'detail': '19.675 baris detail (8 Des 2006–10 Sep 2026)'},
        {'step': '3. Faktur Kerja (Cleaning 03/04)', 'value': '7.123', 'detail': '19.609 detail kerja (-23 duplikat/komisi/halaman)'},
        {'step': '4. Unit Order / Kandidat Induk', 'value': '7.120', 'detail': '19.596 detail induk (6.206 order F=True)'},
        {'step': '5. Pelanggan Kerja', 'value': '2.747', 'detail': '2.112 Model · 635 Nonmodel (538 parsial, 97 tertunda)'},
    ]

    policy = [
        {
            'line': r.lini_produk,
            'options': r.opsi_historis_cabang,
            'authority': r.kewenangan,
            'guidance': r.aturan_penggunaan_usulan,
            'control': r.prinsip_pengendalian,
        }
        for _, r in b['discount_policy_10'].iterrows()
    ]

    linkage_exp = [
        {
            'linkage': r.linkage,
            'k': int(r.k),
            'silhouette': round(float(r.silhouette), 4),
            'dbi': round(float(r.davies_bouldin), 4),
            'ch': round(float(r.calinski_harabasz), 1),
            'sizes': r.distribusi_ukuran_cluster,
            'min_pct': round(float(r.proporsi_terkecil_persen), 2),
            'note': r.penilaian_metodologis,
        }
        for _, r in b['linkage_experiment_10'].iterrows()
    ]

    mapping_audit = [
        {
            'metric': r.metrik_kualitas_pemetaan,
            'old': r.tahap_06_09_lama,
            'new': r.perbaikan_notebook_utama,
            'note': r.penjelasan_perubahan,
        }
        for _, r in b['mapping_quality_10'].iterrows()
    ]

    provenance_files = [
        {
            'path': item['path'],
            'source': item.get('source', '-'),
            'sha256': item['sha256'][:16] + '...',
        }
        for item in b.release.get('bundle_files', [])
    ]

    c = b['customers']
    pc10 = b['product_completeness_10']
    prod_complete = int((pc10['status_kelengkapan_peran_produk_10'] == 'lengkap_peran_produk_arsip').sum())
    overlap_model_prod = int((c.masuk_model & c.status_kelengkapan_peran_produk.eq('lengkap_peran_produk_arsip')).sum())

    return JSONResponse({
        'scope_summary': {
            'period_full': '8 Des 2006 – 10 Sep 2026',
            'reference_r': '11 Sep 2026',
            'total_customers': len(c),
            'model_participants': int(c.masuk_model.sum()),
            'product_complete_10': prod_complete,
            'overlap_model_product': overlap_model_prod,
        },
        'eval_rows': eval_rows,
        'ari_bars': ari_bars,
        'funnel': funnel,
        'policy': policy,
        'linkage_exp': linkage_exp,
        'mapping_audit': mapping_audit,
        'manifest_10': b.manifest_10,
        'provenance_files': provenance_files,
        'limitations': [
            'Nilai pembelian (M) adalah nilai akhir tercetak pada faktur induk terpilih; bukan laba bersih, bukan kas diterima, dan bukan bukti transaksi lunas.',
            'Nominal lintas 2006–2026 belum disesuaikan terhadap inflasi maupun variasi basis pajak/PPH pada dokumen.',
            'Jeda pembelian terakhir (R) terhadap 11 Sep 2026 bukan bukti pelanggan masih memakai atau berhenti memakai Zahir.',
            'Cluster C01–C03 bersifat eksploratif (Ward–Euclidean k=3); bukan kategori produk, bukan urutan jarang–sedang–sering, dan bukan penentu diskon otomatis.',
            '2.112 peserta model RFM dan 2.112 pelanggan peran produk lengkap adalah dua himpunan berbeda (irisan 2.071 pelanggan).',
            'Peningkatan cakupan item dari normalisasi ejaan/OCR (212 baris detail induk) membantu keterbacaan arsip namun memerlukan verifikasi dokumen fisik untuk kepastian mutlak.',
        ],
    })


async def auth_login(request: Request):
    settings = load_oidc_settings(BASE)
    if not settings['configured']:
        return _access_gate_html('unconfigured')
    from authlib.integrations.starlette_client import OAuth
    oauth = OAuth()
    oauth.register(
        name='oidc',
        client_id=settings['auth']['client_id'],
        client_secret=settings['auth']['client_secret'],
        server_metadata_url=settings['auth']['server_metadata_url'],
        client_kwargs={'scope': 'openid profile email'},
    )
    return await oauth.oidc.authorize_redirect(request, settings['auth']['redirect_uri'])


async def auth_callback(request: Request):
    settings = load_oidc_settings(BASE)
    if not settings['configured']:
        return _access_gate_html('unconfigured')
    from authlib.integrations.starlette_client import OAuth
    oauth = OAuth()
    oauth.register(
        name='oidc',
        client_id=settings['auth']['client_id'],
        client_secret=settings['auth']['client_secret'],
        server_metadata_url=settings['auth']['server_metadata_url'],
        client_kwargs={'scope': 'openid profile email'},
    )
    token = await oauth.oidc.authorize_access_token(request)
    userinfo = token.get('userinfo') or {}
    request.session['oidc_user'] = {'sub': userinfo.get('sub', ''), 'iss': userinfo.get('iss', '')}
    return RedirectResponse(url='/')


async def auth_logout(request: Request):
    request.session.clear()
    return RedirectResponse(url='/')


def create_app() -> Starlette:
    settings = load_oidc_settings(BASE)
    cookie_secret = settings['auth'].get('cookie_secret') or os.environ.get('DASHBOARD_SESSION_SECRET') or secrets.token_hex(32)
    routes = [
        Route('/', home),
        Route('/api/overview', api_overview),
        Route('/api/rankings', api_rankings),
        Route('/api/segments', api_segments),
        Route('/api/products', api_products),
        Route('/api/offers', api_offers),
        Route('/api/bi/summary', api_bi_summary),
        Route('/api/bi/products', api_products),
        Route('/api/bi/priorities', api_offers),
        Route('/api/bi/followup', api_bi_followup),
        Route('/api/search', api_search),
        Route('/api/customers/{customer_id:str}', api_customer_detail),
        Route('/api/simulate', api_simulate, methods=['POST']),
        Route('/api/about', api_about),
        Route('/auth/login', auth_login),
        Route('/oauth2callback', auth_callback),
        Route('/auth/logout', auth_logout),
        Mount('/static', StaticFiles(directory=str(FRONTEND_DIR)), name='static'),
        Mount('/assets', StaticFiles(directory=str(ASSETS_DIR)), name='assets'),
    ]
    app = Starlette(routes=routes)
    app.add_middleware(SessionMiddleware, secret_key=cookie_secret, same_site='lax', https_only=False)
    return app


app = create_app()
