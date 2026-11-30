from decimal import Decimal
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pandas as pd
import pytest
from data_access import (
    BASE, ID, EXPECTED, START, END, PackageError,
    load_bundle, verify_release, cents, money_cents, money, date_id,
    customer_subset, search_customers, find_customer, check_rfm_completeness,
    order_history, history_summary, repeat_summary,
    simulate_accounting6_offer, simulate_zahir_online_offer,
)
from access_control import access_decision


def test_integrity_and_full_population(bundle):
    c, o = bundle['customers'], bundle['orders']
    assert len(c) == 2747 and c[ID].is_unique
    assert len(o) == 7120 and o.id_order_kerja.is_unique
    assert c.loc[c.masuk_model, 'cluster'].value_counts().to_dict() == EXPECTED['clusters']
    assert c.loc[~c.masuk_model, 'cluster'].eq('').sum() == 635
    assert int(c.loc[c.masuk_model, 'M_rupiah_sen'].sum()) == EXPECTED['M_sen']
    assert o.F_dapat_dihitung.dtype == bool
    assert o.tanggal_order.min().date() == START and o.tanggal_order.max().date() == END


def test_rankings_ties_and_nonmodel_f_complete(bundle):
    c, rk = bundle['customers'], bundle['rankings_10']
    assert len(rk) == 2153
    assert int(c.masuk_peringkat_F_lengkap.sum()) == 2153
    # 41 pelanggan tanpa cluster (K2) tetap memiliki F lengkap >= 1 dan masuk peringkat
    nonmodel_ranked = c[(~c.masuk_model) & c.masuk_peringkat_F_lengkap]
    assert len(nonmodel_ranked) == 41
    assert (nonmodel_ranked.kode_kualitas_data_fitur == 'K2_F_dan_R_Lengkap_M_Belum_Lengkap').all()
    # Pelanggan dengan frekuensi sama wajib memperoleh nomor peringkat yang sama
    for f_val, grp in rk.groupby('F_pembelian'):
        assert grp['peringkat_F_kompetisi'].nunique() == 1
        assert grp['peringkat_F_padat'].nunique() == 1
        assert (grp['jumlah_pelanggan_F_sama'] == len(grp)).all()


def test_product_completeness_distinct_from_model_participants(bundle):
    c, pc10, ie10 = bundle['customers'], bundle['product_completeness_10'], bundle['item_evidence_10']
    assert int((pc10.status_kelengkapan_peran_produk_10 == 'lengkap_peran_produk_arsip').sum()) == 2112
    assert int((pc10.status_kelengkapan_peran_produk_10 == 'parsial').sum()) == 532
    assert int((pc10.status_kelengkapan_peran_produk_10 == 'tertunda').sum()) == 103
    # 2.112 peserta model dan 2.112 peran produk lengkap adalah dua himpunan berbeda (irisan = 2.071)
    both = int((c.masuk_model & (c.status_kelengkapan_peran_produk == 'lengkap_peran_produk_arsip')).sum())
    only_model = int((c.masuk_model & (c.status_kelengkapan_peran_produk != 'lengkap_peran_produk_arsip')).sum())
    only_prod = int(((~c.masuk_model) & (c.status_kelengkapan_peran_produk == 'lengkap_peran_produk_arsip')).sum())
    assert (both, only_model, only_prod) == (2071, 41, 41)
    # Pastikan agregasi bukti item ke order tidak menggandakan baris order atau mengubah total M
    o = bundle['orders']
    assert len(o) == 7120 and o.id_order_kerja.is_unique
    assert len(ie10) == 19609 and int(ie10.dipakai_rincian_induk.sum()) == 19596
    main_ids = set(c.loc[c.masuk_model, ID])
    assert int(o.loc[o[ID].isin(main_ids) & o.M_dapat_dihitung, 'nilai_M_sen'].sum()) == EXPECTED['M_sen']


