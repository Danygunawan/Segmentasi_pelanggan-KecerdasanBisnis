"""Menyiapkan allowlist paket lokal dari hasil analisis 07–09 dan keluaran_notebook_utama (Tahap 10); tidak dipanggil saat aplikasi dibuka."""
from pathlib import Path
import argparse
import json
import shutil

import pandas as pd
from data_access import TABLES, sha256


def build(source: Path, target: Path):
    contract09 = pd.read_csv(source / 'ipynb_dataset/09_kontrak_data_dashboard.csv')
    allowed09 = set(contract09.berkas_rel_proyek)
    audit09 = json.loads((source / 'json/09_manifest_validasi.json').read_text(encoding='utf-8'))
    manifest10 = json.loads((source / 'keluaran_notebook_utama/json/10_manifest_notebook_utama.json').read_text(encoding='utf-8'))
    csv_hashes_10 = manifest10.get('csv_outputs', {})
    manifest_bi = json.loads((source / 'keluaran_kecerdasan_bisnis/json/bi_manifest_tahap_01.json').read_text(encoding='utf-8'))
    bi_hashes = {item['path']: item['sha256'] for item in manifest_bi.get('generated_outputs', [])}

    records = []
    for folder in ['data', 'assets', 'docs']:
        (target / folder).mkdir(parents=True, exist_ok=True)

    def record_09(original, relative, selected):
        if original not in allowed09:
            raise ValueError('Berkas di luar kontrak 09: ' + original)
        expected = audit09.get('output_hashes', {}).get(original)
        expected = expected or next((h for name, h in audit09['input_hashes'].items() if name.replace(chr(92), '/').endswith('/' + original)), None)
        expected = expected or next((h for name, h in audit09['protected_hashes'].items() if name.replace(chr(92), '/').endswith('/' + original)), None)
        if expected is None or sha256(source / original) != expected:
            raise ValueError('Versi sumber berbeda dari audit 09: ' + original)
        records.append({
            'path': relative,
            'sha256': sha256(target / relative),
            'source': original,
            'source_sha256': sha256(source / original),
            'selected_columns_or_fields': selected,
        })

    def record_10(fname, relative, selected):
        original = 'keluaran_notebook_utama/csv/' + fname
        src_path = source / original
        expected = csv_hashes_10.get(fname)
        if expected is None or sha256(src_path) != expected:
            raise ValueError('Versi sumber berbeda dari manifest 10: ' + original)
        records.append({
            'path': relative,
            'sha256': sha256(target / relative),
            'source': original,
            'source_sha256': sha256(src_path),
            'selected_columns_or_fields': selected,
        })

    def record_bi(fname, relative, selected):
        rel_in_bi = 'paket_dashboard_bi/' + fname
        original = 'keluaran_kecerdasan_bisnis/' + rel_in_bi
        src_path = source / original
        expected = bi_hashes.get(rel_in_bi)
        if expected is None or sha256(src_path) != expected:
            raise ValueError('Versi sumber berbeda dari manifest BI: ' + original)
        records.append({
            'path': relative,
            'sha256': sha256(target / relative),
            'source': original,
            'source_sha256': sha256(src_path),
            'selected_columns_or_fields': selected,
        })

    for _, (name, columns) in TABLES.items():
        if name.startswith('10_'):
            src_csv = source / 'keluaran_notebook_utama/csv' / name
            frame = pd.read_csv(src_csv, dtype='string', keep_default_na=False, encoding='utf-8-sig', usecols=columns)
            frame[columns].to_csv(target / 'data' / name, index=False, encoding='utf-8-sig', lineterminator=chr(10))
            record_10(name, 'data/' + name, columns)
        elif name.startswith('paket_bi_'):
            src_csv = source / 'keluaran_kecerdasan_bisnis/paket_dashboard_bi' / name
            frame = pd.read_csv(src_csv, dtype='string', keep_default_na=False, encoding='utf-8-sig', usecols=columns)
            frame[columns].to_csv(target / 'data' / name, index=False, encoding='utf-8-sig', lineterminator=chr(10))
            record_bi(name, 'data/' + name, columns)
        else:
            original = 'ipynb_dataset/' + name
            frame = pd.read_csv(source / original, dtype='string', keep_default_na=False, encoding='utf-8-sig', usecols=columns)
            frame[columns].to_csv(target / 'data' / name, index=False, encoding='utf-8-sig', lineterminator=chr(10))
            record_09(original, 'data/' + name, columns)

    conf = json.loads((source / 'json/07_konfigurasi_model.json').read_text(encoding='utf-8'))
    config = {k: conf[k] for k in ['version_date', 'period', 'library_versions', 'metrics', 'limitations']}
    config['baseline'] = {k: conf['baseline'][k] for k in ['features', 'transforms', 'scaler', 'linkage', 'metric', 'k_selected_provisional', 'selection_reason']}
    config['stability'] = {k: conf['stability'][k] for k in ['base_seed', 'seeds', 'repetitions', 'fraction', 'n_subsample', 'replacement', 'preprocessing_refit', 'summary']}
    (target / 'data/07_konfigurasi_model.json').write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
    record_09('json/07_konfigurasi_model.json', 'data/07_konfigurasi_model.json', list(config))

    provenance = {k: audit09[k] for k in ['stage_date', 'period', 'counts', 'model_quality', 'M_participants_exact_rupiah',
                  'M_participants_display_rounded_rupiah', 'validation', 'mentor_source', 'mentor_consultation_date', 'mentor_identity']}
    provenance['products'] = {k: audit09['products'][k] for k in ['brochure_status', 'mapped_customer_count', 'mapped_order_count', 'mapped_from_price', 'M_allocated_to_product']}
    provenance['provenance_note'] = 'Ringkasan eksplisit manifest audit 09; dilengkapi manifest 10 dari keluaran_notebook_utama.'
    (target / 'data/09_manifest_validasi.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding='utf-8')
    records.append({
        'path': 'data/09_manifest_validasi.json',
        'sha256': sha256(target / 'data/09_manifest_validasi.json'),
        'source': 'json/09_manifest_validasi.json',
        'source_sha256': sha256(source / 'json/09_manifest_validasi.json'),
        'selected_columns_or_fields': list(provenance),
    })

    # Simpan ringkasan manifest 10
    m10_selected = {k: manifest10[k] for k in ['notebook', 'execution_date', 'timezone', 'environment', 'reconciliation_counts', 'protected_files_checked', 'protected_files_unchanged']}
    (target / 'data/10_manifest_notebook_utama.json').write_text(json.dumps(m10_selected, ensure_ascii=False, indent=2), encoding='utf-8')
    records.append({
        'path': 'data/10_manifest_notebook_utama.json',
        'sha256': sha256(target / 'data/10_manifest_notebook_utama.json'),
        'source': 'keluaran_notebook_utama/json/10_manifest_notebook_utama.json',
        'source_sha256': sha256(source / 'keluaran_notebook_utama/json/10_manifest_notebook_utama.json'),
        'selected_columns_or_fields': list(m10_selected),
    })

    # Simpan manifest paket dashboard BI
    src_bi_manifest = source / 'keluaran_kecerdasan_bisnis/paket_dashboard_bi/bi_manifest_paket_dashboard.json'
    shutil.copyfile(src_bi_manifest, target / 'data/bi_manifest_paket_dashboard.json')
    record_bi('bi_manifest_paket_dashboard.json', 'data/bi_manifest_paket_dashboard.json', ['contract_version', 'rule_version', 'status_integrasi_aplikasi', 'navigation_groups', 'package_files'])

    for original, relative in [
        ('md/09_catatan_konsultasi_dan_interpretasi.md', 'docs/09_catatan_konsultasi_dan_interpretasi.md'),
        ('gambar/09_kontribusi_pelanggan_pembelian_nominal.png', 'assets/09_kontribusi_pelanggan_pembelian_nominal.png'),
    ]:
        shutil.copyfile(source / original, target / relative)
        record_09(original, relative, 'berkas agregat/narasi terpilih, tanpa perubahan')

    shutil.copyfile(source / 'md/10_review_metodologi_dan_interpretasi.md', target / 'docs/10_review_metodologi_dan_interpretasi.md')
    records.append({
        'path': 'docs/10_review_metodologi_dan_interpretasi.md',
        'sha256': sha256(target / 'docs/10_review_metodologi_dan_interpretasi.md'),
        'source': 'md/10_review_metodologi_dan_interpretasi.md',
        'source_sha256': sha256(source / 'md/10_review_metodologi_dan_interpretasi.md'),
        'selected_columns_or_fields': 'laporan review metodologi tahap 10',
    })

    manifest = {
        'format_version': 1,
        'package_date': '2026-11-20',
        'access': 'private business data; not a public dataset',
        'source_audit_09_sha256': sha256(source / 'json/09_manifest_validasi.json'),
        'source_manifest_10_sha256': sha256(source / 'keluaran_notebook_utama/json/10_manifest_notebook_utama.json'),
        'reference_date': '2026-09-11',
        'no_training': True,
        'bundle_files': records,
    }

    logo = target / 'assets/zahir_one_logo.png'
    branding_file = target / 'docs/branding_asset.json'
    if logo.is_file() and branding_file.is_file():
        branding = json.loads(branding_file.read_text(encoding='utf-8'))
        if sha256(logo) != branding['sha256_original']:
            raise ValueError('Logo berbeda dari aset asli pengguna.')
        manifest['bundle_files'].append({
            'path': 'assets/zahir_one_logo.png',
            'sha256': sha256(logo),
            'source': branding['source_filename'],
            'source_sha256': branding['sha256_original'],
            'source_kind': 'user_supplied_brand_asset',
            'selected_columns_or_fields': 'original PNG bytes',
        })

    (target / 'release_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True, help='Folder analisis 01–10, hanya untuk proses persiapan paket.')
    args = parser.parse_args()
    manifest = build(args.source.resolve(), Path(__file__).resolve().parent)
    print('Paket lokal siap:', len(manifest['bundle_files']), 'berkas terpilih. Tidak ada unggahan/deployment.')
