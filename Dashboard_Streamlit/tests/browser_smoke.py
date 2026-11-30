"""Uji browser desktop (1440x1050) & sempit (390x844):
Verifikasi visual 6 menu, ukuran sidebar 240px, header 60px, logo asli 3:1, mode terang/gelap,
pencarian, drawer detail pelanggan, simulasi penawaran, dan pembandingan side-by-side HTML referensi."""
from pathlib import Path
import json
from playwright.sync_api import sync_playwright, expect

BASE = Path(__file__).resolve().parents[1]
FOLDER = 'integrasi_bi_2026-11-22/final'
PAGES = [
    ('nav-ringkasan', 'Ringkasan Segmentasi', 'ringkasan_segmentasi'),
    ('nav-peringkat', 'Peringkat Pelanggan', 'peringkat_pelanggan'),
    ('nav-segmentasi', 'Segmentasi Pelanggan', 'segmentasi_pelanggan'),
    ('nav-bi-ringkasan', 'Ringkasan BI', 'bi_ringkasan'),
    ('nav-produk', 'Pola Pembelian dan Produk', 'bi_pola_pembelian_dan_produk'),
    ('nav-penawaran', 'Prioritas Tindak Lanjut', 'bi_prioritas_tindak_lanjut'),
    ('nav-tentang', 'Tentang Analisis', 'tentang_analisis'),
]


def fit_check(page):
    res = page.evaluate("""()=>{
      const doc = document.documentElement;
      return {
        innerWidth: window.innerWidth,
        scrollWidth: doc.scrollWidth,
        overflowPx: Math.max(0, doc.scrollWidth - window.innerWidth),
      };
    }""")
    assert res['scrollWidth'] <= res['innerWidth'] + 2, res
    return res


def logo_check(page):
    img = page.locator('#sidebar img.brand-logo-img')
    expect(img).to_be_visible(timeout=15000)
    shape = img.evaluate("""(e)=>{
      const r = e.getBoundingClientRect();
      const sb = document.getElementById('sidebar').getBoundingClientRect();
      const parentBg = getComputedStyle(e.parentElement).backgroundColor;
      return {
        w: Math.round(r.width), h: Math.round(r.height),
        nw: e.naturalWidth, nh: e.naturalHeight,
        leftGap: Math.round(r.left - sb.left),
        rightGap: Math.round(sb.right - r.right),
        parentBg,
      };
    }""")
    assert shape['nw'] == 2172 and shape['nh'] == 724, shape
    assert abs(shape['w'] / shape['h'] - 3.0) < 0.02 and 120 <= shape['w'] <= 180, shape
    assert shape['leftGap'] >= 20 and shape['rightGap'] >= 20 and abs(shape['leftGap'] - shape['rightGap']) <= 4, shape
    assert shape['parentBg'] == 'rgba(0, 0, 0, 0)', shape
    return shape


def wait_canvas_charts(page, view_id, min_count):
    page.wait_for_function(
        '([vid, n])=>Array.from(document.querySelectorAll(`#${vid} canvas`)).filter(c=>c.getBoundingClientRect().width>40 && c.getBoundingClientRect().height>40).length>=n',
        arg=[view_id, min_count],
        timeout=20000,
    )