def test_missing_zero_and_separate_rfm_completeness(bundle):
    c = bundle['customers']
    assert c.F_pembelian.isna().sum() == 572
    assert c.F_pembelian.eq(0).sum() == 22
    assert c.R_hari.notna().sum() == 2295
    assert c.M_rupiah_sen.notna().sum() == 2134
    # Pelanggan K2: F dan R lengkap, M belum lengkap
    k2_row = c.loc[c.kode_kualitas_data_fitur == 'K2_F_dan_R_Lengkap_M_Belum_Lengkap'].iloc[0]
    k2_chk = check_rfm_completeness(k2_row)
    assert k2_chk['R_lengkap'] and k2_chk['F_lengkap'] and not k2_chk['M_lengkap'] and not k2_chk['AOV_lengkap']
    # Pelanggan K3: R lengkap, F dan M parsial
    k3_row = c.loc[c.kode_kualitas_data_fitur == 'K3_F_Parsial_R_Lengkap_Order_Terakhir_Pasti'].iloc[0]
    k3_chk = check_rfm_completeness(k3_row)
    assert k3_chk['R_lengkap'] and not k3_chk['F_lengkap'] and not k3_chk['M_lengkap']
    assert cents('15946054656.73') == 1594605465673
    assert cents('') is None
    assert money_cents(None) == 'Belum tersedia'
    assert money_cents(0) == 'Rp0,00'
    assert money_cents(EXPECTED['M_sen']) == 'Rp15.946.054.656,73'
    assert money(9500000) == 'Rp9.500.000'
    assert date_id(pd.Timestamp('2026-09-11')) == '11 September 2026'


def test_search_name_and_code_with_access_restriction(bundle):
    c = bundle['customers']
    sample = c.iloc[0]
    code_q = sample[ID][:10]
    res_code = search_customers(c, query=code_q, allow_names=False)
    assert sample[ID] in set(res_code[ID])
    # Pencarian nama hanya aktif bila allow_names=True (akses internal berwenang)
    sample_name = str(sample['nama_tampilan_internal']).split()[0]
    res_name_allowed = search_customers(c, query=sample_name, allow_names=True)
    assert len(res_name_allowed) >= 1
    res_not_found = search_customers(c, query='ZZZ_TIDAK_ADA_999', allow_names=True)
    assert res_not_found.empty


def test_lookup_and_filtered_history_do_not_change_features(bundle):
    customers = bundle['customers']
    original = customers.copy(deep=True)
    code = customers.loc[customers.masuk_model, ID].iloc[0]
    historic = find_customer(customers, code)
    assert historic is not None
    assert find_customer(customers, 'PK-NOT-FOUND') is None
    complete = history_summary(order_history(bundle['orders'], code, START, END))
    assert complete['purchases'] == historic.F_pembelian
    assert complete['M_sen'] == historic.M_rupiah_sen
    # Filter tahun order
    y2026 = order_history(bundle['orders'], code, START, END, year_filter='2026')
    assert (y2026.tanggal_order.dt.year == 2026).all()
    narrow = order_history(bundle['orders'], code, END, END)
    history_summary(narrow)
    assert history_summary(bundle['orders'].iloc[0:0])['M_sen'] is None
    assert order_history(bundle['orders'], code, END, START).empty
    pd.testing.assert_frame_equal(customers, original)


def test_simulation_calculations_acc6_and_online(bundle):
    customers = bundle['customers']
    before_copy = customers.copy(deep=True)
    # Belum dipilih
    s_none = simulate_accounting6_offer(10_000_000, 'Belum dipilih')
    assert s_none['persen_diskon'] is None and s_none['potongan_sen'] is None and s_none['harga_setelah_sen'] is None
    # Diskon 0%
    s_zero = simulate_accounting6_offer(10_000_000, '0%')
    assert s_zero['persen_diskon'] == 0
    assert s_zero['potongan_sen'] == 0
    assert s_zero['harga_setelah_sen'] == 10_000_000 * 100
    assert s_zero['potongan_rp'] == 'Rp0'
    assert s_zero['harga_setelah_rp'] == 'Rp10.000.000'
    # Diskon 25%
    s_25 = simulate_accounting6_offer(10_000_000, '25%')
    assert s_25['persen_diskon'] == 25
    assert s_25['potongan_sen'] == 2_500_000 * 100
    assert s_25['harga_setelah_sen'] == 7_500_000 * 100
    # Diskon 50%
    s_50 = simulate_accounting6_offer(10_000_000, '50%')
    assert s_50['persen_diskon'] == 50
    assert s_50['potongan_sen'] == 5_000_000 * 100
    assert s_50['harga_setelah_sen'] == 5_000_000 * 100
    assert s_50['potongan_rp'] == 'Rp5.000.000'
    assert s_50['harga_setelah_rp'] == 'Rp5.000.000'
    # Zahir Online +3 dan +6 bulan
    o_none = simulate_zahir_online_offer(12, 6_000_000, 'Belum dipilih')
    assert o_none['tambahan_bulan'] is None and o_none['total_masa_aktif_bulan'] is None
    o_3 = simulate_zahir_online_offer(12, 6_000_000, '+3 bulan masa aktif')
    assert o_3['tambahan_bulan'] == 3 and o_3['total_masa_aktif_bulan'] == 15
    o_6 = simulate_zahir_online_offer(12, 6_000_000, '+6 bulan masa aktif')
    assert o_6['tambahan_bulan'] == 6 and o_6['total_masa_aktif_bulan'] == 18
    # Simulasi tidak boleh mengubah data analisis
    pd.testing.assert_frame_equal(customers, before_copy)


