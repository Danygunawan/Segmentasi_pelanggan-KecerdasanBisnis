import json
import re
from PIL import Image
from data_access import BASE, EXPECTED, sha256
from server import DISPLAY_NAMES, followup_points, short_money_miliar


def test_six_nav_menus_and_zero_embedded_customer_data():
    html = (BASE / 'frontend/index.html').read_text(encoding='utf-8')
    nav_ids = re.findall(r'id="(nav-[a-z-]+)"', html)
    assert nav_ids == [
        'nav-ringkasan',
        'nav-peringkat',
        'nav-segmentasi',
        'nav-bi-ringkasan',
        'nav-produk',
        'nav-penawaran',
        'nav-tentang',
    ]
    assert 'Analisis Segmentasi Pelanggan' in html
    assert 'Kecerdasan Bisnis' in html
    assert 'Ringkasan Segmentasi' in html
    assert 'Ringkasan BI' in html
    assert 'Pola Pembelian dan Produk' in html
    assert 'Prioritas Tindak Lanjut' in html
    assert 'Tentang Analisis' in html
    # Tidak ada menu Detail Pelanggan terpisah, tidak ada lonceng notifikasi/profil login palsu, tidak ada periode di header
    assert 'notif-popover' not in html
    assert 'profile-popover' not in html
    assert 'period-pill' not in html
    # Tidak ada teks Surabaya/Segmentasi di bagian logo sidebar
    assert 'brand-sub' not in html
    assert 'brand-logo-pill' not in html
    # Tidak ada kode pelanggan atau nama bisnis tertanam di HTML statis
    assert 'PK-SBY-' not in html
    # Logo resmi digunakan secara proporsional (150x50 = tepat 3:1) dengan latar transparan
    assert '/assets/zahir_one_logo.png' in html
    assert 'width="150"' in html and 'height="50"' in html
    # Label yang disederhanakan
    assert 'Total Nilai Pembelian' in html
    assert 'Tiga Kelompok Pelanggan' in html
    assert 'Median Hari Sejak Pembelian Terakhir' in html
    assert 'Dalam arsip Surabaya yang dianalisis' in html
    assert '100% arsip SBY' not in html


def test_display_names_and_short_money():
    assert short_money_miliar(EXPECTED['M_sen']) == 'Rp15,95 miliar'
    assert DISPLAY_NAMES['C01'] == 'Dominan sekali beli — nominal lebih rendah'
    assert DISPLAY_NAMES['C02'] == 'Dominan sekali beli — nominal lebih tinggi'
    assert DISPLAY_NAMES['C03'] == 'Pembelian berulang — nominal kumulatif tinggi'
    assert DISPLAY_NAMES['Tanpa cluster'] == 'Belum dikelompokkan'
    assert not any('Small Business' in v or 'Enterprise' in v for v in DISPLAY_NAMES.values())


def test_recommendations_are_short_and_from_existing_rules(bundle):
    for _, row in bundle['customers'].iterrows():
        points = followup_points(row)
        assert 1 <= len(points) <= 3
        assert len(set(points)) == len(points)
        assert all(len(p) < 95 and '%' not in p for p in points)
        if any('berulang' in p for p in points):
            assert 'H01' in row.kode_aturan_json
        if any('belum lengkap' in p for p in points):
            assert set(row.kode_aturan_json).intersection({'D01', 'H03', 'H00', 'R04'})


def test_logo_original_bytes_and_transparency_preserved():
    metadata = json.loads((BASE / 'docs/branding_asset.json').read_text(encoding='utf-8'))
    logo = BASE / 'assets/zahir_one_logo.png'
    assert sha256(logo) == metadata['sha256_original'] == metadata['sha256_copy']
    with Image.open(logo) as image:
        assert image.mode == 'RGBA' and list(image.size) == metadata['dimensions_px']
        assert image.getchannel('A').getextrema() == (0, 255)


def luminance(hex_color):
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    vals = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
    return .2126 * vals[0] + .7152 * vals[1] + .0722 * vals[2]


def test_text_contrast_against_white():
    for color in ['#181B20', '#374151', '#C8102E', '#16649E']:
        assert 1.05 / (luminance(color) + .05) >= 4.5