def run():
    output = BASE / 'docs/screenshots' / FOLDER
    output.mkdir(parents=True, exist_ok=True)
    screenshots = []
    errors = []
    results = []

    def shot(page, name):
        page.screenshot(path=str(output / name))
        screenshots.append(FOLDER + '/' + name)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)

        # 1. Tangkap HTML referensi pada viewport & zoom identik (1440x1050 & 390x844, zoom 100%)
        ref_html = BASE.parent / 'zahir_one_segmentasi_pelanggan_surabaya.html'
        ref_metrics = {}
        if ref_html.is_file():
            for ref_name, vw, vh in [('referensi_html_ringkasan.png', 1440, 1050), ('referensi_html_sempit.png', 390, 844)]:
                ctx_ref = browser.new_context(viewport={'width': vw, 'height': vh}, device_scale_factor=1)
                p_ref = ctx_ref.new_page()
                p_ref.goto(ref_html.as_uri(), wait_until='load')
                p_ref.wait_for_timeout(700)
                if vw == 1440:
                    ref_metrics = p_ref.evaluate("""()=>{
                      const sb = document.getElementById('sidebar').getBoundingClientRect();
                      const hdr = document.querySelector('header').getBoundingClientRect();
                      return { sidebar_w: Math.round(sb.width), header_h: Math.round(hdr.height) };
                    }""")
                p_ref.screenshot(path=str(output / ref_name))
                screenshots.append(FOLDER + '/' + ref_name)
                ctx_ref.close()

        # 2. Uji dashboard aktif (desktop 1440x1050 & sempit 390x844)
        for kind, width, height in [('desktop', 1440, 1050), ('sempit', 390, 844)]:
            context = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=1)
            page = context.new_page()
            page.on('pageerror', lambda e: errors.append(str(e)))
            resp = page.goto('http://127.0.0.1:8501', wait_until='networkidle')
            assert resp.status == 200

            # Tunggu KPI Ringkasan terisi dari /api/overview
            expect(page.locator('#kpi-total')).to_have_text('2.747', timeout=20000)
            expect(page.locator('#kpi-model')).to_have_text('2.112', timeout=20000)
            expect(page.locator('#kpi-nonmodel')).to_have_text('635', timeout=20000)
            expect(page.locator('#kpi-m-short')).to_have_text('Rp15,95 miliar', timeout=20000)
            expect(page.locator('#kpi-total-sub')).to_have_text('Dalam arsip Surabaya yang dianalisis', timeout=10000)
            expect(page.locator('#kpi-m-exact')).to_have_text('Dari 2.112 pelanggan yang dikelompokkan', timeout=10000)

            # Pastikan tidak ada komponen Streamlit / radio button / periode di header
            assert page.locator('[data-testid="stToolbar"]').count() == 0
            assert page.locator('input[type="radio"]').count() == 0
            assert page.locator('.period-pill').count() == 0
            assert page.locator('.side-link').count() == 7

            layout_info = page.evaluate("""()=>{
              const sb = document.getElementById('sidebar');
              const hdr = document.querySelector('header.top-navbar');
              return {
                sidebar_w: Math.round(sb.getBoundingClientRect().width),
                sidebar_bg: getComputedStyle(sb).backgroundColor,
                header_h: Math.round(hdr.getBoundingClientRect().height),
                theme: document.documentElement.getAttribute('data-theme'),
              };
            }""")
            assert layout_info['sidebar_w'] == 240, layout_info
            assert layout_info['sidebar_bg'] == 'rgb(24, 27, 32)', layout_info
            assert layout_info['header_h'] == 60, layout_info
            assert layout_info['theme'] == 'light', layout_info

            if kind == 'sempit':
                page.click('#burger-btn')
                page.wait_for_timeout(300)
                shape = logo_check(page)
                shot(page, 'sempit_00_sidebar_gelap_logo.png')
                page.click('.mobile-close-btn')
                page.wait_for_timeout(250)
            else:
                shape = logo_check(page)

            page_checks = []
            for idx, (nav_id, label, slug) in enumerate(PAGES, 1):
                if kind == 'sempit':
                    page.click('#burger-btn')
                    page.wait_for_timeout(250)
                page.click(f'#{nav_id}')
                page.wait_for_timeout(450)

                view_id = 'view-' + nav_id.replace('nav-', '')
                if nav_id == 'nav-ringkasan':
                    wait_canvas_charts(page, view_id, 2)
                elif nav_id == 'nav-peringkat':
                    expect(page.locator('#rk-tbody tr')).not_to_have_count(0, timeout=15000)
                    wait_canvas_charts(page, view_id, 1)
                elif nav_id == 'nav-segmentasi':
                    expect(page.locator('#seg-kpi-n')).to_have_text('373', timeout=15000)
                    wait_canvas_charts(page, view_id, 4)
                elif nav_id == 'nav-bi-ringkasan':
                    expect(page.locator('#bi-kpi-single')).to_have_text('1.312', timeout=15000)
                    expect(page.locator('#bi-kpi-repeat')).to_have_text('841', timeout=15000)
                    expect(page.locator('#bi-kpi-p1')).to_have_text('48', timeout=15000)
                    expect(page.locator('#bi-short-findings .finding-item')).to_have_count(3, timeout=15000)
                    wait_canvas_charts(page, view_id, 1)
                elif nav_id == 'nav-produk':
                    expect(page.locator('#prod-pkg-tbody tr')).not_to_have_count(0, timeout=15000)
                    expect(page.locator('#prod-role-short-tbody tr')).not_to_have_count(0, timeout=15000)
                    wait_canvas_charts(page, view_id, 1)
                elif nav_id == 'nav-penawaran':
                    expect(page.locator('#off-tier-cards .prio-tile')).to_have_count(6, timeout=15000)
                    expect(page.locator('#off-cand-tbody tr')).not_to_have_count(0, timeout=15000)
                    expect(page.locator('#sim-acc6-choice')).to_have_value('Belum dipilih')
                elif nav_id == 'nav-tentang':
                    expect(page.locator('#ab-funnel .funnel-step')).to_have_count(5, timeout=15000)
                    wait_canvas_charts(page, view_id, 2)

                page.evaluate('window.scrollTo(0, 0)')
                page.wait_for_timeout(250)
                fit = fit_check(page)
                shot(page, f'{kind}_{idx:02d}_{slug}.png')
                page_checks.append({'page': label, 'fit': fit})

            # Uji interaksi tambahan di desktop: simulasi 0% & 50%, pencarian -> drawer detail, mode gelap, collapse sidebar
            interactions = {}
            if kind == 'desktop':
                # Simulasi Penawaran & Daftar Kerja Tindak Lanjut BI (via nav-penawaran)
                page.click('#nav-penawaran')
                page.wait_for_timeout(350)
                page.fill('#sim-acc6-price', '10000000')
                page.select_option('#sim-acc6-choice', '0%')
                expect(page.locator('#sim-res-disc')).to_have_text('Rp0', timeout=10000)
                expect(page.locator('#sim-res-after')).to_have_text('Rp10.000.000', timeout=10000)
                page.select_option('#sim-acc6-choice', '50%')
                expect(page.locator('#sim-res-disc')).to_have_text('Rp5.000.000', timeout=10000)
                expect(page.locator('#sim-res-after')).to_have_text('Rp5.000.000', timeout=10000)
                page.locator('#bi-sens-details summary').click()
                page.wait_for_timeout(350)
                expect(page.locator('#off-tier-tbody tr')).to_have_count(6, timeout=10000)
                expect(page.locator('#off-sens-tbody tr')).to_have_count(11, timeout=10000)
                wait_canvas_charts(page, 'view-penawaran', 1)
                page.locator('#off-list-title').scroll_into_view_if_needed()
                page.wait_for_timeout(250)
                shot(page, 'desktop_06b_daftar_tindak_lanjut_dan_simulasi.png')
                interactions['sim_acc6_50pct'] = 'Rp5.000.000'

                # Pencarian header -> buka slide-over drawer Detail Pelanggan
                page.fill('#top-search-input', 'PK-')
                expect(page.locator('#top-search-results .search-item').first).to_be_visible(timeout=10000)
                page.locator('#top-search-results .search-item').first.click()
                expect(page.locator('#customer-drawer.open')).to_be_visible(timeout=10000)
                page.wait_for_timeout(450)
                shot(page, 'desktop_08_drawer_detail_pelanggan.png')
                page.keyboard.press('Escape')
                page.wait_for_timeout(250)
                interactions['search_drawer'] = 'ok'

                # Mode Gelap pada Ringkasan
                page.click('#nav-ringkasan')
                page.wait_for_timeout(350)
                page.click('#theme-toggle-btn')
                page.wait_for_timeout(450)
                assert page.evaluate('document.documentElement.getAttribute("data-theme")') == 'dark'
                fit_check(page)
                shot(page, 'desktop_07_mode_gelap_ringkasan.png')
                # Kembali ke mode terang
                page.click('#theme-toggle-btn')
                page.wait_for_timeout(300)
                assert page.evaluate('document.documentElement.getAttribute("data-theme")') == 'light'

                # Uji collapse & expand sidebar desktop
                page.click('#burger-btn')
                page.wait_for_timeout(300)
                assert page.evaluate('document.body.classList.contains("sidebar-collapsed")') is True
                page.click('#burger-btn')
                page.wait_for_timeout(300)
                assert page.evaluate('document.body.classList.contains("sidebar-collapsed")') is False
                interactions['sidebar_toggle'] = 'ok'

            results.append({
                'kind': kind,
                'viewport': [width, height],
                'layout': layout_info,
                'logo': shape,
                'pages': page_checks,
                'interactions': interactions,
            })
            context.close()

        version = browser.version
        browser.close()

    assert not errors, errors
    summary = {
        'tested_date': '2026-11-20',
        'revision': 'web_reference_2026-11-20',
        'browser': version,
        'channel': 'msedge',
        'headless': True,
        'url': 'http://127.0.0.1:8501',
        'reference_html_metrics': ref_metrics,
        'viewports': results,
        'page_errors': errors,
        'exceptions': 0,
        'screenshots': screenshots,
    }
    (BASE / 'docs/browser_results.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print('BROWSER_PASS', len(results), 'viewports;', len(screenshots), 'screenshots; zero errors/overflow.')


if __name__ == '__main__':
    run()
