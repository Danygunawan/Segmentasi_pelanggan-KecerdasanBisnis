"""Segel hash kode dan buat ZIP privat lokal; tidak mengunggah apa pun."""
from pathlib import Path
import json
import zipfile
import xml.etree.ElementTree as ET
from data_access import BASE, sha256, verify_release


def seal():
    verify_release(BASE)
    manifest_path = BASE / 'release_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    app_paths = [
        BASE / n
        for n in [
            'server.py',
            'data_access.py',
            'access_control.py',
            'run_local.py',
            'package_data.py',
            'build_distribution.py',
            'requirements.txt',
            'requirements-dev.txt',
            'README.md',
            '.gitignore',
            '.streamlit/secrets.toml.example',
        ]
    ]
    app_paths += sorted((BASE / 'frontend').rglob('*'))
    app_paths = [p for p in app_paths if p.is_file()]
    app_paths += sorted((BASE / 'tests').glob('*.py'))
    app_paths += [
        BASE / 'docs' / name
        for name in [
            'laporan_pengujian.md',
            'versions_tested.json',
            'requirements-tested.txt',
            'browser_results.json',
            'pytest_results.xml',
            'source_integrity.json',
            'branding_asset.json',
        ]
    ]
    browser = json.loads((BASE / 'docs/browser_results.json').read_text(encoding='utf-8'))
    suites = ET.parse(BASE / 'docs/pytest_results.xml').getroot().findall('testsuite')
    tests = sum(int(s.attrib['tests']) for s in suites)
    failures = sum(int(s.attrib.get('failures', 0)) + int(s.attrib.get('errors', 0)) for s in suites)
    if not tests or failures or browser.get('exceptions') or browser.get('page_errors'):
        raise ValueError('Hasil pengujian belum lulus; distribusi tidak disegel.')
    manifest['ui_revision'] = browser.get('revision', 'web_reference_2026-11-20')
    manifest['last_local_validation'] = {
        'pytest_passed': tests,
        'browser_screenshots': len(browser['screenshots']),
        'online_authentication_tested': False,
        'deployment': False,
    }
    app_paths += [BASE / 'docs/screenshots' / name for name in browser['screenshots']]
    app_paths += sorted((BASE / 'docs/history').rglob('*.md'))
    if not all(p.is_file() for p in app_paths):
        missing = [str(p) for p in app_paths if not p.is_file()]
        raise FileNotFoundError(f'Lengkapi pengujian/laporan sebelum menyegel distribusi: {missing}')
    manifest['application_files'] = [{'path': p.relative_to(BASE).as_posix(), 'sha256': sha256(p)} for p in app_paths]
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    selected = [BASE / row['path'] for row in manifest['bundle_files']] + app_paths + [manifest_path]
    selected = sorted(set(selected))
    checksums = {p.relative_to(BASE).as_posix(): sha256(p) for p in selected}
    checksum_path = BASE / 'docs/package_checksums.json'
    checksum_path.write_text(json.dumps(checksums, ensure_ascii=False, indent=2), encoding='utf-8')
    selected.append(checksum_path)
    dist = BASE / 'dist'
    dist.mkdir(exist_ok=True)
    archive = dist / 'Dashboard_Streamlit_paket_privat.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for p in selected:
            z.write(p, 'Dashboard_Streamlit/' + p.relative_to(BASE).as_posix())
    (dist / 'sha256.txt').write_text(sha256(archive) + '  ' + archive.name + chr(10), encoding='utf-8')
    print(f'ZIP privat lokal siap: {len(selected)} berkas; {archive.stat().st_size:,} byte. Tidak ada deployment.')


if __name__ == '__main__':
    seal()