def test_partial_order_flags_exclude_unknown_nominal(bundle):
    c, o = bundle['customers'], bundle['orders']
    code = c.loc[c.status_kesiapan.eq('parsial'), ID].iloc[0]
    history = order_history(o, code, START, END)
    summary = history_summary(history)
    assert summary['purchases'] == int(history.F_dapat_dihitung.sum())
    assert summary['M_sen'] == int(history.loc[history.M_dapat_dihitung, 'nilai_M_sen'].sum())
    assert summary['rows'] >= summary['purchases']


def test_package_filters_are_observed_membership_not_price(bundle):
    c = bundle['customers']
    assert customer_subset(c, packages=[]).empty
    sb = customer_subset(c, packages=['Small Business'])
    assert len(sb) and sb.paket_disebut_teramati_json.map(lambda vals: 'Small Business' in vals).all()
    both = customer_subset(c, packages=['Small Business', 'Enterprise'])
    assert len(both) == len(set(customer_subset(c, packages=['Small Business'])[ID]) | set(customer_subset(c, packages=['Enterprise'])[ID]))
    assert len(customer_subset(c, 'Tanpa cluster')) == 635


def test_repeat_denominator(bundle):
    c = bundle['customers']
    n, den, pct = repeat_summary(c[c.masuk_model])
    assert (n, den) == (824, 2112)
    assert pct == 100 * 824 / 2112
    assert repeat_summary(c.iloc[0:0]) == (0, 0, None)


def test_bi_package_and_narrative_consistency(bundle):
    b_beh = bundle['bi_behavior']
    b_sub = bundle['bi_substatus']
    b_prod = bundle['bi_products']
    b_role = bundle['bi_roles']
    b_fa = bundle['bi_followup_anon']
    b_fi = bundle['bi_followup_internal']
    b_sens = bundle['bi_sensitivity']
    b_find = bundle['bi_findings']

    assert len(b_fa) == 2747 and len(b_fi) == 2747
    assert int(b_sub['jumlah_pelanggan'].sum()) == 2747
    assert int(b_sub.loc[b_sub['substatus_kualitas'].str.startswith('K5A'), 'jumlah_pelanggan'].sum()) == 75
    assert int(b_sub.loc[b_sub['substatus_kualitas'].str.startswith('K5B'), 'jumlah_pelanggan'].sum()) == 22
    assert int(b_beh.iloc[0]['jumlah_pelanggan']) == 1312
    assert int(b_beh.iloc[1]['jumlah_pelanggan']) == 841
    assert len(b_sens) == 11

    t3 = str(b_find.loc[b_find['no_temuan'] == 3, 'angka_dan_cakupan'].iloc[0])
    assert 'Flexy Trade (856 pelanggan total; 332 berulang umum vs 180 berulang paket sama)' in t3
    assert 'Small Business (598 pelanggan total; 220 berulang umum vs 97 berulang paket sama)' in t3
    assert 'Zahir POS (297 pelanggan total; 151 berulang umum vs 68 berulang paket sama)' in t3
    assert 'Zahir Online (181 pelanggan total; 54 berulang umum vs 51 berulang paket sama)' in t3
    assert '1.652 pelanggan pernah membeli modul/add-on (624 berulang pada peran modul)' in t3
    assert '674 pelanggan pernah membeli layanan/pelatihan' in t3
    for stale in ['954', '848', '183', '(91 ', '1.430', '761']:
        assert stale not in t3
    assert len(b_prod) == 11 and len(b_role) == 12


