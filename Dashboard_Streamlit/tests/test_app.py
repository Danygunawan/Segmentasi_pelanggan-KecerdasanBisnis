import asyncio
import json
from urllib.parse import urlencode

from data_access import ID
import server


def call_app(path: str, method: str = 'GET', query: dict | None = None, json_body: dict | None = None, client_host: str = '127.0.0.1'):
    qs = urlencode(query or {}).encode('utf-8')
    raw_body = json.dumps(json_body).encode('utf-8') if json_body is not None else b''
    headers = [(b'host', b'127.0.0.1:8501')]
    if json_body is not None:
        headers.append((b'content-type', b'application/json'))

    async def _run():
        status = None
        resp_headers = {}
        chunks = bytearray()
        sent = False
        scope = {
            'type': 'http',
            'asgi': {'version': '3.0'},
            'http_version': '1.1',
            'method': method,
            'scheme': 'http',
            'path': path,
            'raw_path': path.encode('utf-8'),
            'query_string': qs,
            'headers': headers,
            'client': (client_host, 54321),
            'server': ('127.0.0.1', 8501),
        }

        done = asyncio.Event()

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {'type': 'http.request', 'body': raw_body, 'more_body': False}
            await done.wait()
            return {'type': 'http.disconnect'}

        async def send(message):
            nonlocal status
            if message['type'] == 'http.response.start':
                status = message['status']
                resp_headers.update({k.decode('latin1').lower(): v.decode('latin1') for k, v in message.get('headers', [])})
            elif message['type'] == 'http.response.body':
                chunks.extend(message.get('body', b''))
                if not message.get('more_body', False):
                    done.set()

        await server.app(scope, receive, send)
        return status, resp_headers, bytes(chunks)

    return asyncio.run(_run())


def test_home_and_static_assets(local_access):
    st, hdrs, body = call_app('/')
    assert st == 200
    html = body.decode('utf-8')
    assert 'Zahir ONE' in html
    assert '/assets/zahir_one_logo.png' in html
    assert 'PK-SBY-' not in html

    st_css, _, css = call_app('/static/styles.css')
    assert st_css == 200 and b'--zahir-red: #C8102E' in css

    st_js, _, js = call_app('/static/app.js')
    assert st_js == 200 and b'loadOverview' in js

    st_chart, _, chart_js = call_app('/static/vendor/chart.umd.min.js')
    assert st_chart == 200 and len(chart_js) > 100_000

    st_logo, _, logo_bytes = call_app('/assets/zahir_one_logo.png')
    assert st_logo == 200 and logo_bytes.startswith(b'\x89PNG')


def test_api_overview_reconciliation(local_access):
    st, _, raw = call_app('/api/overview')
    assert st == 200
    data = json.loads(raw)
    k = data['kpis']
    assert k['total_customers'] == 2747
    assert k['model_participants'] == 2112
    assert k['nonmodel_customers'] == 635
    assert (k['parsial'], k['tertunda']) == (538, 97)
    assert k['total_m_short'] == 'Rp15,95 miliar'
    assert k['total_m_exact'] == 'Rp15.946.054.656,73'
    assert k['ranked_f_complete'] == 2153
    assert k['product_complete_10'] == 2112
    assert k['overlap_model_product'] == 2071
    assert {c['code']: c['n'] for c in data['clusters']} == {'C01': 934, 'C02': 805, 'C03': 373}
    assert len(data['top10']) == 10


def test_api_rankings_search_and_nonmodel_detail(local_access, bundle):
    st, _, raw = call_app('/api/rankings', query={'scope': 'Peringkat_F_Lengkap'})
    assert st == 200
    rk = json.loads(raw)
    assert rk['total_matched'] == 2153
    assert rk['summary']['nonmodel_ranked_k2'] == 41

    st_all, _, raw_all = call_app('/api/rankings', query={'scope': 'ALL'})
    assert st_all == 200 and json.loads(raw_all)['total_matched'] == 2747

    st_nf, _, raw_nf = call_app('/api/search', query={'q': 'ZZZ_TIDAK_ADA_999'})
    assert st_nf == 200 and json.loads(raw_nf)['items'] == []

    # Pelanggan tertunda (nonmodel)
    tertunda_id = bundle['customers'].loc[bundle['customers'].status_kesiapan.eq('tertunda'), ID].iloc[0]
    st_det, _, raw_det = call_app(f'/api/customers/{tertunda_id}')
    assert st_det == 200
    det = json.loads(raw_det)
    assert det['id'] == tertunda_id
    assert not det['in_model']
    assert det['cluster'] == ''
    assert det['readiness'] == 'tertunda'
    assert det['m_display'] == 'Belum lengkap'
    assert det['offer_amount'] == 'Belum ditentukan'

    # Pelanggan K2 (F & R lengkap, M parsial)
    k2_id = bundle['customers'].loc[bundle['customers'].kode_kualitas_data_fitur == 'K2_F_dan_R_Lengkap_M_Belum_Lengkap', ID].iloc[0]
    st_k2, _, raw_k2 = call_app(f'/api/customers/{k2_id}')
    assert st_k2 == 200
    k2 = json.loads(raw_k2)
    assert k2['rfm_completeness']['F_lengkap'] is True
    assert k2['rfm_completeness']['R_lengkap'] is True
    assert k2['rfm_completeness']['M_lengkap'] is False
    assert k2['in_ranking'] is True