@pytest.mark.parametrize('mode,address,logged,sub,iss,allowed,expected,out', [
    ('local_only', '127.0.0.1', False, '', '', [], '', 'allowed'),
    ('local_only', '0.0.0.0', False, '', '', [], '', 'blocked_local'),
    ('oidc', None, False, '', '', [], '', 'unconfigured'),
    ('oidc', None, False, '', '', ['subject-test'], 'issuer-test', 'login_required'),
    ('oidc', None, True, 'other', 'issuer-test', ['subject-test'], 'issuer-test', 'denied'),
    ('oidc', None, True, 'subject-test', 'wrong', ['subject-test'], 'issuer-test', 'denied'),
    ('oidc', None, True, 'subject-test', 'issuer-test', ['subject-test'], 'issuer-test', 'allowed'),
])
def test_access_decisions(mode, address, logged, sub, iss, allowed, expected, out):
    assert access_decision(mode, address, logged, sub, iss, allowed, expected) == out


def copy_portable(target):
    for name in ['server.py', 'data_access.py', 'access_control.py', 'run_local.py', 'release_manifest.json', 'frontend', 'data', 'assets', 'docs', '.streamlit']:
        src = BASE / name
        if src.is_dir():
            shutil.copytree(src, target / name, ignore=shutil.ignore_patterns('screenshots', 'secrets.toml', 'history'))
        else:
            shutil.copyfile(src, target / name)


def test_missing_or_changed_file_is_rejected():
    with tempfile.TemporaryDirectory(prefix='zy-') as tmp:
        dest = Path(tmp)
        copy_portable(dest)
        file = dest / 'data/09_order_dashboard_terbatas.csv'
        content = file.read_bytes()
        file.write_bytes(content + b' ')
        with pytest.raises(PackageError, match='Versi berkas'):
            verify_release(dest)
        file.unlink()
        with pytest.raises(PackageError, match='belum tersedia'):
            verify_release(dest)


def test_portable_copy_in_fresh_process_without_analysis():
    with tempfile.TemporaryDirectory(prefix='zy-') as tmp:
        dest = Path(tmp) / 'app'
        dest.mkdir()
        copy_portable(dest)
        code = """
import asyncio, json, os, sys
from pathlib import Path
base = Path(sys.argv[1])
sys.path.insert(0, str(base))
os.environ['DASHBOARD_ACCESS_MODE'] = 'local_only'
os.environ['DASHBOARD_BIND_HOST'] = '127.0.0.1'
from data_access import load_bundle
import server
b = load_bundle(base)
assert len(b['customers']) == 2747
assert len(b['rankings_10']) == 2153
assert not (base.parent / 'Data').exists()

async def call_asgi(path):
    status = None
    body = bytearray()
    sent = False
    done = asyncio.Event()
    scope = {
        'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1',
        'method': 'GET', 'scheme': 'http', 'path': path, 'raw_path': path.encode(),
        'query_string': b'', 'headers': [(b'host', b'127.0.0.1:8501')],
        'client': ('127.0.0.1', 50000), 'server': ('127.0.0.1', 8501),
    }
    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {'type': 'http.request', 'body': b'', 'more_body': False}
        await done.wait()
        return {'type': 'http.disconnect'}
    async def send(msg):
        nonlocal status
        if msg['type'] == 'http.response.start': status = msg['status']
        elif msg['type'] == 'http.response.body':
            body.extend(msg.get('body', b''))
            if not msg.get('more_body', False): done.set()
    await server.app(scope, receive, send)
    return status, bytes(body)

async def run_all():
    for ep in ['/', '/api/overview', '/api/rankings', '/api/segments', '/api/products', '/api/offers', '/api/bi/summary', '/api/bi/products', '/api/bi/priorities', '/api/bi/followup', '/api/about']:
        st, raw = await call_asgi(ep)
        assert st == 200, (ep, st)
        if ep.startswith('/api/'):
            parsed = json.loads(raw.decode('utf-8'))
            assert isinstance(parsed, dict)
    print('PORTABLE_OK')

asyncio.run(run_all())
"""
        proc = subprocess.run([sys.executable, '-c', code, str(dest)], cwd=tmp, capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert 'PORTABLE_OK' in proc.stdout