def test_history_filter_sterile_for_rfm_and_cluster(local_access, bundle):
    cid = bundle['customers'].loc[bundle['customers'].masuk_model & bundle['customers'].R_hari.gt(730), ID].iloc[0]
    st1, _, r1 = call_app(f'/api/customers/{cid}')
    st2, _, r2 = call_app(f'/api/customers/{cid}', query={'year': '2026'})
    st3, _, r3 = call_app(f'/api/customers/{cid}', query={'start': '2026-09-10', 'end': '2026-01-01'})
    assert (st1, st2, st3) == (200, 200, 200)
    d1, d2, d3 = json.loads(r1), json.loads(r2), json.loads(r3)
    # Filter riwayat tidak pernah mengubah RFM historis ataupun cluster
    for field in ['cluster', 'f', 'r', 'm_sen', 'f_display', 'r_display', 'm_display']:
        assert d1[field] == d2[field] == d3[field]
    assert d2['history_summary']['rows'] == 0
    assert d2['history_summary']['m_display'] == 'Belum tersedia'
    assert d3['history_date_error'] is True


def test_segments_products_offers_simulate_and_about(local_access):
    for cl in ['C01', 'C02', 'C03', 'Tanpa cluster']:
        st, _, raw = call_app('/api/segments', query={'cluster': cl})
        assert st == 200
        seg = json.loads(raw)
        assert seg['selected'] == cl
        assert len(seg['cross_clusters']) == 3

    st_p, _, raw_p = call_app('/api/products')
    assert st_p == 200
    prod = json.loads(raw_p)
    assert sum(x['n'] for x in prod['availability_donut']) == 2747
    assert len(prod['packages']) >= 7

    st_o, _, raw_o = call_app('/api/offers')
    assert st_o == 200
    off = json.loads(raw_o)
    assert sum(t['n'] for t in off['tiers']) == 2747
    assert off['acc6_discounts'][0] == 'Belum dipilih'
    assert off['online_bonuses'][0] == 'Belum dipilih'

    # Simulasi Accounting 6: Belum dipilih, 0%, 50%
    st_s0, _, rs0 = call_app('/api/simulate', method='POST', json_body={'line': 'acc6', 'price': 10000000, 'choice': 'Belum dipilih'})
    assert st_s0 == 200 and json.loads(rs0)['harga_setelah_rp'] == 'Belum dipilih'

    st_s1, _, rs1 = call_app('/api/simulate', method='POST', json_body={'line': 'acc6', 'price': 10000000, 'choice': '0%'})
    assert st_s1 == 200 and json.loads(rs1)['potongan_rp'] == 'Rp0' and json.loads(rs1)['harga_setelah_rp'] == 'Rp10.000.000'

    st_s2, _, rs2 = call_app('/api/simulate', method='POST', json_body={'line': 'acc6', 'price': 10000000, 'choice': '50%'})
    d_s2 = json.loads(rs2)
    assert st_s2 == 200 and d_s2['potongan_rp'] == 'Rp5.000.000' and d_s2['harga_setelah_rp'] == 'Rp5.000.000'
    assert d_s2['catatan'] == 'Simulasi. Keputusan penawaran oleh Zahir Surabaya.'

    # Simulasi Zahir Online: +6 bulan
    st_on, _, ron = call_app('/api/simulate', method='POST', json_body={'line': 'online', 'base_months': 12, 'price': 2400000, 'choice': '+6 bulan masa aktif'})
    d_on = json.loads(ron)
    assert st_on == 200 and d_on['tambahan_bulan'] == 6 and d_on['total_masa_aktif_bulan'] == 18

    st_ab, _, raw_ab = call_app('/api/about')
    assert st_ab == 200
    ab = json.loads(raw_ab)
    assert any(r['k'] == 3 and r['selected'] for r in ab['eval_rows'])
    assert any('bukan laba bersih' in txt for txt in ab['limitations'])


def test_api_bi_endpoints_and_narrative_consistency(local_access):
    st_sum, _, raw_sum = call_app('/api/bi/summary')
    assert st_sum == 200
    bsum = json.loads(raw_sum)
    assert bsum['kpis']['total_customers'] == 2747
    assert bsum['kpis']['f_complete_positive'] == 2153
    assert bsum['kpis']['single_buyers_n'] == 1312
    assert bsum['kpis']['repeat_buyers_n'] == 841
    assert bsum['kpis']['k5a_pending_orders'] == 75
    assert bsum['kpis']['k5b_nonpaid_f0'] == 22
    assert bsum['kpis']['p1_initial_priority_n'] == 48
    groups = bsum['report_groups']
    for dimension in ('kode_cluster', 'kode_prioritas'):
        assert sum(row['customers'] for row in groups[dimension]) == 2747
        assert sum(row['repeat'] for row in groups[dimension]) == 841
    c03 = next(row for row in groups['kode_cluster'] if row['label'] == 'C03')
    assert c03['customers'] == c03['repeat'] == 373
    assert len(bsum['short_findings']) == 3
    assert [x['label'] for x in bsum['purchase_chart']] == ['1 kali', '2 kali', '3 kali', '4–5 kali', '6–9 kali', '10 kali atau lebih']
    assert len(bsum['findings']) == 5
    t3 = next(f['numbers_and_scope'] for f in bsum['findings'] if f['no'] == 3)
    assert 'Flexy Trade (856 pelanggan total' in t3
    assert 'Small Business (598 pelanggan total' in t3
    assert 'Zahir POS (297 pelanggan total' in t3
    assert 'Zahir Online (181 pelanggan total' in t3
    assert '1.652 pelanggan pernah membeli modul/add-on' in t3
    assert '674 pelanggan pernah membeli layanan/pelatihan' in t3

    st_pr, _, raw_pr = call_app('/api/bi/products')
    assert st_pr == 200
    bpr = json.loads(raw_pr)
    assert bpr['denominators']['total_customers'] == 2747
    assert bpr['denominators']['packaged_customers'] == 2324
    assert bpr['denominators']['customer_package_pairs'] == 3062
    assert bpr['denominators']['effective_root_rows'] == 19596
    assert bpr['denominators']['supporting_detail_rows'] == 13

    st_po, _, raw_po = call_app('/api/bi/priorities')
    assert st_po == 200
    bpo = json.loads(raw_po)
    assert len(bpo['sensitivity']) == 11
    assert len(bpo['transitions']) == 17

    st_fw, _, raw_fw = call_app('/api/bi/followup', query={'priority': 'P1'})
    assert st_fw == 200
    bfw = json.loads(raw_fw)
    assert bfw['total_matched'] == 48
    assert len(bfw['items'][0]['confirm_items']) >= 1

    st_k24, _, raw_k24 = call_app('/api/bi/followup', query={'priority': 'ALL', 'quality': 'K2_K4'})
    assert st_k24 == 200 and json.loads(raw_k24)['total_matched'] == 538

    st_k34, _, raw_k34 = call_app('/api/bi/followup', query={'priority': 'ALL', 'quality': 'K3_K4'})
    assert st_k34 == 200 and json.loads(raw_k34)['total_matched'] == 497

    st_k5b, _, raw_k5b = call_app('/api/bi/followup', query={'priority': 'ALL', 'quality': 'K5B'})
    assert st_k5b == 200 and json.loads(raw_k5b)['total_matched'] == 22


def test_fail_closed_oidc_and_local_bind_restrictions(monkeypatch):
    # Default mode oidc tanpa konfigurasi harus memblokir / dan /api/* tanpa memuat data bisnis
    monkeypatch.setenv('DASHBOARD_ACCESS_MODE', 'oidc')
    st_home, _, home_body = call_app('/')
    assert st_home == 503
    assert b'Akses daring belum dikonfigurasi' in home_body
    assert b'PK-SBY-' not in home_body

    for ep in ['/api/overview', '/api/rankings', '/api/segments', '/api/products', '/api/offers', '/api/bi/summary', '/api/bi/products', '/api/bi/priorities', '/api/bi/followup', '/api/about']:
        st_api, _, api_body = call_app(ep)
        assert st_api == 503
        assert json.loads(api_body)['decision'] == 'unconfigured'

    # Mode local_only pada alamat non-loopback 0.0.0.0 harus ditolak
    monkeypatch.setenv('DASHBOARD_ACCESS_MODE', 'local_only')
    monkeypatch.setenv('DASHBOARD_BIND_HOST', '0.0.0.0')
    st_blk, _, blk_body = call_app('/')
    assert st_blk == 403
    assert b'loopback' in blk_body
    st_api_blk, _, _ = call_app('/api/overview')
    assert st_api_blk == 403
